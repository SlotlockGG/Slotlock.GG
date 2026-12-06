import io
import json
import os
import shutil
import tempfile
import zipfile
from uuid import uuid4

from pony.orm import db_session, flush

from WebHostLib import lobby_sandbox, lobby_tests, to_url
from WebHostLib.api.lobby import build_lobby_package
from WebHostLib.models import (
    LOBBY_OPEN, YAML_TEST_FAILED, YAML_TEST_PASSED, YAML_TEST_WAITING, Lobby, LobbyApworld, LobbyLibraryApworld,
    LobbyPlayer, LobbyYaml, LobbyYamlTest,
)

from . import TestBase
from .test_lobby_sandbox import SANDBOX_WORLD


def apworld(game: str = "Sandbox Test", version: str | None = "1.0.0", source: str = SANDBOX_WORLD,
            folder: str = "sandbox_test") -> bytes:
    payload = io.BytesIO()
    manifest = {"game": game}
    if version is not None:
        manifest["world_version"] = version
    with zipfile.ZipFile(payload, "w") as zf:
        zf.writestr(f"{folder}/__init__.py", source)
        zf.writestr(f"{folder}/archipelago.json", json.dumps(manifest))
    return payload.getvalue()


class LobbyTestBase(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.host_session = uuid4()
        self.player_session = uuid4()
        self.saved = {key: self.app.config[key] for key in (
            "LOBBY_SANDBOX_ENABLED", "LOBBY_SANDBOX_RUNNER", "LOBBY_APWORLD_PATH", "LOBBY_SANDBOX_WORKDIR",
            "LOBBY_YAML_TESTS_ENABLED")}
        self.apworld_dir = tempfile.mkdtemp(prefix="library-apworlds-")
        self.app.config.update(LOBBY_APWORLD_PATH=self.apworld_dir, LOBBY_SANDBOX_ENABLED=True,
                               LOBBY_YAML_TESTS_ENABLED=True)
        self.scheduled = []
        self.original_schedule = lobby_tests.schedule
        lobby_tests.schedule = lambda config, lobby_id, delay=0: self.scheduled.append(lobby_id)
        self.original_start = lobby_sandbox.start
        lobby_sandbox.start = lambda config, lobby_id, previous: None
        with db_session:
            lobby = Lobby(title="Library", owner=self.host_session, password_hash="", timeout_minutes=60,
                          max_yamls_per_player=3, race=False, meta="{}", state=LOBBY_OPEN, max_players=0,
                          allow_custom_apworlds=True)
            LobbyPlayer(lobby=lobby, session_id=self.host_session, player_name="Host")
            self.player = LobbyPlayer(lobby=lobby, session_id=self.player_session, player_name="Guest")
            flush()
            self.lobby_id = lobby.id
            self.player_id = self.player.id
        self.lobby_url = to_url(self.lobby_id)

    def tearDown(self) -> None:
        lobby_tests.schedule = self.original_schedule
        lobby_sandbox.start = self.original_start
        self.app.config.update(self.saved)
        shutil.rmtree(self.apworld_dir, ignore_errors=True)

    def as_session(self, session_id):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_id"] = session_id
        return client

    def add_yaml(self, content: bytes, game: str, name: str, is_custom: bool) -> int:
        with db_session:
            yaml_record = LobbyYaml(lobby=Lobby[self.lobby_id], player=LobbyPlayer[self.player_id],
                                    filename=f"{name}.yaml", yaml_player_name=name, yaml_game=game,
                                    is_custom=is_custom, requires_game_version=None, content=content)
            flush()
            return yaml_record.id

    def upload_library(self, data: bytes, filename: str = "sandbox_test.apworld", session_id=None):
        return self.as_session(session_id or self.host_session).post(
            f"/api/lobby/{self.lobby_url}/library-apworld",
            data={"file": (io.BytesIO(data), filename)}, content_type="multipart/form-data")


class TestLobbyLibrary(LobbyTestBase):
    def test_host_library_covers_players_custom_yaml(self) -> None:
        self.add_yaml(b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n", "Sandbox Test", "Boxy", True)
        host = self.as_session(self.host_session)
        self.assertIn("Missing APWorlds", host.post(f"/api/lobby/{self.lobby_url}/generate").get_json()["error"])

        response = self.upload_library(apworld())
        self.assertEqual(response.status_code, 201, response.get_json())
        status = self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()
        yaml_info = status["players"][1]["yamls"][0]
        self.assertTrue(yaml_info["apworld"]["from_library"])
        self.assertEqual(status["library_apworlds"][0]["used_by"], 1)
        self.assertFalse(status["force_local_generation"])
        self.assertEqual(host.post(f"/api/lobby/{self.lobby_url}/generate").status_code, 202)

    def test_package_has_library_apworlds_only_for_played_games(self) -> None:
        self.add_yaml(b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n", "Sandbox Test", "Boxy", True)
        self.assertEqual(self.upload_library(apworld()).status_code, 201)
        clique = apworld("Clique", "9.0.0", "", "clique")
        self.assertEqual(self.upload_library(clique, "clique.apworld").status_code, 201)
        with db_session:
            package, _ = build_lobby_package(Lobby[self.lobby_id])
        names = zipfile.ZipFile(io.BytesIO(package)).namelist()
        self.assertIn("custom_worlds/sandbox_test.apworld", names)
        self.assertNotIn("custom_worlds/clique.apworld", names)

    def test_only_the_host_manages_the_library(self) -> None:
        self.assertEqual(self.upload_library(apworld(), session_id=self.player_session).status_code, 403)
        self.assertEqual(self.upload_library(apworld()).status_code, 201)
        with db_session:
            library_id = LobbyLibraryApworld.select().first().id
        player = self.as_session(self.player_session)
        url = f"/api/lobby/{self.lobby_url}/library-apworld/{library_id}"
        self.assertEqual(player.get(url).status_code, 200)
        self.assertEqual(player.delete(url).status_code, 403)
        self.assertEqual(self.as_session(self.host_session).delete(url).status_code, 200)
        with db_session:
            self.assertEqual(LobbyLibraryApworld.select().count(), 0)

    def test_newer_upload_replaces_the_game(self) -> None:
        self.assertEqual(self.upload_library(apworld(version="1.0.0")).status_code, 201)
        self.assertEqual(self.upload_library(apworld(version="1.1.0")).status_code, 201)
        with db_session:
            self.assertEqual([a.world_version for a in LobbyLibraryApworld.select()], ["1.1.0"])

    def test_two_part_versions_are_explained(self) -> None:
        response = self.upload_library(apworld(version="1.4"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("three numbers", response.get_json()["error"])

    def test_known_game_yaml_uses_library_apworld(self) -> None:
        clique = apworld("Clique", "9.0.0", "", "clique")
        self.assertEqual(self.upload_library(clique, "clique.apworld").status_code, 201)
        response = self.as_session(self.player_session).post(
            f"/api/lobby/{self.lobby_url}/upload",
            data={"file": (io.BytesIO(b"name: Clicky\ngame: Clique\nClique:\n  not_a_real_option: true\n"),
                           "clicky.yaml")},
            content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201, response.get_json())
        result = response.get_json()
        self.assertNotIn("needs_apworld_confirmation", result)
        self.assertNotIn("upgrades_needed", result)
        self.assertIn("from the host", result["active_apworld_notices"][0])
        self.assertIn(self.lobby_id, self.scheduled)


class TestHostApworldsOnly(LobbyTestBase):
    def set_host_only(self, value: bool, session_id=None):
        return self.as_session(session_id or self.host_session).patch(
            f"/api/lobby/{self.lobby_url}/settings", json={"host_apworlds_only": value})

    def upload_yaml(self, content: bytes, filename: str):
        return self.as_session(self.player_session).post(
            f"/api/lobby/{self.lobby_url}/upload", data={"file": (io.BytesIO(content), filename)},
            content_type="multipart/form-data")

    def status(self) -> dict:
        return self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()

    def test_only_the_host_turns_it_on(self) -> None:
        self.assertFalse(self.status()["host_apworlds_only"])
        self.assertEqual(self.set_host_only(True, self.player_session).status_code, 403)
        self.assertEqual(self.set_host_only(True).status_code, 200)
        self.assertTrue(self.status()["host_apworlds_only"])
        self.assertEqual(self.set_host_only(False).status_code, 200)
        self.assertFalse(self.status()["host_apworlds_only"])

    def test_it_needs_custom_apworlds(self) -> None:
        with db_session:
            Lobby[self.lobby_id].allow_custom_apworlds = False
        response = self.set_host_only(True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("custom APWorlds", response.get_json()["error"])

    def test_players_cannot_upload_apworlds(self) -> None:
        yaml_id = self.add_yaml(b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n", "Sandbox Test", "Boxy", True)
        self.assertEqual(self.set_host_only(True).status_code, 200)
        response = self.as_session(self.player_session).post(
            f"/api/lobby/{self.lobby_url}/apworld/{yaml_id}",
            data={"file": (io.BytesIO(apworld()), "sandbox_test.apworld")}, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 400)
        self.assertIn("host's APWorlds", response.get_json()["error"])

    def test_custom_yaml_needs_the_hosts_apworld(self) -> None:
        self.assertEqual(self.set_host_only(True).status_code, 200)
        content = b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n"
        response = self.upload_yaml(content, "boxy.yaml")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Host APWorlds", response.get_json()["error"])

        self.assertEqual(self.upload_library(apworld()).status_code, 201)
        response = self.upload_yaml(content, "boxy.yaml")
        self.assertEqual(response.status_code, 201, response.get_json())
        yaml_info = self.status()["players"][1]["yamls"][0]
        self.assertTrue(yaml_info["apworld"]["from_library"])

    def test_players_uploads_are_not_used(self) -> None:
        yaml_id = self.add_yaml(b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n", "Sandbox Test", "Boxy", True)
        path = os.path.join(self.apworld_dir, "player.apworld")
        with open(path, "wb") as file:
            file.write(apworld())
        with db_session:
            LobbyApworld(lobby=Lobby[self.lobby_id], yaml=LobbyYaml[yaml_id], game_name="Sandbox Test",
                         original_filename="sandbox_test.apworld", storage_path=path, file_size=1,
                         world_version="1.0.0")
            package, _ = build_lobby_package(Lobby[self.lobby_id])
        self.assertIn("custom_worlds/sandbox_test.apworld", zipfile.ZipFile(io.BytesIO(package)).namelist())

        self.assertEqual(self.set_host_only(True).status_code, 200)
        self.assertNotIn("apworld", self.status()["players"][1]["yamls"][0])
        with db_session:
            package, _ = build_lobby_package(Lobby[self.lobby_id])
            main, _ = lobby_tests._apworld_sources(Lobby[self.lobby_id])
        self.assertNotIn("custom_worlds/sandbox_test.apworld", zipfile.ZipFile(io.BytesIO(package)).namelist())
        self.assertEqual(main, {})
        response = self.as_session(self.host_session).post(f"/api/lobby/{self.lobby_url}/generate")
        self.assertIn("Missing APWorlds", response.get_json()["error"])


class TestLobbyYamlTests(LobbyTestBase):
    def test_tests_run_against_the_lobby_apworlds(self) -> None:
        self.app.config.update(LOBBY_SANDBOX_RUNNER="local", LOBBY_SANDBOX_WORKDIR=tempfile.mkdtemp(prefix="tests-"))
        try:
            waiting = self.add_yaml(b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n", "Sandbox Test", "Boxy",
                                    True)
            good = self.add_yaml(b"name: Clicky\ngame: Clique\nClique: {}\n", "Clique", "Clicky", False)
            bad = self.add_yaml(b"name: Broken\ngame: Clique\nClique:\n  hard_mode: banana\n", "Clique", "Broken",
                                False)
            self.run_lobby_tests()
            with db_session:
                self.assertEqual(LobbyYaml[waiting].test.state, YAML_TEST_WAITING)
                self.assertIn("Sandbox Test", LobbyYaml[waiting].test.error)
                self.assertEqual(LobbyYaml[good].test.state, YAML_TEST_PASSED, LobbyYaml[good].test.error)
                self.assertEqual(LobbyYaml[bad].test.state, YAML_TEST_FAILED)
                self.assertIn("banana", LobbyYaml[bad].test.error)
                self.assertNotIn("Generation failed (exit code", LobbyYaml[bad].test.error)

            # The host adds the missing APWorld: only the waiting YAML is tested again
            self.assertEqual(self.upload_library(apworld()).status_code, 201)
            with db_session:
                passed_at = LobbyYaml[good].test.updated_at
            self.run_lobby_tests()
            with db_session:
                self.assertEqual(LobbyYaml[waiting].test.state, YAML_TEST_PASSED, LobbyYaml[waiting].test.error)
                self.assertEqual(LobbyYaml[good].test.updated_at, passed_at)

            status = self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()
            tests = {y["player_name"]: y["test"] for y in status["players"][1]["yamls"]}
            self.assertEqual(tests["Clicky"], {"state": "passed"})
            self.assertEqual(tests["Broken"]["state"], "failed")
        finally:
            shutil.rmtree(self.app.config["LOBBY_SANDBOX_WORKDIR"], ignore_errors=True)

    def test_result_of_an_outdated_run_is_dropped(self) -> None:
        yaml_id = self.add_yaml(b"name: Clicky\ngame: Clique\nClique: {}\n", "Clique", "Clicky", False)
        first_id, first_fingerprint, _ = lobby_tests._claim_next_test(self.lobby_id)
        self.assertEqual(first_id, yaml_id)
        # The player changes the YAML while its test runs: the change queues a new test
        with db_session:
            LobbyYaml[yaml_id].content = b"name: Clicky\ngame: Clique\nClique:\n  hard_mode: true\n"
        _, second_fingerprint, _ = lobby_tests._claim_next_test(self.lobby_id)
        self.assertNotEqual(first_fingerprint, second_fingerprint)
        original_run = lobby_sandbox.run
        lobby_sandbox.run = lambda *args, **kwargs: (b"game", "")
        try:
            lobby_tests._run_test(self.app.config, self.lobby_id, yaml_id, first_fingerprint, b"")
        finally:
            lobby_sandbox.run = original_run
        with db_session:
            test = LobbyYamlTest.select().first()
            self.assertEqual(test.fingerprint, second_fingerprint)
            self.assertNotEqual(test.state, YAML_TEST_PASSED)

    FILL_FAILURE = ("Traceback (most recent call last):\nFill.FillError: No more spots to place 386 items. "
                    "Remaining locations are invalid.\nAll Placements:\n[(Prologue - Car, Strawberry)]\n"
                    "Press enter to close.Exception ignored in atexit callback <built-in function input>:\n"
                    "EOFError: EOF when reading a line\nGeneration failed (exit code 1).\n")

    def run_with_results(self, results: list) -> int:
        """Test the lobby's YAML with the sandbox giving these results in turn; returns how many runs it made."""
        yaml_id, fingerprint, package = lobby_tests._claim_next_test(self.lobby_id)
        calls = []

        def fake_run(*args, **kwargs):
            calls.append(1)
            return results[len(calls) - 1]

        original_run = lobby_sandbox.run
        lobby_sandbox.run = fake_run
        try:
            lobby_tests._run_test(self.app.config, self.lobby_id, yaml_id, fingerprint, package)
        finally:
            lobby_sandbox.run = original_run
        return len(calls)

    def test_a_chance_fill_failure_is_tried_again(self) -> None:
        yaml_id = self.add_yaml(b"name: Clicky\ngame: Clique\nClique: {}\n", "Clique", "Clicky", False)
        self.assertEqual(self.run_with_results([(None, self.FILL_FAILURE), (b"game", "")]), 2)
        with db_session:
            test = LobbyYaml[yaml_id].test
            self.assertEqual(test.state, YAML_TEST_PASSED)
            self.assertIn("Passed on try 2", test.error)
            self.assertIn("No more spots to place", test.error)
        status = self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()
        info = status["players"][1]["yamls"][0]["test"]
        self.assertEqual(info["state"], "passed")
        self.assertIn("sometimes fail", info["warning"])
        self.assertNotIn("error", info)

    def test_a_yaml_error_is_not_tried_again(self) -> None:
        yaml_id = self.add_yaml(b"name: Broken\ngame: Clique\nClique: {}\n", "Clique", "Broken", False)
        log = "Exception: Error generating option hard_mode in Clique: banana\n"
        self.assertEqual(self.run_with_results([(None, log), (b"game", "")]), 1)
        with db_session:
            self.assertEqual(LobbyYaml[yaml_id].test.state, YAML_TEST_FAILED)

    def test_failing_every_try_fails_with_the_real_error(self) -> None:
        yaml_id = self.add_yaml(b"name: Clicky\ngame: Clique\nClique: {}\n", "Clique", "Clicky", False)
        self.assertEqual(self.run_with_results([(None, self.FILL_FAILURE)] * 3), 3)
        with db_session:
            test = LobbyYaml[yaml_id].test
            self.assertEqual(test.state, YAML_TEST_FAILED)
            self.assertTrue(test.error.startswith("Failed all 3 tries"))
            self.assertEqual(lobby_tests.error_headline(test.error),
                             "Fill.FillError: No more spots to place 386 items. Remaining locations are invalid.")
            self.assertNotIn("EOFError", test.error)

    def test_tests_are_off_without_the_sandbox(self) -> None:
        self.app.config.update(LOBBY_SANDBOX_ENABLED=False)
        self.assertFalse(lobby_tests.enabled(self.app.config))
        self.add_yaml(b"name: Clicky\ngame: Clique\nClique: {}\n", "Clique", "Clicky", False)
        status = self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()
        self.assertNotIn("test", status["players"][1]["yamls"][0])

    def run_lobby_tests(self) -> None:
        while True:
            job = lobby_tests._claim_next_test(self.lobby_id)
            if job is None:
                return
            lobby_tests._run_test(self.app.config, self.lobby_id, *job)

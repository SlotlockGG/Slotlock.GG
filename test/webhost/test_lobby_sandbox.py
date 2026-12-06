import io
import json
import os
import shutil
import tempfile
import zipfile
from uuid import uuid4

from pony.orm import db_session, flush, select

from WebHostLib import lobby_sandbox, to_url
from WebHostLib.models import (
    LOBBY_DONE, LOBBY_GENERATING, LOBBY_LOCKED, LOBBY_OPEN, Lobby, LobbyApworld, LobbyMessage, LobbyPlayer, LobbyYaml,
)

from . import TestBase

SANDBOX_WORLD = '''
from BaseClasses import Item, ItemClassification, Location, Region
from worlds.AutoWorld import World


class SandboxItem(Item):
    game = "Sandbox Test"


class SandboxLocation(Location):
    game = "Sandbox Test"


class SandboxWorld(World):
    """A one-item world for testing lobby generation with custom APWorlds."""
    game = "Sandbox Test"
    item_name_to_id = {"Thing": 7770001}
    location_name_to_id = {"Spot": 7770001}

    def create_item(self, name):
        return SandboxItem(name, ItemClassification.progression, self.item_name_to_id[name], self.player)

    def create_regions(self):
        menu = Region("Menu", self.player, self.multiworld)
        menu.locations.append(SandboxLocation(self.player, "Spot", 7770001, menu))
        self.multiworld.regions.append(menu)

    def create_items(self):
        self.multiworld.itempool.append(self.create_item("Thing"))

    def set_rules(self):
        self.multiworld.completion_condition[self.player] = lambda state: state.has("Thing", self.player)
'''


def sandbox_apworld() -> bytes:
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("sandbox_test/__init__.py", SANDBOX_WORLD)
        zf.writestr("sandbox_test/archipelago.json", json.dumps(
            {"game": "Sandbox Test", "world_version": "1.0.0", "authors": ["test"]}))
    return payload.getvalue()


class TestLobbySandboxTree(TestBase):
    def test_tree_has_code_but_no_website_data(self) -> None:
        source = tempfile.mkdtemp(prefix="sandbox-source-")
        destination = os.path.join(tempfile.mkdtemp(prefix="sandbox-tree-"), "ap")
        try:
            for name in ("Generate.py", "Utils.py", "application.yaml", "config.yaml", "ap.db3", "host.yaml",
                         "meta.yaml", ".env"):
                with open(os.path.join(source, name), "w") as f:
                    f.write(name)
            for folder in ("certs", "uploads", "logs", "custom_worlds", "Players", "venv", "WebHostLib",
                           "data/sprites", "worlds/keep", "worlds/replaced", "worlds/__pycache__",
                           "deploy/lobby-generator", "deploy/apworld-tester"):
                os.makedirs(os.path.join(source, folder))
                with open(os.path.join(source, folder, "file.py"), "w") as f:
                    f.write("x")
            lobby_sandbox.build_tree(source, destination, {"replaced"})
            present = {os.path.relpath(os.path.join(root, name), destination).replace(os.sep, "/")
                       for root, _, files in os.walk(destination) for name in files}
            self.assertTrue(os.path.isdir(os.path.join(destination, "Players")))
            self.assertEqual(present, {
                "Generate.py", "Utils.py", "application.yaml", "data/sprites/file.py", "worlds/keep/file.py",
                "deploy/lobby-generator/file.py"})
        finally:
            shutil.rmtree(source, ignore_errors=True)
            shutil.rmtree(os.path.dirname(destination), ignore_errors=True)

    def test_tree_can_import_the_server_code(self) -> None:
        # APWorld clients import CommonClient and MultiServer, which need the apmw package
        import subprocess
        import sys
        from Utils import local_path
        destination = os.path.join(tempfile.mkdtemp(prefix="sandbox-tree-"), "ap")
        try:
            lobby_sandbox.build_tree(local_path(), destination, set())
            result = subprocess.run([sys.executable, "-c", "import MultiServer, CommonClient"], cwd=destination,
                                    capture_output=True, text=True, env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "1"})
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
        finally:
            shutil.rmtree(os.path.dirname(destination), ignore_errors=True)

    def test_package_games_and_replaced_bundled_worlds(self) -> None:
        package = io.BytesIO()
        with zipfile.ZipFile(package, "w") as zf:
            zf.writestr("custom_worlds/sandbox_test.apworld", sandbox_apworld())
            with io.BytesIO() as clique:
                with zipfile.ZipFile(clique, "w") as inner:
                    inner.writestr("clique/archipelago.json", json.dumps({"game": "Clique"}))
                zf.writestr("custom_worlds/clique.apworld", clique.getvalue())
            zf.writestr("custom_worlds/broken.apworld", b"not a zip")
        games = lobby_sandbox.apworld_games(package.getvalue())
        self.assertEqual(games, {"Sandbox Test", "Clique"})
        # A lobby's own Clique APWorld replaces the bundled clique folder; an unknown game replaces nothing.
        self.assertEqual(lobby_sandbox.replaced_world_folders(games), {"clique"})

    def test_log_summary_keeps_the_end(self) -> None:
        log = "\n".join(f"line {i}" for i in range(100)) + "\n\nException: bad option\n"
        summary = lobby_sandbox.summarize_log(log, lines=3)
        self.assertEqual(summary, "line 98\nline 99\nException: bad option")

    def test_log_summary_ends_with_the_real_error(self) -> None:
        # A fill error appends every placement, and Generate.py's enter prompt fails without a keyboard
        missing = ", ".join(f"Room {i} (Carter)" for i in range(200))
        log = ("Traceback (most recent call last):\n  File \"/ap/Main.py\", line 378, in main\n"
               f"Fill.FillError: Could not access required locations for accessibility check. Missing: [{missing}]\n"
               "All Placements:\n[(Prologue - Car, Strawberry), (Victory, Victory)]\n"
               "Press enter to close.Exception ignored in atexit callback <built-in function input>:\n"
               "EOFError: EOF when reading a line\nGeneration failed (exit code 1).\n")
        summary = lobby_sandbox.summarize_log(log)
        self.assertNotIn("EOFError", summary)
        self.assertNotIn("All Placements", summary)
        self.assertNotIn("Strawberry", summary)
        last_lines = summary.splitlines()[-2:]
        self.assertTrue(last_lines[0].startswith("Fill.FillError: Could not access required locations"))
        self.assertLess(len(last_lines[0]), lobby_sandbox.LOG_LINE_LIMIT + 5)
        self.assertEqual(last_lines[1], "Generation failed (exit code 1).")


class TestLobbySandboxGeneration(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.session_id = uuid4()
        with self.client.session_transaction() as session:
            session["_id"] = self.session_id
        self.saved = {key: self.app.config[key] for key in (
            "LOBBY_SANDBOX_ENABLED", "LOBBY_SANDBOX_RUNNER", "LOBBY_APWORLD_PATH", "LOBBY_SANDBOX_WORKDIR")}
        self.apworld_dir = tempfile.mkdtemp(prefix="sandbox-apworlds-")
        self.app.config["LOBBY_APWORLD_PATH"] = self.apworld_dir
        self.started = []
        self.original_start = lobby_sandbox.start
        lobby_sandbox.start = lambda config, lobby_id, previous: self.started.append((lobby_id, previous))

    def tearDown(self) -> None:
        lobby_sandbox.start = self.original_start
        self.app.config.update(self.saved)
        shutil.rmtree(self.apworld_dir, ignore_errors=True)

    def make_lobby(self, with_apworld: bool = True, state: int = LOBBY_OPEN) -> str:
        with db_session:
            lobby = Lobby(title="Sandbox", owner=self.session_id, password_hash="", timeout_minutes=60,
                          max_yamls_per_player=3, race=False, meta="{}", state=state, max_players=0,
                          allow_custom_apworlds=True)
            host = LobbyPlayer(lobby=lobby, session_id=self.session_id, player_name="Host")
            custom = LobbyYaml(lobby=lobby, player=host, filename="sandbox.yaml", yaml_player_name="Boxy",
                               yaml_game="Sandbox Test", is_custom=True, requires_game_version=None,
                               content=b"name: Boxy\ngame: Sandbox Test\nSandbox Test: {}\n")
            LobbyYaml(lobby=lobby, player=host, filename="clique.yaml", yaml_player_name="Clicky",
                      yaml_game="Clique", is_custom=False, requires_game_version=None,
                      content=b"name: Clicky\ngame: Clique\nClique: {}\n")
            flush()
            if with_apworld:
                path = os.path.join(self.apworld_dir, f"{uuid4().hex}.apworld")
                with open(path, "wb") as f:
                    f.write(sandbox_apworld())
                LobbyApworld(lobby=lobby, yaml=custom, game_name="Sandbox Test", world_version="1.0.0",
                             original_filename="sandbox_test.apworld", storage_path=path,
                             file_size=os.path.getsize(path))
            return to_url(lobby.id)

    def test_custom_lobbies_stay_local_without_the_sandbox(self) -> None:
        self.app.config["LOBBY_SANDBOX_ENABLED"] = False
        lobby = self.make_lobby()
        self.assertTrue(self.client.get(f"/api/lobby/{lobby}/status").get_json()["force_local_generation"])
        response = self.client.post(f"/api/lobby/{lobby}/generate")
        self.assertEqual(response.status_code, 400)
        self.assertIn("generate locally", response.get_json()["error"])
        self.assertEqual(self.started, [])

    def test_missing_apworld_is_reported_before_generating(self) -> None:
        self.app.config["LOBBY_SANDBOX_ENABLED"] = True
        lobby = self.make_lobby(with_apworld=False)
        response = self.client.post(f"/api/lobby/{lobby}/generate")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Missing APWorlds for: Sandbox Test", response.get_json()["error"])
        self.assertEqual(self.started, [])

    def test_failed_generation_reopens_the_lobby_with_the_reason(self) -> None:
        self.app.config["LOBBY_SANDBOX_ENABLED"] = True
        lobby = self.make_lobby(state=LOBBY_LOCKED)
        self.assertEqual(self.client.post(f"/api/lobby/{lobby}/generate").status_code, 202)
        lobby_id, previous = self.started[0]
        lobby_sandbox._finish(lobby_id, None, "Loading worlds\nException: Sandbox Test exploded\n", previous)
        with db_session:
            lobby = Lobby[lobby_id]
            self.assertEqual(lobby.state, LOBBY_LOCKED)
            last = select(m for m in LobbyMessage if m.lobby == lobby).order_by(lambda m: m.id)[:][-1]
            self.assertIn("Sandbox Test exploded", last.content)

    def test_interrupted_generation_is_reopened(self) -> None:
        lobby = self.make_lobby(state=LOBBY_GENERATING)
        self.assertGreaterEqual(lobby_sandbox.recover_interrupted(), 1)
        self.assertEqual(self.client.get(f"/api/lobby/{lobby}/status").get_json()["state"], LOBBY_OPEN)

    def test_custom_apworld_lobby_generates_on_the_website(self) -> None:
        """End to end with the local runner: the real generator, with the lobby's own APWorld."""
        self.app.config.update(LOBBY_SANDBOX_ENABLED=True, LOBBY_SANDBOX_RUNNER="local",
                               LOBBY_SANDBOX_WORKDIR=tempfile.mkdtemp(prefix="sandbox-jobs-"))
        lobby = self.make_lobby()
        status = self.client.get(f"/api/lobby/{lobby}/status").get_json()
        self.assertFalse(status["force_local_generation"])
        response = self.client.post(f"/api/lobby/{lobby}/generate")
        self.assertEqual(response.status_code, 202, response.get_json())
        lobby_id, previous = self.started[0]
        lobby_sandbox._previous_state[lobby_id] = previous
        lobby_sandbox._job(self.app.config, lobby_id)
        with db_session:
            lobby = Lobby[lobby_id]
            messages = [m.content for m in select(m for m in LobbyMessage if m.lobby == lobby)]
            self.assertEqual(lobby.state, LOBBY_DONE, messages[-1])
            self.assertIsNotNone(lobby.room)
            self.assertEqual(sorted(slot.game for slot in lobby.seed.slots), ["Clique", "Sandbox Test"])
        self.assertEqual(os.listdir(self.app.config["LOBBY_SANDBOX_WORKDIR"]), [])
        shutil.rmtree(self.app.config["LOBBY_SANDBOX_WORKDIR"], ignore_errors=True)

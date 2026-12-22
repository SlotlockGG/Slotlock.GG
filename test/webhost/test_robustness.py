import asyncio
import io
import logging
import zipfile
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from pony.orm import db_session, rollback
from pony.orm.core import OperationalError, UnrepeatableReadError

from . import TestBase
from .test_lobbies_api import HEADERS, LobbyTestBase, yaml_for


def apworld(module: str, game: str, note: str = "") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{module}/__init__.py", f"# {note}\n")
        archive.writestr(f"{module}/archipelago.json", f'{{"game": "{game}"}}')
    return buffer.getvalue()


class TestLobbyProblems(LobbyTestBase):
    def upload(self, lobby: str, module: str, game: str, note: str = "", **form) -> dict:
        response = self.host.post(f"/api/lobbies/{lobby}/worlds", headers=HEADERS, content_type="multipart/form-data",
                                  data={"file": (io.BytesIO(apworld(module, game, note)), f"{module}.apworld"), **form})
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def test_several_apworlds(self) -> None:
        self.app.config["LOBBY_RUNNER"] = "local"  # tests YAMLs, which looks for the APWorld of each game
        self.app.config["LOBBY_CHECKS_ENABLED"] = True
        self.addCleanup(self.app.config.update, LOBBY_RUNNER="off")
        lobby = self.create()
        self.add(self.host, lobby, yaml_for("Hosty", "Made Up Game"))
        self.upload(lobby, "made_up", "Made Up Game")
        self.upload(lobby, "made_up", "Made Up Game", "newer")
        found = self.upload(lobby, "other", "Another Made Up Game", for_everyone="1")
        self.assertEqual(len(found["worlds"]), 3)
        self.assertTrue(all(world["id"] for world in found["worlds"]))

    def test_a_change_while_reading_the_lobby(self) -> None:
        from WebHostLib.lobbies import api
        lobby = self.create()
        real, calls = api._snapshot, []

        def interrupted(*args):
            calls.append(args)
            if len(calls) < 3:
                raise UnrepeatableReadError("Phantom object appeared")
            return real(*args)
        with patch.object(api, "_snapshot", interrupted):
            for url in (f"/api/lobbies/{lobby}", f"/lobby/{lobby}"):
                calls.clear()
                self.assertEqual(self.host.get(url).status_code, 200)
                self.assertEqual(len(calls), 3)
            calls.clear()
            self.act(self.host, "POST", f"/api/lobbies/{lobby}/chat", json={"body": "hello"})
        chat = self.host.get(f"/api/lobbies/{lobby}").get_json()["chat"]
        self.assertEqual([message["body"] for message in chat].count("hello"), 1)

    def test_a_test_run_that_crashes_is_reported(self) -> None:
        from WebHostLib.lobbies import checks, service
        from WebHostLib.models import LobbyCheck, LobbyEntry
        lobby = self.create()
        self.add(self.host, lobby, yaml_for("Hosty"))
        with db_session:
            entry = LobbyEntry.select().first()
            LobbyCheck(entry=entry, state="queued", fingerprint="x")
        with patch.object(checks, "_config", {}), patch.object(checks.runner, "run", side_effect=OSError("disk full")), \
                self.assertLogs("lobby_checks", "ERROR"):
            self.assertTrue(checks._run_next())
        with db_session:
            check = LobbyCheck.select().first()
            self.assertEqual(check.state, "failed")
            self.assertIn("disk full", check.message)


class TestPages(TestBase):
    def test_bad_ids_are_not_found(self) -> None:
        self.app.config["PROPAGATE_EXCEPTIONS"] = False
        self.addCleanup(self.app.config.pop, "PROPAGATE_EXCEPTIONS")
        for path in ("/log/production.log", "/lobby/create", f"/lobby/{'A' * 22}ch", "/room/ä", "/room/abc", "/api/lobbies/x",
                     "/games/No such game/option-presets"):
            self.assertEqual(self.client.get(path).status_code, 404, path)

    def test_a_wrong_preset_leaves_the_others(self) -> None:
        from worlds.AutoWorld import AutoWorldRegister
        world = AutoWorldRegister.world_types["Clique"]
        presets = {"Broken": {"no_such_option": 1, "progression_balancing": "nonsense", "accessibility": "full"},
                   "Fine": {"progression_balancing": "random"}}
        with patch.object(world.web, "options_presets", presets), self.assertLogs(level="WARNING"):
            response = self.client.get("/games/Clique/option-presets?wrong")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"Broken": {"accessibility": "full"},
                                               "Fine": {"progression_balancing": "random"}})


class TestRoomsAndGenerations(TestBase):
    def test_a_locked_database_does_not_stop_room_commands(self) -> None:
        from WebHostLib.customserver import WebHostContext
        tries, ran = [], []

        def process(_):
            tries.append(1)
            if len(tries) == 1:
                raise OperationalError(Exception("database is locked"))
            ran.append(1)
            room.exit_event.set()

        async def listen():
            with patch("WebHostLib.customserver.asyncio.wait_for", side_effect=asyncio.TimeoutError):
                room.main_loop = asyncio.get_running_loop()
                await WebHostContext.listen_to_db_commands(room)
        room = SimpleNamespace(exit_event=asyncio.Event(), logger=logging.getLogger("room"),
                               _process_db_commands=process)
        with patch("WebHostLib.customserver.DBCommandProcessor"), self.assertLogs("room", "ERROR"):
            asyncio.run(listen())
        self.assertEqual((len(tries), len(ran)), (2, 1))

    def test_commands_run_once_and_in_order(self) -> None:
        from WebHostLib.customserver import WebHostContext
        from WebHostLib.models import Command, Room, Seed
        with db_session:
            room = Room(owner=uuid4(), seed=Seed(multidata=b"", owner=uuid4()))
            room_id = room.id
            for text in ("/one", "/two", "/three"):
                Command(room=room, commandtext=text)
        ran = []
        ctx = SimpleNamespace(room_id=room_id, main_loop=SimpleNamespace(
            call_soon_threadsafe=lambda function, text: function(text)))
        for _ in range(2):
            WebHostContext._process_db_commands(ctx, ran.append)
        self.assertEqual(ran, ["/one", "/two", "/three"])

    def test_looking_for_generations_does_not_lock(self) -> None:
        from WebHostLib import autolauncher
        from WebHostLib.models import Generation, STATE_QUEUED
        self.assertFalse(autolauncher.generation_waiting())
        with db_session:
            Generation(owner=uuid4(), options=b"", meta="{}", state=STATE_QUEUED)
        with db_session:
            self.assertTrue(autolauncher.generation_waiting())
            from WebHostLib.models import db
            self.assertFalse(db._get_cache().immediate)
            rollback()

import io
import json
import unittest
import zipfile

import yaml
from pony.orm import db_session

from WebHostLib import lobby_extra_slots
from WebHostLib.api.lobby import build_lobby_package
from WebHostLib.models import Lobby

from .test_lobby_library import LobbyTestBase


class TestSlotYamls(unittest.TestCase):
    def test_nothing_added_by_default(self) -> None:
        self.assertEqual(lobby_extra_slots.slot_yamls({}, ["Alice"], 1), [])

    def test_both_slots(self) -> None:
        meta = {"extra_slots": {"no_logic": True, "slotlock": True, "slotlock_unlocked": 2, "slotlock_copies": 3}}
        added = [yaml.safe_load(text) for _, text in lobby_extra_slots.slot_yamls(meta, ["Alice", "Bob", "Cid"], 3)]
        no_logic, slotlock = added
        self.assertEqual((no_logic["name"], no_logic["game"]), ("NoLogic", "No Logic"))
        self.assertEqual((slotlock["name"], slotlock["game"]), ("SlotLock", "SlotLock"))
        options = slotlock["SlotLock"]
        self.assertFalse(options["slots_whitelist"])
        self.assertEqual(options["slots_to_lock"], ["NoLogic"])  # every slot but No Logic is locked
        self.assertEqual(options["random_unlocked_slots"], 2)
        self.assertEqual(options["unlock_item_copies"], 3)

    def test_names_do_not_clash_with_players(self) -> None:
        meta = {"extra_slots": {"no_logic": True, "slotlock": True}}
        names = [yaml.safe_load(text)["name"]
                 for _, text in lobby_extra_slots.slot_yamls(meta, ["nologic", "SlotLock", "SlotLock2"], 3)]
        self.assertEqual(names, ["NoLogic2", "SlotLock3"])

    def test_unlocked_slots_capped_at_the_slot_count(self) -> None:
        meta = {"extra_slots": {"slotlock": True, "slotlock_unlocked": 50}}
        (_, text), = lobby_extra_slots.slot_yamls(meta, ["Alice", "Bob"], 2)
        self.assertEqual(yaml.safe_load(text)["SlotLock"]["random_unlocked_slots"], 2)

    def test_bad_values(self) -> None:
        current = lobby_extra_slots.settings({})
        for data in ({"no_logic": "yes"}, {"slotlock_unlocked": 0}, {"slotlock_copies": 11},
                     {"slotlock_copies": "many"}):
            with self.assertRaises(ValueError):
                lobby_extra_slots.update(current, data)


class TestExtraSlotSettings(LobbyTestBase):
    def patch(self, data: dict, session_id=None):
        return self.as_session(session_id or self.host_session).patch(
            f"/api/lobby/{self.lobby_url}/settings", json=data)

    def status(self) -> dict:
        return self.as_session(self.player_session).get(f"/api/lobby/{self.lobby_url}/status").get_json()

    def test_host_changes_them(self) -> None:
        self.assertEqual(self.status()["extra_slots"], lobby_extra_slots.DEFAULTS)
        self.assertEqual(self.patch({"no_logic": True}, self.player_session).status_code, 403)
        response = self.patch({"no_logic": True, "slotlock": True, "slotlock_unlocked": 3, "slotlock_copies": 2})
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.status()["extra_slots"],
                         {"no_logic": True, "slotlock": True, "slotlock_unlocked": 3, "slotlock_copies": 2})
        self.assertEqual(self.patch({"slotlock_copies": 0}).status_code, 400)

    def test_package_has_the_added_slots(self) -> None:
        self.add_yaml(b"name: Alice\ngame: Clique\nClique: {}\n", "Clique", "Alice", False)
        self.assertEqual(self.patch({"no_logic": True, "slotlock": True}).status_code, 200)
        with db_session:
            data, _ = build_lobby_package(Lobby[self.lobby_id])
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            self.assertIn("Players/NoLogic.yaml", names)
            self.assertIn("Players/SlotLock.yaml", names)
            slotlock = yaml.safe_load(zf.read("Players/SlotLock.yaml"))
        self.assertEqual(slotlock["SlotLock"]["slots_to_lock"], ["NoLogic"])

    def test_create_form(self) -> None:
        form = {"no_logic": "1", "slotlock": "1", "slotlock_unlocked": "4", "slotlock_copies": "99"}
        self.assertEqual(lobby_extra_slots.from_form(form),
                         {"no_logic": True, "slotlock": True, "slotlock_unlocked": 4, "slotlock_copies": 10})
        with db_session:
            Lobby[self.lobby_id].meta = json.dumps({"extra_slots": lobby_extra_slots.from_form(form)})
        self.assertTrue(self.status()["extra_slots"]["slotlock"])


class TestNoLogicWorld(unittest.TestCase):
    def test_import_leaves_multiserver_alone(self) -> None:
        import MultiServer
        import worlds
        self.assertIn("No Logic", worlds.AutoWorldRegister.world_types)
        self.assertIsNotNone(MultiServer.load_server_cert)
        world = worlds.AutoWorldRegister.world_types["No Logic"]
        self.assertLess(len(world.item_name_to_id), 10)
        self.assertLess(len(world.location_name_to_id), 10)

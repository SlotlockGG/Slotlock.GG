import sys
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import Utils
from MultiServer import Client, Context, ServerCommandProcessor, process_client_cmd, slotlock_locked_by
from NetUtils import NetworkSlot, SlotType

ALICE, BOB, SLOTLOCK = 1, 2, 3


def make_multidata():
    packages = {
        game: {"item_name_to_id": {f"{game} Item": item_id}, "location_name_to_id": {f"{game} Location": item_id},
               "item_name_groups": {}, "location_name_groups": {}, "checksum": f"checksum-{game}"}
        for game, item_id in (("Archipelago", -1), ("Test Game", 1), ("SlotLock", 1002))
    }
    return {
        "minimum_versions": {"server": Utils.version_tuple, "clients": {ALICE: (0, 0, 0), BOB: (0, 0, 0), SLOTLOCK: (0, 0, 0)}},
        "version": Utils.version_tuple,
        "slot_info": {ALICE: NetworkSlot("Alice", "Test Game", SlotType.player),
                      BOB: NetworkSlot("Bob", "Test Game", SlotType.player),
                      SLOTLOCK: NetworkSlot("SlotLock", "SlotLock", SlotType.player)},
        "seed_name": "SlotLock and DeathLink",
        "connect_names": {"Alice": (0, ALICE), "Bob": (0, BOB), "SlotLock": (0, SLOTLOCK)},
        "locations": {ALICE: {1: (1, BOB, 0)}, BOB: {1: (1, ALICE, 0)}, SLOTLOCK: {10010: (1, ALICE, 0)}},
        "slot_data": {ALICE: {}, BOB: {}, SLOTLOCK: {"locked_slots": ["Bob"]}},
        "er_hint_data": {},
        "precollected_items": {},
        "precollected_hints": {},
        "datapackage": deepcopy(packages),
        "server_options": {},
    }


class FakeSocket:
    remote_address = ("127.0.0.1", 0)
    extensions = ()
    open = True


class TestSlotLockAndDeathLink(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        registry = {}
        fake_worlds = SimpleNamespace(AutoWorldRegister=SimpleNamespace(world_types=registry),
                                      ensure_worlds_loaded=lambda: None)
        self.ctx = Context("", 0, "", "", 1, 40, True)
        with patch.dict(sys.modules, worlds=fake_worlds):
            self.ctx._load(make_multidata(), False)
        self.ctx.save = lambda *args, **kwargs: None
        self.ctx.send_msgs = AsyncMock()
        self.ctx.send_encoded_msgs = AsyncMock()
        self.ctx.broadcast_text_all = lambda *args, **kwargs: None
        self.commands = ServerCommandProcessor(self.ctx)
        self.commands.output = lambda text: None

    def client(self, slot: int | None = None, tags=()) -> Client:
        client = Client(FakeSocket(), self.ctx)
        if slot is not None:
            client.auth, client.team, client.slot, client.tags = True, 0, slot, list(tags)
            self.ctx.endpoints.append(client)
        return client

    async def connect(self, name: str, game: str = "Test Game", tags=()) -> list:
        client = self.client()
        await process_client_cmd(self.ctx, client, {
            "cmd": "Connect", "password": None, "game": game, "name": name, "uuid": name,
            "version": Utils.version_tuple, "tags": list(tags), "items_handling": 0b111, "slot_data": False})
        return self.ctx.send_msgs.call_args.args[1]

    async def test_locked_slot_is_refused_until_unlocked(self) -> None:
        self.assertEqual(slotlock_locked_by(self.ctx, 0, BOB), [SLOTLOCK])
        self.assertEqual(slotlock_locked_by(self.ctx, 0, ALICE), [])
        reply = await self.connect("Bob")
        self.assertEqual(reply[0]["cmd"], "ConnectionRefused")
        self.assertIn("SlotLocked", reply[0]["errors"])
        self.assertEqual((await self.connect("Alice"))[0]["cmd"], "Connected")
        # a tracker or text client may still connect to a locked slot
        self.assertEqual((await self.connect("Bob", "", ["Tracker"]))[0]["cmd"], "Connected")

        self.assertTrue(self.commands("/unlock_slot Bob"))
        self.assertEqual(slotlock_locked_by(self.ctx, 0, BOB), [])
        self.assertEqual((await self.connect("Bob"))[0]["cmd"], "Connected")

    async def test_unlock_item_from_another_world_unlocks(self) -> None:
        from MultiServer import send_items_to, NetworkItem
        send_items_to(self.ctx, 0, SLOTLOCK, NetworkItem(BOB + 1001, 10, ALICE))
        self.assertEqual(slotlock_locked_by(self.ctx, 0, BOB), [])

    async def test_deathlink_ban(self) -> None:
        alice, bob = self.client(ALICE, ["DeathLink"]), self.client(BOB, ["DeathLink"])
        death = {"cmd": "Bounce", "tags": ["DeathLink"], "data": {"source": "x", "time": 0}}

        async def bounce(sender) -> list:
            self.ctx.send_encoded_msgs.reset_mock()
            await process_client_cmd(self.ctx, sender, dict(death))
            return [call.args[0] for call in self.ctx.send_encoded_msgs.call_args_list]

        self.assertCountEqual(await bounce(alice), [alice, bob])
        self.assertTrue(self.commands("/deathlink_ban Bob"))
        self.assertEqual(await bounce(alice), [alice])  # Bob no longer gets deaths
        self.assertEqual(await bounce(bob), [])  # Bob's deaths are not sent
        self.assertIn("deathlink_banned", self.ctx.get_save())
        self.assertTrue(self.commands("/deathlink_unban Bob"))
        self.assertCountEqual(await bounce(bob), [alice, bob])

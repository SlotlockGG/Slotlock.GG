import unittest

import Utils
from MultiServer import ClientMessageProcessor, process_client_cmd

from . import test_slotlock_deathlink as base
from .test_slotlock_deathlink import ALICE


class TestSlotPasswords(unittest.IsolatedAsyncioTestCase):
    setUp = base.TestSlotLockAndDeathLink.setUp
    client = base.TestSlotLockAndDeathLink.client

    async def connect_with(self, name: str, password) -> list:
        client = self.client()
        await process_client_cmd(self.ctx, client, {
            "cmd": "Connect", "password": password, "game": "Test Game", "name": name, "uuid": name,
            "version": Utils.version_tuple, "tags": [], "items_handling": 0b111, "slot_data": False})
        return self.ctx.send_msgs.call_args.args[1]

    async def test_first_password_claims_the_slot(self) -> None:
        self.assertEqual((await self.connect_with("Alice", "secret"))[0]["cmd"], "Connected")
        self.assertIn((0, ALICE), self.ctx.slot_password_hashes)
        self.assertEqual((await self.connect_with("Alice", "wrong"))[0]["cmd"], "ConnectionRefused")
        self.assertEqual((await self.connect_with("Alice", "secret"))[0]["cmd"], "Connected")

    async def test_none_text_is_no_password(self) -> None:
        self.assertEqual((await self.connect_with("Alice", "None"))[0]["cmd"], "Connected")
        self.assertNotIn((0, ALICE), self.ctx.slot_password_hashes)

    async def test_none_is_case_sensitive(self) -> None:
        self.assertEqual((await self.connect_with("Alice", "none"))[0]["cmd"], "Connected")
        self.assertIn((0, ALICE), self.ctx.slot_password_hashes)
        self.assertEqual((await self.connect_with("Alice", "None"))[0]["cmd"], "ConnectionRefused")

    async def test_none_text_passes_a_room_without_password(self) -> None:
        self.ctx.slot_passwords = False
        self.assertEqual((await self.connect_with("Alice", "None"))[0]["cmd"], "Connected")

    async def test_slotpassword_none_removes_it(self) -> None:
        await self.connect_with("Alice", "secret")
        commands = ClientMessageProcessor(self.ctx, self.client(ALICE))
        commands.output = lambda text: None
        commands._cmd_slotpassword("None")
        self.assertNotIn((0, ALICE), self.ctx.slot_password_hashes)

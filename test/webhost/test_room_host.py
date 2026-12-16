import unittest
from datetime import datetime
from types import SimpleNamespace

from WebHostLib import app, room_host


class TestRoomHost(unittest.TestCase):
    def setUp(self) -> None:
        self.saved = {key: app.config[key] for key in ("HOST_ADDRESS", "LEGACY_HOST_ADDRESS", "HOST_ADDRESS_SINCE")}
        app.config.update(HOST_ADDRESS="slotlock.gg", LEGACY_HOST_ADDRESS="slotlockgg.com",
                          HOST_ADDRESS_SINCE="2026-12-16T12:00:00")

    def tearDown(self) -> None:
        app.config.update(self.saved)

    def test_rooms_before_the_switch_keep_the_old_domain(self) -> None:
        self.assertEqual(room_host(SimpleNamespace(creation_time=datetime(2026, 12, 15))), "slotlockgg.com")
        self.assertEqual(room_host(SimpleNamespace(creation_time=datetime(2026, 12, 16, 12, 0, 1))), "slotlock.gg")

    def test_without_a_switch_date_every_room_uses_host_address(self) -> None:
        app.config["HOST_ADDRESS_SINCE"] = ""
        self.assertEqual(room_host(SimpleNamespace(creation_time=datetime(2020, 1, 1))), "slotlock.gg")

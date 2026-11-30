from . import PlayroomsTestBase


class TestDefault(PlayroomsTestBase):
    options = {}

    def test_keys_gate_rooms(self) -> None:
        self.collect_by_name(["Flashlight"])
        self.assertFalse(self.can_reach_region("Hotel"))
        self.collect_by_name(["Key: 3rd Door on the Left"])
        self.assertTrue(self.can_reach_region("Hotel"))

    def test_skill_needs_tool(self) -> None:
        self.assertFalse(self.can_reach_location("Skills: Hand Vacuum Tank Size Level 1"))


class TestHardAllSparrowsStep1(PlayroomsTestBase):
    options = {"logic_difficulty": "hard", "sparrowsanity": True, "room_percent_step": 1}


class TestStep100StartFlashlight(PlayroomsTestBase):
    options = {"room_percent_step": 100, "flashlight": "start_with", "robot_vacuum_count": 0,
               "ball_vacuum_count": 1, "charging_station_count": 1}


class TestPitCount(PlayroomsTestBase):
    options = {"goal": "pit_count", "pits_required": 3}


class TestBallPercentage(PlayroomsTestBase):
    options = {"goal": "ball_percentage", "ball_percentage": 100, "price_scale": 107}


class TestCheapPrices(PlayroomsTestBase):
    options = {"price_scale": 25, "trap_percentage": 100}


class TestStartWithHandUpgrades(PlayroomsTestBase):
    options = {"start_with_hand_upgrades": True}

    def test_starters_precollected(self) -> None:
        start = {i.name for i in self.multiworld.precollected_items[self.player]}
        for name in self.world.starter_items:
            self.assertIn(name, start)

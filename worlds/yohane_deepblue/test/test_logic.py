from BaseClasses import CollectionState

from ..data import DataMaps, ItemNames, LocationNames
from ..locations import boss_refight_locations
from ..options import LogicDifficulty
from .bases import YohaneDeepblueTestBase


class TestAccessibilityDefault(YohaneDeepblueTestBase):

    def test_location_count(self) -> None:
        self.assertEqual(len(list(self.multiworld.get_locations())), 82 + 1)

    def test_beatable(self):
        progression_variant1 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.extra_accessory_slot,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.dia_unlock,
            ItemNames.hanamaru_unlock,
            ItemNames.ruby_unlock
        ]
        self.collect_by_name(progression_variant1)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant1:
            try:
                self.collect_by_name([item for item in progression_variant1 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

        progression_variant2 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.extra_accessory_slot,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.hanamaru_unlock,
            ItemNames.ruby_unlock,
            ItemNames.ruby_upgrade
        ]
        self.collect_by_name(progression_variant2)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant2:
            try:
                self.collect_by_name([item for item in progression_variant2 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

    def test_accessibility_grotto(self) -> None:
        self.assertTrue(self.can_reach_location(LocationNames.grotto_next_to_first_save_room_chest))

    def test_accessibility_sunken_volcano(self) -> None:
        self.assertAccessDependency([LocationNames.hotspring_room_chest],
                                    [[ItemNames.kanan_unlock]], True)

class TestAccessibilityHardLogic(YohaneDeepblueTestBase):
    options = {
        "logic_difficulty": LogicDifficulty.option_hard,
    }

    def test_location_count(self) -> None:
        self.assertEqual(len(list(self.multiworld.get_locations())), 82 + 1)

    def test_beatable(self):
        progression_variant1 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.dia_unlock,
            ItemNames.hanamaru_unlock
        ]
        self.collect_by_name(progression_variant1)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant1:
            try:
                self.collect_by_name([item for item in progression_variant1 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

        progression_variant2 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.hanamaru_unlock,
            ItemNames.ruby_unlock,
            ItemNames.ruby_upgrade
        ]
        self.collect_by_name(progression_variant2)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant2:
            try:
                self.collect_by_name([item for item in progression_variant2 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

    def test_accessibility_grotto(self) -> None:
        self.assertTrue(self.can_reach_location(LocationNames.grotto_next_to_first_save_room_chest))

    def test_accessibility_sunken_volcano(self) -> None:
        self.assertAccessDependency([LocationNames.hotspring_room_chest],
                                    [[ItemNames.kanan_unlock]], True)

class TestChikaBlocksNotMoved(YohaneDeepblueTestBase):
    options = {
        "early_chika_blocks_moved": False,
    }

    def test_location_count(self) -> None:
        self.assertEqual(len(list(self.multiworld.get_locations())), 82 + 1)

    def test_accessibility_grotto(self) -> None:
        self.assertAccessDependency([LocationNames.grotto_next_to_first_save_room_chest],
                                    [
                                        [ItemNames.chika_unlock],
                                        [ItemNames.ruby_unlock, ItemNames.ruby_upgrade]
                                    ], True)

    def test_accessibility_sunken_volcano(self) -> None:
        self.assertAccessDependency([LocationNames.hotspring_room_chest],
                                    [
                                        [ItemNames.chika_unlock, ItemNames.kanan_unlock],
                                        [ItemNames.ruby_unlock, ItemNames.ruby_upgrade, ItemNames.kanan_unlock]
                                    ], True)

    def test_beatable(self):
        progression_variant1 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.extra_accessory_slot,
            ItemNames.chika_unlock,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.dia_unlock,
            ItemNames.hanamaru_unlock,
            ItemNames.ruby_unlock
        ]
        self.collect_by_name(progression_variant1)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant1:
            try:
                self.collect_by_name([item for item in progression_variant1 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

        progression_variant2 = [
            ItemNames.fallen_angels_soarshoes,
            ItemNames.gloves_of_might,
            ItemNames.sea_deitys_charm,
            ItemNames.extra_accessory_slot,
            ItemNames.kanan_unlock,
            ItemNames.riko_unlock,
            ItemNames.hanamaru_unlock,
            ItemNames.ruby_unlock,
            ItemNames.ruby_upgrade
        ]
        self.collect_by_name(progression_variant2)
        self.assertBeatable(True)
        self.multiworld.state = CollectionState(self.multiworld)
        for i in progression_variant2:
            try:
                self.collect_by_name([item for item in progression_variant2 if item != i])
                self.assertBeatable(False)
                self.multiworld.state = CollectionState(self.multiworld)
            except AssertionError as e:
                raise AssertionError(f"{e}, Item '{i}' not required to beat the game!") from e

    def test_vanilla_placements(self):
        """
        Tests if the vanilla game path is possible in logic.
        This should never break unless we intentionally make the game more restrictive.
        """
        for chest in DataMaps.chest_data_map:
            self.world.get_location(chest).place_locked_item(self.world.create_item(DataMaps.chest_data_map[chest].vanilla_item))
        for boss in boss_refight_locations:
            self.world.get_location(boss).place_locked_item(self.world.create_item(ItemNames.boss_token))
        self.world.get_location(LocationNames.chika_rescue).place_locked_item(self.world.create_item(ItemNames.chika_unlock))
        self.world.get_location(LocationNames.riko_rescue).place_locked_item(self.world.create_item(ItemNames.riko_unlock))
        self.world.get_location(LocationNames.kanan_rescue).place_locked_item(self.world.create_item(ItemNames.kanan_unlock))
        self.world.get_location(LocationNames.dia_rescue).place_locked_item(self.world.create_item(ItemNames.dia_unlock))
        self.world.get_location(LocationNames.you_rescue).place_locked_item(self.world.create_item(ItemNames.you_unlock))
        self.world.get_location(LocationNames.hanamaru_rescue).place_locked_item(self.world.create_item(ItemNames.hanamaru_unlock))
        self.world.get_location(LocationNames.mari_rescue).place_locked_item(self.world.create_item(ItemNames.mari_unlock))
        self.world.get_location(LocationNames.ruby_rescue).place_locked_item(self.world.create_item(ItemNames.ruby_unlock))
        self.assertBeatable(True)
        pass


class TestCraftSanity(TestAccessibilityDefault):
    options = {
        "craftsanity": True,
    }

    def test_location_count(self) -> None:
        self.assertEqual(len(list(self.multiworld.get_locations())), 175 + 1)



class TestCraftSanityHard(TestAccessibilityHardLogic):
    options = {
        "craftsanity": True,
        "logic_difficulty": LogicDifficulty.option_hard,
    }

    def test_location_count(self) -> None:
        self.assertEqual(len(list(self.multiworld.get_locations())), 175 + 1)

    def test_accessibility_sunken_volcano(self) -> None:
        self.assertAccessDependency([LocationNames.hotspring_room_chest],
                                    [[ItemNames.kanan_unlock],
                                     [
                                         ItemNames.mari_unlock,
                                         ItemNames.mari_upgrade,
                                         ItemNames.tres_perfora,
                                         ItemNames.riko_unlock,
                                         ItemNames.you_unlock,
                                         ItemNames.fallen_angels_soarshoes,
                                     ],
                                     [
                                         ItemNames.mari_unlock,
                                         ItemNames.mari_upgrade,
                                         ItemNames.tres_perfora,
                                         ItemNames.riko_unlock,
                                         ItemNames.you_unlock,
                                         ItemNames.gloves_of_might,
                                     ]], True)
"""
Archipelago World definition for YOHANE THE PARHELION -BLAZE in the DEEPBLUE-
"""
import logging
import typing

from BaseClasses import CollectionState, Item, ItemClassification, MultiWorld, Tutorial
from NetUtils import JSONMessagePart
from Options import Toggle
from rule_builder.cached_world import CachedRuleBuilderWorld
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, launch

from .data import ItemNames, LocationNames
from .data.constants import GAME_NAME
from .items import (
    YohaneDeepblueItem,
    accessories_table,
    accessories_used_in_crafting_set,
    character_unlock_table,
    character_upgrade_table,
    crafting_accessories_set,
    event_table,
    important_progression_set,
    item_groups,
    item_table,
    junk_table,
    progressive_character_table,
    rare_material_table,
    unique_accessories_table,
    weapons_table,
)
from .locations import YohaneDeepblueLocation, crafting_locations, location_groups, location_table, setup_locations
from .options import InfernalAltarAccess, RecipeRandomizationType, YohaneDeepblueOptions, yohane_deepblue_option_groups
from .recipe import RecipeList, ingredient_rules
from .regions import connect_regions, create_regions
from .rules import macros, region_group_rules, set_rules


def run_client(*args: str) -> None:
    from .client.client import launch_client
    launch(launch_client, name="YOHANE THE PARHELION -BLAZE in the DEEPBLUE- Client", args=args)

components.append(
    Component(
        "YOHANE THE PARHELION -BLAZE in the DEEPBLUE- Client",
        func=run_client,
        game_name=GAME_NAME,
        component_type=Type.CLIENT,
        supports_uri=True,
        description="Yohane BiD Client",
    )
)

class YohaneDeepblueWebWorld(WebWorld):
    """
    Webhost info for YOHANE THE PARHELION -BLAZE in the DEEPBLUE-
    """
    theme = "grass"

    setup_en = Tutorial(
        "Multiworld Setup Guide",
        "A guide to playing YOHANE THE PARHELION -BLAZE in the DEEPBLUE- with Archipelago.",
        "English",
        "setup_en.md",
        "setup/en",
        ["SilicDev"]
    )

    tutorials = [setup_en]

    option_groups = yohane_deepblue_option_groups

class YohaneDeepblueWorld(World):
    game = GAME_NAME
    web = YohaneDeepblueWebWorld()
    topology_present = True

    options_dataclass = YohaneDeepblueOptions
    options: YohaneDeepblueOptions

    item_name_to_id = {name: data.code for name, data in item_table.items() if data.code}
    location_name_to_id = location_table
    item_name_groups = item_groups
    location_name_groups = location_groups

    origin_region_name = LocationNames.origin_region
    logger: logging.Logger

    ut_can_gen_without_yaml = True

    def __init__(self, multiworld: MultiWorld, player: int) -> None:
        super().__init__(multiworld, player)
        self.recipe_list = RecipeList()
        self.logger = logging.getLogger(GAME_NAME)

    def explain_rule(self, target_name: str, state: CollectionState) -> list[JSONMessagePart]:
        from Utils import get_intended_text
        if target_name.lower().startswith("ingredient"):
            rules = {ingredient_rules[rule].name: ingredient_rules[rule] for rule in ingredient_rules}
            result, usable, response = get_intended_text(target_name, rules.keys())
            if not usable:
                return [{"type":"text","text":response}]
            return macros[result].child.explain_json(state)
        if target_name.lower().startswith("reach group"):
            target_name = "Can " + target_name
        if target_name.lower().startswith("can reach group"):
            rules = {region_group_rules[rule].name: region_group_rules[rule] for rule in region_group_rules}
            result, usable, response = get_intended_text(target_name, rules.keys())
            if not usable:
                return [{"type":"text","text":response}]
            return macros[result].child.explain_json(state)
        return []

    def generate_early(self) -> None:
        re_gen_passthrough = getattr(self.multiworld, "re_gen_passthrough", {})
        if re_gen_passthrough and self.game in re_gen_passthrough:
            # Get the passed through slot data from the real generation
            slot_data: dict[str, typing.Any] = re_gen_passthrough[self.game]
            recipe_data = bytes.fromhex(slot_data.get("recipes", ""))
            self.recipe_list.from_bytes(bytearray(recipe_data))
            self.options.early_chika_blocks_moved.value = slot_data["early_chika_blocks_moved"]
            self.options.enable_you_skips.value = slot_data["enable_you_skips"]
            self.options.craftsanity.value = slot_data["craftsanity"]
            if "recipesanity" in slot_data.keys():
                self.options.recipesanity.value = slot_data["recipesanity"]
                if self.options.recipesanity.value == Toggle.option_true:
                    self.options.recipe_randomization_type.value = RecipeRandomizationType.option_full
                else:
                    self.options.recipe_randomization_type.value = RecipeRandomizationType.option_none
            else:
                self.options.recipe_randomization_type.value = slot_data["recipe_randomization_type"]
            self.options.progressive_character_unlocks = slot_data["progressive_character_unlocks"]
            # don't reject slot_data from before 0.2.4 -> make breaking change in 0.3.0
            self.options.logic_difficulty.value = slot_data.get("logic_difficulty", self.options.logic_difficulty.default)
            # don't reject slot_data from before 0.2.5 -> make breaking change in 0.3.0
            self.options.infernal_altar_access.value = slot_data.get("infernal_altar_access", self.options.infernal_altar_access.default)

        else:
            # recipes
            match self.options.recipe_randomization_type.value:
                case RecipeRandomizationType.option_full:
                    self.recipe_list.generate_full(self.random,
                                            self.options.max_consumable_ingredient_count.value,
                                            self.options.max_enemy_ingredient_count.value,
                                            self.options.max_breakable_ingredient_count.value)
                case RecipeRandomizationType.option_areas:
                    self.recipe_list.generate_by_areas(self.random,
                                            self.options.max_consumable_ingredient_count.value,
                                            self.options.max_enemy_ingredient_count.value,
                                            self.options.max_breakable_ingredient_count.value,
                                            False)
                    pass
                case RecipeRandomizationType.option_areas_locked:
                    self.recipe_list.generate_by_areas(self.random,
                                            self.options.max_consumable_ingredient_count.value,
                                            self.options.max_enemy_ingredient_count.value,
                                            self.options.max_breakable_ingredient_count.value,
                                            True)
                    pass
                case RecipeRandomizationType.option_none:
                    self.recipe_list.generate_default()
        if self.options.logic_difficulty.value == self.options.logic_difficulty.option_hard:
            if self.options.enable_you_skips.value == self.options.enable_you_skips.option_false:
                self.logger.info("logic_difficulty is 'hard' but enable_you_skips was 'False'. Setting enable_you_skips to 'True'")
                self.options.enable_you_skips.value = self.options.enable_you_skips.option_true
        return super().generate_early()

    def create_regions(self) -> None:
        active_locations = setup_locations(self, self.player)
        create_regions(self, active_locations)
        connect_regions(self)

    def create_items(self) -> None:
        if self.options.random_starting_weapon == Toggle.option_true:
            self.push_precollected(self.create_item(self.random.choice(sorted(weapons_table.keys()))))
        else:
            self.push_precollected(self.create_item(ItemNames.katar))
        self.push_precollected(self.create_item(ItemNames.lailaps_unlock))
        if self.options.infernal_altar_access.value == InfernalAltarAccess.option_bosses:
            self.get_location(LocationNames.sunken_temple_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.ruins_boss_defeated_3).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.grotto_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.coral_hill_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.sea_of_trees_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.crystalline_grotto_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.sunken_volcano_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
            self.get_location(LocationNames.shipwreck_boss_defeated).place_locked_item(self.create_item(ItemNames.boss_token))
        self.get_location(LocationNames.aquors_memoria_boss_defeated).place_locked_item(self.create_item(ItemNames.victory))

        num_locations_to_fill = len(self.multiworld.get_unfilled_locations(self.player))
        itempool: list[Item] = []
        itempool.extend([self.create_item(item) for item in unique_accessories_table
                         for _ in range(unique_accessories_table[item].quantity)])

        if self.options.recipe_randomization_type != RecipeRandomizationType.option_none:
            itempool.extend([self.create_item(item) for item in self.recipe_list.rare_materials
                             for _ in range(self.recipe_list.rare_materials[item])])
        else:
            itempool.extend([self.create_item(item) for item in rare_material_table
                            for _ in range(rare_material_table[item].quantity)])

        if self.options.craftsanity == Toggle.option_true:
            itempool.extend([self.create_item(item) for item in weapons_table])
            accessories = sorted(set(accessories_table.keys()).difference(crafting_accessories_set))
            itempool.extend([self.create_item(item) for item in accessories])
            if self.options.recipe_randomization_type == RecipeRandomizationType.option_none:
                itempool.extend([self.create_item(item) for item in self.recipe_list.accessories
                                for _ in range(self.recipe_list.accessories[item])])

        if self.options.progressive_character_unlocks == Toggle.option_true:
            itempool.extend([self.create_item(item) for item in progressive_character_table
                            for _ in range(2)])
        else:
            itempool.extend(self.create_item(item) for item in character_unlock_table
                            if item != ItemNames.lailaps_unlock)
            itempool.extend(self.create_item(item) for item in character_upgrade_table)

        surplus_checks = num_locations_to_fill - len(itempool)
        itempool += [self.create_filler() for _ in range(surplus_checks)]
        self.multiworld.itempool += itempool

    def create_item(self, name: str) -> Item:
        data = None
        if name in event_table:
            data = event_table[name]
        else:
            data = item_table[name]
        classification = ItemClassification.filler
        if data.progression:
            classification = ItemClassification.progression
            if name in important_progression_set:
                classification |= ItemClassification.useful
        elif data.trap:
            classification = ItemClassification.trap
        elif name in rare_material_table.keys():
            if self.options.craftsanity == Toggle.option_true:
                classification = ItemClassification.progression
            else:
                classification = ItemClassification.useful
        elif name in accessories_used_in_crafting_set:
            if (self.options.craftsanity == Toggle.option_true and
                self.options.recipe_randomization_type == RecipeRandomizationType.option_none):
                classification = ItemClassification.progression
            else:
                classification = ItemClassification.useful
        return YohaneDeepblueItem(name, classification, data.code, self.player)

    def set_rules(self) -> None:
        if self.options.craftsanity.value == Toggle.option_true:
            for location in crafting_locations:
                location_id = location_table[location]
                rule = self.recipe_list.recipes[location_id - 701].access_rule
                if rule is not None:
                    self.set_rule(self.get_location(location), rule)
        set_rules(self)

    def get_filler_item_name(self) -> str:
        junk_items = sorted(junk_table)
        return self.multiworld.random.choice(junk_items)

    def fill_slot_data(self) -> dict[str, typing.Any]:
        slot_data = self.options.as_dict(
            "death_link",
            "death_link_group",
            "damage_link",
            "damage_link_group",
            "drop_rate_increase",
            "early_chika_blocks_moved",
            "enable_you_skips",
            "progressive_character_unlocks",
            "upgrade_hints",
            "recipe_randomization_type",
            "craftsanity",
            "logic_difficulty",
            "infernal_altar_access",
        )
        upgrades = []
        if self.options.progressive_character_unlocks == Toggle.option_true:
            upgrades.extend([
                [
                    (location.player, location.address)
                    for location in self.multiworld.find_item_locations(item, self.player)
                ] for item in progressive_character_table.keys()])
        else:
            for item in character_upgrade_table.keys():
                location = self.multiworld.find_item(item, self.player)
                upgrades.append([(location.player, location.address)])
        slot_data["upgrades"] = upgrades
        slot_data["recipes"] = self.recipe_list.get_bytes().hex()
        slot_data["world_version"] = self.world_version.as_simple_string()
        return slot_data

    @staticmethod
    def interpret_slot_data(slot_data: dict[str, typing.Any]) -> dict[str, typing.Any]:
        return slot_data

from collections.abc import Mapping
from typing import Any

from worlds.AutoWorld import World
from BaseClasses import Region

from . import items, locations, logic, regions, rules, options as ritual_options, web_world
from .content_policy import CONTENT_POLICY_ID


class RitualWorld(World):
    """
    Bloodstained: Ritual of the Night is a fantastic game!
    """

    game = "Bloodstained: Ritual of the Night"
    required_client_version = (0, 6, 7)

    location_name_to_id = locations.LOCATION_NAME_TO_ID
    item_name_to_id = items.ITEM_NAME_TO_ID

    origin_region_name = "SIP_000_START"
    web = web_world.RitualWebWorld()

    options_dataclass = ritual_options.RitualOptions
    options: ritual_options.RitualOptions

    locations_without_progression: tuple[str, ...] = ()

    def active_chest_locations_for(self, internal_base_name: str) -> list[str]:
        return sorted(
            name
            for name in self.active_chest_locations
            if locations.CHEST_CANDIDATES[name].native_name.rsplit(".", 1)[0] == internal_base_name
        )

    def create_region(self, region_name: str):
        return Region(region_name, self.player, self.multiworld)

    def create_regions(self) -> None:
        extra_checks = {
            logic.location_check_region(data.native_name, enemy=False): data.region
            for data in locations.WALL_AND_CHEST_LOCATIONS.values()
        }
        self.logic_model = logic.build_logic_model(self.options.difficulty.current_key, extra_checks)
        regions.create_and_connect_regions(self)
        locations.create_all_locations(self)
        # print("MENU REGION CREATED: ", self.get_entrance("m01SIP_000"))

    def set_rules(self) -> None:
        rules.set_all_rules(self)

    def pre_fill(self) -> None:

        if self.options.chest_starts_with_weapon:
            item = self.items_to_remove["starting_weapon"]
            starting_chest = self.active_chest_locations_for("Treasurebox_SIP000_Tutorial")[0]
            location = self.multiworld.get_location(starting_chest, self.player)
            self._remove_itempool_identity(item)
            location.place_locked_item(item)

        for location, filler_item in self.items_to_remove["locations_without_progression"]:
            location_without_progression = self.multiworld.get_location(location, self.player)
            self._remove_itempool_identity(filler_item)
            location_without_progression.place_locked_item(filler_item)

    def _remove_itempool_identity(self, item_to_remove: items.RitualItem) -> None:
        for index, item in enumerate(self.multiworld.itempool):
            if item is item_to_remove:
                self.multiworld.itempool.pop(index)
                return
        raise ValueError(f"Reserved item {item_to_remove} is no longer in the item pool")


    def create_items(self) -> None:

        items.create_all_items(self)
        self.items_to_remove = {}

        if self.options.chest_starts_with_weapon:
            self.starting_weapon = items.get_random_starting_weapon(self)
            for item in self.multiworld.itempool:
                if item.player == self.player and item.name == self.starting_weapon:
                    self.items_to_remove["starting_weapon"] = item
                    break

        no_progression_locations = [
            location
            for internal_name in self.locations_without_progression
            for location in self.active_chest_locations_for(internal_name)
        ]
        available_fillers = [
            item
            for item in self.multiworld.itempool
            if item.player == self.player and item.name in items.FILLER_ITEMS
        ]
        self.items_to_remove["locations_without_progression"] = []
        for location in no_progression_locations:
            filler_item = self.random.choice(available_fillers)
            available_fillers = [item for item in available_fillers if item is not filler_item]
            self.items_to_remove["locations_without_progression"].append((location, filler_item))

    def create_item(self, name: str) -> items.RitualItem:
        place_item = items.place_item_in_ritual_world(self)
        return place_item(name)

    def get_filler_item_name(self) -> str:
        return items.get_random_filler_item_name(self)

    def fill_slot_data(self):
        slot_data = self.options.as_dict(
            "drop_experience_multiplier",
            "drop_item_multiplier",
            "drop_money_multiplier",
            "drop_shard_initial_grade",
            "drop_shard_multiplier",
        )
        slot_data["difficulty"] = self.options.difficulty.current_key
        slot_data["static_pak_schema"] = 1
        slot_data["content_policy"] = CONTENT_POLICY_ID
        return slot_data

"""Stand-in slots used when a player joins a game that is already being played.

The newcomer's world is generated together with one of these slots for every slot already in the room, each
named after the slot it stands for. A stand-in has one "Exchange Spot" for every unchecked spot of the real slot
that the site may hand over, and as many "Exchange Gift" items, each standing for a filler item already placed
there. Once generated, the site swaps the stand-ins out again: spots become the real slot's spots and gifts become
the filler they stood for. Stand-in spots only take the newcomer's non-progression items, so nobody's logic depends
on them and no gift lands back in a real slot's world (where it could be that slot's own item at a spot its game
treats as someone else's).
"""
from __future__ import annotations

from dataclasses import dataclass

from BaseClasses import Item, ItemClassification, Location, Region
from Options import PerGameCommonOptions, Range
from worlds.AutoWorld import WebWorld, World

GAME = "Late Join Exchange"
BASE_ID = 9_160_000
MAX_SPOTS = 2000
SPOT = "Exchange Spot"
GIFT = "Exchange Gift"


class ExchangeSpots(Range):
    """How many spots of the real slot can be handed over to the newcomer."""
    display_name = "Exchange Spots"
    range_start = 0
    range_end = MAX_SPOTS
    default = 1


@dataclass
class LateJoinOptions(PerGameCommonOptions):
    exchange_spots: ExchangeSpots


class LateJoinWeb(WebWorld):
    options_page = False


def spot_name(index: int) -> str:
    return f"{SPOT} {index + 1}"


class LateJoinExchangeItem(Item):
    game = GAME


class LateJoinExchangeLocation(Location):
    game = GAME


class LateJoinExchangeWorld(World):
    """Only used by the site while adding a player to a game in progress."""
    game = GAME
    hidden = True
    web = LateJoinWeb()
    options_dataclass = LateJoinOptions
    options: LateJoinOptions
    topology_present = False
    item_name_to_id = {GIFT: BASE_ID}
    location_name_to_id = {spot_name(index): BASE_ID + index for index in range(MAX_SPOTS)}

    def create_item(self, name: str) -> Item:
        return LateJoinExchangeItem(name, ItemClassification.filler, self.item_name_to_id[name], self.player)

    def create_regions(self) -> None:
        menu = Region("Menu", self.player, self.multiworld)
        # Only the newcomer's non-progression items. Alone (in tests), a stand-in keeps its own gifts.
        alone = all(game == GAME for game in self.multiworld.game.values())
        for index in range(self.options.exchange_spots.value):
            spot = LateJoinExchangeLocation(self.player, spot_name(index), BASE_ID + index, menu)
            spot.item_rule = lambda item: not item.advancement and (alone or item.game != GAME)
            menu.locations.append(spot)
        self.multiworld.regions.append(menu)

    def create_items(self) -> None:
        self.multiworld.itempool += [self.create_item(GIFT) for _ in range(self.options.exchange_spots.value)]

    def set_rules(self) -> None:
        self.multiworld.completion_condition[self.player] = lambda state: True

    def get_filler_item_name(self) -> str:
        return GIFT

"""Stand-in slots used when a player joins a game that is already being played.

The newcomer's world is generated together with one of these slots for every slot already in the room, each
named after the slot it stands for. A stand-in has one "Exchange Spot" for every unchecked spot of the real slot
that may change hands, and one "Exchange Gift" for the item sitting there now. The fill then shuffles the newcomer's
items and the gifts across the stand-ins' spots and the newcomer's world, as if the newcomer had been there from the
start. The site swaps the stand-ins out again afterwards: spot i becomes the real spot, gift i the item that sat in
it (see WebHostLib/latejoin.py).

Rules, so the real game stays sound:
- Only spots marked open (reachable in the real game right now, so for good) take the newcomer's progression.
- A gift never lands in a spot of its own item's owner, unless that slot's game gets its own items from the server:
  a game that hands out its own items itself would keep handing out the old one.
- Alone (in tests) a stand-in takes anything, so it can be generated on its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from BaseClasses import Item, ItemClassification, Location, Region
from Options import OptionList, PerGameCommonOptions, Range, Toggle
from worlds.AutoWorld import WebWorld, World

GAME = "Late Join Exchange"
BASE_ID = 9_160_000
MAX_SPOTS = 5000
GIFT_BASE = BASE_ID + MAX_SPOTS
SPOT = "Exchange Spot"
GIFT = "Exchange Gift"


class ExchangeSpots(Range):
    """How many spots of the real slot can change hands."""
    display_name = "Exchange Spots"
    range_start = 0
    range_end = MAX_SPOTS
    default = 1


class OpenSpots(OptionList):
    """For each spot, 1 if it may take the newcomer's progression (reachable in the real game right now)."""
    display_name = "Open Spots"


class GiftOwners(OptionList):
    """For each gift, the slot that owns the item it stands for."""
    display_name = "Gift Owners"


class OwnItemsFromServer(Toggle):
    """The real slot's game gets the items found in its own world from the server."""
    display_name = "Own Items From Server"


@dataclass
class LateJoinOptions(PerGameCommonOptions):
    exchange_spots: ExchangeSpots
    open_spots: OpenSpots
    gift_owners: GiftOwners
    own_items_from_server: OwnItemsFromServer


class LateJoinWeb(WebWorld):
    options_page = False


def spot_name(index: int) -> str:
    return f"{SPOT} {index + 1}"


def gift_name(index: int) -> str:
    return f"{GIFT} {index + 1}"


class LateJoinExchangeItem(Item):
    game = GAME
    real_owner: int = 0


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
    item_name_to_id = {gift_name(index): GIFT_BASE + index for index in range(MAX_SPOTS)}
    location_name_to_id = {spot_name(index): BASE_ID + index for index in range(MAX_SPOTS)}

    def create_item(self, name: str) -> Item:
        item = LateJoinExchangeItem(name, ItemClassification.filler, self.item_name_to_id[name], self.player)
        index = self.item_name_to_id[name] - GIFT_BASE
        owners = self.options.gift_owners.value
        item.real_owner = int(owners[index]) if index < len(owners) else 0
        return item

    def create_regions(self) -> None:
        menu = Region("Menu", self.player, self.multiworld)
        alone = all(game == GAME for game in self.multiworld.game.values())
        open_spots = self.options.open_spots.value
        own_ok = bool(self.options.own_items_from_server.value)
        player = self.player
        for index in range(self.options.exchange_spots.value):
            spot = LateJoinExchangeLocation(player, spot_name(index), BASE_ID + index, menu)
            is_open = index < len(open_spots) and bool(int(open_spots[index]))

            def rule(item: Item, is_open: bool = is_open) -> bool:
                if alone:
                    return True
                if item.game == GAME:
                    return own_ok or getattr(item, "real_owner", 0) != player
                return is_open or not item.advancement

            spot.item_rule = rule
            menu.locations.append(spot)
        self.multiworld.regions.append(menu)

    def create_items(self) -> None:
        self.multiworld.itempool += [self.create_item(gift_name(index))
                                     for index in range(self.options.exchange_spots.value)]

    def set_rules(self) -> None:
        self.multiworld.completion_condition[self.player] = lambda state: True

    def get_filler_item_name(self) -> str:
        return gift_name(0)

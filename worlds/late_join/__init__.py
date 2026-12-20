"""Stand-in slots used when a player joins a game that is already being played.

The newcomer's world is generated together with one of these slots for every slot already in the room, each
named after the slot it stands for. A stand-in has one "Exchange Spot" for every unchecked spot of the real slot
that may change hands, and one "Exchange Gift" for the item sitting there now, with that item's classification. The
fill then shuffles the newcomer's items and the gifts across the stand-ins' spots and the newcomer's world, as if the
newcomer had been there from the start: other players' progression can end up in the newcomer's world too. The site
swaps the stand-ins out again afterwards: spot i becomes the real spot, gift i the item that sat in it (see
WebHostLib/latejoin.py).

Rules, so the real game stays sound:
- A spot is open (reachable in the real game right now, so for good), closed, or excluded. Progression, the
  newcomer's or a gift, only goes to open spots or the newcomer's world, where the fill checks it can be reached.
  Excluded spots only take filler and traps.
- A stand-in's goal is to have all its progression gifts, so the fill keeps every moved progression item reachable.
- A gift never lands in a spot of its own item's owner, unless that slot's game gets its own items from the server:
  a game that hands out its own items itself would keep handing out the old one.
- Alone (in tests) a stand-in takes anything, so it can be generated on its own.
"""
from __future__ import annotations

from dataclasses import dataclass

from BaseClasses import Item, ItemClassification, Location, LocationProgressType, Region
from Options import OptionList, PerGameCommonOptions, Range, Toggle
from worlds.AutoWorld import WebWorld, World

GAME = "Late Join Exchange"
BASE_ID = 9_160_000
MAX_SPOTS = 5000
GIFT_BASE = BASE_ID + MAX_SPOTS
SPOT = "Exchange Spot"
GIFT = "Exchange Gift"
CLOSED, OPEN, EXCLUDED = 0, 1, 2


class ExchangeSpots(Range):
    """How many spots of the real slot can change hands."""
    display_name = "Exchange Spots"
    range_start = 0
    range_end = MAX_SPOTS
    default = 1


class SpotKinds(OptionList):
    """For each spot: 0 closed (no progression), 1 open (reachable in the real game right now), 2 excluded."""
    display_name = "Spot Kinds"


class GiftOwners(OptionList):
    """For each gift, the slot that owns the item it stands for."""
    display_name = "Gift Owners"


class GiftFlags(OptionList):
    """For each gift, the flags of the item it stands for (0b001 progression, 0b010 useful, 0b100 trap)."""
    display_name = "Gift Flags"


class OwnItemsFromServer(Toggle):
    """The real slot's game gets the items found in its own world from the server."""
    display_name = "Own Items From Server"


@dataclass
class LateJoinOptions(PerGameCommonOptions):
    exchange_spots: ExchangeSpots
    spot_kinds: SpotKinds
    gift_owners: GiftOwners
    gift_flags: GiftFlags
    own_items_from_server: OwnItemsFromServer


class LateJoinWeb(WebWorld):
    options_page = False


def spot_name(index: int) -> str:
    return f"{SPOT} {index + 1}"


def gift_name(index: int) -> str:
    return f"{GIFT} {index + 1}"


def classification(flags: int) -> ItemClassification:
    result = ItemClassification.filler
    if flags & 0b001:
        result |= ItemClassification.progression
    if flags & 0b010:
        result |= ItemClassification.useful
    if flags & 0b100:
        result |= ItemClassification.trap
    return result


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

    def _listed(self, values: list, index: int) -> int:
        return int(values[index]) if index < len(values) else 0

    def create_item(self, name: str) -> Item:
        index = self.item_name_to_id[name] - GIFT_BASE
        item = LateJoinExchangeItem(name, classification(self._listed(self.options.gift_flags.value, index)),
                                    self.item_name_to_id[name], self.player)
        item.real_owner = self._listed(self.options.gift_owners.value, index)
        return item

    def create_regions(self) -> None:
        menu = Region("Menu", self.player, self.multiworld)
        alone = all(game == GAME for game in self.multiworld.game.values())
        own_ok = bool(self.options.own_items_from_server.value)
        player = self.player
        for index in range(self.options.exchange_spots.value):
            spot = LateJoinExchangeLocation(player, spot_name(index), BASE_ID + index, menu)
            kind = self._listed(self.options.spot_kinds.value, index)
            if kind == EXCLUDED and not alone:
                spot.progress_type = LocationProgressType.EXCLUDED

            def rule(item: Item, kind: int = kind) -> bool:
                if alone:
                    return True
                if item.game == GAME and not own_ok and getattr(item, "real_owner", 0) == player:
                    return False
                if item.advancement:
                    return kind == OPEN
                return kind != EXCLUDED or item.excludable

            spot.item_rule = rule
            menu.locations.append(spot)
        self.multiworld.regions.append(menu)

    def create_items(self) -> None:
        self.multiworld.itempool += [self.create_item(gift_name(index))
                                     for index in range(self.options.exchange_spots.value)]

    def set_rules(self) -> None:
        player = self.player
        needed = [gift_name(index) for index in range(self.options.exchange_spots.value)
                  if self._listed(self.options.gift_flags.value, index) & 0b001]
        self.multiworld.completion_condition[player] = lambda state: all(state.has(name, player) for name in needed)

    def get_filler_item_name(self) -> str:
        return gift_name(0)

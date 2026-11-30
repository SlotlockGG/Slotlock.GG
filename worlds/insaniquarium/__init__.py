from __future__ import annotations

from typing import Any, TextIO

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Tutorial
from Options import OptionError
from worlds.AutoWorld import WebWorld, World

from . import aliens, items, locations
from .constants import EGG_PRICES, GAME_NAME, LEVELS, RANDOM_PRICE_SLOTS, SHOP_SLOTS, TANKS
from .items import ITEM_TABLE, InsaniquariumItem, TANK_LEVELS, TANK_UNLOCKS
from .logic import LEVEL_LICENSES, InsaniquariumLogic
from .options import (
    AlienRandomization, InsaniquariumOptions, PriceRandomization, StarterKit, insaniquarium_option_groups, insaniquarium_option_presets,
)
from .regions import RegionBuilder

MAX_PET_SLOTS = 24
COMFORTABLE_START = 6  # checks reachable from the beginning
MAX_REQUIRED_SHARE = 0.6  # of the locations that can hold items

# Everything logic depends on, so trackers can rebuild the world from slot data alone.
LOGIC_OPTIONS = (
    "logic_difficulty", "upgrade_availability", "starting_pet_slots", "pet_slot_items", "egg_pieces_per_level",
    "aliensanity", "bonus_pet_locations", "include_time_trials", "include_challenge_mode",
    "cyrax_required", "time_trial_required", "challenge_mode_required",
    "fish_licenses", "level_unlocks",
    "fish_checks", "coin_checks", "time_trial_tiers", "cyrax_checks", "store_checks",
    "upgrade_checks", "level_clear_checks",
)
TRAP_OPTIONS = {
    items.TRAP_ALIENS: "alien_attack_trap_weight",
    items.TRAP_FAMINE: "famine_trap_weight",
    items.TRAP_INVISIBLE: "invisible_trap_weight",
    items.TRAP_SPEED: "speed_trap_weight",
    items.TRAP_WAVY: "wavy_trap_weight",
    items.TRAP_PRICE_HIKE: "price_hike_trap_weight",
    items.TRAP_COIN_THIEF: "coin_thief_trap_weight",
    items.TRAP_WEAPON_DOWNGRADE: "weapon_downgrade_trap_weight",
    items.TRAP_BOMB_RAIN: "bomb_rain_trap_weight",
}
BONUS_OPTIONS = {
    items.STARTING_MONEY: "bonus_money_weight",
    items.BONUS_TICKET: "bonus_level_ticket_weight",
    items.FISH_REVIVE: "fish_revive_weight",
    items.ALIEN_REPELLENT: "alien_repellent_weight",
    items.SHELL_PACK: "shell_pack_weight",
}


class InsaniquariumWebWorld(WebWorld):
    theme = "ocean"
    option_groups = insaniquarium_option_groups
    options_presets = insaniquarium_option_presets
    tutorials = [
        Tutorial(
            "Multiworld Setup Guide",
            "A guide to playing Insaniquarium Deluxe with Archipelago.",
            "English",
            "setup_en.md",
            "setup/en",
            ["benyoung32", "dmwever"],
        )
    ]


class InsaniquariumWorld(World):
    """Insaniquarium Deluxe: feed your fish, fight off aliens, collect the pets."""

    game = GAME_NAME
    options_dataclass = InsaniquariumOptions
    options: InsaniquariumOptions
    web = InsaniquariumWebWorld()

    item_name_to_id = items.item_name_to_id
    item_name_groups = items.item_name_groups
    location_name_to_id = locations.location_name_to_id
    location_name_groups = locations.location_name_groups

    origin_region_name = "Menu"
    ut_can_gen_without_yaml = True  # Universal Tracker

    starting_tank: int
    starter_items: list[str]
    pet_slot_items: int
    total_pet_slots: int
    use_time_trials: bool
    use_challenges: bool
    tank_aliens: dict[int, list[str]]  # empty when aliens are vanilla
    logic: InsaniquariumLogic
    money_amounts: list[int]
    egg_prices: list[int]
    shop_prices: list[int]  # percentages by client shop slot
    fish_color_seed: int

    # ---- setup ---------------------------------------------------------------------------------------------------

    def generate_early(self) -> None:
        options = self.options
        tracked = self._universal_tracker_data()
        if tracked:
            for name in LOGIC_OPTIONS:
                if name in tracked:
                    getattr(options, name).value = int(tracked[name])
            options.money_checks.value = int(tracked.get("level_money_count", 0) > 0)
            options.money_checks_per_level.value = max(tracked.get("level_money_count", 0), 1)
            options.money_check_step.value = tracked.get("level_money_step", 0) or 100
            options.alien_checks_per_type.value = tracked.get("alien_check_count", 1)

        self.use_time_trials = bool(options.include_time_trials or options.time_trial_required)
        self.use_challenges = bool(options.include_challenge_mode or options.challenge_mode_required)
        self.pet_slot_items = min(options.pet_slot_items.value, MAX_PET_SLOTS - options.starting_pet_slots.value)
        self.money_amounts = [
            options.money_check_step.value * index
            for index in range(1, options.money_checks_per_level.value + 1)
        ] if options.money_checks else []
        self.total_pet_slots = options.starting_pet_slots.value + self.pet_slot_items

        if tracked:
            self.starting_tank = int(tracked["starting_tank_unlock"].split()[1])
            self.tank_aliens = {
                int(tank.split()[1]): list(names) for tank, names in tracked["alien_randomization"].items()
            }
        else:
            self.starting_tank = options.starting_tank.value or self.random.choice(list(TANKS))
            self.tank_aliens = self._roll_aliens()

        self._roll_prices()
        self.logic = InsaniquariumLogic(self)
        # A tracker already receives these from the server, pushing them again would count them twice.
        self.starter_items = [] if tracked else [TANK_UNLOCKS[self.starting_tank], *self._roll_starter_kit()]
        for name in self.starter_items:
            self.multiworld.push_precollected(self.create_item(name))

    def _roll_aliens(self) -> dict[int, list[str]]:
        if self.options.alien_randomization == AlienRandomization.option_balanced:
            return aliens.balanced(self.random, self.starting_tank)
        if self.options.alien_randomization == AlienRandomization.option_chaos:
            return aliens.chaos(self.random)
        return {}

    def _roll_percent(self, option: PriceRandomization) -> int:
        low, high = {0: (100, 100), 1: (75, 125), 2: (50, 200)}[option.value]
        return self.random.randint(low, high)

    def _roll_prices(self) -> None:
        options = self.options
        self.egg_prices = [
            min(max(round(price * options.egg_price_percent.value * self._roll_percent(
                options.egg_price_randomization) / 10000 / 50) * 50, 50), 99999)
            for tank in EGG_PRICES for price in tank
        ]
        self.shop_prices = [
            self._roll_percent(options.fish_price_randomization) if slot in RANDOM_PRICE_SLOTS else 100
            for slot in range(len(SHOP_SLOTS))
        ]
        self.fish_color_seed = self.random.randrange(1 << 30)

    def _roll_starter_kit(self) -> list[str]:
        # The first level of the starting tank has to be playable whatever the kit.
        kit: list[str] = list(LEVEL_LICENSES.get((self.starting_tank, 1), ())) if self.options.fish_licenses else []
        if self.options.starter_kit == StarterKit.option_none:
            return kit
        quantity, quality, weapon = {1: (1, 0, 0), 2: (1, 1, 0), 3: (2, 1, 0), 4: (2, 1, 1)}[self.starting_tank]
        if self.options.starter_kit == StarterKit.option_generous:
            quantity, quality, weapon = quantity + 1, 1, weapon + 2
            if self.pet_slot_items:
                kit.append(items.PET_SLOT)
            if self.total_pet_slots:
                kit.append(self.random.choice(sorted(items.HELPER_PETS)))
        return kit + [items.FOOD_QUANTITY] * quantity + [items.FOOD_QUALITY] * quality + [items.WEAPON] * weapon

    # ---- regions and rules ---------------------------------------------------------------------------------------

    def create_regions(self) -> None:
        RegionBuilder(self).build()

    # ---- items ---------------------------------------------------------------------------------------------------

    def create_item(self, name: str) -> InsaniquariumItem:
        data = ITEM_TABLE[name]
        return InsaniquariumItem(name, data.classification, data.id, self.player)

    def create_items(self) -> None:
        self._top_up_start()
        required, spare = self._split_pool()

        open_locations = self.multiworld.get_unfilled_locations(self.player)
        # Excluded locations can only hold filler, so they are no use to anything in the two lists above.
        excluded = sum(
            location.progress_type == LocationProgressType.EXCLUDED
            or location.name in self.options.exclude_locations.value
            for location in open_locations
        )
        room = len(open_locations) - excluded
        # Not enough checks for every lock (or so few that filling gets unreliable): start with some of them open.
        openable = [item for item in required if item.name in TANK_LEVELS.values()]
        self.random.shuffle(openable)
        openable += [item for item in required if item.name in items.LICENSES]
        while len(required) > room * MAX_REQUIRED_SHARE and openable:
            item = openable.pop(0)
            required.remove(item)
            self.multiworld.push_precollected(self.create_item(item.name))
        if len(required) > room and not self._universal_tracker_data():
            raise OptionError(
                f"{self.player_name}'s {self.game} world has room for {room} items but needs {len(required)}. "
                f"Enable more locations (egg pieces, aliensanity, time trials) or exclude fewer."
            )
        pool = required + spare[:max(room - len(required), 0)]
        pool += self._create_filler(len(open_locations) - len(pool))
        self.multiworld.itempool += pool

    def _top_up_start(self) -> None:
        """
        Few checks or a nasty starting tank can leave almost nothing to do at first, which is no fun and can make
        generation fail. Hand out the upgrades that help the most until there is enough.
        """
        if self._universal_tracker_data():
            return
        state = CollectionState(self.multiworld)
        pets = sorted(items.COMBAT_PETS)
        self.random.shuffle(pets)
        next_tank = 2 if self.starting_tank == 1 else 1
        candidates = [items.FOOD_QUANTITY, items.FOOD_QUALITY, TANK_UNLOCKS[next_tank], items.WEAPON]
        if self.options.level_unlocks:
            candidates.insert(0, TANK_LEVELS[self.starting_tank])
        if self.options.fish_licenses:
            candidates += LEVEL_LICENSES.get((self.starting_tank, 2), ())
        if self.total_pet_slots:
            candidates += [items.PET_SLOT, pets[0]]
        limits = {name: ITEM_TABLE[name].quantity for name in candidates}
        limits[items.PET_SLOT] = self.pet_slot_items
        limits.update({name: 1 for name in items.LICENSES}, **{name: 4 for name in TANK_LEVELS.values()})

        while (opening := self._count_opening(state)) < COMFORTABLE_START:
            candidates = [name for name in candidates if self.starter_items.count(name) < limits[name]]
            if not candidates:
                return
            gains: dict[str, int] = {}
            for name in candidates:
                attempt = state.copy()
                attempt.collect(self.create_item(name), True)
                gains[name] = self._count_opening(attempt) - opening
            best = max(candidates, key=gains.__getitem__)  # ties go to the earliest in the list
            if not gains[best]:
                # Nothing helps on its own: build up evenly.
                best = min(candidates, key=self.starter_items.count)
            item = self.create_item(best)
            self.starter_items.append(best)
            self.multiworld.push_precollected(item)
            state.collect(item, True)

    def _count_opening(self, state: CollectionState) -> int:
        return sum(
            location.address is not None and location.progress_type != LocationProgressType.EXCLUDED
            and location.name not in self.options.exclude_locations.value and location.can_reach(state)
            for location in self.multiworld.get_locations(self.player)
        )

    def _split_pool(self) -> tuple[list[InsaniquariumItem], list[InsaniquariumItem]]:
        """Items that must be in the pool, and items (best first) that may be dropped if there is no room."""
        counts = {name: data.quantity for name, data in ITEM_TABLE.items()}
        counts[items.PET_SLOT] = self.pet_slot_items
        counts[items.SHOP_DISCOUNT] = self.options.shop_discounts.value
        counts[items.SLOWER_HUNGER] = self.options.slower_hungers.value
        if self.options.fish_licenses:
            counts.update({name: 1 for name in items.LICENSES})
        if self.options.level_unlocks:
            counts.update({name: 4 for name in TANK_LEVELS.values()})
        for name in self.starter_items:
            counts[name] -= 1

        highest = self.logic.highest()
        needed = {
            items.FOOD_QUALITY: highest.quality,
            items.FOOD_QUANTITY: highest.quantity,
            items.WEAPON: highest.weapon,
            items.PET_SLOT: max(highest.pets - self.options.starting_pet_slots.value, 0),
            **{name: 1 for name in TANK_UNLOCKS.values()},
            **{name: 1 for name in items.LICENSES},
            **{name: 4 for name in TANK_LEVELS.values()},
        }
        # Keep a couple more helper pets than logic needs, so that no single pet is ever mandatory.
        for group, amount in ((items.COMBAT_PETS, highest.combat), (items.SUPPORT_PETS, highest.pets)):
            if amount:
                for name in self.random.sample(sorted(group), min(amount + 2, len(group))):
                    needed[name] = 1
        for name in self.starter_items:
            if needed.get(name):
                needed[name] -= 1

        required: list[InsaniquariumItem] = []
        spare_upgrades: list[InsaniquariumItem] = []
        spare_helpers: list[InsaniquariumItem] = []
        spare_pets: list[InsaniquariumItem] = []
        for name, count in counts.items():
            must_have = min(needed.get(name, 0), count)
            required += [self.create_item(name) for _ in range(must_have)]
            for _ in range(count - must_have):
                item = self.create_item(name)
                if name in items.HELPER_PETS:
                    if not highest.pets:
                        item.classification = ItemClassification.useful
                    spare_helpers.append(item)
                elif name in items.PETS:
                    spare_pets.append(item)
                else:
                    # Spare copies count for logic too, so any 7 of 10 weapon upgrades will do.
                    if not needed.get(name):
                        item.classification = ItemClassification.useful
                    spare_upgrades.append(item)
        for group in (spare_helpers, spare_upgrades, spare_pets):
            self.random.shuffle(group)
        return required, spare_helpers + spare_upgrades + spare_pets

    def _create_filler(self, amount: int) -> list[InsaniquariumItem]:
        guppies_left = self.options.bonus_starting_guppies.value
        result = []
        for _ in range(amount):
            name = self.get_filler_item_name()
            if name not in items.item_name_groups["Trap"] and guppies_left and self.random.random() < 0.5:
                name = items.BONUS_GUPPY
                guppies_left -= 1
            result.append(self.create_item(name))
        return result

    def get_filler_item_name(self) -> str:
        options = self.options
        traps = {name: getattr(options, option).value for name, option in TRAP_OPTIONS.items()}
        bonuses = {name: getattr(options, option).value for name, option in BONUS_OPTIONS.items()}
        use_trap = any(traps.values()) and self.random.randrange(100) < options.trap_chance.value
        pool = traps if use_trap else bonuses
        if not any(pool.values()):
            return items.STARTING_MONEY
        return self.random.choices(list(pool), weights=list(pool.values()))[0]

    # ---- output --------------------------------------------------------------------------------------------------

    def fill_slot_data(self) -> dict[str, Any]:
        options = self.options
        return {
            # Read by the game client
            "starting_tank_unlock": TANK_UNLOCKS[self.starting_tank],
            "cyrax_required": bool(options.cyrax_required),
            "time_trial_required": bool(options.time_trial_required),
            "challenge_mode_required": bool(options.challenge_mode_required),
            "upgrade_availability": options.upgrade_availability.value,
            "aliensanity": bool(options.aliensanity),
            "starting_pet_slots": options.starting_pet_slots.value,
            "death_link": bool(options.death_link),
            # The client sends on the death *after* this many, so the option's number is one higher.
            "death_link_amnesty": options.death_link_amnesty.value - 1,
            "death_link_effect": options.death_link_effect.value,
            "alien_randomized": bool(self.tank_aliens),
            "alien_randomization": {f"Tank {tank}": names for tank, names in sorted(self.tank_aliens.items())},
            # Read by the game client, 0.5.0 and newer
            "fish_licenses": bool(options.fish_licenses),
            "level_unlocks": bool(options.level_unlocks),
            "fish_checks": bool(options.fish_checks),
            "coin_checks": bool(options.coin_checks),
            "upgrade_checks": bool(options.upgrade_checks),
            "level_clear_checks": bool(options.level_clear_checks),
            "level_money_count": len(self.money_amounts),
            "level_money_step": options.money_check_step.value,
            "alien_check_count": options.alien_checks_per_type.value,
            "fish_names": options.fish_names.value,
            "time_trial_tiers": bool(options.time_trial_tiers and self.use_time_trials),
            "cyrax_checks": bool(options.cyrax_checks),
            "store_checks": bool(options.store_checks),
            "shell_multiplier": options.shell_multiplier.value,
            "bonus_round_extra_seconds": options.bonus_round_extra_seconds.value,
            "level_shells": options.level_shells.value,
            "bonus_pet_price": options.bonus_pet_price.value,
            "alien_health": options.alien_health.value,
            "alien_delay": options.alien_delay.value,
            "hunger_speed": options.hunger_speed.value,
            "egg_price_percent": options.egg_price_percent.value,
            "egg_prices": self.egg_prices,
            "shop_prices": self.shop_prices,
            "fish_colors": options.fish_colors.value,
            "fish_color_seed": self.fish_color_seed,
            "logic_levels": {
                str(tank * 10 + level): self.logic.tracker_row(self.logic.level_gate(tank, level))
                for tank in TANKS for level in LEVELS
            },
            "logic_time_trials": {
                str(tank): self.logic.tracker_row(self.logic.time_trial_gate(tank)) for tank in TANKS
            } if self.use_time_trials else {},
            "logic_challenges": {
                str(tank): self.logic.tracker_row(self.logic.challenge_gate(tank)) for tank in TANKS
            } if self.use_challenges else {},
            "logic_cyrax": [*self.logic.cyrax(), 0],
            "helper_pets": [index for index, name in enumerate(items.PETS) if name in items.HELPER_PETS],
            "combat_pets": [index for index, name in enumerate(items.PETS) if name in items.COMBAT_PETS],
            # Only for trackers
            "world_version": self.world_version.as_simple_string(),
            "logic_difficulty": options.logic_difficulty.value,
            "egg_pieces_per_level": options.egg_pieces_per_level.value,
            "pet_slot_items": options.pet_slot_items.value,
            "bonus_pet_locations": options.bonus_pet_locations.value,
            "include_time_trials": bool(options.include_time_trials),
            "include_challenge_mode": bool(options.include_challenge_mode),
        }

    def write_spoiler(self, spoiler_handle: TextIO) -> None:
        if self.tank_aliens:
            spoiler_handle.write(f"\n\nAliens ({self.player_name}):\n")
            for tank, names in sorted(self.tank_aliens.items()):
                spoiler_handle.write(f"    Tank {tank}: {', '.join(names)}\n")
        spoiler_handle.write(f"\n\nEgg prices ({self.player_name}):\n")
        for tank in TANKS:
            prices = self.egg_prices[(tank - 1) * 5:tank * 5]
            spoiler_handle.write(f"    Tank {tank}: {', '.join(map(str, prices))}\n")

    # ---- Universal Tracker ---------------------------------------------------------------------------------------

    @staticmethod
    def interpret_slot_data(slot_data: dict[str, Any]) -> dict[str, Any]:
        return slot_data

    def _universal_tracker_data(self) -> dict[str, Any] | None:
        return getattr(self.multiworld, "re_gen_passthrough", {}).get(self.game)

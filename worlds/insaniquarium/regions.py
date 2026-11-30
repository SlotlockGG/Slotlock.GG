"""Regions, locations, events and the rules between them."""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from BaseClasses import CollectionState, ItemClassification, LocationProgressType, Region

from . import locations
from .constants import ALIENS, EGG_PIECES, LEVELS, TANKS, VANILLA_ALIENS, has_weapon_shop
from .items import InsaniquariumItem, TANK_UNLOCKS
from .locations import InsaniquariumLocation, location_name_to_id
from .logic import ALIEN_REQUIREMENTS, CYRAX_HEALTH_REQUIREMENTS, Gate, Requirement

if TYPE_CHECKING:
    from . import InsaniquariumWorld

CYRAX_DEFEATED = "Cyrax Defeated"
VICTORY = "Victory"


def tank_cleared(tank: int) -> str:
    return f"Tank {tank} Cleared"


def time_trial_beaten(tank: int) -> str:
    return f"Time Trial {tank} Beaten"


def challenge_beaten(tank: int) -> str:
    return f"Challenge {tank} Beaten"


def checked_egg_pieces(per_level: int) -> list[int]:
    return {1: [3], 2: [1, 3], 3: list(EGG_PIECES)}[per_level]


class RegionBuilder:
    def __init__(self, world: InsaniquariumWorld) -> None:
        self.world = world
        self.player = world.player
        self.logic = world.logic
        self.levels: dict[tuple[int, int], Region] = {}

    # ---- helpers -------------------------------------------------------------------------------------------------

    def region(self, name: str) -> Region:
        region = Region(name, self.player, self.world.multiworld)
        self.world.multiworld.regions.append(region)
        return region

    def connect(self, source: Region, target: Region, gate: Gate | Requirement,
                extra: Callable[[CollectionState], bool] | None = None) -> None:
        logic = self.logic
        if isinstance(gate, Requirement):
            gate = Gate(gate)
        if extra is None:
            source.connect(target, rule=lambda state: logic.passes(state, gate))
        else:
            source.connect(target, rule=lambda state: extra(state) and logic.passes(state, gate))

    def add_location(self, region: Region, name: str) -> InsaniquariumLocation:
        location = InsaniquariumLocation(self.player, name, location_name_to_id[name], region)
        region.locations.append(location)
        return location

    def add_event(self, region: Region, name: str) -> InsaniquariumLocation:
        location = InsaniquariumLocation(self.player, name, None, region)
        location.place_locked_item(InsaniquariumItem(name, ItemClassification.progression, None, self.player))
        region.locations.append(location)
        return location

    # ---- construction --------------------------------------------------------------------------------------------

    def build(self) -> None:
        menu = self.region(self.world.origin_region_name)
        self.build_tanks(menu)
        self.build_cyrax(menu)
        self.build_aliens()
        self.build_extra_checks(menu)
        if self.world.use_time_trials:
            self.build_time_trials(menu)
        if self.world.use_challenges:
            self.build_challenges(menu)
        self.build_bonus_pets(menu)
        self.build_goal(menu)

    def build_tanks(self, menu: Region) -> None:
        player = self.player
        pieces = checked_egg_pieces(self.world.options.egg_pieces_per_level.value)
        for tank in TANKS:
            unlock = TANK_UNLOCKS[tank]
            previous = menu
            for level in LEVELS:
                region = self.levels[tank, level] = self.region(f"Tank {tank}-{level}")
                for piece in pieces:
                    self.add_location(region, locations.egg_piece(tank, level, piece))
                # Levels are played in order, so each one opens from the one before it.
                self.connect(
                    previous, region, self.logic.level_gate(tank, level),
                    (lambda state, unlock=unlock: state.has(unlock, player)) if level == 1 else None,
                )
                previous = region
            self.add_location(previous, locations.tank_complete(tank))
            self.add_event(previous, tank_cleared(tank))

    def build_cyrax(self, menu: Region) -> None:
        # The client opens the Cyrax button once all four tank completions are checked, not when tanks are unlocked.
        player = self.player
        cleared = [tank_cleared(tank) for tank in TANKS]
        if self.world.options.cyrax_checks:
            for name, requirement in zip(locations.CYRAX_CHECKS, CYRAX_HEALTH_REQUIREMENTS):
                part = self.region(name)
                self.connect(menu, part, self.logic.finish(requirement), lambda state: state.has_all(cleared, player))
                self.add_location(part, name)
        region = self.region("Cyrax")
        self.connect(menu, region, self.logic.cyrax(), lambda state: state.has_all(cleared, player))
        self.add_location(region, locations.CYRAX)
        self.add_event(region, CYRAX_DEFEATED)

    def build_aliens(self) -> None:
        if not self.world.options.aliensanity:
            return
        for alien in ALIENS:
            region = self.region(locations.defeat(alien))
            self.add_location(region, locations.defeat(alien))
            for tank, level in self.alien_levels(alien):
                self.connect(self.levels[tank, level], region, self.logic.alien(alien))
            for kill in range(2, self.world.options.alien_checks_per_type.value + 1):
                self.add_location(region, locations.defeat(alien, kill))

    def build_extra_checks(self, menu: Region) -> None:
        options = self.world.options
        for enabled, table in ((options.fish_checks, locations.FISH_CHECKS),
                               (options.coin_checks, locations.COIN_CHECKS)):
            if not enabled:
                continue
            for name, levels in table.items():
                region = self.region(name)
                self.add_location(region, name)
                for tank, level in levels:
                    self.levels[tank, level].connect(region)
        for (tank, level), region in self.levels.items():
            if options.level_clear_checks:
                self.add_location(region, locations.level_clear(tank, level))
            if options.upgrade_checks:
                for name in locations.upgrade_checks(tank, level):
                    self.add_location(region, name)
            for index, amount in enumerate(self.world.money_amounts, start=1):
                requirement = self.logic.money(tank, level, amount)
                location = self.add_location(region, locations.level_money(tank, level, index))
                location.access_rule = lambda state, req=requirement: self.logic.meets(state, req)
        if options.store_checks:
            player = self.player
            cleared = [tank_cleared(tank) for tank in TANKS]
            for index in range(1, 5):
                location = self.add_location(menu, locations.store_purchase(index))
                location.access_rule = lambda state, n=index: state.has_from_list_unique(cleared, player, n)

    def alien_levels(self, alien: str) -> list[tuple[int, int]]:
        if not self.world.tank_aliens:
            return VANILLA_ALIENS[alien]
        # First level of each tank where it can be fought: weapons are useless without a shop button.
        needs_weapon = ALIEN_REQUIREMENTS[alien].weapon > 1
        return [
            next((tank, level) for level in LEVELS if not needs_weapon or has_weapon_shop(tank, level))
            for tank in TANKS if alien in self.world.tank_aliens[tank]
        ]

    def build_time_trials(self, menu: Region) -> None:
        # The main menu refuses Time Trial until the profile has been on tank 2 or later: either play another tank,
        # or finish tank 1. The tank itself also has to be unlocked.
        player = self.player
        openers = [TANK_UNLOCKS[2], TANK_UNLOCKS[3], TANK_UNLOCKS[4], tank_cleared(1)]
        for tank in TANKS:
            unlock = TANK_UNLOCKS[tank]
            region = self.region(f"Time Trial {tank}")
            self.connect(
                menu, region, self.logic.time_trial_gate(tank),
                lambda state, unlock=unlock: state.has(unlock, player) and state.has_any(openers, player),
            )
            self.add_location(region, locations.time_trial(tank))
            if self.world.options.time_trial_tiers:
                self.add_location(region, locations.time_trial_half(tank))
                gold = self.region(f"Time Trial {tank} Gold")
                self.connect(region, gold, self.logic.time_trial_gold_gate(tank))
                self.add_location(gold, locations.time_trial_gold(tank))
            if self.world.options.time_trial_required:
                self.add_event(region, time_trial_beaten(tank))

    def build_challenges(self, menu: Region) -> None:
        player = self.player
        for tank in TANKS:
            region = self.region(f"Challenge {tank}")
            # Beating Cyrax already implies all four tanks are unlocked.
            self.connect(menu, region, self.logic.challenge_gate(tank), lambda state: state.has(CYRAX_DEFEATED, player))
            self.add_location(region, locations.challenge(tank))
            if self.world.options.challenge_mode_required:
                self.add_event(region, challenge_beaten(tank))

    def build_bonus_pets(self, menu: Region) -> None:
        player = self.player
        cleared = [tank_cleared(tank) for tank in TANKS]
        region = self.region("Bonus Pets")
        menu.connect(region)
        for index in range(1, 5):
            location = self.add_location(region, locations.bonus_pet(index))
            # Shells come from bonus rounds after clearing a tank.
            location.access_rule = lambda state, n=index: state.has_from_list_unique(cleared, player, n)
            if index > self.world.options.bonus_pet_locations.value:
                location.progress_type = LocationProgressType.EXCLUDED

    def build_goal(self, menu: Region) -> None:
        player = self.player
        options = self.world.options
        goal = [tank_cleared(tank) for tank in TANKS]
        if options.cyrax_required:
            goal.append(CYRAX_DEFEATED)
        if options.time_trial_required:
            goal += [time_trial_beaten(tank) for tank in TANKS]
        if options.challenge_mode_required:
            goal += [challenge_beaten(tank) for tank in TANKS]
        self.add_event(menu, VICTORY).access_rule = lambda state: state.has_all(goal, player)
        self.world.multiworld.completion_condition[player] = lambda state: state.has(VICTORY, player)

"""
What the randomizer expects you to own before it asks anything of you.

Everything that tunes difficulty lives in the tables below. They are written for the Casual setting;
Standard and Expert are derived from them in Requirement.scaled().
"""
from __future__ import annotations

from typing import TYPE_CHECKING, NamedTuple

from BaseClasses import CollectionState

from . import items
from .constants import (
    BALROG, BILATERUS, DESTRUCTOR, EGG_PRICES, GUS, HARD_ALIENS, PSYCHOSQUID, SYLVESTER, ULYSSES, WEAK_SYLVESTER,
    TANKS, LEVELS, has_weapon_shop,
)
from .items import BEETLEMUNCHER, CARNIVORE, GUPPYCRUNCHER, LICENSES, STARCATCHER, TANK_LEVELS, ULTRAVORE
from .options import LogicDifficulty, UpgradeAvailability

if TYPE_CHECKING:
    from . import InsaniquariumWorld


class Requirement(NamedTuple):
    quality: int = 0   # Food Quality Upgrades (max 2)
    quantity: int = 0  # Food Quantity Upgrades (max 8)
    weapon: int = 0    # Progressive Weapon Upgrades (max 10)
    pets: int = 0      # helper pets that can be brought at once (needs that many slots as well)
    combat: int = 0    # how many of those must be combat pets

    def merge(self, other: Requirement) -> Requirement:
        return Requirement(*map(max, self, other))

    def scaled(self, difficulty: int) -> Requirement:
        if difficulty == LogicDifficulty.option_casual:
            return self
        if difficulty == LogicDifficulty.option_standard:
            return Requirement(
                min(self.quality, 1), max(self.quantity - 1, 0), max(self.weapon - 1, 0),
                max(self.pets - 1, 0), 0,
            )
        return Requirement(self.quality // 2, self.quantity // 2, self.weapon // 2, 0, 0)


class Gate(NamedTuple):
    """A requirement plus the hard locks on top of it."""
    requirement: Requirement
    licenses: tuple[str, ...] = ()
    level_item: str = ""
    level_count: int = 0


NONE = Requirement()

#                           quality  quantity  weapon  pets  combat
LEVEL_REQUIREMENTS: dict[tuple[int, int], Requirement] = {
    (1, 1): NONE,
    (1, 2): Requirement(0, 1),
    (1, 3): Requirement(1, 1),
    (1, 4): Requirement(1, 2, 1, 1),
    (1, 5): Requirement(1, 2, 2, 1),
    (2, 1): Requirement(1, 1),
    (2, 2): Requirement(1, 2, 1, 1),
    (2, 3): Requirement(1, 3, 2, 1),
    (2, 4): Requirement(1, 3, 3, 1),
    (2, 5): Requirement(2, 3, 3, 2, 1),
    (3, 1): Requirement(1, 2, 0, 1),
    (3, 2): Requirement(1, 2, 2, 1),
    (3, 3): Requirement(1, 3, 4, 1),
    (3, 4): Requirement(2, 3, 4, 2, 1),
    (3, 5): Requirement(2, 4, 5, 2, 1),
    (4, 1): Requirement(1, 2, 0, 1),
    (4, 2): Requirement(2, 3, 4, 2, 1),
    (4, 3): Requirement(2, 4, 4, 2, 1),
    (4, 4): Requirement(2, 5, 5, 2, 1),
    (4, 5): Requirement(2, 5, 6, 3, 1),
}

# The egg button only appears after buying these fish, so without the license a level cannot be finished at all.
LEVEL_LICENSES: dict[tuple[int, int], tuple[str, ...]] = {
    **{(1, level): (CARNIVORE,) for level in (3, 4, 5)},
    **{(2, level): (STARCATCHER,) for level in (2, 3, 4, 5)},
    (3, 1): (GUPPYCRUNCHER,),
    **{(3, level): (GUPPYCRUNCHER, BEETLEMUNCHER) for level in (2, 3, 4, 5)},
    (4, 1): (CARNIVORE,),
    **{(4, level): (CARNIVORE, ULTRAVORE) for level in (2, 3, 4, 5)},
}

# Time trials run on the x-5 version of a tank against a clock, with a money goal of 5k/10k/15k/20k.
TIME_TRIAL_REQUIREMENTS = {
    1: Requirement(1, 3, 2, 1),
    2: Requirement(2, 3, 3, 2, 1),
    3: Requirement(2, 4, 5, 2, 1),
    4: Requirement(2, 5, 6, 3, 1),
}

# Challenge mode can only be opened after beating Cyrax.
CHALLENGE_REQUIREMENTS = {
    1: Requirement(2, 4, 5, 2, 1),
    2: Requirement(2, 5, 6, 3, 1),
    3: Requirement(2, 5, 6, 3, 1),
    4: Requirement(2, 6, 7, 3, 1),
}

# Eighteen pets join this fight for free and there is no shop, so only weapon level counts.
CYRAX_REQUIREMENT = Requirement(weapon=7)

CYRAX_HEALTH_REQUIREMENTS = [Requirement(weapon=3), Requirement(weapon=5), Requirement(weapon=6)]

TIME_TRIAL_GOLD_REQUIREMENT = Requirement(2, 5, 6)

# What it takes to reliably kill one (a laser hit does 3x weapon level at best, health runs from 60 to 260;
# Gus is beaten with food).
ALIEN_REQUIREMENTS = {
    WEAK_SYLVESTER: NONE,
    SYLVESTER: NONE,
    BALROG: Requirement(weapon=1),
    GUS: Requirement(quality=1, quantity=2),
    DESTRUCTOR: Requirement(weapon=3),
    PSYCHOSQUID: Requirement(weapon=4),
    ULYSSES: Requirement(weapon=4),
    BILATERUS: Requirement(weapon=5),
}


class InsaniquariumLogic:
    def __init__(self, world: InsaniquariumWorld) -> None:
        self.world = world
        self.player = world.player
        self.difficulty = world.options.logic_difficulty.value

    def finish(self, requirement: Requirement) -> Requirement:
        """Apply difficulty, and never ask for more pets than this seed has slots for."""
        scaled = requirement.scaled(self.difficulty)
        pets = min(scaled.pets, self.world.total_pet_slots)
        return scaled._replace(pets=pets, combat=min(scaled.combat, pets))

    def licenses(self, tank: int, level: int) -> tuple[str, ...]:
        return LEVEL_LICENSES.get((tank, level), ()) if self.world.options.fish_licenses else ()

    def level_gate(self, tank: int, level: int) -> Gate:
        requirement = self.level(tank, level)
        if not self.world.options.level_unlocks:
            return Gate(requirement, self.licenses(tank, level))
        return Gate(requirement, self.licenses(tank, level), TANK_LEVELS[tank], level - 1)

    def time_trial_gate(self, tank: int) -> Gate:
        return Gate(self.time_trial(tank), self.licenses(tank, 5))

    def time_trial_gold_gate(self, tank: int) -> Gate:
        requirement = self.finish(TIME_TRIAL_GOLD_REQUIREMENT).merge(self.time_trial(tank))
        return Gate(requirement, self.licenses(tank, 5))

    def challenge_gate(self, tank: int) -> Gate:
        return Gate(self.challenge(tank), self.licenses(tank, 5))

    def level(self, tank: int, level: int) -> Requirement:
        is_start_tank = tank == self.world.starting_tank
        if is_start_tank and level == 1:
            return NONE  # there must always be something to do
        requirement = LEVEL_REQUIREMENTS[tank, level]

        if tank in self.world.tank_aliens:  # randomized: any alien of this tank can show up in any of its levels
            aliens = self.world.tank_aliens[tank]
            weapons_work = (has_weapon_shop(tank, level)
                            or self.world.options.upgrade_availability == UpgradeAvailability.option_always)
            if weapons_work:
                if not (is_start_tank and level < 3):  # keep the opening levels loose
                    for alien in aliens:
                        requirement = requirement.merge(ALIEN_REQUIREMENTS[alien])
            elif tank != 1 and not is_start_tank and any(alien in HARD_ALIENS for alien in aliens):
                # Stuck with the default laser here, so something else has to fight.
                # (1-1 and 1-2 are so cheap that they can be finished before this matters.)
                requirement = requirement.merge(Requirement(pets=1, combat=1))
        return self.finish(requirement)

    def time_trial(self, tank: int) -> Requirement:
        return self._with_tank_aliens(tank, TIME_TRIAL_REQUIREMENTS[tank])

    def challenge(self, tank: int) -> Requirement:
        return self._with_tank_aliens(tank, CHALLENGE_REQUIREMENTS[tank])

    def _with_tank_aliens(self, tank: int, requirement: Requirement) -> Requirement:
        for alien in self.world.tank_aliens.get(tank, ()):
            requirement = requirement.merge(ALIEN_REQUIREMENTS[alien])
        return self.finish(requirement)

    def money(self, tank: int, level: int, amount: int) -> Requirement:
        """Holding far more money than a level is worth takes a tank that can be kept running for a while."""
        worth = EGG_PRICES[tank - 1][level - 1] * 3
        if amount <= max(1500, worth):
            return NONE
        if amount <= max(4000, worth * 2):
            return self.finish(Requirement(1, 2, 0, 1))
        return self.finish(Requirement(2, 4, 1, 2))

    def cyrax(self) -> Requirement:
        return self.finish(CYRAX_REQUIREMENT)

    def alien(self, alien: str) -> Requirement:
        return self.finish(ALIEN_REQUIREMENTS[alien])

    def highest(self) -> Requirement:
        """The most this seed will ever ask for, used to tell required copies from spare ones."""
        result = self.cyrax()
        for tank, level in LEVEL_REQUIREMENTS:
            result = result.merge(self.level(tank, level))
        for tank in TIME_TRIAL_REQUIREMENTS:
            if self.world.use_time_trials:
                result = result.merge(self.time_trial(tank))
                if self.world.options.time_trial_tiers:
                    result = result.merge(self.time_trial_gold_gate(tank).requirement)
            if self.world.use_challenges:
                result = result.merge(self.challenge(tank))
        for alien in ALIEN_REQUIREMENTS:
            result = result.merge(self.alien(alien))
        for amount in self.world.money_amounts:
            for tank in TANKS:
                for level in LEVELS:
                    result = result.merge(self.money(tank, level, amount))
        return result

    def tracker_row(self, gate: Gate) -> list[int]:
        """Format the client's tracker reads."""
        return [*gate.requirement, sum(1 << LICENSES.index(name) for name in gate.licenses)]

    def passes(self, state: CollectionState, gate: Gate) -> bool:
        return (
            (not gate.level_count or state.has(gate.level_item, self.player, gate.level_count))
            and state.has_all(gate.licenses, self.player)
            and self.meets(state, gate.requirement)
        )

    def meets(self, state: CollectionState, requirement: Requirement) -> bool:
        player = self.player
        return (
            state.has(items.FOOD_QUALITY, player, requirement.quality)
            and state.has(items.FOOD_QUANTITY, player, requirement.quantity)
            and state.has(items.WEAPON, player, requirement.weapon)
            and state.has(items.PET_SLOT, player,
                          max(requirement.pets - self.world.options.starting_pet_slots.value, 0))
            and state.has_from_list_unique(items.HELPER_PETS, player, requirement.pets)
            and state.has_from_list_unique(items.COMBAT_PETS, player, requirement.combat)
        )

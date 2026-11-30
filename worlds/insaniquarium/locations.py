"""Location table. IDs must match APDefinitions.h in the game client - do not renumber."""
from __future__ import annotations

from BaseClasses import Location

from .constants import (
    ALIENS, EGG_PIECES, GAME_NAME, LEVELS, MAX_ALIEN_CHECKS, MAX_MONEY_CHECKS, TANKS, has_food_shop, has_weapon_shop,
)


class InsaniquariumLocation(Location):
    game = GAME_NAME


CYRAX = "Cyrax"


def tank_complete(tank: int) -> str:
    return f"Tank {tank} Complete"


def egg_piece(tank: int, level: int, piece: int) -> str:
    return f"Tank {tank}-{level} Egg Piece {piece}"


def time_trial(tank: int) -> str:
    return f"Time Trial {tank} Complete"


def challenge(tank: int) -> str:
    return f"Challenge {tank} Complete"


def bonus_pet(index: int) -> str:
    return f"Bonus Pet {index}"


def defeat(alien: str, kill: int = 1) -> str:
    return f"Defeat {alien}" if kill == 1 else f"Defeat {alien} {kill}"


def level_clear(tank: int, level: int) -> str:
    return f"Tank {tank}-{level} Clear"


def level_money(tank: int, level: int, index: int) -> str:
    return f"Tank {tank}-{level} Money {index}"


def buy_quality(tank: int, level: int) -> str:
    return f"Tank {tank}-{level} Buy Food Quality"


def buy_quantity(tank: int, level: int) -> str:
    return f"Tank {tank}-{level} Buy Food Quantity"


def buy_weapon(tank: int, level: int) -> str:
    return f"Tank {tank}-{level} Buy Weapon"


def upgrade_checks(tank: int, level: int) -> list[str]:
    names = [buy_quality(tank, level), buy_quantity(tank, level)] if has_food_shop(tank, level) else []
    return names + [buy_weapon(tank, level)] if has_weapon_shop(tank, level) else names


def time_trial_half(tank: int) -> str:
    return f"Time Trial {tank} Half Goal"


def time_trial_gold(tank: int) -> str:
    return f"Time Trial {tank} Gold"


def store_purchase(index: int) -> str:
    return f"Virtual Tank Purchase {index}"


# Extra checks and every (tank, level) they can be done in. A level being reachable already means that its whole
# shop is expected to be usable.
EVERY_TANK = [(1, 1), (2, 1), (3, 1), (4, 1)]
FISH_CHECKS: dict[str, list[tuple[int, int]]] = {
    "Buy a Guppy": [(1, 1), (2, 1), (3, 1)],
    "Buy a Breeder": [(4, 1)],
    "Buy a Carnivore": [(1, 3), (4, 1)],
    "Buy a Star Potion": [(2, 1)],
    "Buy a Starcatcher": [(2, 2)],
    "Buy a Guppycruncher": [(3, 1)],
    "Buy a Beetlemuncher": [(3, 2)],
    "Buy an Ultravore": [(4, 2)],
    "Grow a Medium Guppy": EVERY_TANK,
    "Grow a Large Guppy": EVERY_TANK,
    "Grow a Star Guppy": [(2, 1)],
    "Grow a King Guppy": [(1, 3), (2, 3), (3, 3), (4, 3)],
}
COIN_CHECKS: dict[str, list[tuple[int, int]]] = {
    "Collect a Silver Coin": EVERY_TANK,
    "Collect a Gold Coin": EVERY_TANK,
    "Collect a Star": [(2, 1)],
    "Collect a Diamond": [(1, 3), (2, 2), (4, 1)],
    "Collect a Pearl": [(3, 2)],
    "Collect a Treasure Chest": [(4, 2)],
}
CYRAX_CHECKS = ["Cyrax to 75% Health", "Cyrax to 50% Health", "Cyrax to 25% Health"]


def _build() -> dict[str, int]:
    table: dict[str, int] = {}
    for tank in TANKS:
        base = (tank - 1) * 18 + 1
        table[tank_complete(tank)] = base
        for level in LEVELS:
            for piece in EGG_PIECES:
                table[egg_piece(tank, level, piece)] = base + (level - 1) * 3 + piece
        table[time_trial(tank)] = base + 16
        table[challenge(tank)] = base + 17
    table[CYRAX] = 73
    for index in range(1, 5):
        table[bonus_pet(index)] = 73 + index
    for index, alien in enumerate(ALIENS):
        table[defeat(alien)] = 78 + index
    for index, name in enumerate([*FISH_CHECKS, *COIN_CHECKS]):
        table[name] = 101 + index
    for tank in TANKS:
        table[time_trial_half(tank)] = 130 + tank
        table[time_trial_gold(tank)] = 134 + tank
    for index, name in enumerate(CYRAX_CHECKS):
        table[name] = 139 + index
    for index in range(1, 5):
        table[store_purchase(index)] = 141 + index
    for tank in TANKS:
        for level in LEVELS:
            offset = (tank - 1) * 5 + level - 1
            table[level_clear(tank, level)] = 151 + offset
            if has_food_shop(tank, level):
                table[buy_quality(tank, level)] = 201 + offset
                table[buy_quantity(tank, level)] = 221 + offset
            if has_weapon_shop(tank, level):
                table[buy_weapon(tank, level)] = 241 + offset
            for index in range(1, MAX_MONEY_CHECKS + 1):
                table[level_money(tank, level, index)] = 300 + offset * 10 + index
    for index, alien in enumerate(ALIENS):
        for kill in range(2, MAX_ALIEN_CHECKS + 1):
            table[defeat(alien, kill)] = 601 + index * 9 + kill - 2
    return table


location_name_to_id = _build()

location_name_groups: dict[str, set[str]] = {
    **{
        f"Tank {tank}": {tank_complete(tank)}
        | {egg_piece(tank, lv, pc) for lv in LEVELS for pc in EGG_PIECES}
        | {level_clear(tank, lv) for lv in LEVELS}
        | {name for lv in LEVELS for name in upgrade_checks(tank, lv)}
        | {level_money(tank, lv, index) for lv in LEVELS for index in range(1, MAX_MONEY_CHECKS + 1)}
        for tank in TANKS
    },
    "Tank Completions": {tank_complete(tank) for tank in TANKS},
    "Time Trials": {name(tank) for tank in TANKS for name in (time_trial, time_trial_half, time_trial_gold)},
    "Fish Checks": set(FISH_CHECKS),
    "Coin Checks": set(COIN_CHECKS),
    "Money Checks": {
        level_money(tank, level, index)
        for tank in TANKS for level in LEVELS for index in range(1, MAX_MONEY_CHECKS + 1)
    },
    "Upgrade Checks": {name for tank in TANKS for level in LEVELS for name in upgrade_checks(tank, level)},
    "Level Clears": {level_clear(tank, level) for tank in TANKS for level in LEVELS},
    "Cyrax Checks": {CYRAX, *CYRAX_CHECKS},
    "Virtual Tank": {store_purchase(index) for index in range(1, 5)},
    "Challenges": {challenge(tank) for tank in TANKS},
    "Bonus Pets": {bonus_pet(index) for index in range(1, 5)},
    "Aliens": {defeat(alien, kill) for alien in ALIENS for kill in range(1, MAX_ALIEN_CHECKS + 1)},
}

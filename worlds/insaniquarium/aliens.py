"""
Chooses which aliens attack in which tank.

The client picks every wave at random from the tank's list, on every level of that tank, and loops forever if
a list has only one distinct entry - so every list must hold at least two.
"""
from __future__ import annotations

from random import Random

from .constants import ALIENS, BALROG, GUS, HARD_ALIENS, SYLVESTER, TANKS, WEAK_SYLVESTER


def balanced(random: Random, starting_tank: int) -> dict[int, list[str]]:
    """
    Two calm tanks (the starting tank, and the lowest other one so there is always somewhere easy to go) and two
    nasty ones.
    """
    rest = [tank for tank in TANKS if tank != starting_tank]
    calm = min(rest)
    nasty = random.sample([tank for tank in rest if tank != calm], 2)
    return {
        starting_tank: [WEAK_SYLVESTER, SYLVESTER, BALROG],
        calm: [SYLVESTER, BALROG, GUS],
        nasty[0]: [GUS, *HARD_ALIENS],
        nasty[1]: list(HARD_ALIENS),
    }


def chaos(random: Random) -> dict[int, list[str]]:
    """Any four aliens anywhere, each in at least two tanks."""
    slots = ALIENS * 2
    while True:
        random.shuffle(slots)
        result = {tank: list(dict.fromkeys(slots[tank - 1::4])) for tank in TANKS}
        if sum(map(len, result.values())) == len(slots):  # no tank drew the same alien twice
            break
    for names in result.values():
        while len(names) < 4:
            names.append(random.choice([alien for alien in ALIENS if alien not in names]))
    return result

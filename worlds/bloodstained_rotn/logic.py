"""Canonical extraction and AP adaptation of Bloodstained traversal logic.

The True Randomizer data describes traversal from a room entry to doors and
checks.  Scripted predicates implemented in True Randomizer's Python code are
adapted here as derived events so every consumer uses the same semantics.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping

from rule_builder.rules import Has, HasAny, Rule, True_

from .logic_data import DOORS, ITEM_TRANSLATIONS, ROOM_REQUIREMENTS, SHARD_ENEMIES, SHARD_TRANSLATIONS


@dataclasses.dataclass(frozen=True)
class LogicEdge:
    source: str
    target: str
    rule: Rule


@dataclasses.dataclass(frozen=True)
class LogicEvent:
    """A progression fact derived when its source region and rule are reachable."""

    name: str
    source: str
    rule: Rule


@dataclasses.dataclass(frozen=True)
class LogicModel:
    edges: tuple[LogicEdge, ...]
    events: tuple[LogicEvent, ...]
    region_rooms: dict[str, str]
    generated_checks: frozenset[str]
    start_region: str


HAS_HEIGHT = HasAny("Double Jump", "High Jump", "Invert", "Dimension Shift", "Reflector Ray")
HAS_FLIGHT = HasAny("High Jump", "Invert", "Dimension Shift")
HAS_WATER_MOVEMENT = HasAny("Invert", "Deep Sinker", "Aqua Stream")

DEN_PORTAL_OPEN = "Den Portal Open"
JOURNEY_AVAILABLE = "Journey Available"
VICTORY = "Victory"

_SCRIPTED_TRANSITION_EVENTS = {
    "TO_BIG_000_START": DEN_PORTAL_OPEN,
    "TO_JRN_000_START": JOURNEY_AVAILABLE,
}

# True Randomizer records the backer-room keys on the checks inside each
# locked room.  The keys actually unlock the doors, so attach each requirement
# to the outside-to-inside doorway instead.  Everything in the room then
# inherits the key requirement from ordinary region reachability.
_LOCKED_DOOR_RULES = {
    ("GDN_006_0_0_LEFT", "BKR_001_0_0_RIGHT"): Has("Warhorse's Key"),
    ("KNG_013_0_1_RIGHT", "BKR_002_0_0_LEFT"): Has("Millionaire's Key"),
    ("LIB_036_0_0_LEFT", "BKR_003_0_0_RIGHT"): Has("Celeste's Key"),
    ("JPN_011_0_2_LEFT", "BKR_004_0_0_RIGHT"): Has("Carpenter's Key"),
}

# True Randomizer treats this special chest as an ordinary check after replacing
# its contents, but the game normally hides it behind the effectively
# unattainable all-shards gimmick.  In Archipelago, unlock it with the successful
# Zangetsuto Gebel outcome instead.  That outcome is already represented by the
# Den Portal Open event, unlike merely reducing Gebel to the bad-ending state.
_SCRIPTED_CHECK_RULES = {
    "Treasurebox_VIL005_1": Has(DEN_PORTAL_OPEN),
    # These two vanilla stat pickups occupy the same high ledge above the
    # Arvantville drawbridge.  The extracted table incorrectly marks them as
    # reachable merely by entering the room.
    "Treasurebox_VIL008_1": HasAny("High Jump", "Invert"),
    "Treasurebox_VIL008_2": HasAny("High Jump", "Invert"),
}

# Conditions imposed by game scripts in addition to the extracted room-table
# requirement. IGA replaces Gebel only after Miriam uses Zangetsuto to destroy
# the moon during Gebel's fight, so merely reaching the shared boss room is not
# sufficient to make IGA's shard obtainable.
_ADDITIONAL_CHECK_RULES = {
    "N2013": Has("Zangetsuto"),
}


def build_logic_model(difficulty: str, extra_checks: Mapping[str, str] | None = None) -> LogicModel:
    """Extract True Randomizer's door graph and apply declared AP semantics."""

    if difficulty not in {"normal", "hard", "nightmare"}:
        raise ValueError(f"Unknown Bloodstained difficulty: {difficulty}")

    doors: dict[str, dict[str, list[str]]] = DOORS
    room_requirements = ROOM_REQUIREMENTS
    door_to_room = {
        door_name: room_name
        for room_name, room_doors in doors.items()
        for door_name in room_doors
    }
    for room_name, entries in room_requirements.items():
        for entry_name in entries:
            door_to_room.setdefault(entry_name, room_name)

    edges: list[LogicEdge] = []
    region_rooms = dict(door_to_room)
    generated_checks: set[str] = set()
    scripted_transitions_found: set[str] = set()

    for room_name, room_doors in doors.items():
        for door_name, destinations in room_doors.items():
            edges.extend(
                LogicEdge(
                    door_name,
                    destination,
                    _LOCKED_DOOR_RULES.get((door_name, destination), True_()),
                )
                for destination in destinations
            )

        if room_name not in room_requirements:
            for entry_name in room_doors:
                edges.extend(
                    LogicEdge(entry_name, exit_name, True_())
                    for exit_name in room_doors
                    if exit_name != entry_name
                )
            continue

        for entry_name, checks in room_requirements[room_name].items():
            for check_name, requirement in checks.items():
                if not _check_applies_to_difficulty(check_name, difficulty):
                    continue

                rule = requirement_rule(requirement)
                if check_name in _SCRIPTED_CHECK_RULES:
                    rule = _SCRIPTED_CHECK_RULES[check_name]
                if check_name in _ADDITIONAL_CHECK_RULES:
                    rule &= _ADDITIONAL_CHECK_RULES[check_name]
                if check_name in door_to_room:
                    edges.append(LogicEdge(entry_name, check_name, rule))
                    continue

                if check_name.startswith("TO_"):
                    target = check_name[3:]
                    if target not in door_to_room:
                        raise ValueError(f"Transition {check_name} targets unknown door {target}")
                    if check_name in _SCRIPTED_TRANSITION_EVENTS:
                        scripted_transitions_found.add(check_name)
                    edges.append(LogicEdge(entry_name, target, _scripted_transition_rule(check_name, rule)))
                    continue

                check_region = check_region_name(check_name)
                edges.append(LogicEdge(entry_name, check_region, rule))
                generated_checks.add(check_region)
                region_rooms.setdefault(check_region, "" if is_enemy_check(check_name) else room_name)

    for check_region, room_name in (extra_checks or {}).items():
        if check_region in generated_checks:
            region_rooms[check_region] = room_name
            continue
        entries = room_requirements[room_name] if room_name in room_requirements else doors[room_name]
        edges.extend(LogicEdge(entry_name, check_region, True_()) for entry_name in entries)
        generated_checks.add(check_region)
        region_rooms[check_region] = room_name

    missing_scripted_transitions = set(_SCRIPTED_TRANSITION_EVENTS) - scripted_transitions_found
    if missing_scripted_transitions:
        raise ValueError(f"Scripted transitions are absent from extracted logic: {sorted(missing_scripted_transitions)}")

    events = (
        LogicEvent(DEN_PORTAL_OPEN, check_region_name("N1012"), Has("Zangetsuto")),
        LogicEvent(JOURNEY_AVAILABLE, "BIG_000_START", True_()),
        LogicEvent(VICTORY, check_region_name("N1013_Bael"), True_()),
    )
    region_rooms["SIP_000_START"] = "m01SIP_000"
    reachable_regions = _topologically_reachable_regions(edges, "SIP_000_START")
    edges = [edge for edge in edges if edge.source in reachable_regions]
    generated_checks.intersection_update(reachable_regions)
    region_rooms = {
        region_name: room_name
        for region_name, room_name in region_rooms.items()
        if region_name in reachable_regions
    }
    return LogicModel(
        edges=tuple(edges),
        events=events,
        region_rooms=region_rooms,
        generated_checks=frozenset(generated_checks),
        start_region="SIP_000_START",
    )


def _topologically_reachable_regions(edges: list[LogicEdge], start_region: str) -> set[str]:
    """Discard alternate-character and stale door components with no path from Miriam's start."""

    destinations: dict[str, list[str]] = {}
    for edge in edges:
        destinations.setdefault(edge.source, []).append(edge.target)

    reachable = {start_region}
    pending = [start_region]
    while pending:
        source = pending.pop()
        for target in destinations.get(source, ()):
            if target not in reachable:
                reachable.add(target)
                pending.append(target)
    return reachable


def _scripted_transition_rule(check_name: str, extracted_rule: Rule) -> Rule:
    """Adapt True Randomizer callbacks that cannot be represented in its JSON."""

    if check_name in _SCRIPTED_TRANSITION_EVENTS:
        return Has(_SCRIPTED_TRANSITION_EVENTS[check_name])
    return extracted_rule


def _check_applies_to_difficulty(check_name: str, difficulty: str) -> bool:
    if check_name.endswith("_Hard"):
        return difficulty in {"hard", "nightmare"}
    if check_name.endswith("_Normal"):
        return difficulty == "normal"
    return True


def is_enemy_check(check_name: str) -> bool:
    base_name = check_name.split("_", 1)[0]
    return base_name in SHARD_ENEMIES


def check_region_name(check_name: str) -> str:
    if is_enemy_check(check_name):
        return f"check:{check_name.split('_', 1)[0]}_Shard"
    return f"check:{check_name}"


def location_check_region(native_name: str, *, enemy: bool) -> str:
    if enemy:
        return f"check:{native_name}"
    base_name = native_name.rsplit(".", 1)[0] if "." in native_name else native_name
    return f"check:{base_name}"


def requirement_rule(requirement: list[str | list[str]]) -> Rule:
    if not requirement:
        return True_()
    options = [
        _all_requirements(option) if isinstance(option, list) else requirement_atom(option)
        for option in requirement
    ]
    if len(options) == 1:
        return options[0]
    result = options[0]
    for option in options[1:]:
        result = result | option
    return result


def _all_requirements(requirements: list[str]) -> Rule:
    if not requirements:
        return True_()
    result = requirement_atom(requirements[0])
    for requirement in requirements[1:]:
        result = result & requirement_atom(requirement)
    return result


def requirement_atom(requirement: str) -> Rule:
    macros = {
        "Height": HAS_HEIGHT,
        "Flight": HAS_FLIGHT,
        "WaterM": HAS_WATER_MOVEMENT,
    }
    if requirement in macros:
        return macros[requirement]
    return Has(ITEM_TRANSLATIONS.get(requirement, SHARD_TRANSLATIONS.get(requirement, requirement)))

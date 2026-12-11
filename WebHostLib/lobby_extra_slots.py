"""Lobby settings that add a slot of their own when the lobby generates: No logic and SlotLock.

- No logic adds a slot of the bundled No Logic world (worlds/noLogic), which removes the access rules of every
  world, so items can be anywhere.
- SlotLock adds a slot of the SlotLock world (worlds/slotlock), which locks every player's slot behind an unlock
  item. A few random slots start unlocked; the host runs the SlotLock client during the game.

The settings live in the lobby's meta under "extra_slots". The slots are added as YAMLs to every way a lobby
generates: on the website, in the sandbox and in the downloaded package.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

import yaml

NO_LOGIC_GAME = "No Logic"
SLOTLOCK_GAME = "SlotLock"
DEFAULTS: dict[str, Any] = {"no_logic": False, "slotlock": False, "slotlock_unlocked": 1, "slotlock_copies": 1}
MAX_UNLOCKED = 100
MAX_COPIES = 10


def _number(value: Any, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(int(value), high))
    except (TypeError, ValueError):
        return default


def settings(meta: Mapping[str, Any]) -> dict[str, Any]:
    """The lobby's extra slot settings, with defaults filled in."""
    raw = meta.get("extra_slots") or {}
    if not isinstance(raw, Mapping):
        raw = {}
    return {
        "no_logic": bool(raw.get("no_logic")),
        "slotlock": bool(raw.get("slotlock")),
        "slotlock_unlocked": _number(raw.get("slotlock_unlocked"), 1, MAX_UNLOCKED, 1),
        "slotlock_copies": _number(raw.get("slotlock_copies"), 1, MAX_COPIES, 1),
    }


def update(current: Mapping[str, Any], data: Mapping[str, Any]) -> dict[str, Any]:
    """current with the settings in data (a request) changed. Raises ValueError for a wrong value."""
    result = dict(current)
    for key in ("no_logic", "slotlock"):
        if key in data:
            if not isinstance(data[key], bool):
                raise ValueError(f"{key} must be true or false")
            result[key] = data[key]
    for key, high in (("slotlock_unlocked", MAX_UNLOCKED), ("slotlock_copies", MAX_COPIES)):
        if key in data:
            try:
                value = int(data[key])
            except (TypeError, ValueError):
                raise ValueError(f"{key} must be a number")
            if not 1 <= value <= high:
                raise ValueError(f"{key} must be between 1 and {high}")
            result[key] = value
    return result


def from_form(form: Mapping[str, Any]) -> dict[str, Any]:
    """The settings from the lobby creation form."""
    return settings({"extra_slots": {
        "no_logic": bool(form.get("no_logic")),
        "slotlock": bool(form.get("slotlock")),
        "slotlock_unlocked": form.get("slotlock_unlocked"),
        "slotlock_copies": form.get("slotlock_copies"),
    }})


def describe(current: Mapping[str, Any]) -> list[str]:
    """Short labels for the lobby page, e.g. ["No logic", "SlotLock (1 slot open at the start)"]."""
    labels = []
    if current.get("no_logic"):
        labels.append("No logic")
    if current.get("slotlock"):
        unlocked = current.get("slotlock_unlocked", 1)
        labels.append(f"SlotLock ({unlocked} slot{'' if unlocked == 1 else 's'} open at the start)")
    return labels


def _unique_name(base: str, taken: set[str]) -> str:
    name, number = base, 1
    while name.lower() in taken:
        number += 1
        name = f"{base}{number}"
    taken.add(name.lower())
    return name


def slot_yamls(meta: Mapping[str, Any], player_names: Iterable[str], slot_count: int) -> list[tuple[str, str]]:
    """The YAMLs of the slots these settings add, as (file name, YAML text). player_names are the names in the
    lobby's YAMLs, which the added slots must not take; slot_count is how many slots those YAMLs have."""
    current = settings(meta)
    taken = {str(name).lower() for name in player_names if name}
    result: list[tuple[str, str]] = []
    no_logic_name = None
    if current["no_logic"]:
        no_logic_name = _unique_name("NoLogic", taken)
        result.append((f"{no_logic_name}.yaml", yaml.safe_dump({
            "name": no_logic_name,
            "game": NO_LOGIC_GAME,
            "description": "Added by the lobby's No logic setting",
            NO_LOGIC_GAME: {},
        }, sort_keys=False)))
    if current["slotlock"]:
        slotlock_name = _unique_name("SlotLock", taken)
        result.append((f"{slotlock_name}.yaml", yaml.safe_dump({
            "name": slotlock_name,
            "game": SLOTLOCK_GAME,
            "description": "Added by the lobby's SlotLock setting",
            SLOTLOCK_GAME: {
                # Lock every slot except the ones listed (the No Logic slot has nothing to play)
                "slots_whitelist": False,
                "slots_to_lock": [no_logic_name] if no_logic_name else [],
                # SlotLock refuses to start more slots unlocked than it locks
                "random_unlocked_slots": max(1, min(current["slotlock_unlocked"], max(1, slot_count))),
                "unlock_item_copies": current["slotlock_copies"],
            },
        }, sort_keys=False)))
    return result

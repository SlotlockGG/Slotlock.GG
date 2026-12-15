from __future__ import annotations

from typing import Any

import yaml


def _free_name(wanted: str, taken: set[str]) -> str:
    name, number = wanted, 2
    while name.casefold() in taken:
        name = f"{wanted}{number}"
        number += 1
    taken.add(name.casefold())
    return name


def slot_yamls(settings: dict[str, Any], player_names: list[str]) -> dict[str, bytes]:
    extra = settings["extra"]
    taken = {name.casefold() for name in player_names}
    result: dict[str, bytes] = {}
    no_logic_name = None
    if extra["no_logic"]:
        no_logic_name = _free_name("NoLogic", taken)
        result["extra_no_logic.yaml"] = yaml.safe_dump(
            {"name": no_logic_name, "game": "No Logic", "No Logic": {}}, sort_keys=False).encode()
    if extra["slotlock"]:
        name = _free_name("SlotLock", taken)
        unlocked_at_start = min(extra["slotlock_unlocked"], max(len(player_names), 1))
        options = {
            "slots_to_lock": [no_logic_name] if no_logic_name else [],
            "slots_whitelist": False,
            "random_unlocked_slots": unlocked_at_start,
            "unlock_item_copies": extra["slotlock_copies"],
        }
        result["extra_slotlock.yaml"] = yaml.safe_dump(
            {"name": name, "game": "SlotLock", "SlotLock": options}, sort_keys=False).encode()
    return result


def labels(settings: dict[str, Any]) -> list[str]:
    extra = settings["extra"]
    result = []
    if extra["no_logic"]:
        result.append("No Logic slot")
    if extra["slotlock"]:
        result.append(f"SlotLock ({extra['slotlock_unlocked']} unlocked at the start)")
    return result

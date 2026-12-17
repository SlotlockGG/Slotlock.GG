from __future__ import annotations

import copy
import json
from typing import Any

PLANDO_KINDS = ("bosses", "items", "connections", "texts")
RELEASE_MODES = ("disabled", "enabled", "auto", "auto-enabled", "goal")
REMAINING_MODES = ("disabled", "enabled", "goal")
COUNTDOWN_MODES = ("disabled", "enabled", "auto")
HINT_MODES = ("default", "own", "all")
CUSTOM_WORLDS = (
    "off",
    "host",
    "approval",
    "open",
)

DEFAULTS: dict[str, Any] = {
    "max_players": 0,
    "max_entries": 3,
    "idle_hours": 6,
    "custom_worlds": "open",
    "after_dark": False,
    "nsfw": False,
    "server": {
        "hint_cost": 5,
        "release_mode": "enabled",
        "collect_mode": "disabled",
        "remaining_mode": "goal",
        "countdown_mode": "auto",
        "hint_mode": "default",
        "release_threshold": 0,
        "item_cheat": True,
        "server_password": "",
    },
    "generator": {
        "spoiler": 0,
        "race": False,
        "progression_equalization": 0,
        "plando": list(PLANDO_KINDS),
    },
    "extra": {
        "no_logic": False,
        "slotlock": False,
        "slotlock_unlocked": 1,
        "slotlock_copies": 1,
    },
    "meta_yaml": "",
}

MAX_META_YAML = 20_000


class SettingsError(ValueError):
    pass


def defaults() -> dict[str, Any]:
    return copy.deepcopy(DEFAULTS)


def load(text: str | None) -> dict[str, Any]:
    try:
        stored = json.loads(text or "{}")
    except ValueError:
        stored = {}
    try:
        return clean(stored if isinstance(stored, dict) else {})
    except SettingsError:
        return defaults()


def dump(settings: dict[str, Any]) -> str:
    return json.dumps(settings, sort_keys=True)


def clean(changes: dict[str, Any], base: dict[str, Any] | None = None) -> dict[str, Any]:
    result = copy.deepcopy(base) if base is not None else defaults()
    problems: list[str] = []

    def number(value: Any, name: str, low: int, high: int) -> int | None:
        if isinstance(value, bool):
            value = int(value)
        try:
            number_value = int(value)
        except (TypeError, ValueError):
            problems.append(f"{name} must be a whole number.")
            return None
        if not low <= number_value <= high:
            problems.append(f"{name} must be between {low} and {high}.")
            return None
        return number_value

    def flag(value: Any) -> bool:
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    def choice(value: Any, name: str, options: tuple[str, ...]) -> str | None:
        if value not in options:
            problems.append(f"{name} must be one of: {', '.join(options)}.")
            return None
        return value

    def apply(target: dict, key: str, value: Any) -> None:
        if value is not None:
            target[key] = value

    for key, value in changes.items():
        if key == "max_players":
            apply(result, key, number(value, "Maximum players", 0, 1000))
        elif key == "max_entries":
            apply(result, key, number(value, "YAMLs per player", 1, 25))
        elif key == "idle_hours":
            apply(result, key, number(value, "Idle time", 1, 24 * 28))
        elif key == "custom_worlds":
            apply(result, key, choice(value, "Custom APWorlds", CUSTOM_WORLDS))
        elif key in ("after_dark", "nsfw"):
            result[key] = flag(value)
        elif key == "meta_yaml":
            text = str(value or "")
            if len(text) > MAX_META_YAML:
                problems.append("The meta.yaml is too long.")
            else:
                result[key] = text
        elif key == "server" and isinstance(value, dict):
            server = result["server"]
            for option, option_value in value.items():
                if option == "hint_cost":
                    apply(server, option, number(option_value, "Hint cost", 0, 100))
                elif option == "release_threshold":
                    apply(server, option, number(option_value, "Release threshold", 0, 100))
                elif option in ("release_mode", "collect_mode"):
                    apply(server, option, choice(option_value, option.replace("_", " ").capitalize(), RELEASE_MODES))
                elif option == "remaining_mode":
                    apply(server, option, choice(option_value, "Remaining mode", REMAINING_MODES))
                elif option == "countdown_mode":
                    apply(server, option, choice(option_value, "Countdown mode", COUNTDOWN_MODES))
                elif option == "hint_mode":
                    apply(server, option, choice(option_value, "Hint mode", HINT_MODES))
                elif option == "item_cheat":
                    server[option] = flag(option_value)
                elif option == "server_password":
                    password = str(option_value or "")
                    if len(password) > 64:
                        problems.append("The server password is too long.")
                    else:
                        server[option] = password
        elif key == "generator" and isinstance(value, dict):
            generator = result["generator"]
            for option, option_value in value.items():
                if option == "spoiler":
                    apply(generator, option, number(option_value, "Spoiler", 0, 3))
                elif option == "progression_equalization":
                    apply(generator, option, number(option_value, "Progression equalization", 0, 100))
                elif option == "race":
                    generator[option] = flag(option_value)
                elif option == "plando":
                    kinds = option_value if isinstance(option_value, (list, tuple, set)) else []
                    generator[option] = [kind for kind in PLANDO_KINDS if kind in kinds]
        elif key == "extra" and isinstance(value, dict):
            extra = result["extra"]
            for option, option_value in value.items():
                if option in ("no_logic", "slotlock"):
                    extra[option] = flag(option_value)
                elif option == "slotlock_unlocked":
                    apply(extra, option, number(option_value, "Slots unlocked at the start", 1, 100))
                elif option == "slotlock_copies":
                    apply(extra, option, number(option_value, "Copies of each unlock", 1, 10))

    if result["nsfw"] and not result["after_dark"]:
        result["nsfw"] = False
    if result["generator"]["race"]:
        result["generator"]["spoiler"] = 0
        result["server"]["item_cheat"] = False
        result["server"]["remaining_mode"] = "disabled"
    if problems:
        raise SettingsError(" ".join(problems))
    return result


def generation_meta(settings: dict[str, Any]) -> dict[str, Any]:
    from ..generate import get_meta
    server = settings["server"]
    generator = settings["generator"]
    form: dict[str, Any] = {f"plando_{kind}": kind in generator["plando"] for kind in PLANDO_KINDS}
    form.update({
        "hint_cost": server["hint_cost"],
        "release_mode": server["release_mode"],
        "remaining_mode": server["remaining_mode"],
        "collect_mode": server["collect_mode"],
        "release_threshold": server["release_threshold"],
        "countdown_mode": server["countdown_mode"],
        "hint_mode": server["hint_mode"],
        "item_cheat": int(server["item_cheat"]),
        "server_password": server["server_password"],
        "spoiler": generator["spoiler"],
        "progression_equalization": generator["progression_equalization"],
    })
    return get_meta(form, race=generator["race"])


def summary(settings: dict[str, Any]) -> list[str]:
    labels = []
    if settings["generator"]["race"]:
        labels.append("Race")
    labels.append({"off": "Website games only", "host": "Host's APWorlds", "approval": "APWorlds with approval",
                   "open": "Custom APWorlds"}[settings["custom_worlds"]])
    if settings["extra"]["slotlock"]:
        labels.append("SlotLock")
    if settings["extra"]["no_logic"]:
        labels.append("No Logic")
    if settings["nsfw"]:
        labels.append("NSFW allowed")
    elif settings["after_dark"]:
        labels.append("After Dark allowed")
    return labels

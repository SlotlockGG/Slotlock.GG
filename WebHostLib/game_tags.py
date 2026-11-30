"""Content tags on games (After Dark = PEGI 18, NSFW) and the lobby settings that allow them."""
from __future__ import annotations

import json
from typing import Iterable

import yaml

from .models import GameTag, Lobby

AFTER_DARK = "After Dark"
NSFW = "NSFW"


def all_tags() -> dict[str, dict[str, bool]]:
    return {tag.game: {"after_dark": tag.after_dark, "nsfw": tag.nsfw}
            for tag in GameTag.select() if tag.after_dark or tag.nsfw}


def tag_labels(tags: dict[str, bool] | None) -> list[str]:
    if not tags:
        return []
    return [label for key, label in (("after_dark", AFTER_DARK), ("nsfw", NSFW)) if tags.get(key)]


def lobby_allows(lobby: Lobby) -> tuple[bool, bool]:
    """(After Dark games allowed, NSFW games allowed); NSFW needs After Dark."""
    try:
        meta = json.loads(lobby.meta or "{}")
    except ValueError:
        meta = {}
    after_dark = bool(meta.get("allow_after_dark"))
    return after_dark, after_dark and bool(meta.get("allow_nsfw"))


def yaml_games(content: bytes | str) -> set[str]:
    """Every game a YAML can roll: a plain game, or each game with a non-zero weight."""
    games: set[str] = set()
    try:
        documents = list(yaml.safe_load_all(content))
    except yaml.YAMLError:
        return games
    for document in documents:
        if not isinstance(document, dict):
            continue
        game = document.get("game")
        if isinstance(game, str):
            games.add(game.strip())
        elif isinstance(game, dict):
            for name, weight in game.items():
                try:
                    if float(weight) > 0:
                        games.add(str(name).strip())
                except (TypeError, ValueError):
                    games.add(str(name).strip())
    return games


def blocked_games(lobby: Lobby, games: Iterable[str], allows: tuple[bool, bool] | None = None) -> list[str]:
    """Messages for the games this lobby's content settings (or the given ones) don't allow."""
    allow_after_dark, allow_nsfw = allows if allows is not None else lobby_allows(lobby)
    tags = all_tags()
    problems = []
    for game in sorted(set(games)):
        tag = tags.get(game)
        if not tag:
            continue
        if tag["nsfw"] and not allow_nsfw:
            problems.append(f"{game} is tagged NSFW, and this lobby doesn't allow NSFW games.")
        elif tag["after_dark"] and not allow_after_dark:
            problems.append(f"{game} is tagged After Dark (PEGI 18), and this lobby doesn't allow After Dark games.")
    return problems


def _from_json_or_empty(text: str | None) -> dict:
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _register_filters() -> None:
    from . import app
    app.jinja_env.filters["from_json_or_empty"] = _from_json_or_empty


_register_filters()

"""Content tags on games (After Dark = PEGI 18, NSFW), set by admins on /admin/games."""
from __future__ import annotations

from .models import GameTag

AFTER_DARK = "After Dark"
NSFW = "NSFW"


def all_tags() -> dict[str, dict[str, bool]]:
    return {tag.game: {"after_dark": tag.after_dark, "nsfw": tag.nsfw}
            for tag in GameTag.select() if tag.after_dark or tag.nsfw}

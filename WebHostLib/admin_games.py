"""Admin page for tagging games After Dark (PEGI 18) or NSFW."""
from __future__ import annotations

from flask import flash, redirect, render_template, request, url_for

from Utils import utcnow
from . import app, cache
from .apworld_tests import _csrf_token, admin_required, current_admin
from .models import GameTag


def _site_games() -> list[str]:
    from worlds.AutoWorld import AutoWorldRegister
    return sorted((name for name, world in AutoWorldRegister.world_types.items()
                   if name != "Archipelago" and not getattr(world, "hidden", False)), key=str.lower)


@app.route("/admin/games", methods=["GET", "POST"])
@admin_required
def admin_games():
    games = _site_games()
    if request.method == "POST":
        after_dark = set(request.form.getlist("after_dark"))
        nsfw = set(request.form.getlist("nsfw"))
        admin = current_admin().discord_name
        changed = 0
        for game in games:
            wanted = (game in after_dark, game in nsfw)
            tag = GameTag.get(game=game)
            current = (tag.after_dark, tag.nsfw) if tag else (False, False)
            if wanted == current:
                continue
            changed += 1
            if tag is None:
                GameTag(game=game, after_dark=wanted[0], nsfw=wanted[1], updated_by=admin)
            else:
                tag.set(after_dark=wanted[0], nsfw=wanted[1], updated_by=admin, updated_at=utcnow())
        if changed:
            cache.clear()  # the supported games page is cached
        flash(f"Saved {changed} change{'s' if changed != 1 else ''}." if changed else "Nothing changed.")
        return redirect(url_for("admin_games"))
    tags = {tag.game: tag for tag in GameTag.select()}
    return render_template("adminGames.html", games=games, tags=tags, admin=current_admin(), csrf=_csrf_token())

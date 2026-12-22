from __future__ import annotations

from typing import Any
from uuid import UUID

import yaml
from flask import abort, flash, redirect, render_template, url_for
from flask import session

from . import api, service, settings as lobby_settings
from .service import LobbyError
from .. import app
from ..models import GameLobby


@app.route("/lobbies")
def lobby_list() -> str:
    return render_template("lobbies/list.html", lobbies=api.list_lobbies())


@app.route("/lobby/new")
def lobby_new() -> str:
    return render_template("lobbies/create.html", defaults=lobby_settings.defaults(),
                           release_modes=lobby_settings.RELEASE_MODES,
                           remaining_modes=lobby_settings.REMAINING_MODES,
                           countdown_modes=lobby_settings.COUNTDOWN_MODES,
                           hint_modes=lobby_settings.HINT_MODES,
                           plando_kinds=lobby_settings.PLANDO_KINDS)


@app.route("/lobby/<suuid:lobby_id>")
def lobby_page(lobby_id: UUID) -> str:
    lobby = GameLobby.get(id=lobby_id)
    if lobby is None:
        abort(404)
    service.expire_if_idle(lobby)
    snapshot = api.snapshot(lobby)
    lobby = GameLobby[lobby_id]  # the snapshot may have had to start over
    return render_template("lobbies/lobby.html", lobby=lobby, snapshot=snapshot,
                           games=_website_games(),
                           live_port=app.config.get("LOBBY_LIVE_PORT"),
                           release_modes=lobby_settings.RELEASE_MODES,
                           remaining_modes=lobby_settings.REMAINING_MODES,
                           countdown_modes=lobby_settings.COUNTDOWN_MODES,
                           hint_modes=lobby_settings.HINT_MODES,
                           plando_kinds=lobby_settings.PLANDO_KINDS)


def _website_games() -> list[str]:
    from worlds.AutoWorld import AutoWorldRegister
    hidden = set(app.config.get("HIDDEN_WEBWORLDS", []))
    return sorted((name for name, world in AutoWorldRegister.world_types.items()
                   if not world.hidden and world.web.options_page is not False and name not in hidden),
                  key=str.casefold)


def save_built_yaml(lobby_key: str, player_name: str, formatted_options: dict[str, Any]) -> Any:
    try:
        lobby_id = app.url_map.converters["suuid"](app.url_map).to_python(lobby_key)
    except Exception:
        abort(400)
    lobby = GameLobby.get(id=lobby_id)
    if lobby is None:
        abort(404)
    lobby_url = url_for("lobby_page", lobby_id=lobby.id)
    member = service.member_of(lobby, session["_id"])
    if member is None:
        flash("Join the lobby before saving a YAML to it.")
        return redirect(lobby_url)
    content = yaml.dump(formatted_options, sort_keys=False, allow_unicode=True).encode("utf-8")
    try:
        service.add_yaml(lobby, member, f"{player_name}.yaml", content, source="builder")
    except LobbyError as error:
        flash(f"Your YAML wasn't added: {error.message}")
    return redirect(lobby_url)

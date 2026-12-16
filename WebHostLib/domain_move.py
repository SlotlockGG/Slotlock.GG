"""Moving a player's rooms, games and lobbies from the old domain to the new one.

Everything a player owns hangs off the session id in their cookie, and cookies don't cross domains. The old domain
hands the session id to the new one in a short-lived signed token; the new domain adopts it and keeps anything the
player already made there.
"""
from __future__ import annotations

from urllib.parse import urlencode
from uuid import UUID

from flask import abort, flash, redirect, request, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pony.orm import commit, count, select

from . import app, cache
from .models import ApworldSubmission, GameLobby, Generation, LobbyMember, Room, Seed

TOKEN_SECONDS = 300


def _bare(host: str) -> str:
    host = host.split(":", 1)[0].lower()
    return host[4:] if host.startswith("www.") else host


def new_host() -> str:
    return app.config["HOST_ADDRESS"]


def old_host() -> str:
    return app.config["LEGACY_HOST_ADDRESS"]


def enabled() -> bool:
    return bool(old_host() and new_host() and _bare(old_host()) != _bare(new_host()))


def on_old_domain() -> bool:
    return enabled() and _bare(request.host) == _bare(old_host())


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="slotlock-domain-move")


@app.context_processor
def _domain_move_helpers():
    # Pages are cached for every visitor whichever domain they came in on, so the page itself checks which
    # domain it is on (see pageWrapper.html); only the site-wide settings go into the HTML.
    return {"domain_move": {"enabled": enabled(), "new_host": new_host(), "old_host": _bare(old_host())}}


@app.route("/move-domain")
def move_domain():
    """Start a move. On the old domain this hands the session over; on the new one it fetches it from the old."""
    if not enabled():
        abort(404)
    if on_old_domain():
        token = _serializer().dumps(str(session["_id"]))
        return redirect(f"https://{new_host()}{url_for('move_domain_in')}?{urlencode({'token': token})}")
    return redirect(f"https://{old_host()}{url_for('move_domain')}")


@app.route("/move-domain/in")
def move_domain_in():
    if not enabled() or on_old_domain():
        abort(404)
    token = request.args.get("token", "")
    try:
        old_id = UUID(_serializer().loads(token, max_age=TOKEN_SECONDS), version=4)
    except (BadSignature, ValueError):
        flash("That move link has expired. Press the button on the old site again.")
        return _clean_redirect()
    if not cache.add(f"domain-move:{token}", True, timeout=TOKEN_SECONDS * 2):
        return _clean_redirect()  # already used: a reload or the back button
    current = session["_id"]
    if current != old_id:
        merge_sessions(from_id=current, into_id=old_id)
        session["_id"] = old_id
    rooms = count(r for r in Room if r.owner == old_id)
    seeds = count(s for s in Seed if s.owner == old_id)
    lobbies = count(m for m in LobbyMember if m.session_id == old_id and not m.banned)
    flash(f"Moved to {new_host()}: {rooms} room{'s' * (rooms != 1)}, {seeds} game{'s' * (seeds != 1)} and "
          f"{lobbies} lobb{'ies' if lobbies != 1 else 'y'} are here now.")
    return _clean_redirect()


def _clean_redirect():
    response = redirect(url_for("user_content"))
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def merge_sessions(from_id: UUID, into_id: UUID) -> None:
    """Give everything owned by from_id to into_id."""
    for room in select(r for r in Room if r.owner == from_id):
        room.owner = into_id
    for seed in select(s for s in Seed if s.owner == from_id):
        seed.owner = into_id
    for generation in select(g for g in Generation if g.owner == from_id):
        generation.owner = into_id
    for submission in select(s for s in ApworldSubmission if s.owner == from_id):
        submission.owner = into_id
    for lobby in select(lobby for lobby in GameLobby if lobby.host == from_id):
        lobby.host = into_id
    for member in select(m for m in LobbyMember if m.session_id == from_id):
        if not LobbyMember.get(lobby=member.lobby, session_id=into_id):
            member.session_id = into_id
    commit()

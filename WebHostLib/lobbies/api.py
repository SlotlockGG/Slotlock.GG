from __future__ import annotations

import functools
import io
import json
import zipfile
from datetime import timedelta
from typing import Any, Callable
from uuid import UUID

from flask import Response, abort, jsonify, request, send_file, session
from pony.orm import commit

from Utils import utcnow
from . import extra_slots, generation, live, readiness, service, settings as lobby_settings
from .service import LobbyError
from .. import app, limiter
from ..models import GameLobby, LobbyEntry, LobbyMember, LobbyWorldFile

UNLOCKED_KEY = "lobbies_unlocked"


def session_id() -> UUID:
    return session["_id"]


def unlocked(lobby: GameLobby) -> bool:
    return str(lobby.id) in session.get(UNLOCKED_KEY, [])


def remember_unlocked(lobby: GameLobby) -> None:
    known = [key for key in session.get(UNLOCKED_KEY, []) if key != str(lobby.id)]
    session[UNLOCKED_KEY] = (known + [str(lobby.id)])[-20:]


def get_lobby(lobby_id: UUID) -> GameLobby:
    lobby = GameLobby.get(id=lobby_id)
    if lobby is None:
        abort(404)
    service.expire_if_idle(lobby)
    return lobby


def action(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if request.headers.get("X-Lobby") != "1":
            return jsonify(error="Missing X-Lobby header."), 400
        try:
            result = view(*args, **kwargs)
        except LobbyError as error:
            return jsonify(error=error.message), error.status
        if isinstance(result, GameLobby):
            return jsonify(snapshot(result))
        return result
    return wrapper


def body() -> dict[str, Any]:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else request.form.to_dict()


def flag(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def require_member(lobby: GameLobby) -> LobbyMember:
    member = service.member_of(lobby, session_id())
    if member is None:
        raise LobbyError("Join the lobby first.", 403)
    return member


def require_view(lobby: GameLobby) -> None:
    if not service.can_view(lobby, session_id(), unlocked(lobby)):
        raise LobbyError("This lobby has a password.", 403)


def _time(value: Any) -> str:
    return value.isoformat() + "Z"


def snapshot(lobby: GameLobby) -> dict[str, Any]:
    sid = session_id()
    me = service.member_of(lobby, sid)
    host = service.is_host(lobby, sid)
    settings = service.settings_of(lobby)
    base = {
        "id": app.jinja_env.filters["suuid"](lobby.id),
        "title": lobby.title,
        "state": lobby.state,
        "revision": lobby.revision,
        "has_password": bool(lobby.password_hash),
        "listed": lobby.listed,
        "created_at": _time(lobby.created_at),
        "me": {"member_id": me.id, "name": me.name, "ready": me.ready, "is_host": host} if me else None,
        "banned": bool(LobbyMember.get(lobby=lobby, session_id=sid, banned=True)),
        "live": live.running(),
    }
    if not service.can_view(lobby, sid, unlocked(lobby)):
        return {**base, "locked_out": True}

    if me is not None and utcnow() - me.seen_at > timedelta(minutes=1):
        me.seen_at = utcnow()
        commit()

    online = live.online_members(lobby.id)
    report = readiness.report(lobby)
    member_reports = {item["id"]: item for item in report["members"]}
    entry_reports = {entry["id"]: entry for item in report["members"] for entry in item["entries"]}
    members = []
    for member in sorted((m for m in lobby.members if not m.banned), key=lambda m: m.id):
        members.append({
            "id": member.id,
            "name": member.name,
            "ready": member.ready,
            "is_host": member.session_id == lobby.host,
            "online": member.id in online or (not live.running() and utcnow() - member.seen_at < timedelta(minutes=2)),
            "status": member_reports.get(member.id, {}).get("status", "no-yaml"),
            "mine": member == me,
        })
    entries = []
    for entry in sorted(lobby.entries, key=lambda e: e.id):
        check = entry.check
        problems = entry_reports.get(entry.id, {"blockers": [], "warnings": [], "missing_games": []})
        entries.append({
            "id": entry.id,
            "member_id": entry.member.id,
            "slot_name": entry.slot_name,
            "games": json.loads(entry.games),
            "filename": entry.filename,
            "source": entry.source,
            "updated_at": _time(entry.updated_at),
            "mine": entry.member == me,
            "check": {"state": check.state, "message": check.message, "attempts": check.attempts}
            if check else None,
            "blockers": problems["blockers"],
            "warnings": problems["warnings"],
            "missing_games": problems.get("missing_games", []),
        })
    worlds = []
    for world in sorted(lobby.world_files, key=lambda w: w.id):
        if world.status == "rejected":
            continue
        worlds.append({
            "id": world.id,
            "game": world.game,
            "version": world.version,
            "filename": world.filename,
            "size": world.size,
            "for_everyone": world.for_everyone,
            "status": world.status,
            "member_id": world.member.id,
            "mine": world.member == me,
            "on_website": service.site_has_game(world.game),
        })
    chat = [{
        "id": message.id,
        "member_id": message.member.id if message.member else None,
        "author": message.author,
        "body": message.body,
        "deleted": message.deleted,
        "system": message.member is None and message.author == "Lobby",
        "created_at": _time(message.created_at),
    } for message in service.recent_chat(lobby)]

    visible_settings = json.loads(lobby_settings.dump(settings))
    if not host:
        visible_settings["server"]["server_password"] = bool(settings["server"]["server_password"])
    return {
        **base,
        "locked_out": False,
        "settings": visible_settings,
        "labels": lobby_settings.summary(settings),
        "extra_slots": extra_slots.labels(settings),
        "members": members,
        "entries": entries,
        "worlds": worlds,
        "chat": chat,
        "readiness": {key: report[key] for key in
                      ("can_generate", "blockers", "warnings", "players", "ready", "entries", "checks")},
        "generation": {
            "error": (lobby.generation_error or "").split("\n\n", 1)[0] or None,
            "has_log": bool(lobby.generation_error and "\n\n" in lobby.generation_error),
            "queued": lobby.state == service.GENERATING,
            "room": f"/room/{app.jinja_env.filters['suuid'](lobby.room.id)}" if lobby.room else None,
            "seed": f"/seed/{app.jinja_env.filters['suuid'](lobby.seed.id)}" if lobby.seed else None,
        },
    }


@app.route("/api/lobbies")
def api_lobby_list() -> Response:
    return jsonify(lobbies=list_lobbies())


def list_lobbies() -> list[dict[str, Any]]:
    from pony.orm import select
    lobbies = select(l for l in GameLobby if l.listed and l.state in service.ACTIVE)[:]
    result = []
    for lobby in lobbies:
        if service.expire_if_idle(lobby):
            continue
        settings = service.settings_of(lobby)
        players = [m for m in lobby.members if not m.banned]
        games = sorted({game for entry in lobby.entries for game in json.loads(entry.games)})
        result.append({
            "id": app.jinja_env.filters["suuid"](lobby.id),
            "title": lobby.title,
            "state": lobby.state,
            "players": len(players),
            "max_players": settings["max_players"],
            "ready": sum(1 for m in players if m.ready and m.entries),
            "with_yamls": sum(1 for m in players if m.entries),
            "entries": len(lobby.entries),
            "games": games,
            "has_password": bool(lobby.password_hash),
            "labels": lobby_settings.summary(settings),
            "active_at": _time(lobby.active_at),
            "created_at": _time(lobby.created_at),
            "host": next((m.name for m in players if m.session_id == lobby.host), "?"),
        })
    result.sort(key=lambda item: (item["state"] != service.OPEN, -item["players"], item["created_at"]))
    return result


@app.route("/api/lobbies", methods=["POST"])
@limiter.limit("10/hour")
@action
def api_lobby_create() -> Any:
    data = body()
    changes = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    lobby = service.create(session_id(), data.get("title", ""), data.get("name", ""), data.get("password", ""),
                           listed=flag(data.get("listed"), default=True),
                           changes=changes)
    return jsonify(id=app.jinja_env.filters["suuid"](lobby.id), url=f"/lobby/{app.jinja_env.filters['suuid'](lobby.id)}")


@app.route("/api/lobbies/<suuid:lobby_id>")
def api_lobby(lobby_id: UUID) -> Response:
    return jsonify(snapshot(get_lobby(lobby_id)))


@app.route("/api/lobbies/<suuid:lobby_id>/revision")
def api_lobby_revision(lobby_id: UUID) -> Response:
    lobby = GameLobby.get(id=lobby_id)
    if lobby is None:
        abort(404)
    return jsonify(revision=lobby.revision)


@app.route("/api/lobbies/<suuid:lobby_id>/unlock", methods=["POST"])
@limiter.limit("20/minute")
@action
def api_lobby_unlock(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    if not service.check_password(lobby, str(body().get("password", ""))):
        raise LobbyError("That password isn't right.", 403)
    remember_unlocked(lobby)
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>", methods=["PATCH"])
@action
def api_lobby_update(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    service.update(lobby, session_id(), body())
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/<any(join,leave,rename,ready,lock,close,reopen):verb>", methods=["POST"])
@limiter.limit("60/minute")
@action
def api_lobby_verb(lobby_id: UUID, verb: str) -> Any:
    lobby = get_lobby(lobby_id)
    data = body()
    sid = session_id()
    if verb == "join":
        service.join(lobby, sid, data.get("name", ""), str(data.get("password", "")), unlocked=unlocked(lobby))
        if lobby.password_hash:
            remember_unlocked(lobby)
    elif verb == "leave":
        service.leave(lobby, require_member(lobby))
    elif verb == "rename":
        service.rename(lobby, require_member(lobby), data.get("name", ""))
    elif verb == "ready":
        service.set_ready(lobby, require_member(lobby), flag(data.get("ready"), default=True))
    elif verb == "lock":
        service.set_locked(lobby, sid, flag(data.get("locked"), default=True))
    elif verb == "close":
        service.close(lobby, sid)
    elif verb == "reopen":
        service.reopen(lobby, sid)
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/members/<int:member_id>/kick", methods=["POST"])
@action
def api_lobby_kick(lobby_id: UUID, member_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    service.kick(lobby, session_id(), member_id)
    return lobby


def get_entry(lobby: GameLobby, entry_id: int) -> LobbyEntry:
    entry = LobbyEntry.get(id=entry_id, lobby=lobby)
    if entry is None:
        raise LobbyError("That YAML isn't in the lobby.", 404)
    return entry


@app.route("/api/lobbies/<suuid:lobby_id>/entries", methods=["POST"])
@limiter.limit("60/minute")
@action
def api_lobby_add_entries(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    member = require_member(lobby)
    uploads = request.files.getlist("file")
    if uploads:
        for upload in uploads:
            data = upload.read(lobby_files_limit() + 1)
            service.add_yaml(lobby, member, upload.filename or "player.yaml", data)
    else:
        data = body()
        content = str(data.get("content", ""))
        if not content.strip():
            raise LobbyError("Choose a YAML file or write one.")
        service.add_yaml(lobby, member, data.get("filename") or "player.yaml", content.encode("utf-8"),
                         source="editor")
    return lobby


def lobby_files_limit() -> int:
    from .files import MAX_YAML_BYTES
    return MAX_YAML_BYTES


@app.route("/api/lobbies/<suuid:lobby_id>/entries/<int:entry_id>", methods=["GET"])
def api_lobby_entry(lobby_id: UUID, entry_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    try:
        require_view(lobby)
        entry = get_entry(lobby, entry_id)
    except LobbyError as error:
        return jsonify(error=error.message), error.status
    if request.args.get("download"):
        return send_file(io.BytesIO(entry.content), mimetype="text/yaml", as_attachment=True,
                         download_name=entry.filename if entry.filename.endswith((".yaml", ".yml"))
                         else f"{entry.slot_name}.yaml")
    return Response(entry.content, mimetype="text/plain; charset=utf-8")


@app.route("/api/lobbies/<suuid:lobby_id>/entries/<int:entry_id>", methods=["PUT"])
@limiter.limit("60/minute")
@action
def api_lobby_replace_entry(lobby_id: UUID, entry_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    entry = get_entry(lobby, entry_id)
    upload = request.files.get("file")
    if upload is not None:
        service.replace_yaml(lobby, entry, session_id(), upload.read(lobby_files_limit() + 1), source="upload")
    else:
        service.replace_yaml(lobby, entry, session_id(), str(body().get("content", "")).encode("utf-8"))
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/entries/<int:entry_id>", methods=["DELETE"])
@action
def api_lobby_remove_entry(lobby_id: UUID, entry_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    service.remove_yaml(lobby, get_entry(lobby, entry_id), session_id())
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/entries/<int:entry_id>/log")
def api_lobby_entry_log(lobby_id: UUID, entry_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    try:
        require_view(lobby)
        entry = get_entry(lobby, entry_id)
    except LobbyError as error:
        return jsonify(error=error.message), error.status
    log = entry.check.log if entry.check and entry.check.log else "No test log yet."
    return Response(log, mimetype="text/plain; charset=utf-8")


@app.route("/api/lobbies/<suuid:lobby_id>/yamls.zip")
def api_lobby_all_yamls(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    try:
        require_view(lobby)
    except LobbyError as error:
        return jsonify(error=error.message), error.status
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in sorted(lobby.entries, key=lambda e: e.id):
            archive.writestr(f"{entry.id:05d}_{generation._plain(entry.slot_name)}.yaml", entry.content)
    buffer.seek(0)
    return send_file(buffer, mimetype="application/zip", as_attachment=True,
                     download_name=f"{generation._plain(lobby.title)}_yamls.zip")


@app.route("/api/lobbies/<suuid:lobby_id>/worlds", methods=["POST"])
@limiter.limit("20/minute")
@action
def api_lobby_add_world(lobby_id: UUID) -> Any:
    from .files import MAX_APWORLD_BYTES
    lobby = get_lobby(lobby_id)
    member = require_member(lobby)
    upload = request.files.get("file")
    if upload is None:
        raise LobbyError("Choose an .apworld file.")
    data = upload.read(MAX_APWORLD_BYTES + 1)
    for_everyone = flag(request.form.get("for_everyone"))
    service.add_world(lobby, member, upload.filename or "world.apworld", data, for_everyone)
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/worlds/<int:world_id>/review", methods=["POST"])
@action
def api_lobby_review_world(lobby_id: UUID, world_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    service.review_world(lobby, session_id(), world_id, flag(body().get("approve")))
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/worlds/<int:world_id>", methods=["DELETE"])
@action
def api_lobby_remove_world(lobby_id: UUID, world_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    service.remove_world(lobby, session_id(), world_id)
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/worlds/<int:world_id>")
def api_lobby_world_file(lobby_id: UUID, world_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    world = LobbyWorldFile.get(id=world_id, lobby=lobby)
    if world is None or world.status == "rejected":
        abort(404)
    if service.member_of(lobby, session_id()) is None:
        abort(403)
    return send_file(world.path, mimetype="application/zip", as_attachment=True, download_name=world.filename)


@app.route("/api/lobbies/<suuid:lobby_id>/chat", methods=["POST"])
@limiter.limit("20/minute")
@action
def api_lobby_say(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    service.say(lobby, require_member(lobby), body().get("body", ""))
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/chat/<int:message_id>", methods=["DELETE"])
@action
def api_lobby_unsay(lobby_id: UUID, message_id: int) -> Any:
    lobby = get_lobby(lobby_id)
    service.delete_message(lobby, session_id(), message_id)
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/generate", methods=["POST"])
@limiter.limit("10/minute")
@action
def api_lobby_generate(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    generation.start(lobby, session_id(), confirmed=flag(body().get("confirm")))
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/cancel", methods=["POST"])
@action
def api_lobby_cancel(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    generation.cancel(lobby, session_id())
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/result", methods=["POST"])
@limiter.limit("10/minute")
@action
def api_lobby_upload_result(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    upload = request.files.get("file")
    if upload is None:
        raise LobbyError("Choose the AP_*.zip you generated.")
    generation.upload_result(lobby, session_id(), upload.read())
    return lobby


@app.route("/api/lobbies/<suuid:lobby_id>/package.zip")
def api_lobby_package(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    if not service.is_host(lobby, session_id()):
        abort(403)
    return send_file(io.BytesIO(generation.package(lobby)), mimetype="application/zip", as_attachment=True,
                     download_name=f"{generation._plain(lobby.title)}_package.zip")


@app.route("/api/lobbies/<suuid:lobby_id>/generation-log")
def api_lobby_generation_log(lobby_id: UUID) -> Any:
    lobby = get_lobby(lobby_id)
    try:
        require_view(lobby)
    except LobbyError as error:
        return jsonify(error=error.message), error.status
    return Response(lobby.generation_error or "No failed generation.", mimetype="text/plain; charset=utf-8")


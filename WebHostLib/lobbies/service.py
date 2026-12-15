from __future__ import annotations

import json
import os
from datetime import timedelta
from typing import Any, Iterable
from uuid import UUID

from pony.orm import commit, select
from werkzeug.security import check_password_hash, generate_password_hash

from Utils import utcnow
from . import files, live, settings as lobby_settings
from ..models import GameLobby, GameTag, LobbyChat, LobbyEntry, LobbyMember, LobbyWorldFile

OPEN = "open"
LOCKED = "locked"
GENERATING = "generating"
DONE = "done"
CLOSED = "closed"
ACTIVE = (OPEN, LOCKED, GENERATING)

MAX_TITLE = 60
MAX_NAME = 32
MAX_CHAT = 500


class LobbyError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


def settings_of(lobby: GameLobby) -> dict[str, Any]:
    return lobby_settings.load(lobby.settings)


def member_of(lobby: GameLobby, session_id: UUID | None) -> LobbyMember | None:
    if session_id is None:
        return None
    return LobbyMember.get(lobby=lobby, session_id=session_id, banned=False)


def is_host(lobby: GameLobby, session_id: UUID | None) -> bool:
    return session_id is not None and lobby.host == session_id


def can_view(lobby: GameLobby, session_id: UUID | None, unlocked: bool = False) -> bool:
    if member_of(lobby, session_id) or is_host(lobby, session_id):
        return True
    return not lobby.password_hash or unlocked


def check_password(lobby: GameLobby, password: str) -> bool:
    return not lobby.password_hash or check_password_hash(lobby.password_hash, password or "")


def expire_if_idle(lobby: GameLobby) -> bool:
    if lobby.state not in (OPEN, LOCKED):
        return False
    idle = timedelta(hours=settings_of(lobby)["idle_hours"])
    if utcnow() - lobby.active_at < idle:
        return False
    lobby.state = CLOSED
    _system(lobby, "The lobby closed after being idle.")
    changed(lobby, touch=False)
    return True


def world_sources(lobby: GameLobby) -> dict[str, LobbyWorldFile]:
    sources: dict[str, LobbyWorldFile] = {}
    for world in sorted(lobby.world_files, key=lambda w: (not w.for_everyone, w.id)):
        if world.status == "approved" and world.game not in sources:
            sources[world.game] = world
    return sources


def site_has_game(game: str) -> bool:
    from worlds.AutoWorld import AutoWorldRegister
    return game in AutoWorldRegister.world_types


def tag_problems(lobby: GameLobby, games: Iterable[str]) -> list[str]:
    settings = settings_of(lobby)
    problems = []
    for game in sorted(set(games)):
        tag = GameTag.get(game=game)
        if tag is None:
            continue
        if tag.nsfw and not settings["nsfw"]:
            problems.append(f"{game} is tagged NSFW, which this lobby doesn't allow.")
        elif tag.after_dark and not settings["after_dark"]:
            problems.append(f"{game} is tagged After Dark (PEGI 18), which this lobby doesn't allow.")
    return problems


def changed(lobby: GameLobby, touch: bool = True) -> None:
    lobby.revision += 1
    if touch:
        lobby.active_at = utcnow()
    commit()
    live.publish(lobby.id, lobby.revision)
    from . import checks
    checks.wake()


def _system(lobby: GameLobby, text: str) -> None:
    LobbyChat(lobby=lobby, member=None, author="Lobby", body=text)


def _require_state(lobby: GameLobby, *states: str, action: str = "do that") -> None:
    if lobby.state not in states:
        raise LobbyError(f"You can't {action} while the lobby is {lobby.state}.", 409)


def _require_host(lobby: GameLobby, session_id: UUID, action: str = "do that") -> None:
    if not is_host(lobby, session_id):
        raise LobbyError(f"Only the host can {action}.", 403)


def _clean_name(name: str) -> str:
    name = " ".join(str(name or "").split())
    if not name:
        raise LobbyError("Please enter a name.")
    if len(name) > MAX_NAME:
        raise LobbyError(f"Names can be at most {MAX_NAME} characters.")
    return name


def files_folder(lobby_id: UUID) -> str:
    from .. import app
    return os.path.join(app.config["LOBBY_FILES_PATH"], str(lobby_id))


def _remove_world_file(world: LobbyWorldFile) -> None:
    path = world.path
    world.delete()
    if not LobbyWorldFile.exists(path=path):
        try:
            os.remove(path)
        except OSError:
            pass


def create(session_id: UUID, title: str, host_name: str, password: str = "", listed: bool = True,
           changes: dict[str, Any] | None = None) -> GameLobby:
    title = " ".join(str(title or "").split())
    if not title:
        raise LobbyError("Please give the lobby a title.")
    if len(title) > MAX_TITLE:
        raise LobbyError(f"Titles can be at most {MAX_TITLE} characters.")
    host_name = _clean_name(host_name)
    try:
        settings = lobby_settings.clean(changes or {})
    except lobby_settings.SettingsError as error:
        raise LobbyError(str(error)) from None
    lobby = GameLobby(title=title, host=session_id, listed=bool(listed),
                      password_hash=generate_password_hash(password) if password else "",
                      settings=lobby_settings.dump(settings))
    LobbyMember(lobby=lobby, session_id=session_id, name=host_name)
    _system(lobby, f"{host_name} opened the lobby.")
    changed(lobby)
    return lobby


def update(lobby: GameLobby, session_id: UUID, changes: dict[str, Any]) -> None:
    _require_host(lobby, session_id, "change the lobby's settings")
    _require_state(lobby, OPEN, LOCKED, action="change settings")
    notes = []
    if "title" in changes:
        title = " ".join(str(changes["title"] or "").split())
        if not title or len(title) > MAX_TITLE:
            raise LobbyError(f"Titles need 1 to {MAX_TITLE} characters.")
        lobby.title = title
    if "password" in changes:
        password = str(changes["password"] or "")
        lobby.password_hash = generate_password_hash(password) if password else ""
        notes.append("set a password" if password else "removed the password")
    if "listed" in changes:
        lobby.listed = bool(changes["listed"])
    setting_changes = {key: value for key, value in changes.items() if key in lobby_settings.DEFAULTS}
    if setting_changes:
        before = settings_of(lobby)
        try:
            after = lobby_settings.clean(setting_changes, before)
        except lobby_settings.SettingsError as error:
            raise LobbyError(str(error)) from None
        if after["max_players"] and after["max_players"] < _player_count(lobby):
            raise LobbyError("The lobby already has more players than that.")
        lobby.settings = lobby_settings.dump(after)
        if after != before:
            notes.append("changed the settings")
    if notes:
        host = member_of(lobby, session_id)
        _system(lobby, f"{host.name if host else 'The host'} {' and '.join(notes)}.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def set_locked(lobby: GameLobby, session_id: UUID, locked: bool) -> None:
    _require_host(lobby, session_id, "lock the lobby")
    _require_state(lobby, OPEN, LOCKED, action="lock or unlock")
    lobby.state = LOCKED if locked else OPEN
    _system(lobby, "The host locked the lobby: no new players or YAML changes." if locked
            else "The host unlocked the lobby.")
    changed(lobby)


def close(lobby: GameLobby, session_id: UUID) -> None:
    _require_host(lobby, session_id, "close the lobby")
    _require_state(lobby, OPEN, LOCKED, DONE, action="close it")
    lobby.state = CLOSED
    _system(lobby, "The host closed the lobby.")
    changed(lobby)


def reopen(lobby: GameLobby, session_id: UUID) -> None:
    _require_host(lobby, session_id, "reopen the lobby")
    _require_state(lobby, DONE, CLOSED, action="reopen it")
    previous_room = lobby.room
    lobby.state = OPEN
    lobby.seed = None
    lobby.room = None
    lobby.generation_id = None
    lobby.generation_error = None
    for member in lobby.members:
        member.ready = False
    _system(lobby, "The host reopened the lobby." +
            (" The previous room still works." if previous_room else ""))
    changed(lobby)


def _player_count(lobby: GameLobby) -> int:
    return LobbyMember.select(lambda m: m.lobby == lobby and not m.banned).count()


def join(lobby: GameLobby, session_id: UUID, name: str, password: str = "", unlocked: bool = False) -> LobbyMember:
    name = _clean_name(name)
    existing = LobbyMember.get(lobby=lobby, session_id=session_id)
    if existing and existing.banned:
        raise LobbyError("The host removed you from this lobby.", 403)
    if existing:
        return existing
    _require_state(lobby, OPEN, action="join")
    if not unlocked and not check_password(lobby, password):
        raise LobbyError("That password isn't right.", 403)
    limit = settings_of(lobby)["max_players"]
    if limit and _player_count(lobby) >= limit:
        raise LobbyError("The lobby is full.", 409)
    if LobbyMember.get(lobby=lobby, name=name, banned=False):
        raise LobbyError(f"Someone in the lobby is already called {name}.", 409)
    member = LobbyMember(lobby=lobby, session_id=session_id, name=name)
    _system(lobby, f"{name} joined.")
    changed(lobby)
    return member


def rename(lobby: GameLobby, member: LobbyMember, name: str) -> None:
    name = _clean_name(name)
    if name == member.name:
        return
    if LobbyMember.get(lobby=lobby, name=name, banned=False):
        raise LobbyError(f"Someone in the lobby is already called {name}.", 409)
    _system(lobby, f"{member.name} is now {name}.")
    member.name = name
    changed(lobby)


def _drop_member_content(member: LobbyMember) -> None:
    for entry in list(member.entries):
        entry.delete()
    for world in list(member.world_files):
        _remove_world_file(world)
    for message in member.chat:
        message.member = None


def leave(lobby: GameLobby, member: LobbyMember) -> None:
    if is_host(lobby, member.session_id):
        raise LobbyError("The host can't leave. Close the lobby instead.", 409)
    if lobby.state == GENERATING:
        raise LobbyError("Wait until the generation finishes.", 409)
    name = member.name
    _drop_member_content(member)
    member.delete()
    _system(lobby, f"{name} left.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def kick(lobby: GameLobby, session_id: UUID, member_id: int) -> None:
    _require_host(lobby, session_id, "remove players")
    if lobby.state == GENERATING:
        raise LobbyError("Wait until the generation finishes.", 409)
    member = LobbyMember.get(id=member_id, lobby=lobby, banned=False)
    if member is None:
        raise LobbyError("That player isn't in the lobby.", 404)
    if member.session_id == lobby.host:
        raise LobbyError("You can't remove yourself.")
    _drop_member_content(member)
    member.banned = True
    member.ready = False
    _system(lobby, f"The host removed {member.name}.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def set_ready(lobby: GameLobby, member: LobbyMember, ready: bool) -> None:
    _require_state(lobby, OPEN, LOCKED, action="change your ready status")
    if ready and not member.entries:
        raise LobbyError("Add a YAML before you mark yourself ready.")
    if member.ready == ready:
        return
    member.ready = ready
    players = [m for m in lobby.members if not m.banned and m.entries]
    done = sum(1 for m in players if m.ready)
    _system(lobby, f"{member.name} is {'ready' if ready else 'not ready'} ({done}/{len(players)}).")
    changed(lobby)


def _check_slot(lobby: GameLobby, slot: files.SlotYaml, ignore: LobbyEntry | None = None,
                taken: set[str] | None = None) -> None:
    problem = files.slot_name_problem(slot.name)
    if problem:
        raise LobbyError(problem)
    if "{" not in slot.name:
        folded = slot.name.casefold()
        clash = any(entry.slot_name.casefold() == folded for entry in lobby.entries if entry != ignore)
        if clash or (taken is not None and folded in taken):
            raise LobbyError(f"There already is a slot called {slot.name} in this lobby.", 409)
        if taken is not None:
            taken.add(folded)
    problems = tag_problems(lobby, slot.games)
    if problems:
        raise LobbyError(" ".join(problems))
    policy = settings_of(lobby)["custom_worlds"]
    if policy == "off":
        missing = [game for game in slot.games if not site_has_game(game)]
        if missing:
            raise LobbyError(f"{', '.join(missing)} isn't on this website, and this lobby doesn't allow APWorlds.")


def add_yaml(lobby: GameLobby, member: LobbyMember, filename: str, data: bytes,
             source: str = "upload") -> list[LobbyEntry]:
    _require_state(lobby, OPEN, action="add YAMLs")
    filename = files.safe_filename(filename, "player.yaml")
    try:
        slots = files.read_yamls(data, filename)
    except files.FileProblem as problem:
        raise LobbyError(str(problem)) from None
    limit = settings_of(lobby)["max_entries"]
    if len(member.entries) + len(slots) > limit:
        raise LobbyError(f"Each player can add at most {limit} YAML{'s' if limit != 1 else ''} here.")
    taken: set[str] = set()
    for slot in slots:
        _check_slot(lobby, slot, taken=taken)
    entries = [LobbyEntry(lobby=lobby, member=member, filename=filename, slot_name=slot.name,
                          games=json.dumps(slot.games), content=slot.content, source=source) for slot in slots]
    if member.ready:
        member.ready = False
    names = ", ".join(f"{slot.name} ({' / '.join(slot.games)})" for slot in slots)
    _system(lobby, f"{member.name} added {names}.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)
    return entries


def replace_yaml(lobby: GameLobby, entry: LobbyEntry, session_id: UUID, data: bytes, source: str = "editor") -> None:
    _require_state(lobby, OPEN, action="change YAMLs")
    if entry.member.session_id != session_id:
        raise LobbyError("You can only change your own YAMLs.", 403)
    try:
        slots = files.read_yamls(data, entry.filename)
    except files.FileProblem as problem:
        raise LobbyError(str(problem)) from None
    if len(slots) != 1:
        raise LobbyError("Put exactly one player in the YAML. Upload a file to add several.")
    slot = slots[0]
    _check_slot(lobby, slot, ignore=entry)
    entry.slot_name = slot.name
    entry.games = json.dumps(slot.games)
    entry.content = slot.content
    entry.source = source
    entry.updated_at = utcnow()
    entry.member.ready = False
    _system(lobby, f"{entry.member.name} changed {slot.name}.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def remove_yaml(lobby: GameLobby, entry: LobbyEntry, session_id: UUID) -> None:
    host = is_host(lobby, session_id)
    if entry.member.session_id != session_id and not host:
        raise LobbyError("You can only remove your own YAMLs.", 403)
    _require_state(lobby, OPEN, LOCKED if host else OPEN, action="remove YAMLs")
    member = entry.member
    _system(lobby, f"{'The host' if host and member.session_id != session_id else member.name} "
                   f"removed {entry.slot_name}.")
    entry.delete()
    if not member.entries:
        member.ready = False
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def add_world(lobby: GameLobby, member: LobbyMember, filename: str, data: bytes, for_everyone: bool) -> LobbyWorldFile:
    _require_state(lobby, OPEN, action="add APWorlds")
    policy = settings_of(lobby)["custom_worlds"]
    host = is_host(lobby, member.session_id)
    if policy == "off":
        raise LobbyError("This lobby only uses the website's games.", 403)
    if policy == "host" and not host:
        raise LobbyError("Only the host can add APWorlds in this lobby.", 403)
    if for_everyone and not host:
        raise LobbyError("Only the host can add APWorlds for everyone.", 403)
    try:
        info = files.read_apworld(data, files.safe_filename(filename, "world.apworld"))
    except files.FileProblem as problem:
        raise LobbyError(str(problem)) from None
    problems = tag_problems(lobby, [info.game])
    if problems:
        raise LobbyError(" ".join(problems))
    for existing in lobby.world_files:
        if existing.game == info.game and existing.sha256 == info.sha256 and existing.status != "rejected":
            raise LobbyError(f"This APWorld for {info.game} is already in the lobby.", 409)
    folder = files_folder(lobby.id)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, f"{info.sha256}.apworld")
    if not os.path.exists(path):
        with open(path, "wb") as file:
            file.write(data)
    if for_everyone:
        for old in [w for w in lobby.world_files if w.for_everyone and w.game == info.game]:
            _remove_world_file(old)
    status = "pending" if policy == "approval" and not host else "approved"
    world = LobbyWorldFile(lobby=lobby, member=member, for_everyone=for_everyone, game=info.game,
                           version=info.version, filename=f"{info.module}.apworld", path=path, size=len(data),
                           sha256=info.sha256, status=status)
    version = f" {info.version}" if info.version else ""
    if status == "pending":
        _system(lobby, f"{member.name} added an APWorld for {info.game}{version}. It waits for the host's approval.")
    else:
        whose = "for everyone" if for_everyone else ""
        _system(lobby, f"{member.name} added the APWorld for {info.game}{version}{' ' + whose if whose else ''}.")
    from . import checks
    checks.refresh(lobby)
    changed(lobby)
    return world


def review_world(lobby: GameLobby, session_id: UUID, world_id: int, approve: bool) -> None:
    _require_host(lobby, session_id, "approve APWorlds")
    world = LobbyWorldFile.get(id=world_id, lobby=lobby)
    if world is None:
        raise LobbyError("That APWorld isn't in the lobby.", 404)
    if world.status != "pending":
        raise LobbyError("That APWorld isn't waiting for approval.", 409)
    world.status = "approved" if approve else "rejected"
    _system(lobby, f"The host {'approved' if approve else 'rejected'} {world.member.name}'s APWorld for {world.game}.")
    if not approve:
        _remove_world_file(world)
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def remove_world(lobby: GameLobby, session_id: UUID, world_id: int) -> None:
    world = LobbyWorldFile.get(id=world_id, lobby=lobby)
    if world is None:
        raise LobbyError("That APWorld isn't in the lobby.", 404)
    if world.member.session_id != session_id and not is_host(lobby, session_id):
        raise LobbyError("You can only remove your own APWorlds.", 403)
    _require_state(lobby, OPEN, LOCKED, action="remove APWorlds")
    _system(lobby, f"The APWorld for {world.game} was removed.")
    _remove_world_file(world)
    from . import checks
    checks.refresh(lobby)
    changed(lobby)


def say(lobby: GameLobby, member: LobbyMember, body: str) -> LobbyChat:
    body = str(body or "").strip()
    if not body:
        raise LobbyError("Write something first.")
    if len(body) > MAX_CHAT:
        raise LobbyError(f"Messages can be at most {MAX_CHAT} characters.")
    message = LobbyChat(lobby=lobby, member=member, author=member.name, body=body)
    changed(lobby)
    return message


def delete_message(lobby: GameLobby, session_id: UUID, message_id: int) -> None:
    message = LobbyChat.get(id=message_id, lobby=lobby)
    if message is None or message.deleted:
        raise LobbyError("That message doesn't exist.", 404)
    own = message.member is not None and message.member.session_id == session_id
    if not own and not is_host(lobby, session_id):
        raise LobbyError("You can only delete your own messages.", 403)
    message.deleted = True
    message.body = "(deleted)"
    changed(lobby, touch=False)


def recent_chat(lobby: GameLobby, limit: int = 200) -> list[LobbyChat]:
    messages = select(m for m in LobbyChat if m.lobby == lobby).order_by(lambda m: (-m.id,))[:limit]
    return list(reversed(messages))

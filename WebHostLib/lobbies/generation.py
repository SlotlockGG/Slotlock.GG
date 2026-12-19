from __future__ import annotations

import io
import json
import logging
import os
import shutil
import threading
import uuid
import zipfile
from datetime import timedelta
from typing import Any
from uuid import UUID

import yaml
from pony.orm import commit, db_session, select

from BaseClasses import get_seed
from Utils import restricted_dumps, utcnow
from . import extra_slots, live, logic, readiness, runner, service, settings as lobby_settings
from .service import LobbyError
from ..models import STATE_ERROR, STATE_QUEUED, GameLobby, Generation, Room, Seed

logger = logging.getLogger("lobby_generation")

CLOSED_KEPT = timedelta(days=1)
DONE_KEPT = timedelta(days=7)

_running_jobs: set[UUID] = set()
_jobs_lock = threading.Lock()


def player_yamls(lobby: GameLobby) -> dict[str, bytes]:
    entries = sorted(lobby.entries, key=lambda e: e.id)
    yamls = {f"entry_{entry.id}.yaml": entry.content for entry in entries}
    yamls.update(extra_slots.slot_yamls(service.settings_of(lobby), [entry.slot_name for entry in entries]))
    return yamls


def used_world_files(lobby: GameLobby) -> dict[str, Any]:
    sources = service.world_sources(lobby)
    games = {game for entry in lobby.entries for game in json.loads(entry.games)}
    return {game: world for game, world in sources.items() if game in games}


def start(lobby: GameLobby, session_id: UUID, confirmed: bool = False) -> None:
    from .. import app
    service._require_host(lobby, session_id, "generate")
    service._require_state(lobby, service.OPEN, service.LOCKED, action="generate")
    report = readiness.report(lobby)
    if report["blockers"]:
        raise LobbyError(report["blockers"][0], 409)
    if report["warnings"] and not confirmed:
        raise LobbyError("confirm", 428)
    settings = service.settings_of(lobby)
    meta = lobby_settings.generation_meta(settings)
    yamls = player_yamls(lobby)
    worlds = used_world_files(lobby)
    lobby.generation_error = None
    race = bool(settings["generator"]["race"])
    seed = None if race else get_seed()  # a known seed lets the room's logic tracker replay the generation

    if worlds:
        if not runner.enabled(app.config):
            raise LobbyError("This lobby uses uploaded APWorlds. Download the package to generate it yourself.", 409)
        job_id = uuid.uuid4()
        lobby.state = service.GENERATING
        lobby.generation_id = job_id
        service._system(lobby, "Generating the game with the lobby's APWorlds. This can take a few minutes…")
        job = runner.Run(
            yamls=yamls,
            world_files=[(world.filename[:-len(".apworld")], world.path) for world in worlds.values()],
            replaced_games={game for game in worlds if service.site_has_game(game)},
            meta=meta, meta_yaml=settings["meta_yaml"], kind="generation", seed=seed)
        if seed is not None:
            logic.keep(job_id, seed=seed, meta=meta, meta_yaml=job.meta_yaml, yamls=yamls,
                       world_files=job.world_files, replaced_games=job.replaced_games)
        service.changed(lobby)
        with _jobs_lock:
            _running_jobs.add(job_id)
        threading.Thread(target=_run_job, args=(app.config, lobby.id, job_id, job, settings),
                         name="lobby-generation", daemon=True).start()
        return

    from ..check import roll_options
    meta_weights = _meta_weights(settings["meta_yaml"])
    results, rolled = roll_options(yamls, set(meta["plando_options"]), meta_weights=meta_weights)
    errors = [f"{_slot_label(lobby, name)}: {result}" for name, result in results.items() if isinstance(result, str)]
    if errors:
        raise LobbyError("Some YAMLs can't be used: " + " ".join(errors))
    if seed is not None:
        meta["seed"] = seed
    rolled_options = restricted_dumps({name: vars(options) for name, options in rolled.items()})
    generation = Generation(options=rolled_options, meta=json.dumps(meta), state=STATE_QUEUED, owner=lobby.host)
    if seed is not None:
        logic.keep(generation.id, seed=seed, meta=meta, rolled_options=rolled_options)
    lobby.state = service.GENERATING
    lobby.generation_id = generation.id
    service._system(lobby, "Generating the game…")
    service.changed(lobby)


def _slot_label(lobby: GameLobby, filename: str) -> str:
    if filename.startswith("entry_"):
        try:
            entry = lobby.entries.select(lambda e: e.id == int(filename[6:-5])).first()
        except ValueError:
            entry = None
        if entry is not None:
            return entry.slot_name
    return filename


def _meta_weights(text: str) -> dict | None:
    if not text.strip():
        return None
    try:
        meta = yaml.safe_load(text)
    except yaml.YAMLError:
        raise LobbyError("The lobby's meta.yaml isn't valid YAML.") from None
    if not isinstance(meta, dict) or "meta_description" not in meta:
        raise LobbyError("The lobby's meta.yaml needs a meta_description.")
    meta = dict(meta)
    meta.pop("meta_description")
    return meta


def _run_job(config: dict[str, Any], lobby_id: UUID, job_id: UUID, job: runner.Run, settings: dict) -> None:
    try:
        result = runner.run(config, job)
        with db_session:
            lobby = GameLobby.get(id=lobby_id)
            if lobby is None or lobby.state != service.GENERATING or lobby.generation_id != job_id:
                return
            if not result.ok:
                from .checks import failure_reason
                _failed(lobby, failure_reason(result.log), result.log)
                return
            seed = _seed_from_archive(result.archive, lobby.host, settings["generator"]["race"], job_id)
            if isinstance(seed, str):
                _failed(lobby, seed, result.log)
            else:
                _finished(lobby, seed)
    except Exception as error:
        logger.exception("Lobby generation %s failed", job_id)
        with db_session:
            lobby = GameLobby.get(id=lobby_id)
            if lobby is not None and lobby.generation_id == job_id and lobby.state == service.GENERATING:
                _failed(lobby, f"Something went wrong on the website: {error}", "")
    finally:
        with _jobs_lock:
            _running_jobs.discard(job_id)


def _seed_from_archive(archive: bytes, owner: UUID, race: bool, seed_id: UUID | None = None) -> Seed | str:
    from .. import app
    from ..upload import upload_zip_to_db
    from flask import get_flashed_messages
    try:
        zfile = zipfile.ZipFile(io.BytesIO(archive))
    except zipfile.BadZipFile:
        return "That isn't a zip file."
    with app.test_request_context():
        seed = upload_zip_to_db(zfile, owner=owner, meta={"race": race}, sid=seed_id or uuid.uuid4())
        messages = get_flashed_messages()
    if isinstance(seed, Seed):
        return seed
    if isinstance(seed, str):
        return seed
    return " ".join(str(message) for message in messages) or "The game file couldn't be read."


def _finished(lobby: GameLobby, seed: Seed) -> None:
    room = Room(seed=seed, owner=lobby.host, tracker=uuid.uuid4())
    lobby.seed = seed
    lobby.room = room
    lobby.state = service.DONE
    lobby.generation_id = None
    lobby.generation_error = None
    service._system(lobby, "The game is ready! Open the room to play.")
    service.changed(lobby)


def _failed(lobby: GameLobby, reason: str, log: str) -> None:
    if lobby.generation_id:
        logic.discard(lobby.generation_id)
    lobby.state = service.OPEN
    lobby.generation_id = None
    lobby.generation_error = (reason + ("\n\n" + log[-100_000:] if log else ""))[:120_000]
    service._system(lobby, f"Generation failed: {reason}")
    service.changed(lobby)


def cancel(lobby: GameLobby, session_id: UUID) -> None:
    service._require_host(lobby, session_id, "cancel the generation")
    service._require_state(lobby, service.GENERATING, action="cancel")
    generation = Generation.get(id=lobby.generation_id) if lobby.generation_id else None
    if generation is not None and generation.state == STATE_QUEUED:
        generation.delete()
    if lobby.generation_id:
        logic.discard(lobby.generation_id)
    lobby.state = service.OPEN
    lobby.generation_id = None
    service._system(lobby, "The host cancelled the generation.")
    service.changed(lobby)


def upload_result(lobby: GameLobby, session_id: UUID, archive: bytes) -> None:
    service._require_host(lobby, session_id, "upload the game")
    service._require_state(lobby, service.OPEN, service.LOCKED, action="upload a game")
    seed = _seed_from_archive(archive, lobby.host, service.settings_of(lobby)["generator"]["race"])
    if isinstance(seed, str):
        raise LobbyError(seed)
    service._system(lobby, "The host uploaded the game they generated.")
    _finished(lobby, seed)


def package(lobby: GameLobby) -> bytes:
    settings = service.settings_of(lobby)
    meta = lobby_settings.generation_meta(settings)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for entry in sorted(lobby.entries, key=lambda e: e.id):
            archive.writestr(f"Players/{entry.id:05d}_{_plain(entry.slot_name)}.yaml", entry.content)
        for name, content in extra_slots.slot_yamls(settings, [e.slot_name for e in lobby.entries]).items():
            archive.writestr(f"Players/{name}", content)
        if settings["meta_yaml"].strip():
            archive.writestr("Players/meta.yaml", settings["meta_yaml"])
        for world in used_world_files(lobby).values():
            try:
                archive.write(world.path, f"custom_worlds/{world.filename}")
            except OSError:
                pass
        archive.writestr("host_settings.yaml", yaml.safe_dump(runner._host_settings(meta), sort_keys=False))
        archive.writestr("README.txt", _README.format(title=lobby.title))
    return buffer.getvalue()


def _plain(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in name)[:32] or "player"


_README = """Lobby package: {title}

1. Copy the .apworld files from custom_worlds/ into the custom_worlds folder of your Slotlock.GG installation.
2. Put the YAMLs from Players/ into your Players folder (take the others out).
3. Optional: copy the server_options and generator sections of host_settings.yaml into your host.yaml,
   so the game uses this lobby's hint cost, release and collect modes.
4. Run Generate, then upload the AP_*.zip from the output folder on the lobby page ("Upload game").
"""


_maintenance: threading.Thread | None = None


def start_maintenance(config: dict[str, Any]) -> None:
    global _maintenance
    with db_session:
        _recover_interrupted()
    from .. import latejoin
    latejoin.recover_interrupted()
    if _maintenance is None or not _maintenance.is_alive():
        _maintenance = threading.Thread(target=_maintain_forever, name="lobby-maintenance", daemon=True)
        _maintenance.start()


def _maintain_forever() -> None:
    import time
    last_cleanup = 0.0
    while True:
        time.sleep(3)
        try:
            with db_session:
                poll_generations()
            from . import logic
            logic.slow_release_tick()
            from .. import latejoin
            latejoin.tick()
            if time.monotonic() - last_cleanup > 300:
                last_cleanup = time.monotonic()
                with db_session:
                    expire_and_clean()
        except Exception:
            logger.exception("Lobby maintenance failed")


def _recover_interrupted() -> None:
    for lobby in select(l for l in GameLobby if l.state == service.GENERATING):
        if lobby.generation_id and (Generation.exists(id=lobby.generation_id) or Seed.exists(id=lobby.generation_id)):
            continue
        _failed(lobby, "The website restarted during the generation. Please generate again.", "")


def poll_generations() -> None:
    for lobby in select(l for l in GameLobby if l.state == service.GENERATING)[:]:
        generation_id = lobby.generation_id
        if generation_id is None:
            continue
        with _jobs_lock:
            if generation_id in _running_jobs:
                continue
        seed = Seed.get(id=generation_id)
        if seed is not None:
            _finished(lobby, seed)
            continue
        generation = Generation.get(id=generation_id)
        if generation is None:
            _failed(lobby, "The generation disappeared from the queue. Please generate again.", "")
        elif generation.state == STATE_ERROR:
            try:
                error = json.loads(generation.meta).get("error") or "unknown error"
            except ValueError:
                error = "unknown error"
            _failed(lobby, error, "")


def expire_and_clean() -> None:
    now = utcnow()
    for lobby in select(l for l in GameLobby if l.state in (service.OPEN, service.LOCKED))[:]:
        service.expire_if_idle(lobby)
    old = select(l for l in GameLobby if (l.state == service.CLOSED and l.active_at < now - CLOSED_KEPT) or
                 (l.state == service.DONE and l.active_at < now - DONE_KEPT))[:]
    for lobby in old:
        folder = service.files_folder(lobby.id)
        lobby.delete()
        commit()
        shutil.rmtree(folder, ignore_errors=True)
    if old:
        logger.info("Deleted %d old lobbies", len(old))
    logic.clean_up()

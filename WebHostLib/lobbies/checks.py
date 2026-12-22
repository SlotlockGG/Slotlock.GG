from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from typing import Any

from pony.orm import commit, db_session, select

from Utils import utcnow
from . import live, runner, service, settings as lobby_settings
from ..models import GameLobby, LobbyCheck, LobbyEntry

logger = logging.getLogger("lobby_checks")

_wake = threading.Event()
_thread: threading.Thread | None = None
_thread_lock = threading.Lock()
_config: dict[str, Any] | None = None

RANDOM_FAILURES = ("FillError", "No more spots to place", "Game appears as unbeatable", "unbeatable")


def enabled(config: dict[str, Any]) -> bool:
    return runner.enabled(config) and bool(config.get("LOBBY_CHECKS_ENABLED", True))


def fingerprint(lobby: GameLobby, entry: LobbyEntry, sources: dict[str, Any], settings: dict[str, Any]) -> str:
    digest = hashlib.sha256(entry.content)
    for game in sorted(json.loads(entry.games)):
        source = sources.get(game)
        digest.update(f"\n{game}:{source.sha256 if source else 'website'}".encode())
    digest.update(json.dumps([settings["generator"]["plando"], settings["meta_yaml"]]).encode())
    return digest.hexdigest()


def refresh(lobby: GameLobby) -> None:
    from .. import app
    if not enabled(app.config):
        return
    sources = service.world_sources(lobby)
    settings = service.settings_of(lobby)
    for entry in lobby.entries:
        wanted = fingerprint(lobby, entry, sources, settings)
        check = entry.check
        if check is not None and check.fingerprint == wanted:
            continue
        missing = [game for game in json.loads(entry.games)
                   if game not in sources and not service.site_has_game(game)]
        state = "waiting" if missing else "queued"
        message = f"Waiting for an APWorld for {', '.join(missing)}." if missing else None
        if check is None:
            LobbyCheck(entry=entry, state=state, fingerprint=wanted, message=message)
        else:
            check.state, check.fingerprint, check.message, check.attempts = state, wanted, message, 0
            check.log = None
            check.updated_at = utcnow()


def wake() -> None:
    _wake.set()


def start(config: dict[str, Any]) -> None:
    global _thread, _config
    if not enabled(config):
        return
    _config = config
    with db_session:
        for check in select(c for c in LobbyCheck if c.state == "running"):
            check.state = "queued"
        for lobby in select(l for l in GameLobby if l.state in (service.OPEN, service.LOCKED)):
            refresh(lobby)
        commit()
    with _thread_lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_work, name="lobby-checks", daemon=True)
            _thread.start()
    _wake.set()


def _work() -> None:
    while True:
        _wake.wait(30)
        _wake.clear()
        try:
            while _run_next():
                pass
        except Exception:
            logger.exception("Lobby YAML tests stopped with an error")


def _run_next() -> bool:
    assert _config is not None
    with db_session:
        check = select(c for c in LobbyCheck if c.state == "queued"
                       and c.entry.lobby.state in (service.OPEN, service.LOCKED)).order_by(LobbyCheck.id).first()
        if check is None:
            return False
        entry = check.entry
        lobby = entry.lobby
        settings = service.settings_of(lobby)
        sources = service.world_sources(lobby)
        games = json.loads(entry.games)
        job = runner.Run(
            yamls={f"entry_{entry.id}.yaml": entry.content},
            world_files=[(_module(sources[game]), sources[game].path) for game in games if game in sources],
            replaced_games={game for game in games if game in sources and service.site_has_game(game)},
            meta=lobby_settings.generation_meta(settings),
            meta_yaml=settings["meta_yaml"],
            kind="check",
        )
        check_id, wanted = check.id, check.fingerprint
        check.state = "running"
        check.attempts += 1
        check.updated_at = utcnow()
        lobby.revision += 1
        commit()
        live.publish(lobby.id, lobby.revision)

    try:
        result = runner.run(_config, job)
    except Exception as error:  # or the test would show as running until the website restarts
        logger.exception("Lobby YAML test %s stopped with an error", check_id)
        result = runner.Result(ok=False, archive=None, log=f"Something went wrong on the website: {error}")

    with db_session:
        check = LobbyCheck.get(id=check_id)
        if check is None or check.fingerprint != wanted:
            return True
        lobby = check.entry.lobby
        attempts_allowed = max(1, int(_config.get("LOBBY_CHECK_ATTEMPTS", 3)))
        if result.ok:
            check.state = "passed"
            check.message = None if check.attempts == 1 else (
                f"Passed on try {check.attempts}: generating with this YAML can fail by chance.")
        elif not result.timed_out and _random_failure(result.log) and check.attempts < attempts_allowed:
            check.state = "queued"
        else:
            check.state = "failed"
            check.message = failure_reason(result.log)
        check.log = result.log[-200_000:]
        check.updated_at = utcnow()
        lobby.revision += 1
        commit()
        live.publish(lobby.id, lobby.revision)
    return True


def _module(world: Any) -> str:
    return world.filename[:-len(".apworld")] if world.filename.endswith(".apworld") else world.filename


def _random_failure(log: str) -> bool:
    return any(marker in log for marker in RANDOM_FAILURES)


_ERROR_LINE = re.compile(r"^(?:[\w.]+(?:Error|Exception|Failure)|Exception|Error)\b.*", re.MULTILINE)


def failure_reason(log: str) -> str:
    if "took longer than" in log:
        return log.strip().splitlines()[-1]
    matches = [match.group(0).strip() for match in _ERROR_LINE.finditer(log)]
    matches = [line for line in matches if not line.startswith(("Exception ignored", "EOFError"))]
    if matches:
        return matches[-1][:400]
    lines = [line.strip() for line in log.strip().splitlines() if line.strip()]
    return lines[-1][:400] if lines else "The generator stopped without saying why."

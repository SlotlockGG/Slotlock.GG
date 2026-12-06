"""Test generation of every lobby YAML, so players see right away when their YAML or APWorld can't generate.

Each YAML is generated on its own, with the APWorlds for its games (its player's, another player's for the same game,
or the host's library), in the same container as lobby generations (see lobby_sandbox). A test runs again whenever
the YAML or one of those APWorlds changes. Lobby generations always go first; tests only run while no lobby generation
is waiting.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import threading
import time
import zipfile
from typing import Any
from uuid import UUID

import yaml as pyyaml
from pony.orm import commit, db_session, select

from . import lobby_sandbox

logger = logging.getLogger("lobby_tests")

DEBOUNCE_SECONDS = 2.0  # changes are committed when their request ends, after it scheduled the tests

_lock = threading.Lock()
_wake = threading.Event()
_pending: dict[UUID, float] = {}  # lobby id -> earliest time to look at it
_thread: threading.Thread | None = None


def enabled(config: dict[str, Any]) -> bool:
    return lobby_sandbox.enabled(config) and bool(config["LOBBY_YAML_TESTS_ENABLED"])


def schedule(config: dict[str, Any], lobby_id: UUID, delay: float = DEBOUNCE_SECONDS) -> None:
    """Bring the lobby's YAML tests up to date soon (in a background thread)."""
    global _thread
    if not enabled(config):
        return
    with _lock:
        _pending[lobby_id] = min(_pending.get(lobby_id, float("inf")), time.monotonic() + delay)
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, args=(config,), name="lobby-yaml-tests", daemon=True)
            _thread.start()
    _wake.set()


def recover(config: dict[str, Any]) -> int:
    """After a restart: tests that were running start over, and every open lobby is brought up to date."""
    from .models import LOBBY_LOCKED, LOBBY_OPEN, YAML_TEST_QUEUED, YAML_TEST_RUNNING, Lobby, LobbyYamlTest
    if not enabled(config):
        return 0
    with db_session:
        for test in select(t for t in LobbyYamlTest if t.state == YAML_TEST_RUNNING):
            test.state = YAML_TEST_QUEUED
        commit()
        lobby_ids = select(lobby.id for lobby in Lobby if lobby.state in (LOBBY_OPEN, LOBBY_LOCKED))[:]
    for lobby_id in lobby_ids:
        schedule(config, lobby_id, delay=0)
    return len(lobby_ids)


def _next_lobby() -> UUID | None:
    with _lock:
        now = time.monotonic()
        ready = [lobby_id for lobby_id, when in _pending.items() if when <= now]
        if not ready:
            return None
        del _pending[ready[0]]
        return ready[0]


def _wait_time() -> float | None:
    with _lock:
        if not _pending:
            return None
        return max(0.0, min(_pending.values()) - time.monotonic())


def _worker(config: dict[str, Any]) -> None:
    while True:
        lobby_id = _next_lobby()
        if lobby_id is None:
            _wake.clear()
            _wake.wait(_wait_time())
            continue
        try:
            while True:
                job = _claim_next_test(lobby_id)
                if job is None:
                    break
                _run_test(config, lobby_id, *job)
        except Exception:
            logger.exception("Test generation for lobby %s failed", lobby_id)


def _apworld_sources(lobby: Any) -> tuple[dict[str, Any], dict[str, list[Any]]]:
    """The APWorld each game uses in this lobby (a player's upload before the host's library), and the auxiliary
    APWorlds of each game."""
    from .api.lobby import player_apworlds, used_auxiliary_apworlds
    main: dict[str, Any] = {}
    for library in sorted(lobby.library_apworlds, key=lambda a: a.id):
        main[library.game_name] = library
    for uploaded in sorted(player_apworlds(lobby), key=lambda a: -a.id):
        main[uploaded.game_name] = uploaded  # the oldest upload of a game is the active one
    auxiliary: dict[str, list[Any]] = {}
    for file in used_auxiliary_apworlds(lobby):
        auxiliary.setdefault(file.game_name, []).append(file)
    return main, auxiliary


def _file_identity(record: Any) -> str:
    try:
        stat = os.stat(record.storage_path)
        return f"{record.storage_path}:{stat.st_size}:{stat.st_mtime_ns}"
    except OSError:
        return f"{record.storage_path}:missing"


def _yaml_test_plan(yaml_record: Any, main: dict[str, Any], auxiliary: dict[str, list[Any]],
                    plando: list[str]) -> tuple[str, list[Any], list[str]]:
    """The fingerprint of what a test of this YAML covers, the APWorld files it needs, and the custom games it needs
    an APWorld for that nobody uploaded."""
    from worlds.AutoWorld import AutoWorldRegister
    from .game_tags import yaml_games
    content = bytes(yaml_record.content)
    games = set(yaml_games(content))
    if yaml_record.yaml_game:
        games.add(yaml_record.yaml_game)
    files: list[Any] = []
    missing: list[str] = []
    digest = hashlib.sha256(content)
    digest.update(json.dumps(sorted(plando)).encode())
    for game in sorted(games):
        records = ([main[game]] if game in main else []) + auxiliary.get(game, [])
        if not records and game not in AutoWorldRegister.world_types:
            missing.append(game)
        for record in records:
            files.append(record)
            digest.update(f"\n{game}:{_file_identity(record)}".encode())
    return digest.hexdigest(), files, missing


def _claim_next_test(lobby_id: UUID) -> tuple[int, str, bytes] | None:
    """Bring the lobby's test records up to date with its YAMLs and APWorlds, then mark the next queued test as
    running and return its YAML id, fingerprint and lobby package."""
    from .models import (LOBBY_LOCKED, LOBBY_OPEN, YAML_TEST_QUEUED, YAML_TEST_RUNNING, YAML_TEST_WAITING, Lobby,
                         LobbyYaml, LobbyYamlTest)
    from Utils import utcnow
    import worlds
    worlds.ensure_worlds_loaded(write_launcher_cache=False)

    with db_session:
        lobby = Lobby.get(id=lobby_id)
        if lobby is None or lobby.state not in (LOBBY_OPEN, LOBBY_LOCKED):
            return None
        main, auxiliary = _apworld_sources(lobby)
        plando = sorted(json.loads(lobby.meta or "{}").get("plando_options", []))
        plans: dict[int, tuple[str, list[Any]]] = {}
        for yaml_record in select(y for y in LobbyYaml if y.lobby == lobby).order_by(LobbyYaml.id)[:]:
            fingerprint, files, missing = _yaml_test_plan(yaml_record, main, auxiliary, plando)
            plans[yaml_record.id] = fingerprint, files
            test = yaml_record.test
            if test is not None and test.fingerprint == fingerprint:
                continue
            state = YAML_TEST_WAITING if missing else YAML_TEST_QUEUED
            error = f"Waiting for the APWorld for {', '.join(missing)}." if missing else None
            if test is None:
                LobbyYamlTest(yaml=yaml_record, state=state, fingerprint=fingerprint, error=error)
            else:
                test.state, test.fingerprint, test.error, test.updated_at = state, fingerprint, error, utcnow()
        commit()

        queued = select(t for t in LobbyYamlTest if t.yaml.lobby == lobby and t.state == YAML_TEST_QUEUED) \
            .order_by(lambda t: t.yaml.id).first()
        if queued is None:
            return None
        queued.state = YAML_TEST_RUNNING
        queued.updated_at = utcnow()
        yaml_record = queued.yaml
        fingerprint, files = plans[yaml_record.id]
        package = _test_package(lobby, yaml_record, files, plando)
        commit()
        return yaml_record.id, fingerprint, package


def _test_package(lobby: Any, yaml_record: Any, files: list[Any], plando: list[str]) -> bytes:
    from .api.lobby import _apworld_package_filename, _safe_zip_name
    host_yaml = pyyaml.dump({"generator": {"player_files_path": "Players", "spoiler": 1, "race": 0,
                                           "plando_options": ", ".join(plando)}})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as package:
        package.writestr("host.yaml", host_yaml)
        package.writestr(f"Players/{_safe_zip_name(yaml_record.filename or 'player')}.yaml", bytes(yaml_record.content))
        written: set[str] = set()
        for record in files:
            try:
                with open(record.storage_path, "rb") as source:
                    data = source.read()
            except OSError:
                continue
            if record.__class__.__name__ == "LobbyAuxiliaryApworld":
                filename = record.original_filename
            else:
                filename = _apworld_package_filename(record, data)
            if filename.casefold() in written:
                continue
            written.add(filename.casefold())
            package.writestr(f"custom_worlds/{filename}", data)
    return buffer.getvalue()


# Failures that depend on the random seed: another try of the same YAML can generate
_CHANCE_FAILURES = ("FillError", "Could not access required locations", "No more spots to place")
_ERROR_LINE = re.compile(r"^[A-Za-z_][\w.]*(Error|Exception)\b")


def failed_by_chance(log: str) -> bool:
    return any(marker in log for marker in _CHANCE_FAILURES)


def error_headline(summary: str) -> str:
    """The error line of a failure summary, or its last line."""
    lines = [line for line in summary.splitlines() if line.strip()]
    errors = [line for line in lines if _ERROR_LINE.match(line)]
    return (errors or lines or ["Generation failed"])[-1]


def _test_is_current(yaml_id: int, fingerprint: str) -> bool:
    from .models import LobbyYaml
    with db_session:
        yaml_record = LobbyYaml.get(id=yaml_id)
        return bool(yaml_record and yaml_record.test and yaml_record.test.fingerprint == fingerprint)


def _generate_once(config: dict[str, Any], lobby_id: UUID, yaml_id: int, package: bytes) -> tuple[bytes | None, str]:
    try:
        return lobby_sandbox.run(config, lobby_id, package, kind="test",
                                 timeout=int(config["LOBBY_YAML_TEST_TIMEOUT"]),
                                 cpus=config["LOBBY_YAML_TEST_CPUS"], memory=config["LOBBY_YAML_TEST_MEMORY"])
    except Exception as error:
        logger.exception("Test generation of lobby YAML %s could not run", yaml_id)
        return None, f"The test could not run: {type(error).__name__}: {error}"


def _run_test(config: dict[str, Any], lobby_id: UUID, yaml_id: int, fingerprint: str, package: bytes) -> None:
    """Test generate a YAML. Each generation uses a random seed, so one that fails only by chance (a fill error) is
    tried again, up to LOBBY_YAML_TEST_ATTEMPTS times: a YAML that generates on some tries passes, with a warning."""
    from .models import YAML_TEST_FAILED, YAML_TEST_PASSED, LobbyYaml
    from Utils import utcnow
    attempts = max(1, int(config.get("LOBBY_YAML_TEST_ATTEMPTS", 1)))
    failures: list[str] = []
    game, log = None, ""
    for _ in range(attempts):
        game, log = _generate_once(config, lobby_id, yaml_id, package)
        if game is not None:
            break
        failures.append(log)
        if not failed_by_chance(log) or not _test_is_current(yaml_id, fingerprint):
            break
    with db_session:
        yaml_record = LobbyYaml.get(id=yaml_id)
        test = yaml_record.test if yaml_record else None
        if test is None or test.fingerprint != fingerprint:
            return  # the YAML or its APWorlds changed meanwhile: a new test is queued
        if game is not None:
            test.state = YAML_TEST_PASSED
            test.error = None
            if failures:
                tries = len(failures) + 1
                test.error = (f"Passed on try {tries}. Generation uses a random seed, and "
                              f"{'the first try' if len(failures) == 1 else f'the first {len(failures)} tries'} "
                              f"failed, so generating this YAML can sometimes fail:\n"
                              f"{error_headline(failure_summary(failures[-1]))}")
        else:
            test.state = YAML_TEST_FAILED
            test.error = failure_summary(log)
            if len(failures) > 1:
                test.error = (f"Failed all {len(failures)} tries, each with a different random seed.\n"
                              + test.error)
        test.updated_at = utcnow()
        commit()


_GENERATOR_LINES = re.compile(r"^(Generation failed \(exit code -?\d+\)\.|Generating with \d+ player files .*)$")


def failure_summary(log: str) -> str:
    """The end of a failed test's log, where the error is, without the generator script's own status lines."""
    lines = [line for line in log.splitlines() if not _GENERATOR_LINES.match(line.strip())]
    return lobby_sandbox.summarize_log("\n".join(lines), lines=30, characters=4000)


TEST_STATE_NAMES = {0: "queued", 1: "running", 2: "passed", 3: "failed", 4: "waiting"}


def test_info(test: Any) -> dict[str, Any] | None:
    """A YAML's test for the lobby status."""
    if test is None:
        return None
    info: dict[str, Any] = {"state": TEST_STATE_NAMES.get(test.state, "queued")}
    if test.error:
        # a passed test's note says it failed on some tries: a warning, not an error
        info["warning" if info["state"] == "passed" else "error"] = test.error
    return info

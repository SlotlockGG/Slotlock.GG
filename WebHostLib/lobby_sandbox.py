"""Server generation for lobbies with custom APWorlds.

Custom APWorlds are Python code that anyone can upload, so they never run in the website itself. The lobby's download
package goes to deploy/lobby-generator/generate.py in the slotlock-lobby-generator container, which runs without
network access and sees only:

* a read-only copy of the generator code (hard links to the core and the bundled worlds, without the website's data,
  settings or uploads; bundled worlds that the lobby replaces with its own APWorld are left out), and
* the website's virtualenv, read-only.

The finished game comes back on stdout and is added to the lobby like an uploaded local generation.
"""
from __future__ import annotations

import concurrent.futures
import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from typing import Any
from uuid import UUID

from pony.orm import commit, db_session, select

from Utils import local_path

logger = logging.getLogger("lobby_sandbox")

# What the generator needs from the website's folder, besides the top-level .py files and compiled modules.
TOP_LEVEL_FILES = ("application.yaml", "requirements.txt", "manifest.json")
TOP_LEVEL_FOLDERS = ("apmw", "data", "lib", "rule_builder", os.path.join("deploy", "lobby-generator"))
INTERRUPTED_MESSAGE = "Generation was interrupted by a website restart. Please generate again."

_executor: concurrent.futures.ThreadPoolExecutor | None = None
_executor_lock = threading.Lock()
_running: set[UUID] = set()
_previous_state: dict[UUID, int] = {}

# One container at a time (the server has little memory to spare), and lobby generations go before test generations.
_container_condition = threading.Condition()
_container_busy = False
_generations_waiting = 0


class _ContainerSlot:
    def __init__(self, priority: bool) -> None:
        self.priority = priority

    def __enter__(self) -> None:
        global _container_busy, _generations_waiting
        with _container_condition:
            if self.priority:
                _generations_waiting += 1
            try:
                while _container_busy or (not self.priority and _generations_waiting):
                    _container_condition.wait()
            finally:
                if self.priority:
                    _generations_waiting -= 1
            _container_busy = True

    def __exit__(self, *exc_info: object) -> None:
        global _container_busy
        with _container_condition:
            _container_busy = False
            _container_condition.notify_all()


def enabled(config: dict[str, Any]) -> bool:
    return bool(config["LOBBY_SANDBOX_ENABLED"])


def is_running(lobby_id: UUID) -> bool:
    return lobby_id in _running


def start(config: dict[str, Any], lobby_id: UUID, previous_state: int) -> None:
    """Generate the lobby in the background. The caller has set it to LOBBY_GENERATING."""
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=max(1, int(config["LOBBY_SANDBOX_CONCURRENCY"])), thread_name_prefix="lobby-sandbox")
        _running.add(lobby_id)
        _previous_state[lobby_id] = previous_state
        _executor.submit(_job, config, lobby_id)


def recover_interrupted() -> int:
    """Reopen lobbies that a website restart left generating in a container (they have no Generation row)."""
    from .models import LOBBY_GENERATING, LOBBY_OPEN, Lobby, LobbyMessage
    with db_session:
        stuck = select(lobby for lobby in Lobby
                       if lobby.state == LOBBY_GENERATING and lobby.generation_id is None)[:]
        for lobby in stuck:
            if lobby.id in _running:
                continue
            lobby.state = LOBBY_OPEN
            LobbyMessage(lobby=lobby, player=None, sender_name="System", content=INTERRUPTED_MESSAGE)
        commit()
        return len(stuck)


def apworld_games(package: bytes) -> set[str]:
    """The games of the APWorlds in a lobby package (from each APWorld's archipelago.json)."""
    games: set[str] = set()
    with zipfile.ZipFile(io.BytesIO(package)) as outer:
        for name in outer.namelist():
            if not (name.startswith("custom_worlds/") and name.lower().endswith(".apworld")):
                continue
            try:
                with zipfile.ZipFile(io.BytesIO(outer.read(name))) as apworld:
                    for inner in apworld.namelist():
                        if inner.count("/") <= 1 and inner.rsplit("/", 1)[-1] == "archipelago.json":
                            game = json.loads(apworld.read(inner)).get("game")
                            if isinstance(game, str) and game:
                                games.add(game)
            except (zipfile.BadZipFile, ValueError, KeyError):
                continue
    return games


def replaced_world_folders(games: set[str]) -> set[str]:
    """Bundled world folders for games a lobby brings its own APWorld for. They are left out of the generator's
    copy, because the loader would otherwise keep the bundled folder and skip the uploaded APWorld."""
    import worlds
    from worlds.AutoWorld import AutoWorldRegister
    worlds.ensure_worlds_loaded(write_launcher_cache=False)
    folders = set()
    for game in games:
        world_type = AutoWorldRegister.world_types.get(game)
        module = getattr(world_type, "__module__", "").split(".")
        if len(module) >= 2 and module[0] == "worlds" and os.path.isdir(local_path("worlds", module[1])):
            folders.add(module[1])
    return folders


def _link(source: str, destination: str) -> str:
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)
    return destination


def build_tree(source_root: str, destination: str, left_out_worlds: set[str]) -> None:
    """Hard-link the generator code into destination: never the website's settings, database, uploads or logs."""
    os.makedirs(destination)
    ignore = shutil.ignore_patterns("__pycache__", ".*")
    for entry in os.scandir(source_root):
        if entry.is_file() and not entry.name.startswith(".") and \
                (entry.name.endswith((".py", ".so", ".pyd")) or entry.name in TOP_LEVEL_FILES):
            _link(entry.path, os.path.join(destination, entry.name))
    for folder in TOP_LEVEL_FOLDERS:
        if os.path.isdir(os.path.join(source_root, folder)):
            shutil.copytree(os.path.join(source_root, folder), os.path.join(destination, folder),
                            copy_function=_link, ignore=ignore)
    # Utils.user_path copies Players/ into the home folder when the code folder is read-only, as in the container.
    os.makedirs(os.path.join(destination, "Players"))
    os.makedirs(os.path.join(destination, "worlds"))
    for entry in os.scandir(os.path.join(source_root, "worlds")):
        if entry.name.startswith(".") or entry.name == "__pycache__" or entry.name in left_out_worlds:
            continue
        target = os.path.join(destination, "worlds", entry.name)
        if entry.is_dir():
            shutil.copytree(entry.path, target, copy_function=_link, ignore=ignore)
        elif entry.is_file():
            _link(entry.path, target)


def container_name(lobby_id: UUID, kind: str = "generation") -> str:
    return f"slotlock-lobby-{kind}-{lobby_id.hex[:16]}"


def build_command(config: dict[str, Any], lobby_id: UUID, tree: str, work: str, name: str | None = None,
                  cpus: object = None, memory: object = None) -> list[str]:
    script = os.path.join("deploy", "lobby-generator", "generate.py")
    if config["LOBBY_SANDBOX_RUNNER"] == "local":  # development only: runs the uploaded code unsandboxed
        return [sys.executable, os.path.join(tree, script), "--ap-root", tree, "--work", work]
    venv = config["LOBBY_SANDBOX_VENV"] or os.path.dirname(os.path.dirname(sys.executable))
    python = f"{venv}/bin/python"
    memory = str(memory or config["LOBBY_SANDBOX_MEMORY"])
    return [config["LOBBY_SANDBOX_DOCKER"], "run", "--rm", "-i",
            "--name", name or container_name(lobby_id),
            "--network", "none",
            "--cpus", str(cpus or config["LOBBY_SANDBOX_CPUS"]),
            "--memory", memory, "--memory-swap", memory,
            "--pids-limit", "1024",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "--read-only", "--tmpfs", "/tmp:size=256m",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "-v", f"{tree}:/ap:ro",
            "-v", f"{venv}:{venv}:ro",
            "-v", f"{work}:/work",
            config["LOBBY_SANDBOX_IMAGE"],
            python, f"/ap/{script}", "--ap-root", "/ap", "--work", "/work", "--python", python]


def run(config: dict[str, Any], lobby_id: UUID, package: bytes, *, kind: str = "generation",
        timeout: int | None = None, cpus: object = None, memory: object = None) -> tuple[bytes | None, str]:
    """Generate a lobby package. Returns the game file (or None) and the end of the generation log.
    kind "generation" is a lobby's real generation, which goes before any waiting "test" generation."""
    timeout = int(timeout or config["LOBBY_SANDBOX_TIMEOUT"])
    name = container_name(lobby_id, kind) if kind == "generation" else         f"slotlock-lobby-{kind}-{lobby_id.hex[:12]}-{os.urandom(3).hex()}"
    root = config["LOBBY_SANDBOX_WORKDIR"] or local_path("lobby_generation")
    os.makedirs(root, exist_ok=True)
    job = tempfile.mkdtemp(prefix="lobby-", dir=root)
    try:
        tree, work = os.path.join(job, "ap"), os.path.join(job, "work")
        os.makedirs(work)
        build_tree(local_path(), tree, replaced_world_folders(apworld_games(package)))
        command = build_command(config, lobby_id, tree, work, name, cpus, memory)
        with _ContainerSlot(priority=kind == "generation"):
            try:
                result = subprocess.run(command, input=package, capture_output=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                if config["LOBBY_SANDBOX_RUNNER"] != "local":
                    subprocess.run([config["LOBBY_SANDBOX_DOCKER"], "kill", name],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
                if timeout >= 120:
                    return None, f"Generation took longer than {timeout // 60} minutes and was stopped."
                return None, f"Generation took longer than {timeout} seconds and was stopped."
        log = result.stderr.decode("utf-8", "replace")
        if result.returncode == 0 and result.stdout:
            return result.stdout, log
        return None, log or f"The generator exited with code {result.returncode}."
    finally:
        shutil.rmtree(job, ignore_errors=True)


LOG_LINE_LIMIT = 500
_PROMPT = "Press enter to close."  # Generate.py asks for enter after an error; with no keyboard it fails with EOFError
_PROMPT_NOISE = ("Exception ignored in atexit callback", "EOFError: EOF when reading a line")


def clean_log(log: str) -> list[str]:
    """A generation log's lines without the noise around an error: the enter prompt and its EOFError, the list of
    every item placement a fill error appends, and the rest of overly long lines."""
    lines: list[str] = []
    after_placements = False
    for line in log.splitlines():
        line = line.replace(_PROMPT, "").rstrip()
        stripped = line.strip()
        if not stripped or stripped.startswith(_PROMPT_NOISE):
            continue
        if stripped == "All Placements:":
            after_placements = True
            continue
        if after_placements and stripped.startswith("[("):
            continue  # the placements, all on one line
        after_placements = False
        if len(line) > LOG_LINE_LIMIT:
            line = line[:LOG_LINE_LIMIT] + " …"
        lines.append(line)
    return lines


def summarize_log(log: str, lines: int = 12, characters: int = 1500) -> str:
    """The end of the generation log, where Generate.py reports what went wrong."""
    return "\n".join(clean_log(log)[-lines:])[-characters:]


def _job(config: dict[str, Any], lobby_id: UUID) -> None:
    from .api.lobby import LobbyPackageError, build_lobby_package
    from .models import Lobby
    game, log = None, ""
    try:
        with db_session:
            lobby = Lobby.get(id=lobby_id)
            package = build_lobby_package(lobby)[0] if lobby else None
        if package is not None:
            game, log = run(config, lobby_id, package)
    except LobbyPackageError as error:
        log = error.message
    except Exception as error:  # report it in the lobby instead of leaving it generating
        logger.exception("Generation of lobby %s failed", lobby_id)
        log = f"{type(error).__name__}: {error}"
    finally:
        _running.discard(lobby_id)
    _finish(lobby_id, game, log, _previous_state.pop(lobby_id, None))


def _finish(lobby_id: UUID, game: bytes | None, log: str, previous_state: int | None) -> None:
    from .api.lobby import attach_finished_game
    from .models import LOBBY_GENERATING, LOBBY_OPEN, Lobby, LobbyMessage
    with db_session:
        lobby = Lobby.get_for_update(id=lobby_id)
        if lobby is None or lobby.state != LOBBY_GENERATING:
            return  # closed or expired meanwhile
        if game is not None:
            try:
                attach_finished_game(lobby, game, "Seed generated! Room is ready.")
                commit()
                return
            except ValueError as error:
                log = str(error)
        lobby.state = previous_state if previous_state is not None else LOBBY_OPEN
        LobbyMessage(lobby=lobby, player=None, sender_name="System",
                     content=f"Generation failed:\n{summarize_log(log)}")
        commit()

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

import yaml

from Utils import local_path

logger = logging.getLogger("lobby_runner")

CODE_FILES = ("application.yaml", "requirements.txt", "manifest.json")
CODE_FOLDERS = ("worlds", "lib", "data", "apmw", "rule_builder", os.path.join("deploy", "lobby-runner"))
SKIPPED_NAMES = {"__pycache__", ".git", ".pytest_cache"}


@dataclass
class Run:
    yamls: dict[str, bytes]
    world_files: list[tuple[str, str]] = field(default_factory=list)
    replaced_games: set[str] = field(default_factory=set)
    meta: dict[str, Any] = field(default_factory=dict)
    meta_yaml: str = ""
    kind: str = "check"  # "check", "generation", "logic" or "latejoin"
    seed: int | None = None
    extra_files: dict[str, bytes] = field(default_factory=dict)  # more files for the work folder
    code_root: str | None = None  # the game code to use, if not the website's current code


@dataclass
class Result:
    ok: bool
    archive: bytes | None
    log: str
    timed_out: bool = False


def enabled(config: dict[str, Any]) -> bool:
    return config.get("LOBBY_RUNNER", "off") in ("docker", "local")


_condition = threading.Condition()
_busy = False
_generations_waiting = 0


class _Turn:
    def __init__(self, generation: bool) -> None:
        self.generation = generation

    def __enter__(self) -> None:
        global _busy, _generations_waiting
        with _condition:
            if self.generation:
                _generations_waiting += 1
            try:
                while _busy or (not self.generation and _generations_waiting):
                    _condition.wait()
            finally:
                if self.generation:
                    _generations_waiting -= 1
            _busy = True

    def __exit__(self, *exc: object) -> None:
        global _busy
        with _condition:
            _busy = False
            _condition.notify_all()


def generations_waiting() -> bool:
    with _condition:
        return _generations_waiting > 0


def run(config: dict[str, Any], job: Run) -> Result:
    generation = job.kind in ("generation", "latejoin")
    timeout = int(config["LOBBY_GENERATION_TIMEOUT" if generation else "LOBBY_CHECK_TIMEOUT"])
    with _Turn(generation):
        base = config.get("LOBBY_RUNNER_WORKDIR") or os.path.join(local_path(), "lobby_runs")
        os.makedirs(base, exist_ok=True)
        folder = tempfile.mkdtemp(prefix=f"{job.kind}-", dir=base)
        try:
            return _run_in(config, job, folder, timeout)
        except Exception as error:
            logger.exception("Lobby %s run failed to start", job.kind)
            return Result(False, None, f"The generator could not be started: {error}")
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def _run_in(config: dict[str, Any], job: Run, folder: str, timeout: int) -> Result:
    code = os.path.join(folder, "ap")
    work = os.path.join(folder, "work")
    _copy_code(code, _replaced_world_folders(job.replaced_games), job.code_root)
    os.makedirs(os.path.join(work, "Players"))
    os.makedirs(os.path.join(work, "worlds"))
    os.makedirs(os.path.join(work, "output"))
    for name, content in job.yamls.items():
        with open(os.path.join(work, "Players", name), "wb") as file:
            file.write(content)
    for module, path in job.world_files:
        shutil.copyfile(path, os.path.join(work, "worlds", f"{module}.apworld"))
    if job.meta_yaml.strip():
        with open(os.path.join(work, "meta.yaml"), "w", encoding="utf-8") as file:
            file.write(job.meta_yaml)
    with open(os.path.join(work, "host.yaml"), "w", encoding="utf-8") as file:
        yaml.safe_dump(_host_settings(job.meta), file)
    for name, content in job.extra_files.items():
        with open(os.path.join(work, name), "wb") as file:
            file.write(content)
    options = ["--mode", job.kind if job.kind in ("logic", "latejoin") else "generate"]
    if job.seed is not None:
        options += ["--seed", str(job.seed)]

    runner = config.get("LOBBY_RUNNER", "off")
    if runner == "docker":
        command, name = _docker_command(config, job, code, work)
        command += options
    else:
        python = sys.executable
        command = [python, os.path.join(code, "deploy", "lobby-runner", "run.py"),
                   "--ap-root", code, "--work", work, "--python", python, *options]
        name = None
    try:
        process = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as expired:
        if name:
            subprocess.run([config["LOBBY_RUNNER_DOCKER"], "kill", name], capture_output=True)
        output = (expired.stdout or b"") + (expired.stderr or b"")
        minutes = max(1, timeout // 60)
        return Result(False, None, output.decode("utf-8", "replace") +
                      f"\nGeneration took longer than {minutes} minutes and was stopped.", timed_out=True)
    log = (process.stdout + process.stderr).decode("utf-8", "replace")
    output = os.path.join(work, "output")
    if job.kind == "logic":
        answer = os.path.join(output, "logic.json")
        if process.returncode != 0 or not os.path.exists(answer):
            return Result(False, None, log)
        with open(answer, "rb") as file:
            return Result(True, file.read(), log)
    archives = sorted(name for name in os.listdir(output) if name.startswith("AP_") and name.endswith(".zip"))
    if process.returncode != 0 or not archives:
        return Result(False, None, log)
    with open(os.path.join(output, archives[-1]), "rb") as file:
        return Result(True, file.read(), log)


def _docker_command(config: dict[str, Any], job: Run, code: str, work: str) -> tuple[list[str], str]:
    generation = job.kind in ("generation", "logic", "latejoin")  # a logic run rebuilds a whole multiworld, so it gets as much
    venv = config.get("LOBBY_RUNNER_VENV") or sys.prefix
    python = os.path.join(venv, "bin", "python")
    name = f"slotlock-lobby-{job.kind}-{uuid.uuid4().hex[:12]}"
    command = [config["LOBBY_RUNNER_DOCKER"], "run", "--rm", "-i", "--name", name,
               "--network", "none",
               "--cpus", str(config["LOBBY_GENERATION_CPUS" if generation else "LOBBY_CHECK_CPUS"]),
               "--memory", str(config["LOBBY_GENERATION_MEMORY" if generation else "LOBBY_CHECK_MEMORY"]),
               "--memory-swap", str(config["LOBBY_GENERATION_MEMORY" if generation else "LOBBY_CHECK_MEMORY"]),
               "--pids-limit", "1024", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
               "--read-only", "--tmpfs", "/tmp:size=256m"]
    if hasattr(os, "getuid"):
        command += ["--user", f"{os.getuid()}:{os.getgid()}"]
    command += ["-v", f"{code}:/ap:ro", "-v", f"{venv}:{venv}:ro", "-v", f"{work}:/work",
                config["LOBBY_RUNNER_IMAGE"], python, "/ap/deploy/lobby-runner/run.py",
                "--ap-root", "/ap", "--work", "/work", "--python", python]
    return command, name


def _host_settings(meta: dict[str, Any]) -> dict[str, Any]:
    server = dict(meta.get("server_options", {}))
    generator = dict(meta.get("generator_options", {}))
    server_settings = {key: server[key] for key in ("hint_cost", "release_mode", "collect_mode", "remaining_mode",
                                                    "countdown_mode", "hint_mode", "release_threshold")
                       if key in server}
    server_settings["disable_item_cheat"] = not server.get("item_cheat", False)
    server_settings["server_password"] = server.get("server_password") or None
    return {
        "server_options": server_settings,
        "generator": {
            "spoiler": int(generator.get("spoiler", 0)),
            "race": int(bool(generator.get("race", False))),
            "plando_options": ", ".join(meta.get("plando_options", [])),
            "progression_equalization": int(generator.get("progression_equalization", 0)),
        },
    }


def _replaced_world_folders(games: set[str]) -> set[str]:
    if not games:
        return set()
    from worlds.AutoWorld import AutoWorldRegister
    folders = set()
    for game in games:
        parts = getattr(AutoWorldRegister.world_types.get(game), "__module__", "").split(".")
        if len(parts) >= 2 and parts[0] == "worlds" and os.path.isdir(local_path("worlds", parts[1])):
            folders.add(parts[1])
    return folders


def _copy_code(target: str, skipped_worlds: set[str], root: str | None = None) -> None:
    root = root or local_path()
    os.makedirs(target)
    for entry in os.scandir(root):
        if entry.is_file() and (entry.name.endswith((".py", ".pyd", ".so")) or entry.name in CODE_FILES):
            _link(entry.path, os.path.join(target, entry.name))
    for folder in CODE_FOLDERS:
        source = os.path.join(root, folder)
        if not os.path.isdir(source):
            continue
        for directory, subdirectories, files in os.walk(source):
            relative = os.path.relpath(directory, root)
            subdirectories[:] = [name for name in subdirectories if name not in SKIPPED_NAMES and not (
                relative == "worlds" and name in skipped_worlds)]
            os.makedirs(os.path.join(target, relative), exist_ok=True)
            for name in files:
                if relative == "worlds" and name.endswith(".apworld") and name[:-8] in skipped_worlds:
                    continue
                _link(os.path.join(directory, name), os.path.join(target, relative, name))
    for folder in ("Players", os.path.join("data", "sprites"), os.path.join("data", "lua")):
        os.makedirs(os.path.join(target, folder), exist_ok=True)
    if os.path.abspath(root) != os.path.abspath(local_path()):
        # A snapshot of older game code still runs the current runner scripts (the replay's checks, for one)
        scripts = os.path.join(local_path(), "deploy", "lobby-runner")
        os.makedirs(os.path.join(target, "deploy", "lobby-runner"), exist_ok=True)
        for entry in os.scandir(scripts):
            if entry.is_file() and entry.name.endswith(".py"):
                destination = os.path.join(target, "deploy", "lobby-runner", entry.name)
                if os.path.exists(destination):
                    os.remove(destination)
                _link(entry.path, destination)


def _link(source: str, destination: str) -> None:
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)

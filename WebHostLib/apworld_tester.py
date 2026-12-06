"""Runs queued apworld submissions through the tester (deploy/apworld-tester), one container each.

Submissions are untrusted code, so by default they run in Docker with no network, dropped
capabilities and CPU/memory/process limits. The apworld goes in on stdin; the container prints
progress lines on stderr and a .tar.gz with result.json on stdout.
"""
from __future__ import annotations

import io
import json
import logging
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from collections import deque
from typing import Any
from uuid import UUID

from pony.orm import db_session, select

from Utils import local_path, utcnow
from .models import (ApworldSubmission, SUBMISSION_REPLACED, version_key, SUBMISSION_ERROR, SUBMISSION_FAILED, SUBMISSION_PASSED, SUBMISSION_QUEUED,
                     SUBMISSION_RUNNING)

logger = logging.getLogger("ApworldTester")
MAX_OUTPUT_BYTES = 256 * 1024 * 1024
_claim_lock = threading.Lock()
STOPPING_PROGRESS = "Stopping (an admin stopped this test)"
STOPPED_ERROR = "An admin stopped this test before it finished. It can be tested again from the admin page."
_running: dict[UUID, subprocess.Popen] = {}  # submissions this process is testing right now
_stop = threading.Event()
TESTER_DIR = local_path("deploy", "apworld-tester")
# Worlds the core needs; everything else is left out of a local test copy, as in the tester image.
CORE_WORLDS = {"generic", "tracker", "tracker_addons", "_bizhawk", "_manual"}


def start(config: dict[str, Any]) -> None:
    """Start the worker threads (called once by WebHost.py when APWORLD_TESTS_ENABLED is set)."""
    if config["APWORLD_TESTS_RUNNER"] == "local":
        logger.warning("APWORLD_TESTS_RUNNER is 'local': submitted apworlds run unsandboxed on this machine. "
                       "Only use this for development.")
    if config["APWORLD_TESTS_RUNNER"] == "github":
        from . import apworld_github
        apworld_github.clean_up(config)
    with db_session:
        # Runs cut off by a restart start over.
        for submission in select(s for s in ApworldSubmission if s.state == SUBMISSION_RUNNING):
            submission.state = SUBMISSION_QUEUED
            submission.progress = "Queued again after a server restart"
    from . import release_inclusion
    if release_inclusion.enabled(config):
        threading.Thread(target=_watch_releases, args=(config,), name="ReleaseWatcher", daemon=True).start()
    for number in range(max(1, int(config["APWORLD_TESTS_CONCURRENCY"]))):
        threading.Thread(target=_worker, args=(config,), name=f"ApworldTester{number}", daemon=True).start()


def mark_released(config: dict[str, Any]) -> int:
    """Mark included worlds that a published release now contains as released. Returns how many changed."""
    from . import release_inclusion
    from .models import ReleaseInclusion
    with db_session:
        pending = {i.commit: i.id for i in ReleaseInclusion.select(lambda i: i.state == "included") if i.commit}
    if not pending:
        return 0
    found = release_inclusion.released_in(config, list(pending))
    with db_session:
        for commit, tag in found.items():
            inclusion = ReleaseInclusion.get(id=pending[commit])
            if inclusion is not None and inclusion.state == "included":
                inclusion.state = release_inclusion.RELEASED_PREFIX + tag
    if found:
        logger.info("Marked %d included world(s) as released", len(found))
    return len(found)


def _watch_releases(config: dict[str, Any]) -> None:
    while not _stop.is_set():
        try:
            mark_released(config)
        except Exception:
            logger.exception("Checking which included worlds were released failed")
        _stop.wait(max(60, int(config["APWORLD_RELEASE_CHECK_SECONDS"])))


def stop() -> None:
    _stop.set()


def _worker(config: dict[str, Any]) -> None:
    while not _stop.is_set():
        try:
            submission_id = _claim_next()
            if submission_id is None:
                _stop.wait(5)
                continue
            run_submission(config, submission_id)
        except Exception:
            logger.exception("Apworld tester worker error")
            _stop.wait(5)


def _claim_next() -> UUID | None:
    with _claim_lock, db_session:
        submission = select(s for s in ApworldSubmission if s.state == SUBMISSION_QUEUED) \
            .order_by(ApworldSubmission.created).first()
        if submission is None:
            return None
        submission.state = SUBMISSION_RUNNING
        submission.started = utcnow()
        submission.finished = None
        submission.progress = "Starting"
        return submission.id


def request_stop(config: dict[str, Any], submission_id: UUID) -> None:
    """Stop a running test. The caller first sets the submission's progress to STOPPING_PROGRESS, so the
    worker records it as stopped by an admin even when it runs in another process."""
    if config["APWORLD_TESTS_RUNNER"] == "github":
        return  # the worker sees the stop request and cancels the GitHub run
    if config["APWORLD_TESTS_RUNNER"] != "local":
        try:
            subprocess.run([config["APWORLD_TESTS_DOCKER"], "kill", _container_name(submission_id)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            logger.exception("Could not stop the container of submission %s", submission_id)
    process = _running.get(submission_id)
    if process is not None and process.poll() is None:
        process.kill()


def _stop_was_requested(submission_id: UUID) -> bool:
    with db_session:
        submission = ApworldSubmission.get(id=submission_id)
        return submission is not None and submission.progress == STOPPING_PROGRESS


def _container_name(submission_id: UUID) -> str:
    return f"slotlock-apworld-test-{submission_id.hex[:16]}"


def build_command(config: dict[str, Any], submission_id: UUID, local_root: str | None = None) -> list[str]:
    tester_args = ["--runs-full", str(config["APWORLD_TESTS_RUNS_FULL"]),
                   "--runs-check", str(config["APWORLD_TESTS_RUNS_CHECK"]),
                   "--jobs", str(config["APWORLD_TESTS_JOBS"]),
                   "--generation-timeout", str(config["APWORLD_TESTS_GENERATION_TIMEOUT"])]
    for check, rate in (config["APWORLD_TESTS_FAILURE_LIMITS"] or {}).items():
        tester_args += ["--failure-limit", f"{check}={rate}"]
    for check in config["APWORLD_TESTS_ADVISORY_CHECKS"] or []:
        tester_args += ["--advisory", check]
    if config["APWORLD_TESTS_RUNNER"] == "local":
        return [sys.executable, os.path.join(TESTER_DIR, "run_tests.py"), "--ap-root", local_root,
                "--fuzzer-dir", config["APWORLD_TESTS_FUZZER_DIR"], *tester_args]
    memory = str(config["APWORLD_TESTS_MEMORY"])
    return [config["APWORLD_TESTS_DOCKER"], "run", "--rm", "-i",
            "--name", _container_name(submission_id),
            "--network", "none",
            "--cpus", str(config["APWORLD_TESTS_CPUS"]),
            # Low CPU priority: the tests can use every core, but the website and game rooms come first.
            "--cpu-shares", str(config["APWORLD_TESTS_CPU_SHARES"]),
            "--memory", memory, "--memory-swap", memory,
            "--pids-limit", "2048",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            config["APWORLD_TESTS_IMAGE"], *tester_args]


def _prepare_local_root() -> str:
    """A throwaway copy of the core with only the built-in worlds, like the tester image."""
    root = tempfile.mkdtemp(prefix="apworld-tester-root-")
    source = local_path()
    skip_top = {".git", ".github", "build", "dist", "venv", ".venv", "custom_worlds", "Players", "output", "logs",
                "fuzz_output", "deploy", "docs", "SNI", "setups"}

    def ignore(directory: str, names: list[str]) -> set[str]:
        ignored = {name for name in names
                   if name == "__pycache__" or name.endswith((".pyc", ".apworld", ".exe", ".db3"))}
        relative = os.path.relpath(directory, source)
        if relative == ".":
            ignored |= skip_top & set(names)
            # Without the source, the core uses its pure Python fallback instead of compiling _speedups
            # in every fuzzer worker at once (which fails on Windows). The tester image ships it compiled.
            ignored |= {name for name in names if name.startswith("_speedups")}
        elif relative == "worlds":
            ignored |= {name for name in names if os.path.isdir(os.path.join(directory, name))
                        and name not in CORE_WORLDS}
        elif relative == os.path.join("WebHostLib", "static"):
            ignored |= set(names)
        return ignored

    shutil.copytree(source, root, ignore=ignore, dirs_exist_ok=True)
    return root


def run_submission(config: dict[str, Any], submission_id: UUID) -> None:
    with db_session:
        data = ApworldSubmission[submission_id].apworld
    local_root = _prepare_local_root() if config["APWORLD_TESTS_RUNNER"] == "local" else None
    try:
        state, progress, result, report, error = _run(config, submission_id, data, local_root)
    finally:
        if local_root:
            shutil.rmtree(local_root, ignore_errors=True)
    with db_session:
        submission = ApworldSubmission.get(id=submission_id)
        if submission is None:  # deleted while it ran
            return
        submission.state = state
        submission.progress = progress
        submission.result = json.dumps(result) if result is not None else None
        submission.report = report
        submission.error = error
        submission.finished = utcnow()
        if result:
            submission.game = result.get("game") or submission.game
        # A newer version of the world arrived while this one was being tested
        own = version_key(submission.world_version)
        if own is not None:
            for other in select(s for s in ApworldSubmission if s.module == submission.module
                                and s.id != submission.id and s.state != SUBMISSION_REPLACED):
                other_key = version_key(other.world_version)
                if other_key is not None and other_key > own:
                    submission.state = SUBMISSION_REPLACED
                    submission.progress = f"Replaced by version {other.world_version}"
                    break
    logger.info("Apworld submission %s finished: %s", submission_id, progress)


def _run(config: dict[str, Any], submission_id: UUID, data: bytes, local_root: str | None
         ) -> tuple[int, str, dict | None, bytes | None, str | None]:
    if config["APWORLD_TESTS_RUNNER"] == "github":
        from . import apworld_github
        return apworld_github.run(config, submission_id, data)
    if config["APWORLD_TESTS_RUNNER"] != "local":
        subprocess.run([config["APWORLD_TESTS_DOCKER"], "rm", "-f", _container_name(submission_id)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    command = build_command(config, submission_id, local_root)
    try:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        return SUBMISSION_ERROR, "Could not start the tester", None, None, f"{command[0]}: {e}"
    _running[submission_id] = process
    try:
        return _collect(config, submission_id, data, process)
    finally:
        _running.pop(submission_id, None)


def _collect(config: dict[str, Any], submission_id: UUID, data: bytes, process: subprocess.Popen
             ) -> tuple[int, str, dict | None, bytes | None, str | None]:

    stdout = bytearray()
    stderr_tail: deque[str] = deque(maxlen=200)

    def feed() -> None:
        try:
            process.stdin.write(data)
            process.stdin.close()
        except OSError:
            pass

    def collect() -> None:
        while chunk := process.stdout.read(65536):
            if len(stdout) < MAX_OUTPUT_BYTES:
                stdout.extend(chunk)

    def watch_progress() -> None:
        for raw in process.stderr:
            line = raw.decode("utf-8", errors="replace").rstrip()
            if not line.startswith("@@progress "):
                stderr_tail.append(line)
                continue
            try:
                step = json.loads(line[len("@@progress "):])
            except ValueError:
                continue
            _set_progress(submission_id, _describe(step))

    threads = [threading.Thread(target=target, daemon=True) for target in (feed, collect, watch_progress)]
    for thread in threads:
        thread.start()
    timed_out = False
    try:
        process.wait(timeout=config["APWORLD_TESTS_MAX_SECONDS"])
    except subprocess.TimeoutExpired:
        timed_out = True
        if config["APWORLD_TESTS_RUNNER"] != "local":
            subprocess.run([config["APWORLD_TESTS_DOCKER"], "kill", _container_name(submission_id)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        process.kill()
        process.wait()
    for thread in threads:
        thread.join(timeout=30)

    log_tail = "\n".join(stderr_tail)
    if _stop_was_requested(submission_id):
        return SUBMISSION_FAILED, "Stopped by an admin", None, None, STOPPED_ERROR
    if timed_out:
        hours = config["APWORLD_TESTS_MAX_SECONDS"] / 3600
        return SUBMISSION_FAILED, f"Stopped after {hours:g} hours", None, None, \
            f"The test run took longer than {hours:g} hours.\n\n{log_tail}"
    try:
        report = bytes(stdout)
        with tarfile.open(fileobj=io.BytesIO(report), mode="r:gz") as tar:
            result = json.load(tar.extractfile("./result.json"))
    except (tarfile.TarError, KeyError, AttributeError, ValueError):
        return SUBMISSION_ERROR, "The tester did not return a result", None, None, \
            f"Exit code {process.returncode}.\n\n{log_tail}"
    if result.get("passed"):
        return SUBMISSION_PASSED, "Passed", result, report, None
    return SUBMISSION_FAILED, "Failed", result, report, result.get("error")


def _describe(step: dict) -> str:
    position = f"step {step['index']} of {step['total']}" if "index" in step else ""
    if step.get("step") == "unit":
        return f"Running unit tests ({position})"
    if step.get("step") == "fuzz":
        return f"Fuzzing: {step.get('variant')}, {step.get('runs')} generations ({position})"
    if step.get("step") == "done":
        return "Collecting results"
    return "Setting up"


def _set_progress(submission_id: UUID, text: str) -> None:
    with db_session:
        submission = ApworldSubmission.get(id=submission_id)
        if submission is not None and submission.state == SUBMISSION_RUNNING \
                and submission.progress != STOPPING_PROGRESS:
            submission.progress = text

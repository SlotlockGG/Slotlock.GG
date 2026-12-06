"""Apworld submission tests on GitHub Actions (APWORLD_TESTS_RUNNER: "github").

For each submission the website starts .github/workflows/apworld-submission.yml with a random key. The workflow runs
the unit tests and every fuzz variant on separate runners at the same time. Each runner downloads the apworld from
this website and posts its part of the result back; once every part is in, they are merged into one result, the same
as the tester container gives. Both endpoints need APWORLD_TESTS_GITHUB_SECRET, which is also a repository secret.
"""
from __future__ import annotations

import hmac
import io
import json
import logging
import os
import re
import secrets
import shutil
import tarfile
import tempfile
import time
from datetime import timedelta
from typing import Any
from uuid import UUID

import requests
from flask import abort, request, send_file

from Utils import utcnow
from . import app

logger = logging.getLogger("ApworldTester")
WORKFLOW = "apworld-submission.yml"
# The unit tests and the tester's fuzz variants (deploy/apworld-tester/run_tests.py), in the order results show them
PARTS = ["unit", "default", "no-restrictive-starts", "check-collect-accessibility", "check-determinism",
         "check-gerpocalypse", "check-indirect-conditions", "check-item-location-count", "check-lambda-capture",
         "check-placement-item-location-refs", "check-static-output-placement", "check-ut"]
_KEY = re.compile(r"[0-9a-f]{24}")
START_TIMEOUT = 15 * 60  # seconds for GitHub to show the run
GITHUB_API = "https://api.github.com"


def _workdir(config: dict[str, Any]) -> str:
    return config["APWORLD_TESTS_GITHUB_WORKDIR"] or os.path.abspath("apworld-github-runs")


def _run_dir(config: dict[str, Any], key: str) -> str | None:
    if not _KEY.fullmatch(key):
        return None
    path = os.path.join(_workdir(config), key)
    return path if os.path.isdir(path) else None


def _api(config: dict[str, Any], method: str, path: str, **kwargs) -> requests.Response:
    response = requests.request(method, f"{GITHUB_API}/repos/{config['APWORLD_TESTS_GITHUB_REPO']}{path}",
                                headers={"Authorization": f"Bearer {config['APWORLD_TESTS_GITHUB_TOKEN']}",
                                         "Accept": "application/vnd.github+json",
                                         "X-GitHub-Api-Version": "2022-11-28"},
                                timeout=30, **kwargs)
    response.raise_for_status()
    return response


def tester_args(config: dict[str, Any]) -> list[str]:
    args = ["--runs-full", str(config["APWORLD_TESTS_RUNS_FULL"]),
            "--runs-check", str(config["APWORLD_TESTS_RUNS_CHECK"]),
            "--generation-timeout", str(config["APWORLD_TESTS_GENERATION_TIMEOUT"])]
    for check, rate in (config["APWORLD_TESTS_FAILURE_LIMITS"] or {}).items():
        args += ["--failure-limit", f"{check}={rate}"]
    for check in config["APWORLD_TESTS_ADVISORY_CHECKS"] or []:
        args += ["--advisory", check]
    return args


def clean_up(config: dict[str, Any], max_age: float = 24 * 3600) -> None:
    """Remove the folders of runs that ended a long time ago (for example cut off by a restart)."""
    workdir = _workdir(config)
    if not os.path.isdir(workdir):
        return
    for name in os.listdir(workdir):
        path = os.path.join(workdir, name)
        try:
            if time.time() - os.path.getmtime(path) > max_age:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


Outcome = tuple[int, str, "dict | None", "bytes | None", "str | None"]


def run(config: dict[str, Any], submission_id: UUID, data: bytes) -> Outcome:
    """Test a submission on GitHub; returns (state, progress, result, report, error) like the tester container."""
    from .apworld_tester import STOPPED_ERROR, _set_progress, _stop_was_requested
    from .models import SUBMISSION_ERROR, SUBMISSION_FAILED
    if not (config["APWORLD_TESTS_GITHUB_TOKEN"] and config["APWORLD_TESTS_GITHUB_SECRET"]
            and config["APWORLD_TESTS_GITHUB_SITE"]):
        return SUBMISSION_ERROR, "The GitHub tester is not set up", None, None, \
            "APWORLD_TESTS_GITHUB_TOKEN, APWORLD_TESTS_GITHUB_SECRET and APWORLD_TESTS_GITHUB_SITE must be set."
    key = secrets.token_hex(12)
    folder = os.path.join(_workdir(config), key)
    os.makedirs(os.path.join(folder, "parts"))
    with open(os.path.join(folder, "submission.apworld"), "wb") as f:
        f.write(data)
    try:
        started = utcnow()
        try:
            _api(config, "POST", f"/actions/workflows/{WORKFLOW}/dispatches", json={
                "ref": config["APWORLD_TESTS_GITHUB_REF"],
                "inputs": {"key": key, "site": config["APWORLD_TESTS_GITHUB_SITE"].rstrip("/"),
                           "tester_args": " ".join(tester_args(config))}})
        except requests.RequestException as e:
            return SUBMISSION_ERROR, "Could not start the test on GitHub", None, None, f"GitHub: {e}"
        _set_progress(submission_id, "Waiting for GitHub to start the test")
        logger.info("Apworld submission %s: started GitHub test run %s", submission_id, key)
        run_info: dict | None = None
        deadline = time.monotonic() + config["APWORLD_TESTS_MAX_SECONDS"]
        poll = max(1.0, float(config["APWORLD_TESTS_GITHUB_POLL_SECONDS"]))
        start_deadline = time.monotonic() + START_TIMEOUT
        while True:
            done = _finished_parts(folder)
            if len(done) == len(PARTS):
                return _merge(folder, run_info)
            if _stop_was_requested(submission_id):
                _cancel(config, run_info or _find_run(config, key, started))
                return SUBMISSION_FAILED, "Stopped by an admin", None, None, STOPPED_ERROR
            if time.monotonic() > deadline:
                _cancel(config, run_info or _find_run(config, key, started))
                hours = config["APWORLD_TESTS_MAX_SECONDS"] / 3600
                return SUBMISSION_FAILED, f"Stopped after {hours:g} hours", None, None, \
                    f"The test run on GitHub took longer than {hours:g} hours."
            try:
                run_info = _refresh_run(config, key, started, run_info)
            except requests.RequestException as e:
                logger.warning("Apworld submission %s: checking the GitHub run failed: %s", submission_id, e)
            if run_info is None:
                if time.monotonic() > start_deadline:
                    return SUBMISSION_ERROR, "GitHub did not start the test", None, None, \
                        f"The test run did not show up on GitHub within {START_TIMEOUT // 60} minutes."
            elif run_info.get("status") == "completed":
                # Every job posts its part before it ends; give a late request a moment anyway.
                time.sleep(min(poll, 5))
                done = _finished_parts(folder)
                if len(done) == len(PARTS):
                    return _merge(folder, run_info)
                return _incomplete(folder, run_info, done)
            else:
                _set_progress(submission_id, f"Testing on GitHub: {len(done)} of {len(PARTS)} checks done")
            time.sleep(poll)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _finished_parts(folder: str) -> set[str]:
    names = os.listdir(os.path.join(folder, "parts"))
    return {name.split(".", 1)[0] for name in names if name.endswith((".tar.gz", ".failed"))}


def _find_run(config: dict[str, Any], key: str, started) -> dict | None:
    since = (started - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = _api(config, "GET", f"/actions/workflows/{WORKFLOW}/runs",
                params={"event": "workflow_dispatch", "created": f">={since}", "per_page": 100}).json()
    for found in runs.get("workflow_runs", []):
        if found.get("display_title") == f"apworld submission {key}":
            return found
    return None


def _refresh_run(config: dict[str, Any], key: str, started, run_info: dict | None) -> dict | None:
    if run_info is None:
        return _find_run(config, key, started)
    return _api(config, "GET", f"/actions/runs/{run_info['id']}").json()


def _cancel(config: dict[str, Any], run_info: dict | None) -> None:
    if run_info is None:
        return
    try:
        _api(config, "POST", f"/actions/runs/{run_info['id']}/cancel")
    except requests.RequestException as e:
        logger.warning("Could not cancel GitHub run %s: %s", run_info.get("id"), e)


def _part_result(path: str) -> dict:
    with tarfile.open(path, mode="r:gz") as tar:
        return json.load(tar.extractfile("./result.json"))


def _failure_log(folder: str, part: str) -> str:
    path = os.path.join(folder, "parts", f"{part}.failed")
    if not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()[-3000:]


def _incomplete(folder: str, run_info: dict | None, done: set[str]) -> Outcome:
    from .models import SUBMISSION_ERROR
    missing = [part for part in PARTS if part not in done]
    lines = [f"The test run on GitHub ended ({run_info.get('conclusion') if run_info else 'unknown'}) "
             f"without a result for: {', '.join(missing)}."]
    if run_info and run_info.get("html_url"):
        lines.append(f"Run: {run_info['html_url']}")
    return SUBMISSION_ERROR, "The tester did not return a result", None, None, "\n".join(lines)


def _merge(folder: str, run_info: dict | None) -> Outcome:
    """One result and report from the parts, laid out as the tester container's (result.json, unit.*, fuzz/...)."""
    from .models import SUBMISSION_ERROR, SUBMISSION_FAILED, SUBMISSION_PASSED
    results: dict[str, dict] = {}
    failed: list[str] = []
    merged_dir = tempfile.mkdtemp(prefix="apworld-merge-")
    try:
        for part in PARTS:
            path = os.path.join(folder, "parts", f"{part}.tar.gz")
            if not os.path.isfile(path):
                failed.append(part)
                continue
            try:
                results[part] = _part_result(path)
                with tarfile.open(path, mode="r:gz") as tar:
                    members = [m for m in tar.getmembers() if m.name not in ("./result.json", ".")]
                    tar.extractall(merged_dir, members=members, filter="data")
            except (tarfile.TarError, KeyError, AttributeError, ValueError, OSError):
                failed.append(part)
        if failed:
            # The apworld itself may be invalid: every part then reports the same error.
            errors = [result["error"] for result in results.values() if result.get("error")]
            if errors:
                return SUBMISSION_FAILED, "Failed", results[next(iter(results))], None, errors[0]
            logs = "\n\n".join(f"{part}:\n{_failure_log(folder, part)}" for part in failed if _failure_log(folder, part))
            return SUBMISSION_ERROR, "The tester did not return a result", None, None, \
                f"No result from GitHub for: {', '.join(failed)}.\n\n{logs}".strip()

        base = results["unit"]
        result = {key: value for key, value in base.items() if key != "fuzz"}
        result["settings"] = {**base.get("settings", {}), "only": None, "runner": "github"}
        if run_info and run_info.get("html_url"):
            result["github_run"] = run_info["html_url"]
        unit = base.get("unit")
        if base.get("error"):
            result["fuzz"], result["passed"] = [], False
        elif unit and "error" in unit and not unit.get("game"):
            result["fuzz"], result["passed"] = [], False
        else:
            result["fuzz"] = [variant for part in PARTS[1:] for variant in results[part].get("fuzz", [])]
            result["game"] = result.get("game") or next(
                (r.get("game") for r in results.values() if r.get("game")), None)
            result["passed"] = bool(unit and unit.get("passed")) and all(
                variant["passed"] or variant.get("advisory") for variant in result["fuzz"])
        with open(os.path.join(merged_dir, "result.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1)
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            tar.add(merged_dir, arcname=".")
        report = buffer.getvalue()
    finally:
        shutil.rmtree(merged_dir, ignore_errors=True)
    if result["passed"]:
        return SUBMISSION_PASSED, "Passed", result, report, None
    return SUBMISSION_FAILED, "Failed", result, report, result.get("error")


# Endpoints for the GitHub runners

def _authorized() -> bool:
    secret = app.config["APWORLD_TESTS_GITHUB_SECRET"]
    if not secret or app.config["APWORLD_TESTS_RUNNER"] != "github":
        return False
    header = request.headers.get("Authorization", "")
    return hmac.compare_digest(header.encode(), f"Bearer {secret}".encode())


@app.route("/api/apworld-tests/github/<key>/apworld")
def github_tester_apworld(key: str):
    folder = _run_dir(app.config, key) if _authorized() else None
    if folder is None:
        abort(404)
    with open(os.path.join(folder, "submission.apworld"), "rb") as f:
        data = f.read()
    return send_file(io.BytesIO(data), mimetype="application/zip", download_name="submission.apworld")


@app.route("/api/apworld-tests/github/<key>/part/<part>", methods=["POST"])
def github_tester_part(key: str, part: str):
    folder = _run_dir(app.config, key) if _authorized() else None
    if folder is None or part not in PARTS:
        abort(404)
    extension = "failed" if request.args.get("failed") else "tar.gz"
    target = os.path.join(folder, "parts", f"{part}.{extension}")
    temporary = f"{target}.{secrets.token_hex(4)}.tmp"
    with open(temporary, "wb") as f:
        f.write(request.get_data(cache=False))
    os.replace(temporary, target)
    return {"received": part}

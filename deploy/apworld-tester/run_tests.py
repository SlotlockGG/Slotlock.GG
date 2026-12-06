"""Test one submitted apworld: unit tests, then the Archipelago Index's fuzz variants.

Runs inside the tester container (see Dockerfile), started by the website for each submission.
  stdin:  the .apworld file
  stdout: a .tar.gz with result.json and the logs/reports
  stderr: progress lines starting with "@@progress " (JSON), plus plain log lines

The checks mirror the Archipelago Index CI (ionium-ap/Archipelago-index, as run by
https://aptests.ionium.fyi): its unit test harness and its 11 fuzz variants, using
ionium-ap/Archipelago-fuzzer. A run passes when the unit tests pass and every fuzz variant
fails fewer than 1% of its generations (OptionErrors don't count, as in the Index).
"""
import argparse
import io
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

# (name, hook, run count kind, description) in the Index CI's order
VARIANTS = [
    ("default", None, "full", "Standard fuzz"),
    ("no-restrictive-starts", "hooks.with_empty:Hook", "full", "Removes restrictive starts"),
    ("check-collect-accessibility", "hooks.collect_accessibility_test:Hook", "check",
     "Collecting items into a state never reduces accessibility"),
    ("check-determinism", "hooks.determinism:Hook", "check", "Same seed gives the same result"),
    ("check-gerpocalypse", "hooks.gerpocalypse:Hook", "check", "Generic entrance randomizer issues"),
    ("check-indirect-conditions", "hooks.indirect_conditions:Hook", "check", "Missing indirect conditions"),
    ("check-item-location-count", "hooks.item_location_count:Hook", "check", "Item count matches location count"),
    ("check-lambda-capture", "hooks.detect_rule_variable_capture_issues:Hook", "check",
     "Rules capturing loop variables by mistake"),
    ("check-placement-item-location-refs", "hooks.check_placement_item_location_references:Hook", "check",
     "Items and locations agree on their placements"),
    ("check-static-output-placement", "hooks.detect_output_placement_changes:Hook", "check",
     "Output doesn't change placements"),
    ("check-ut", "worlds.tracker.fuzzer_hook:Hook", "check", "Universal Tracker support"),
]
PARTS = ["unit"] + [variant[0] for variant in VARIANTS]
FAILURE_RATE_LIMIT = 0.01  # share of generations a fuzz check may fail; --failure-limit overrides it per check
MAX_ERROR_SAMPLES = 10  # per error kind and variant, kept in the report
MAX_LOG_BYTES = 512 * 1024
BUILTIN_WORLDS = {"generic", "tracker", "tracker_addons"}
# These hooks load an extra world from fixed paths that only exist in the tester image.
CONTAINER_ONLY_HOOKS = {"hooks.with_empty:Hook": "/ap/empty.apworld",
                        "hooks.gerpocalypse:Hook": "/ap/supported_worlds"}


def progress(**fields) -> None:
    print("@@progress " + json.dumps(fields), file=sys.stderr, flush=True)


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def read_apworld(data: bytes) -> tuple[str, dict]:
    """Validate the upload and return (module name, manifest)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValueError("The file is not a valid .apworld (zip) file.")
    names = archive.namelist()
    # One world folder, plus optionally the manifest next to it (where Archipelago looks for it first)
    folders = {name.split("/", 1)[0] for name in names if "/" in name.strip("/")}
    root_files = {name for name in names if "/" not in name.strip("/") and not name.endswith("/")}
    if len(folders) != 1 or root_files - {"archipelago.json"}:
        raise ValueError(f"An .apworld must contain exactly one world folder (and at most an archipelago.json "
                         f"next to it), found: {sorted(folders | root_files)}")
    module = folders.pop()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module):
        raise ValueError(f"The world folder name {module!r} is not a valid Python module name.")
    if module in BUILTIN_WORLDS or module.startswith("_"):
        raise ValueError(f"The world folder name {module!r} clashes with a built-in world.")
    if f"{module}/__init__.py" not in names:
        raise ValueError(f"{module}/__init__.py is missing.")
    manifest = {}
    manifest_name = "archipelago.json" if "archipelago.json" in names else f"{module}/archipelago.json"
    if manifest_name in names:
        try:
            manifest = json.loads(archive.read(manifest_name))
        except ValueError:
            raise ValueError("archipelago.json is not valid JSON.")
    return module, manifest


def run_logged(cmd: list[str], cwd: str, log_path: str, timeout: float,
               extra_env: dict | None = None, failures_dir: str | None = None,
               stop_after_failures: int = 0) -> tuple[int | None, float, int]:
    """Run cmd with its output in log_path. Returns (exit code or None on timeout, seconds, failures seen
    when stopped early, else 0). When failures_dir holds stop_after_failures entries, the run is
    interrupted: the fuzzer then stops cleanly and still writes its report."""
    start = time.monotonic()
    stopped_at = 0
    with open(log_path, "wb") as log_file:
        # Its own process group, so its workers can be stopped along with it.
        process = subprocess.Popen(cmd, cwd=cwd, stdout=log_file, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, start_new_session=True,
                                   env={**os.environ, "PYTHONUNBUFFERED": "1", **(extra_env or {})})
        code = None
        deadline = start + timeout
        while True:
            try:
                code = process.wait(2)
                break
            except subprocess.TimeoutExpired:
                pass
            if time.monotonic() > deadline:
                kill_group(process)
                code = None
                break
            if not stopped_at and failures_dir and stop_after_failures and os.path.isdir(failures_dir) \
                    and len(os.listdir(failures_dir)) >= stop_after_failures:
                stopped_at = len(os.listdir(failures_dir))
                interrupt(process)
                try:
                    code = process.wait(120)
                except subprocess.TimeoutExpired:
                    kill_group(process)
                    code = None
                break
        kill_group(process)  # workers a crashed or interrupted fuzzer left behind
    trim_log(log_path)
    return code, time.monotonic() - start, stopped_at


def interrupt(process: subprocess.Popen) -> None:
    if os.name == "posix":
        process.send_signal(signal.SIGINT)
    else:
        process.terminate()


def kill_group(process: subprocess.Popen) -> None:
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    elif process.poll() is None:
        process.kill()
    if process.poll() is None:
        process.wait()


def trim_log(path: str) -> None:
    if os.path.getsize(path) > MAX_LOG_BYTES:
        with open(path, "rb") as f:
            f.seek(-MAX_LOG_BYTES, os.SEEK_END)
            tail = f.read()
        with open(path, "wb") as f:
            f.write(b"[... log trimmed ...]\n" + tail)


def keep_error_samples(fuzz_output: str, destination: str) -> None:
    """Copy report.json and a few example failures (their YAMLs and tracebacks) into the report."""
    os.makedirs(destination, exist_ok=True)
    report = os.path.join(fuzz_output, "report.json")
    if os.path.isfile(report):
        shutil.copy(report, destination)
    for kind in ("error", "timeout"):
        kind_dir = os.path.join(fuzz_output, kind)
        if not os.path.isdir(kind_dir):
            continue
        for world in os.listdir(kind_dir):
            runs = sorted(os.listdir(os.path.join(kind_dir, world)), key=lambda run: int(run) if run.isdigit() else 0)
            for run in runs[:MAX_ERROR_SAMPLES]:
                shutil.copytree(os.path.join(kind_dir, world, run), os.path.join(destination, kind, world, run))


def judge_fuzz(stats: dict | None, exit_code: int | None, stopped_early: bool = False,
               limit: float = FAILURE_RATE_LIMIT) -> tuple[bool, list[str]]:
    if exit_code is None:
        return False, ["The fuzzer ran out of time."]
    if not stats:
        return False, [f"The fuzzer exited with code {exit_code} without a report."]
    notes = []
    total = stats.get("total", 0)
    failure = stats.get("failure", 0)
    ok = True
    if exit_code in (2, 3):
        ok = False
        notes.append("The fuzzer crashed." if exit_code == 2 else "The fuzzer gave up waiting for generations.")
    if total == 0:
        return False, notes + ["No generation finished."]
    if failure / total >= limit:
        ok = False
        notes.append(f"{failure} of {total} generations failed ({failure / total:.1%}); the limit is under {limit:.0%}.")
    elif failure:
        notes.append(f"{failure} of {total} generations failed, under the {limit:.0%} limit.")
    ignored = stats.get("ignored", 0)
    if ignored / total > 0.8:
        ok = False
        notes.append(f"{ignored} of {total} generations hit an OptionError, so the world was barely tested.")
    elif ignored / total > 0.5:
        notes.append(f"{ignored} of {total} generations hit an OptionError.")
    if stats.get("timeout"):
        notes.append(f"{stats['timeout']} generations timed out.")
    if stats.get("unfinished") and not stopped_early:
        notes.append(f"{stats['unfinished']} generations never finished.")
    return ok, notes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ap-root", default="/ap")
    parser.add_argument("--fuzzer-dir", default="/fuzzer")
    parser.add_argument("--runs-full", type=int, default=500)
    parser.add_argument("--runs-check", type=int, default=50)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--generation-timeout", type=int, default=30)
    parser.add_argument("--unit-timeout", type=int, default=1800)
    parser.add_argument("--skip-fuzz", action="store_true")
    parser.add_argument("--failure-limit", action="append", default=[], metavar="CHECK=RATE",
                        help="share of generations a fuzz check may fail, e.g. default=0.1 (default 0.01)")
    parser.add_argument("--advisory", action="append", default=[], metavar="CHECK",
                        help="a fuzz check that is reported but can't fail the submission, e.g. check-ut")
    parser.add_argument("--input", help="read the apworld from this file instead of stdin")
    parser.add_argument("--only", choices=PARTS, help="run only the unit tests or one fuzz variant (the website "
                                                     "merges the parts of a run split across machines)")
    args = parser.parse_args()

    data = open(args.input, "rb").read() if args.input else sys.stdin.buffer.read()
    out_dir = tempfile.mkdtemp(prefix="apworld-test-")
    result: dict = {
        "schema": 1,
        "settings": {"runs_full": args.runs_full, "runs_check": args.runs_check, "jobs": args.jobs,
                     "generation_timeout": args.generation_timeout,
                     "failure_limits": parse_limits(args.failure_limit), "advisory": args.advisory,
                     "only": args.only},
        "fuzzer_commit": os.environ.get("FUZZER_COMMIT", ""),
        "passed": False,
    }
    try:
        result.update(run(args, data, out_dir))
    except ValueError as e:
        result["error"] = str(e)
    with open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        tar.add(out_dir, arcname=".")
    sys.stdout.buffer.write(buffer.getvalue())
    sys.stdout.buffer.flush()
    return 0


def parse_limits(values: list[str]) -> dict[str, float]:
    limits = {}
    for value in values:
        name, _, rate = value.partition("=")
        limits[name.strip()] = float(rate)
    return limits


def run(args, data: bytes, out_dir: str) -> dict:
    limits = parse_limits(args.failure_limit)
    module, manifest = read_apworld(data)
    progress(step="setup", module=module)
    ap_root = args.ap_root
    custom_worlds = os.path.join(ap_root, "custom_worlds")
    os.makedirs(custom_worlds, exist_ok=True)
    # Universal Tracker's settings require a Players folder (the Index's image creates it too)
    os.makedirs(os.path.join(ap_root, "Players"), exist_ok=True)
    if os.path.exists(os.path.join(ap_root, "worlds", module)):
        raise ValueError(f"The world folder name {module!r} clashes with a world bundled with Slotlock.GG.")
    with open(os.path.join(custom_worlds, f"{module}.apworld"), "wb") as f:
        f.write(data)
    for item in ("fuzz.py", "hooks"):
        source, target = os.path.join(args.fuzzer_dir, item), os.path.join(ap_root, item)
        if not os.path.exists(target):
            (shutil.copytree if os.path.isdir(source) else shutil.copy)(source, target)

    sys.path.insert(0, ap_root)
    from Utils import __version__ as core_version
    result: dict = {"module": module, "manifest": manifest, "core_version": core_version}

    if args.skip_fuzz or args.only == "unit":
        variants = []
    else:
        variants = [variant for variant in VARIANTS if args.only in (None, variant[0])]
    total_steps = (0 if args.only not in (None, "unit") else 1) + len(variants)
    if args.only not in (None, "unit"):
        result["fuzz"] = run_fuzz(args, module, ap_root, out_dir, variants, limits, 1, total_steps)
        result["passed"] = all(variant["passed"] or variant.get("advisory") for variant in result["fuzz"])
        progress(step="done", index=total_steps, total=total_steps)
        return result

    progress(step="unit", index=1, total=total_steps)
    unit_json = os.path.join(out_dir, "unit.json")
    code, elapsed, _ = run_logged([sys.executable, os.path.join(os.path.dirname(__file__), "unit_tests.py"),
                                   module, unit_json], ap_root, os.path.join(out_dir, "unit.log"), args.unit_timeout)
    unit = json.load(open(unit_json, encoding="utf-8")) if os.path.isfile(unit_json) else {}
    unit.update(exit_code=code, seconds=round(elapsed, 1))
    if code is None:
        unit["error"] = "The unit tests ran out of time."
    unit["passed"] = bool(unit.get("passed")) and code == 0
    result["unit"] = unit
    result["game"] = unit.get("game") or manifest.get("game")
    if "error" in unit and not unit.get("game"):
        result["passed"] = False
        result["fuzz"] = []
        return result

    fuzz_results = run_fuzz(args, module, ap_root, out_dir, variants, limits, 2, total_steps)
    result["fuzz"] = fuzz_results
    result["passed"] = unit["passed"] and all(variant["passed"] or variant.get("advisory")
                                               for variant in fuzz_results)
    progress(step="done", index=total_steps, total=total_steps)
    return result


def run_fuzz(args, module: str, ap_root: str, out_dir: str, variants: list, limits: dict, first_index: int,
             total_steps: int) -> list[dict]:
    fuzz_results = []
    if variants:
        for index, (name, hook, kind, description) in enumerate(variants, start=first_index):
            runs = args.runs_full if kind == "full" else args.runs_check
            if hook in CONTAINER_ONLY_HOOKS and not os.path.exists(CONTAINER_ONLY_HOOKS[hook]):
                fuzz_results.append({"variant": name, "description": description, "runs": 0, "skipped": True,
                                     "passed": True, "stats": None, "errors": {}, "exit_code": None, "seconds": 0,
                                     "notes": ["Skipped: this check only runs in the tester image."]})
                continue
            progress(step="fuzz", variant=name, index=index, total=total_steps, runs=runs)
            cmd = [sys.executable, "fuzz.py", "-r", str(runs), "-j", str(args.jobs), "-t", str(args.generation_timeout),
                   "-g", module, "-n", "1"]
            if hook:
                cmd += ["--hook", hook]
            variant_dir = os.path.join(out_dir, "fuzz", name)
            os.makedirs(variant_dir, exist_ok=True)
            # Every worker could hit the per-generation timeout; add room for startup and stalls.
            budget = runs * (args.generation_timeout + 5) / max(1, args.jobs) + 900
            fuzz_output = os.path.join(ap_root, "fuzz_output")
            shutil.rmtree(fuzz_output, ignore_errors=True)
            limit = limits.get(name, FAILURE_RATE_LIMIT)
            # Once the allowed share of the planned generations has failed, the check can't pass: stop there.
            stop_after = max(1, math.ceil(runs * limit))
            code, elapsed, stopped_at = run_logged(
                cmd, ap_root, os.path.join(variant_dir, "fuzz.log"), budget, {"AP_LOAD_WORLDS_ON_IMPORT": "1"},
                failures_dir=os.path.join(fuzz_output, "error", module), stop_after_failures=stop_after)
            keep_error_samples(fuzz_output, variant_dir)
            report_path = os.path.join(fuzz_output, "report.json")
            report = json.load(open(report_path, encoding="utf-8")) if os.path.isfile(report_path) else {}
            stats = report.get("stats")
            ok, notes = judge_fuzz(stats, code, stopped_early=bool(stopped_at), limit=limit)
            if stopped_at:
                ok = False
                notes.insert(0, f"Stopped early: {stopped_at} generations had failed, so this check could no longer "
                                f"stay under {limit:.0%} of {runs}.")
            if name in args.advisory and not ok:
                notes.append("This check is informational on this site, so it doesn't fail the submission.")
            errors = {kind_name: len(yamls) for game_errors in report.get("errors", {}).values()
                      for kind_name, yamls in game_errors.items()}
            fuzz_results.append({"variant": name, "description": description, "runs": runs, "exit_code": code,
                                 "seconds": round(elapsed, 1), "stats": stats, "errors": errors,
                                 "passed": ok, "notes": notes, "limit": limit,
                                 "advisory": name in args.advisory})
            log(f"{name}: {'passed' if ok else 'failed'} {stats}")
    return fuzz_results


if __name__ == "__main__":
    sys.exit(main())

"""Generates a lobby's game from its download package, inside the slotlock-lobby-generator container.

The website runs this for lobbies with custom APWorlds, which are code anyone can upload, so it runs without network
access and sees only a read-only copy of the generator's code (no website data or settings):

    docker run --rm -i --network none ... slotlock-lobby-generator < package.zip > game.zip

The package is the lobby's "Download Package" zip: host.yaml, Players/*.yaml (and Players/meta.yaml) and
custom_worlds/*.apworld. The finished game (the AP_*.zip Generate.py writes) goes to stdout; Generate.py's log goes
to stderr.
"""
from __future__ import annotations

import argparse
import io
import os
import shutil
import subprocess
import sys
import zipfile

MAX_PACKAGE_BYTES = 512 * 1024 * 1024


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def safe_members(package: zipfile.ZipFile, folder: str) -> list[tuple[zipfile.ZipInfo, str]]:
    """The package's files directly inside folder/, with plain file names only."""
    members = []
    for info in package.infolist():
        if info.is_dir() or not info.filename.startswith(folder + "/"):
            continue
        name = info.filename[len(folder) + 1:]
        if not name or "/" in name or "\\" in name or name.startswith(".") or name in ("..",):
            continue
        members.append((info, name))
    return members


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ap-root", required=True, help="the read-only generator code")
    parser.add_argument("--work", required=True, help="an empty writable folder")
    parser.add_argument("--python", default=sys.executable)
    args = parser.parse_args()

    data = sys.stdin.buffer.read(MAX_PACKAGE_BYTES + 1)
    if len(data) > MAX_PACKAGE_BYTES:
        log("The lobby package is too big.")
        return 2
    try:
        package = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        log("The lobby package is not a valid zip file.")
        return 2

    work = os.path.abspath(args.work)
    players = os.path.join(work, "Players")
    output = os.path.join(work, "output")
    os.makedirs(players, exist_ok=True)
    os.makedirs(output, exist_ok=True)
    env = {**os.environ,
           "HOME": work,
           "XDG_DATA_HOME": os.path.join(work, "data"),
           "SKIP_REQUIREMENTS_UPDATE": "true",
           "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONUNBUFFERED": "1"}

    # Where this copy of the core reads host.yaml and custom worlds from (see Utils.user_path and worlds/__init__.py):
    # the code folder when it is writable, otherwise the user's home folder, which then takes .apworld files in
    # "worlds" instead of "custom_worlds".
    probe = subprocess.run(
        [args.python, "-c", "import Utils; print(Utils.user_path()); print(Utils.local_path())"],
        cwd=args.ap_root, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        log(probe.stderr)
        log("Could not start the generator.")
        return 3
    user_dir, local_dir = [line.strip() for line in probe.stdout.splitlines() if line.strip()][-2:]
    custom_worlds = os.path.join(user_dir, "custom_worlds" if os.path.normcase(user_dir) == os.path.normcase(local_dir)
                                 else "worlds")
    os.makedirs(custom_worlds, exist_ok=True)

    try:
        host_yaml = package.read("host.yaml")
    except KeyError:
        host_yaml = b""
    with open(os.path.join(user_dir, "host.yaml"), "wb") as f:
        f.write(host_yaml)
    for info, name in safe_members(package, "Players"):
        if name.lower().endswith((".yaml", ".yml", ".txt")):
            with open(os.path.join(players, name), "wb") as f:
                f.write(package.read(info))
    apworlds = 0
    for info, name in safe_members(package, "custom_worlds"):
        if name.lower().endswith(".apworld"):
            with open(os.path.join(custom_worlds, name), "wb") as f:
                f.write(package.read(info))
            apworlds += 1
    log(f"Generating with {len(os.listdir(players))} player files and {apworlds} custom APWorld(s).")

    generate = subprocess.run(
        [args.python, os.path.join(args.ap_root, "Generate.py"),
         "--player_files_path", players, "--outputpath", output],
        cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=sys.stderr, stderr=sys.stderr)
    if generate.returncode != 0:
        log(f"Generation failed (exit code {generate.returncode}).")
        return 1
    results = sorted(name for name in os.listdir(output) if name.startswith("AP_") and name.endswith(".zip"))
    if not results:
        log("Generation finished without a game file.")
        return 1
    with open(os.path.join(output, results[-1]), "rb") as f:
        shutil.copyfileobj(f, sys.stdout.buffer)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())

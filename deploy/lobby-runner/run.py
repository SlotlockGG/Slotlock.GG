from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ap-root", required=True, help="the read-only generator code")
    parser.add_argument("--work", required=True, help="the run's writable folder")
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--mode", choices=("generate", "logic", "latejoin"), default="generate")
    parser.add_argument("--seed", type=int, help="the seed number, so the game can be rebuilt for its logic tracker")
    args = parser.parse_args()
    work = os.path.abspath(args.work)
    home = os.path.join(work, "home")
    os.makedirs(home, exist_ok=True)
    env = {**os.environ, "HOME": home, "XDG_DATA_HOME": os.path.join(home, "data"),
           "SKIP_REQUIREMENTS_UPDATE": "true", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUNBUFFERED": "1"}

    probe = subprocess.run([args.python, "-c", "import Utils; print(Utils.user_path()); print(Utils.local_path())"],
                           cwd=args.ap_root, env=env, capture_output=True, text=True)
    if probe.returncode != 0:
        print(probe.stdout + probe.stderr)
        print("The generator could not start.")
        return 3
    user_dir, local_dir = [line.strip() for line in probe.stdout.splitlines() if line.strip()][-2:]
    same = os.path.normcase(os.path.abspath(user_dir)) == os.path.normcase(os.path.abspath(local_dir))
    world_dir = os.path.join(user_dir, "custom_worlds" if same else "worlds")
    os.makedirs(world_dir, exist_ok=True)
    shutil.copyfile(os.path.join(work, "host.yaml"), os.path.join(user_dir, "host.yaml"))
    uploads = os.path.join(work, "worlds")
    for name in sorted(os.listdir(uploads)):
        shutil.copyfile(os.path.join(uploads, name), os.path.join(world_dir, name))

    if args.mode == "logic":
        print("Rebuilding the game's world to work out what each slot can reach.", flush=True)
        process = subprocess.run([args.python, os.path.join(args.ap_root, "deploy", "lobby-runner", "logic.py"),
                                  "--work", work], cwd=work, env=env, stdin=subprocess.DEVNULL)
        return process.returncode

    if args.mode == "latejoin":
        print("Generating a player who joins the game while it's being played.", flush=True)
        command = [args.python, os.path.join(args.ap_root, "deploy", "lobby-runner", "latejoin.py"), "--work", work]
        if args.seed is not None:
            command += ["--seed", str(args.seed)]
        return subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL).returncode

    command = [args.python, os.path.join(args.ap_root, "Generate.py"),
               "--player_files_path", os.path.join(work, "Players"), "--outputpath", os.path.join(work, "output")]
    meta = os.path.join(work, "meta.yaml")
    if os.path.exists(meta):
        command += ["--meta_file_path", meta]
    if args.seed is not None:
        command += ["--seed", str(args.seed)]
    print(f"Generating {len(os.listdir(os.path.join(work, 'Players')))} YAML(s) "
          f"with {len(os.listdir(uploads))} uploaded APWorld(s).", flush=True)
    process = subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL)
    return process.returncode


if __name__ == "__main__":
    sys.exit(main())

"""Generates a player who joins a game that is already being played.

The Players folder holds one "Late Join Exchange" stand-in for every slot already in the room (named after it, so
the newcomer gets the same slot number and sees the same names as everyone else) and the newcomer's own YAML last.
This generates them like Generate.py would, but with the room's seed name, so the newcomer's files belong to the
room. The website then swaps the stand-ins out (see WebHostLib/latejoin.py).

The stand-ins' spots only take the newcomer's non-progression items. A small world may not have enough of those for
every spot, so when the fill fails, this tries again with half the spots, down to none.

Input, in the work folder: latejoin_input.json {"seed_name", "games"} plus Players/, host.yaml and meta.yaml.
Output: output/AP_<seed name>.zip, as from Generate.py.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback

import yaml

AP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAME = "Late Join Exchange"


def _halve_spots(players: str) -> bool:
    """Halves every stand-in's spots. False once they're all at none already."""
    changed = False
    for name in sorted(os.listdir(players)):
        path = os.path.join(players, name)
        with open(path, encoding="utf-8-sig") as file:
            try:
                document = yaml.safe_load(file)
            except yaml.YAMLError:
                continue
        if not isinstance(document, dict) or document.get("game") != GAME:
            continue
        spots = int(document[GAME]["exchange_spots"])
        if spots:
            document[GAME]["exchange_spots"] = spots // 2
            with open(path, "w", encoding="utf-8") as file:
                yaml.safe_dump(document, file, allow_unicode=True)
            changed = True
    return changed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    parser.add_argument("--seed", type=int)
    options = parser.parse_args()
    work = os.path.abspath(options.work)
    sys.path.insert(0, AP_ROOT)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(work, "latejoin_input.json"), encoding="utf-8") as file:
        data = json.load(file)

    import Utils
    Utils.init_logging("LateJoin", exception_logger="Generator")
    limited = bool(data.get("games")) and not os.environ.get("LOGIC_LOAD_ALL")
    if limited:
        from logic import load_only
        load_only(set(data["games"]), {"late_join"})

    import Generate
    from Main import main as generate
    players = os.path.join(work, "Players")
    argv = ["--player_files_path", players, "--outputpath", os.path.join(work, "output")]
    meta = os.path.join(work, "meta.yaml")
    if os.path.exists(meta):
        argv += ["--meta_file_path", meta]
    if options.seed is not None:
        argv += ["--seed", str(options.seed)]
    sys.argv = [os.path.join(AP_ROOT, "Generate.py"), *argv]
    while True:
        try:
            args, seed = Generate.main(Generate.mystery_argparse())
            args.outputname = data["seed_name"]  # the room's, so the newcomer's files are for this room
            generate(args, seed)
            return 0
        except Exception as error:
            traceback.print_exc()
            if limited and "No world found" in str(error):
                print("Trying again with every world loaded.", flush=True)
                os.environ["LOGIC_LOAD_ALL"] = "1"
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), *_own_args(options)])
            if not _halve_spots(players):
                return 1
            print("Trying again with fewer spots handed over.", flush=True)


def _own_args(options: argparse.Namespace) -> list[str]:
    args = ["--work", options.work]
    if options.seed is not None:
        args += ["--seed", str(options.seed)]
    return args


if __name__ == "__main__":
    sys.exit(main())

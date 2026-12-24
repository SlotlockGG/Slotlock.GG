"""Generates a player who joins a game that is already being played.

The Players folder holds one "Late Join Exchange" stand-in for every slot already in the room (named after it, so
the newcomer gets the same slot number and sees the same names as everyone else) and the newcomer's own YAML last.
This generates them like Generate.py would, but with the room's seed name, so the newcomer's files belong to the
room. The website then swaps the stand-ins out (see WebHostLib/latejoin.py).

Moved progression (gifts standing for progression, and the newcomer's) only fits in the stand-ins' open and later spots
and the newcomer's world, and how much room that leaves isn't known before generating. So when the fill fails, this tries
again without half of the spots holding progression, and once there are none, with half of all spots, down to none.
If it was the excluded spots that couldn't be filled (they only take filler), it leaves out half of those first.

Input, in the work folder: latejoin_input.json {"seed_name", "games"} plus Players/, host.yaml and meta.yaml.
Output: output/AP_<seed name>.zip, as from Generate.py, with latejoin_kept.json added: for every stand-in's slot,
which of the spots it was given (by position) are still in, in order.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import sys
import traceback
import zipfile

import yaml

AP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
GAME = "Late Join Exchange"
EXCLUDED = 2  # worlds/late_join


LISTS = ("spot_kinds", "spot_spheres", "gift_owners", "gift_flags")


def _stand_ins(players: str) -> dict[str, dict]:
    stand_ins = {}
    for name in sorted(os.listdir(players)):
        path = os.path.join(players, name)
        with open(path, encoding="utf-8-sig") as file:
            try:
                document = yaml.safe_load(file)
            except yaml.YAMLError:
                continue
        if isinstance(document, dict) and document.get("game") == GAME:
            stand_ins[path] = document
    return stand_ins


def _write(path: str, document: dict) -> None:
    with open(path, "w", encoding="utf-8") as file:
        yaml.safe_dump(document, file, allow_unicode=True)


def _fewer_spots(players: str, kept: dict[str, list[int]], excluded_failed: bool = False) -> bool:
    """Drops half of the spots holding progression, or once there are none, half of all spots. If the excluded spots
    couldn't be filled, that's half of those instead. `kept` follows which of the original spots are left. False once
    there's nothing left to drop."""
    stand_ins = _stand_ins(players)
    excluded_failed = excluded_failed and any(
        int(kind) == EXCLUDED for document in stand_ins.values()
        for kind in document[GAME].get("spot_kinds", [])[:int(document[GAME]["exchange_spots"])])
    progression = any(int(flags) & 1 for document in stand_ins.values()
                      for flags in document[GAME].get("gift_flags", [])[:int(document[GAME]["exchange_spots"])])
    changed = False
    for path, document in stand_ins.items():
        options = document[GAME]
        count = int(options["exchange_spots"])
        lists = {key: list(options.get(key, []))[:count] for key in LISTS}
        indices = kept.setdefault(path, list(range(count)))[:count]
        if excluded_failed:
            holding = [position for position, kind in enumerate(lists["spot_kinds"]) if int(kind) == EXCLUDED]
            drop = set(holding[len(holding) // 2:])
        elif progression:
            holding = [position for position, flags in enumerate(lists["gift_flags"]) if int(flags) & 1]
            drop = set(holding[len(holding) // 2:])
        else:
            drop = set(range(count // 2, count))
        if not drop:
            continue
        keep = [position for position in range(count) if position not in drop]
        for key in LISTS:
            options[key] = [lists[key][position] for position in keep if position < len(lists[key])]
        options["exchange_spots"] = len(keep)
        kept[path] = [indices[position] for position in keep]
        _write(path, document)
        changed = True
    return changed


def _place_one_at_a_time() -> None:
    """The fill places one item per player at once, and only where none of them is needed first. A stand-in's later
    spots need every gift out of earlier spheres, and with many players nearly every such round holds one of those: no
    later spot would ever take progression, and the newcomer would only be mixed into what's reachable already."""
    import Fill
    fill_restrictive = Fill.fill_restrictive

    @functools.wraps(fill_restrictive)
    def one_at_a_time(*args, **kwargs) -> None:
        if kwargs.get("name") == "Progression":  # the main fill; worlds' own fills stay as they are
            kwargs["one_item_per_player"] = False
        fill_restrictive(*args, **kwargs)

    Fill.fill_restrictive = one_at_a_time


def _add_kept(output: str, kept: dict[str, list[int]], players: str) -> None:
    """Tells the site which of the picked spots are still in."""
    answer = {}
    for path, document in _stand_ins(players).items():
        slot = int(os.path.basename(path).split(".")[0])
        count = int(document[GAME]["exchange_spots"])
        answer[str(slot)] = kept.get(path, list(range(count)))[:count]
    for name in os.listdir(output):
        if name.startswith("AP_") and name.endswith(".zip"):
            with zipfile.ZipFile(os.path.join(output, name), "a") as archive:
                archive.writestr("latejoin_kept.json", json.dumps(answer))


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
    _place_one_at_a_time()
    players = os.path.join(work, "Players")
    argv = ["--player_files_path", players, "--outputpath", os.path.join(work, "output")]
    meta = os.path.join(work, "meta.yaml")
    if os.path.exists(meta):
        argv += ["--meta_file_path", meta]
    if options.seed is not None:
        argv += ["--seed", str(options.seed)]
    sys.argv = [os.path.join(AP_ROOT, "Generate.py"), *argv]
    kept: dict[str, list[int]] = {}
    while True:
        try:
            args, seed = Generate.main(Generate.mystery_argparse())
            args.outputname = data["seed_name"]  # the room's, so the newcomer's files are for this room
            generate(args, seed)
            _add_kept(os.path.join(work, "output"), kept, players)
            return 0
        except Exception as error:
            traceback.print_exc()
            if limited and "No world found" in str(error):
                print("Trying again with every world loaded.", flush=True)
                os.environ["LOGIC_LOAD_ALL"] = "1"
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), *_own_args(options)])
            if not _fewer_spots(players, kept, "excluded locations" in str(error)):
                return 1
            left = {os.path.basename(path): len(indices) for path, indices in kept.items() if indices}
            print(f"Trying again with fewer spots handed over: {sum(left.values())} left.", flush=True)


def _own_args(options: argparse.Namespace) -> list[str]:
    args = ["--work", options.work]
    if options.seed is not None:
        args += ["--seed", str(options.seed)]
    return args


if __name__ == "__main__":
    sys.exit(main())

"""Works out which locations each slot of a room can reach right now.

Generation is deterministic: the same options, the same code and the same seed make the same world. So this replays
the lobby's generation up to the point where items would be placed (the rules, regions and entrances all exist by
then), stops, and asks the rebuilt world which of each slot's unchecked locations are reachable with the items the
room has handed out so far.

Input, in the work folder: logic_input.json (see WebHostLib/lobbies/logic.py) plus the generation's own files.
Output: output/logic.json.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from typing import Any

AP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class _Stop(Exception):
    """Raised when the replay reaches the item placement, which the tracker doesn't need."""


def rebuild(work: str, data: dict[str, Any]) -> Any:
    """The MultiWorld of the generation, as it was right before items were placed."""
    import Generate

    output = os.path.join(work, "output")
    if data["mode"] == "yamls":
        argv = ["--player_files_path", os.path.join(work, "Players"), "--outputpath", output,
                "--seed", str(data["seed"])]
        meta_file = os.path.join(work, "meta.yaml")
        if os.path.exists(meta_file):
            argv += ["--meta_file_path", meta_file]
        args, seed = Generate.main(Generate.mystery_argparse(argv))
        server_options = generator_options = None
    else:
        import worlds
        from Utils import restricted_loads
        worlds.ensure_worlds_loaded()  # the website's generator has its worlds loaded before it seeds
        with open(os.path.join(work, "rolled_options.pickle"), "rb") as file:
            rolled = restricted_loads(file.read())
        meta = data["meta"]
        seed = data["seed"]
        args = Generate.website_generation_args(rolled, meta, seed, output)
        server_options, generator_options = meta["server_options"], meta["generator_options"]

    import Main
    from worlds import AutoWorld

    captured: dict[str, Any] = {}
    call_all = AutoWorld.call_all

    def stop_before_fill(multiworld: Any, method_name: str, *args: Any) -> Any:
        if method_name == "pre_fill":
            captured["multiworld"] = multiworld
            raise _Stop
        return call_all(multiworld, method_name, *args)

    AutoWorld.call_all = stop_before_fill
    try:
        Main.main(args, seed, baked_server_options=server_options, baked_generator_options=generator_options)
    except _Stop:
        pass
    finally:
        AutoWorld.call_all = call_all
    if "multiworld" not in captured:
        raise RuntimeError("The replay finished without reaching item placement.")
    return captured["multiworld"]


def reachable(multiworld: Any, data: dict[str, Any]) -> dict[str, Any]:
    from BaseClasses import CollectionState

    problems = []
    if multiworld.seed_name != data["seed_name"]:
        problems.append(f"the rebuilt seed is {multiworld.seed_name}, the room's is {data['seed_name']}")
    for slot, info in data["slots"].items():
        player = int(slot)
        if player not in multiworld.worlds:
            problems.append(f"slot {slot} is missing")
            continue
        rebuilt = {location.address for location in multiworld.get_locations(player) if location.address is not None}
        if not set(info["locations"]) <= rebuilt:
            problems.append(f"{multiworld.player_name[player]}'s locations differ")
    if problems:
        return {"ok": False, "error": "The rebuilt world doesn't match this room (" + "; ".join(problems) + "). "
                "The game's code may have changed since it was generated."}

    state = CollectionState(multiworld)  # includes everyone's starting inventory
    skipped = 0
    for item_id, player in data["received"]:
        world = multiworld.worlds.get(player)
        name = world.item_id_to_name.get(item_id) if world else None
        if name is None:
            skipped += 1
            continue
        try:
            state.collect(multiworld.create_item(name, player), prevent_sweep=True)
        except Exception:
            skipped += 1
    # Events aren't sent by the server; whatever events the items so far unlock are collected here
    events = [location for location in multiworld.get_locations() if location.address is None and location.item]
    state.sweep_for_advancements(events)

    slots = {}
    for slot, info in data["slots"].items():
        player = int(slot)
        if player not in multiworld.worlds:
            continue
        wanted = set(info["locations"]) - set(info["checked"])
        locations = sorted((location for location in multiworld.get_locations(player) if location.address in wanted),
                           key=lambda location: location.address)
        reach = [location.can_reach(state) for location in locations]
        in_logic = [location.name for location, can in zip(locations, reach) if can]
        out_of_logic = [location.name for location, can in zip(locations, reach) if not can]
        try:
            goal = bool(multiworld.completion_condition[player](state))
        except Exception:
            goal = None
        slots[slot] = {"in_logic": in_logic, "out_of_logic": out_of_logic, "goal": goal}
    return {"ok": True, "slots": slots, "unknown_items": skipped}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", required=True)
    args = parser.parse_args()
    work = os.path.abspath(args.work)
    sys.path.insert(0, AP_ROOT)
    os.makedirs(os.path.join(work, "output"), exist_ok=True)
    answer_path = os.path.join(work, "output", "logic.json")
    with open(os.path.join(work, "logic_input.json"), encoding="utf-8") as file:
        data = json.load(file)
    try:
        answer = reachable(rebuild(work, data), data)
    except Exception as error:
        traceback.print_exc()
        answer = {"ok": False, "error": f"The world couldn't be rebuilt: {type(error).__name__}: {error}"}
    with open(answer_path, "w", encoding="utf-8") as file:
        json.dump(answer, file)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Late join: the host adds a player to a game that is already being played.

A finished generation can't be rolled again, so the newcomer's world is generated on its own and joined to the room,
shuffled in as if they had been there from the start:

1. The site picks, in the other slots' worlds, unchecked and unhinted spots whose items can change hands: they hold
   filler (or useful or trap items) for a player, and a spot holding its own slot's item only if that slot's game
   gets its own items from the server (the room records what each game client asks for, see
   MultiServer.Context.game_items_handling). Spots the logic tracker shows as reachable right now are "open".
2. The lobby runner generates the newcomer's YAML together with one "Late Join Exchange" stand-in per slot already in
   the room (worlds/late_join), named after it, with one spot per picked spot and one gift per item sitting there. So
   the newcomer gets the next slot number, the room's seed name and everyone's names, and the normal fill shuffles the
   newcomer's items and the gifts across all of it. The newcomer's progression only goes to open spots (or their own
   world), so it's always reachable.
3. The site swaps the stand-ins out: stand-in spot i becomes the picked spot, gift i the item that sat in it. Only
   non-progression items of the existing players moved, so nobody else's logic changes.
4. The room's multidata gets the new slot, the seed gets its patch file, and the room restarts (players reconnect).
   A newcomer item whose spot was checked while this ran goes into the newcomer's starting inventory.

Kept per room, next to the logic tracker's files: latejoin/<room id>/ with state.json, the YAML, the generated
zip and the original multidata (original.archipelago, written once, before the first change).
"""
from __future__ import annotations

import io
import json
import logging
import os
import pickle
import random
import threading
import zipfile
import zlib
from datetime import timedelta
from typing import Any
from uuid import UUID

import yaml
from flask import abort, jsonify, request, session
from pony.orm import commit, db_session, select

from Utils import restricted_loads, utcnow
from . import app
from .models import Command, Room

logger = logging.getLogger("latejoin")

GAME = "Late Join Exchange"  # worlds/late_join
SPOT_BASE = 9_160_000  # worlds/late_join: BASE_ID
GIFT_BASE = 9_165_000  # worlds/late_join: GIFT_BASE
MAX_SPOTS_PER_SLOT = 5000  # worlds/late_join: MAX_SPOTS
MAX_SPOTS = 3000  # across the room, to keep the generation quick
MAX_YAML_BYTES = 256 * 1024
RESTART_WAIT = timedelta(minutes=3)

QUEUED, GENERATING, RESTARTING, DONE, FAILED = "queued", "generating", "restarting", "done", "failed"
BUSY = (QUEUED, GENERATING, RESTARTING)

_lock = threading.Lock()
_working: set[UUID] = set()


def base() -> str:
    from .lobbies import logic
    return os.path.join(logic.base(), "latejoin")


def folder(room_id: UUID) -> str:
    return os.path.join(base(), str(room_id))


def read_state(room_id: UUID) -> dict[str, Any] | None:
    try:
        with open(os.path.join(folder(room_id), "state.json"), encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def _write_state(room_id: UUID, state: dict[str, Any]) -> None:
    os.makedirs(folder(room_id), exist_ok=True)
    path = os.path.join(folder(room_id), "state.json")
    with open(path + ".tmp", "w", encoding="utf-8") as file:
        json.dump(state, file)
    os.replace(path + ".tmp", path)


def _update(room_id: UUID, **changes: Any) -> dict[str, Any]:
    state = read_state(room_id) or {}
    state.update(changes)
    _write_state(room_id, state)
    return state


def enabled() -> bool:
    from .lobbies import runner
    return runner.enabled(app.config)


def _decompress(blob: bytes) -> dict[str, Any]:
    from MultiServer import Context
    return Context.decompress(blob)


def _compress(original: bytes, multidata: dict[str, Any]) -> bytes:
    return original[0:1] + zlib.compress(pickle.dumps(multidata), 9)


def _save(room: Room) -> dict[str, Any]:
    try:
        return restricted_loads(room.multisave) if room.multisave else {}
    except Exception:
        return {}


# What the host sends

def problem_with_room(room: Room) -> str | None:
    if not enabled():
        return "Adding players needs the site's generator, which is off here."
    if len(room.seed.rooms) > 1:
        return "This game has more than one room, so a player can't be added to just this one."
    state = read_state(room.id)
    if state and state.get("state") in BUSY:
        return f"{state.get('name')} is still being added."
    return None


def check_yaml(content: bytes, multidata: dict[str, Any]) -> tuple[str, str] | str:
    """Returns (name, game), or what's wrong with the YAML."""
    from worlds.AutoWorld import AutoWorldRegister
    if len(content) > MAX_YAML_BYTES:
        return "That YAML is too big."
    try:
        documents = [document for document in yaml.safe_load_all(content.decode("utf-8-sig")) if document]
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        return f"That YAML can't be read: {error}"
    if len(documents) != 1 or not isinstance(documents[0], dict):
        return "The YAML must hold exactly one player."
    player = documents[0]
    if int(player.get("quantity", 1) or 1) != 1:
        return "The YAML must hold exactly one player (no quantity)."
    name, game = player.get("name"), player.get("game")
    if isinstance(game, dict):
        weighted = [key for key, weight in game.items() if weight]
        game = weighted[0] if len(weighted) == 1 else None
    if not isinstance(game, str):
        return "Pick a single game in the YAML; a random game can't be added later."
    if game not in AutoWorldRegister.world_types or game in (GAME, "Archipelago") or \
            getattr(AutoWorldRegister.world_types[game], "hidden", False):
        return f"The site doesn't have {game}. Only games the site has can be added to a running game."
    if not isinstance(name, str) or not name.strip():
        return "The YAML needs a name."
    name = name.strip()
    if "{" in name or len(name) > 16:
        return "The name must be at most 16 characters, with no {placeholders}."
    taken = {info.name.casefold() for info in multidata["slot_info"].values()}
    if name.casefold() in taken:
        return f"Someone in the room is already called {name}."
    return name, game


def request_join(room: Room, content: bytes) -> str | None:
    """Queues a newcomer. Returns what's wrong, if something is."""
    problem = problem_with_room(room)
    if problem:
        return problem
    checked = check_yaml(content, _decompress(room.seed.multidata))
    if isinstance(checked, str):
        return checked
    name, game = checked
    os.makedirs(folder(room.id), exist_ok=True)
    with open(os.path.join(folder(room.id), "player.yaml"), "wb") as file:
        file.write(content)
    _write_state(room.id, {"state": QUEUED, "name": name, "game": game, "requested": utcnow().isoformat()})
    return None


# Picking the spots to hand over

def pick_spots(multidata: dict[str, Any], save: dict[str, Any], rng: random.Random, total: int,
               open_spots: dict[int, set[int]] | None = None) -> dict[int, list[list[int]]]:
    """Up to `total` spots that can change hands, drawn from the whole room: {slot: [[location, open], ...]}. A spot
    qualifies when it's unchecked, unhinted, in the world of a slot that hasn't finished, and holds a non-progression
    item of a player (not an item link group); one holding its own slot's item only if that slot's game clients get
    their own items from the server. `open_spots` (from the logic tracker) are reachable right now."""
    from NetUtils import ClientStatus, SlotType
    slot_info = multidata["slot_info"]
    players = {slot for slot, info in slot_info.items() if info.type == SlotType.player}
    checked = {slot: set(locations) for (team, slot), locations in save.get("location_checks", {}).items()
               if team == 0}
    finished = {slot for (team, slot), status in save.get("client_game_state", {}).items()
                if team == 0 and status == ClientStatus.CLIENT_GOAL}
    own_from_server = own_items_from_server(save)
    hinted: set[tuple[int, int]] = set()
    for hints in list(save.get("hints", {}).values()) + list(multidata.get("precollected_hints", {}).values()):
        hinted.update((hint.finding_player, hint.location) for hint in hints)

    pool: list[tuple[int, int]] = []
    for slot in sorted(players - finished):
        own_ok = slot in own_from_server
        pool += [(slot, location) for location, (item, owner, flags) in multidata["locations"].get(slot, {}).items()
                 if not flags & 0b001 and (owner != slot or own_ok) and owner in players
                 and location not in checked.get(slot, ()) and (slot, location) not in hinted]
    rng.shuffle(pool)
    picked: dict[int, list[list[int]]] = {}
    for slot, location in pool:
        if sum(map(len, picked.values())) >= total:
            break
        spots = picked.setdefault(slot, [])
        if len(spots) < MAX_SPOTS_PER_SLOT:
            spots.append([location, int(location in (open_spots or {}).get(slot, ()))])
    return picked


def own_items_from_server(save: dict[str, Any]) -> set[int]:
    """Slots whose game clients all got their own items from the server (items_handling 0b010), as the room saw."""
    return {slot for team, slot, value in save.get("game_items_handling", ()) if team == 0 and value & 0b010}


def spot_count(multidata: dict[str, Any], game: str) -> int:
    """How many spots to offer: the newcomer's items should end up spread over the room like everyone else's, which
    in a game of n players is about (n - 1) items elsewhere for every one at home."""
    from worlds.AutoWorld import AutoWorldRegister
    from NetUtils import SlotType
    world = AutoWorldRegister.world_types.get(game)
    size = min(len(getattr(world, "location_name_to_id", {}) or {}) or 200, 800)
    players = sum(1 for info in multidata["slot_info"].values() if info.type == SlotType.player)
    return min(MAX_SPOTS, max(1, players) * size)


def open_spots_of(room: Room) -> dict[int, set[int]]:
    """The spots the logic tracker last found reachable (they stay reachable), less excluded ones."""
    from .lobbies import logic
    try:
        with open(os.path.join(logic.folder(room.seed.id), logic.RESULT), encoding="utf-8") as file:
            answer = json.load(file).get("answer") or {}
    except (OSError, ValueError):
        return {}
    if not answer.get("ok"):
        return {}
    spots = {}
    for slot, found in (answer.get("slots") or {}).items():
        if "in_logic_ids" in found and "excluded_ids" in found:
            spots[int(slot)] = set(found["in_logic_ids"]) - set(found["excluded_ids"])
    return spots


def _refresh_tracker(room_id: UUID) -> None:
    """Runs the logic tracker now if its answer is missing or older than the room's progress, so the newcomer's
    progression can go to the spots that are reachable right now. Rooms without a tracker skip this."""
    from .lobbies import logic
    with db_session:
        room = Room[room_id]
        if not logic.available(room):
            return
        _, data, fingerprint = logic.progress(room)
        seed_id = room.seed.id
        try:
            with open(os.path.join(logic.folder(seed_id), logic.RESULT), encoding="utf-8") as file:
                stored = json.load(file)
        except (OSError, ValueError):
            stored = None
    answer = (stored or {}).get("answer") or {}
    fresh = stored and stored.get("fingerprint") == fingerprint and all(
        "excluded_ids" in found for found in (answer.get("slots") or {}).values())
    if not fresh:
        _update(room_id, step="Working out which spots are reachable right now")
        logic._run(app.config, seed_id, data, fingerprint)
        _update(room_id, step=None)


def stand_in_yamls(multidata: dict[str, Any], picked: dict[int, list[list[int]]], save: dict[str, Any],
                   player_yaml: bytes) -> dict[str, bytes]:
    """The YAMLs for the generation: a stand-in for every slot of the room (groups too, so the numbers line up),
    then the newcomer. Generate.py numbers players by file name."""
    own_from_server = own_items_from_server(save)
    yamls = {}
    for slot, info in sorted(multidata["slot_info"].items()):
        spots = picked.get(slot, [])
        options = {"exchange_spots": len(spots), "open_spots": [is_open for _, is_open in spots],
                   "gift_owners": [multidata["locations"][slot][location][1] for location, _ in spots],
                   "own_items_from_server": slot in own_from_server}
        yamls[f"{slot:05d}.yaml"] = yaml.safe_dump({"name": info.name, "game": GAME, GAME: options},
                                                   allow_unicode=True).encode("utf-8")
    yamls["99999-player.yaml"] = player_yaml
    return yamls


# The work, from the site's maintenance loop

def tick() -> None:
    if not os.path.isdir(base()):
        return
    for name in os.listdir(base()):
        try:
            room_id = UUID(name)
        except ValueError:
            continue
        state = read_state(room_id)
        if not state:
            continue
        if state.get("state") == QUEUED:
            with _lock:
                if room_id in _working:
                    continue
                _working.add(room_id)
            threading.Thread(target=_work, args=(room_id,), name=f"latejoin-{room_id}", daemon=True).start()
        elif state.get("state") == RESTARTING:
            with db_session:
                _wake(room_id, state)


def recover_interrupted() -> None:
    """A generation the site restarted during goes back in the queue."""
    if not os.path.isdir(base()):
        return
    for name in os.listdir(base()):
        try:
            room_id = UUID(name)
        except ValueError:
            continue
        state = read_state(room_id)
        if state and state.get("state") == GENERATING:
            _update(room_id, state=QUEUED)


def _work(room_id: UUID) -> None:
    try:
        _generate(room_id)
    except Exception as error:
        logger.exception("Adding a player to room %s failed", room_id)
        _update(room_id, state=FAILED, error=f"Something went wrong: {error}")
    finally:
        with _lock:
            _working.discard(room_id)


def _generate(room_id: UUID) -> None:
    from .lobbies import runner
    state = _update(room_id, state=GENERATING, started=utcnow().isoformat())
    with db_session:
        room = Room.get(id=room_id)
        if room is None:
            _update(room_id, state=FAILED, error="The room is gone.")
            return
        multidata = _decompress(room.seed.multidata)
        save = _save(room)
    _refresh_tracker(room_id)
    with db_session:
        open_spots = open_spots_of(Room[room_id])
    with open(os.path.join(folder(room_id), "player.yaml"), "rb") as file:
        player_yaml = file.read()
    picked = pick_spots(multidata, save, random.Random(), spot_count(multidata, state["game"]), open_spots)
    with open(os.path.join(folder(room_id), "picked.json"), "w", encoding="utf-8") as file:
        json.dump({str(slot): spots for slot, spots in picked.items()}, file)
    job = runner.Run(yamls=stand_in_yamls(multidata, picked, save, player_yaml), kind="latejoin",
                     meta={"server_options": {}, "generator_options": {"spoiler": 0}},
                     extra_files={"latejoin_input.json": json.dumps(
                         {"seed_name": multidata["seed_name"], "games": [GAME, state["game"]]}).encode("utf-8")})
    result = runner.run(app.config, job)
    if not result.ok or not result.archive:
        _update(room_id, state=FAILED, error=_last_lines(result.log) or "The generator gave no answer.",
                log=result.log[-20000:])
        return
    with open(os.path.join(folder(room_id), "generated.zip"), "wb") as file:
        file.write(result.archive)
    with db_session:
        _apply(room_id, result.archive, picked)


def _last_lines(log: str, count: int = 6) -> str:
    lines = [line for line in log.strip().splitlines() if line.strip()]
    return "\n".join(lines[-count:])


# Joining the generated player to the room

def read_archive(archive: bytes) -> tuple[bytes, dict[int, bytes]]:
    """The multidata and the per-slot files of a generated zip (the same rules as uploading one)."""
    from worlds.Files import AutoPatchRegister
    multidata, files = None, {}
    with zipfile.ZipFile(io.BytesIO(archive)) as zfile:
        for info in zfile.infolist():
            name = info.filename
            if info.is_dir() or name.endswith(".txt"):
                continue
            data = zfile.read(info)
            if name.endswith(".archipelago"):
                multidata = data
            elif AutoPatchRegister.get_handler(name):
                with zipfile.ZipFile(io.BytesIO(data)) as container:
                    files[json.loads(container.read("archipelago.json"))["player"]] = data
            elif name.endswith(".zip"):
                files[int(name.split("_")[0].split("-", 3)[2][1:])] = data
            else:
                try:
                    files[int(name.split(".")[0].split("_", 3)[2][1:])] = data
                except (IndexError, ValueError):
                    logger.warning("Unexpected file in a late join's zip: %s", name)
    if multidata is None:
        raise ValueError("The generator made no multidata.")
    return multidata, files


def merge(room_data: dict[str, Any], join_data: dict[str, Any], picked: dict[int, list[list[int]]],
          checked: dict[int, set[int]], own_from_server: set[int] = frozenset()) -> tuple[dict[str, Any], int, dict[str, int]]:
    """The room's multidata with the newcomer added. `join_data` is the newcomer's generation, its datapackage
    already reduced to checksums. Returns it, the new slot and a summary."""
    newcomer = max(room_data["slot_info"]) + 1
    info = join_data["slot_info"].get(newcomer)
    if info is None or info.game == GAME:
        raise ValueError("The generation doesn't hold the new player where expected.")
    if join_data["seed_name"] != room_data["seed_name"]:
        raise ValueError("The generation was made for another game.")
    for slot in range(1, newcomer):
        if join_data["slot_info"][slot].name != room_data["slot_info"][slot].name:
            raise ValueError("The generation's names don't line up with the room's.")
    old_package = room_data.get("datapackage", {}).get(info.game)
    new_package = join_data.get("datapackage", {}).get(info.game)
    if old_package and new_package and old_package.get("checksum") != new_package.get("checksum"):
        raise ValueError(f"{info.game} on the site has changed since this game was generated, so its items "
                         f"wouldn't line up with the room's. Only games unchanged since then can be added.")

    used: set[tuple[int, int]] = set()

    def real(content: tuple[int, int, int]) -> tuple[int, int, int]:
        """A placed item as the room knows it: the newcomer's stay, gift i of a stand-in is what sat in its spot i."""
        item, owner, flags = content
        if owner == newcomer:
            return item, owner, flags
        index = item - GIFT_BASE
        if owner in picked and 0 <= index < len(picked[owner]) and (owner, index) not in used:
            used.add((owner, index))
            return tuple(room_data["locations"][owner][picked[owner][index][0]])
        raise ValueError(f"The generation placed something unexpected: {content}")

    locations = {slot: dict(spots) for slot, spots in room_data["locations"].items()}
    handed = progression_out = lost = 0
    lost_items: list[int] = []
    for slot, spots in picked.items():
        placed = join_data["locations"].get(slot, {})
        if len(placed) > len(spots):
            raise ValueError("The generation has more exchange spots than were picked.")
        for index, (location, is_open) in enumerate(spots[:len(placed)]):
            content = real(placed[SPOT_BASE + index])
            if content[1] == newcomer and content[2] & 0b001 and not is_open:
                raise ValueError("The generation put the new player's progression where it may not be reachable.")
            if content[1] == slot and slot not in own_from_server and content != room_data["locations"][slot][location]:
                raise ValueError("The generation put a player's own item where their game may not hand it out.")
            if location in checked.get(slot, ()):
                lost += 1  # checked while this ran: its old item is already out
                if content[1] == newcomer:
                    lost_items.append(content[0])  # the newcomer starts with it instead
                continue
            locations[slot][location] = content
            if content[1] == newcomer:
                handed += 1
                progression_out += bool(content[2] & 0b001)
    locations[newcomer] = {location: real(content) for location, content in join_data["locations"][newcomer].items()}

    merged = dict(room_data)
    merged["locations"] = locations
    merged["slot_info"] = {**room_data["slot_info"], newcomer: info}
    merged["connect_names"] = {**room_data["connect_names"], info.name: (0, newcomer)}
    merged["slot_data"] = {**room_data["slot_data"], newcomer: join_data["slot_data"][newcomer]}
    merged["er_hint_data"] = {**room_data.get("er_hint_data", {})}
    if newcomer in join_data.get("er_hint_data", {}):
        merged["er_hint_data"][newcomer] = join_data["er_hint_data"][newcomer]
    merged["precollected_items"] = {**room_data["precollected_items"],
                                    newcomer: list(join_data["precollected_items"].get(newcomer, [])) + lost_items}
    merged["precollected_hints"] = {**room_data["precollected_hints"], newcomer: {
        hint for hint in join_data["precollected_hints"].get(newcomer, ())
        if hint.finding_player == newcomer and hint.receiving_player == newcomer}}
    versions = room_data["minimum_versions"]
    merged["minimum_versions"] = {
        "server": max(versions["server"], join_data["minimum_versions"]["server"], key=tuple),
        "clients": {**versions.get("clients", {}), newcomer: join_data["minimum_versions"]["clients"][newcomer]},
    }
    merged["world_versions"] = {**join_data.get("world_versions", {}), **room_data.get("world_versions", {})}
    merged["world_versions"].pop(GAME, None)
    if new_package and not old_package:
        merged["datapackage"] = {**room_data.get("datapackage", {}), info.game: new_package}
    if "checks_in_area" in room_data and newcomer in join_data.get("checks_in_area", {}):
        merged["checks_in_area"] = {**room_data["checks_in_area"], newcomer: join_data["checks_in_area"][newcomer]}
    received = sum(1 for content in locations[newcomer].values() if content[1] != newcomer)
    return merged, newcomer, {"handed_over": handed, "progression_out": progression_out, "received": received,
                              "lost": lost}


def _apply(room_id: UUID, archive: bytes, picked: dict[int, list[list[int]]]) -> None:
    from .upload import process_multidata
    room = Room.get(id=room_id)
    if room is None:
        _update(room_id, state=FAILED, error="The room is gone.")
        return
    seed = room.seed
    original = seed.multidata
    backup = os.path.join(folder(room_id), "original.archipelago")
    if not os.path.exists(backup):
        with open(backup, "wb") as file:
            file.write(original)
    join_blob, files = read_archive(archive)
    stray_slots, join_blob = process_multidata(join_blob, files)  # stores the newcomer's datapackage
    room_data = _decompress(original)
    save = _save(room)
    checked = {slot: set(locations) for (team, slot), locations in save.get("location_checks", {}).items()
               if team == 0}
    try:
        merged, newcomer, summary = merge(room_data, _decompress(join_blob), picked, checked,
                                          own_items_from_server(save))
    except ValueError as error:
        for slot in stray_slots:
            slot.delete()
        _update(room_id, state=FAILED, error=str(error))
        return
    for slot in stray_slots:
        if slot.player_id == newcomer:
            slot.seed = seed
        else:
            slot.delete()  # the stand-ins
    seed.multidata = _compress(original, merged)
    running = room.last_activity >= utcnow() - timedelta(seconds=room.timeout) and bool(room.last_port) \
        and room.last_port > 0
    if running:
        Command(room=room, commandtext="/exit")
    commit()
    _update(room_id, state=RESTARTING if running else DONE, slot=newcomer, summary=summary,
            restart_requested=utcnow().isoformat(), finished=None if running else utcnow().isoformat())
    logger.info("Added %s to room %s as slot %s: %s", merged["slot_info"][newcomer].name, room_id, newcomer, summary)


def _wake(room_id: UUID, state: dict[str, Any]) -> None:
    """Once the room has shut down for the restart, starts it again with the new player."""
    from datetime import datetime
    room = Room.get(id=room_id)
    if room is None:
        _update(room_id, state=DONE, finished=utcnow().isoformat())
        return
    stopped = room.last_activity < utcnow() - timedelta(seconds=room.timeout)
    waited = utcnow() - datetime.fromisoformat(state["restart_requested"]) > RESTART_WAIT
    if not stopped and not waited:
        return
    for command in select(c for c in Command if c.room == room and c.commandtext == "/exit"):
        command.delete()  # never left for a later start of the room
    room.last_activity = utcnow()  # starts it again
    commit()
    _update(room_id, state=DONE, finished=utcnow().isoformat())


# The host's page and API

def status(room: Room) -> dict[str, Any]:
    state = read_state(room.id) or {}
    return {
        "available": problem_with_room(room) is None or state.get("state") in BUSY,
        "problem": problem_with_room(room) if state.get("state") not in BUSY else None,
        "state": state.get("state"),
        "name": state.get("name"),
        "game": state.get("game"),
        "error": state.get("error"),
        "step": state.get("step"),
        "slot": state.get("slot"),
        "summary": state.get("summary"),
    }


def _host_room(room_id: UUID) -> Room:
    room = Room.get(id=room_id)
    if room is None or room.owner != session.get("_id"):
        abort(404)
    return room


@app.get("/api/rooms/<suuid:room_id>/late-join")
def api_late_join_status(room_id: UUID) -> Any:
    return jsonify(status(_host_room(room_id)))


@app.post("/api/rooms/<suuid:room_id>/late-join")
def api_late_join(room_id: UUID) -> Any:
    if request.headers.get("X-Lobby") != "1":  # only the page's own script, not a form on another site
        return jsonify(error="Missing X-Lobby header."), 400
    room = _host_room(room_id)
    upload = request.files.get("yaml")
    if upload is None:
        return jsonify(error="Choose the new player's YAML."), 400
    problem = request_join(room, upload.read(MAX_YAML_BYTES + 1))
    if problem:
        return jsonify(error=problem), 400
    return jsonify(status(room))


@app.post("/api/rooms/<suuid:room_id>/late-join/dismiss")
def api_late_join_dismiss(room_id: UUID) -> Any:
    if request.headers.get("X-Lobby") != "1":
        return jsonify(error="Missing X-Lobby header."), 400
    room = _host_room(room_id)
    state = read_state(room.id)
    if state and state.get("state") in (DONE, FAILED):
        _update(room.id, state=None)
    return jsonify(status(room))

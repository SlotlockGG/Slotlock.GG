"""Late join: the host adds players to a game that is already being played.

A finished generation can't be rolled again, so the newcomer's world is generated on its own and joined to the room,
shuffled in as if they had been there from the start:

1. The site picks, in the other slots' worlds, unchecked and unhinted spots whose items can change hands, progression
   included. A spot holding its own slot's item only if that slot's game gets its own items from the server (the
   room records what each game client asks for, see MultiServer.Context.game_items_handling), or the host chose to
   move those too. Each spot is open (the logic tracker found it reachable right now), later (it's known in which
   sphere of the room it opens), excluded, or closed.
2. The lobby runner generates the newcomer's YAML (and APWorld, if the host gave one) together with one "Late Join
   Exchange" stand-in per slot already in the room (worlds/late_join), named after it, with one spot per picked spot
   and one gift per item sitting there, of the same classification. So the newcomer gets the next slot number, the
   room's seed name and everyone's names, and the normal fill shuffles the newcomer's items and the gifts across all
   of it. Progression only goes to open and later spots or the newcomer's world, where the fill checks it can be
   reached, so everything stays beatable; excluded spots only take filler and traps.
3. The stand-ins are swapped out: stand-in spot i becomes the picked spot, gift i the item that sat in it. A picked
   spot checked while the newcomer was generated keeps what it had; the item meant for it goes where that one went
   instead. A running room does this itself (the /latejoin command, see customserver.WebHostContext), between two
   messages, so it sees every check and nobody gets disconnected; the seed's multidata gets the new slot and the seed
   its patch file. If the room can't, it's stopped, merged and started again instead (players reconnect).

Several players sent together go through this one after another, so each is shuffled with the ones before too.

Kept per room, next to the logic tracker's files: latejoin/<room id>/ with state.json, uploads/ (the YAMLs and APWorlds
of the last request), the generated zip and the original multidata (original.archipelago, written once, before the first change).
"""
from __future__ import annotations

import io
import json
import logging
import os
import pickle
import random
import shutil
import threading
import zipfile
import zlib
from collections import Counter
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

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
MAX_YAML_BYTES = 256 * 1024  # one player
MAX_YAMLS_BYTES = 512 * 1024  # one file, which may hold several (lobbies/files.py: MAX_YAML_BYTES)
RESTART_WAIT = timedelta(minutes=3)

QUEUED, GENERATING, JOINING, STOPPING, RESTARTING, DONE, FAILED = \
    "queued", "generating", "joining", "stopping", "restarting", "done", "failed"
BUSY = (QUEUED, GENERATING, JOINING, STOPPING, RESTARTING)
JOIN_WAIT = timedelta(minutes=1)  # for a running room to take the newcomer in, before restarting it instead
CLOSED, OPEN, EXCLUDED, LATER = 0, 1, 2, 3  # worlds/late_join
PROVEN = "late_join_spheres"  # in a room's multidata after a join: how many of its spheres are proven
UPLOADS = "uploads"
OLD_YAML, OLD_WORLD = "player.yaml", "world.apworld"  # where they were before several could be sent
MAX_PLAYERS = 20  # per request

_lock = threading.Lock()
_working: set[UUID] = set()


_base: str | None = None  # set in a room's process, which has no site config


def base() -> str:
    if _base:
        return _base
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

def is_busy(state: dict[str, Any] | None) -> bool:
    return bool(state) and (state.get("state") in BUSY or bool(state.get("queue")))


def problem_with_room(room: Room) -> str | None:
    if not enabled():
        return "Adding players needs the site's generator, which is off here."
    if len(room.seed.rooms) > 1:
        return "This game has more than one room, so a player can't be added to just this one."
    state = read_state(room.id)
    if is_busy(state):
        waiting = len(state.get("queue") or [])
        others = f" and {waiting} more" if waiting else ""
        return f"{state.get('name')}{others} {'are' if waiting else 'is'} still being added."
    return None


def check_yaml(content: bytes, taken: set[str], custom_games: set[str] | frozenset[str] = frozenset()) \
        -> tuple[str, str] | str:
    """Returns (name, game), or what's wrong with the YAML. `taken` are the names in use, casefolded."""
    from worlds.AutoWorld import AutoWorldRegister
    if len(content) > MAX_YAML_BYTES:
        return "That YAML is too big."
    try:
        documents = [document for document in yaml.safe_load_all(content.decode("utf-8-sig")) if document]
    except (UnicodeDecodeError, yaml.YAMLError) as error:
        return f"That YAML can't be read: {error}"
    if len(documents) != 1 or not isinstance(documents[0], dict):
        return "That isn't a player YAML."
    player = documents[0]
    try:
        quantity = int(player.get("quantity", 1) or 1)
    except (TypeError, ValueError):
        quantity = 0
    if quantity != 1:
        return "A quantity can't be used here. Give every player their own YAML."
    name, game = player.get("name"), player.get("game")
    if isinstance(game, dict):
        weighted = [key for key, weight in game.items() if weight]
        game = weighted[0] if len(weighted) == 1 else None
    if not isinstance(game, str):
        return "Pick a single game in the YAML; a random game can't be added later."
    if game in (GAME, "Archipelago"):
        return f"{game} can't be added."
    if game not in custom_games and (game not in AutoWorldRegister.world_types or
                                     getattr(AutoWorldRegister.world_types[game], "hidden", False)):
        return f"The site doesn't have {game}. Add its .apworld too."
    if not isinstance(name, str) or not name.strip():
        return "The YAML needs a name."
    name = name.strip()
    if "{" in name or len(name) > 16:
        return "The name must be at most 16 characters, with no {placeholders}."
    if name.casefold() in taken:
        return f"Someone in the room is already called {name}."
    return name, game


def split_yaml(content: bytes, filename: str) -> list[tuple[str, bytes]]:
    """A YAML file's players, as (what to call it in a message, its own YAML)."""
    from .lobbies.files import FileProblem, read_yamls
    try:
        players = read_yamls(content, filename)
    except FileProblem:
        return [(filename, content)]  # check_yaml says what's wrong with it
    if len(players) == 1:
        return [(filename, content)]
    return [(f"{filename} ({player.name})", player.content) for player in players]


def request_joins(room: Room, yamls: list[tuple[str, bytes]], worlds: list[tuple[str, bytes]] = (),
                  move_local: bool = False) -> str | None:
    """Queues newcomers, given as (file name, content), with the APWorlds of games the site doesn't have (or other
    versions of ones it has). They join one after another, so each is mixed with the ones before, and one that can't
    be added doesn't hold up the rest. Returns what's wrong, if something is; then nobody is queued."""
    from .lobbies.files import FileProblem, read_apworld
    problem = problem_with_room(room)
    if problem:
        return problem
    problems: list[str] = []
    custom: dict[str, tuple[str, str, bytes]] = {}  # game: (file name, module, content)
    for filename, content in worlds:
        try:
            info = read_apworld(content, filename)
        except FileProblem as error:
            problems.append(str(error))
            continue
        if info.game in custom:
            problems.append(f"{custom[info.game][0]} and {filename} are both for {info.game}. Keep one of them.")
            continue
        custom[info.game] = (filename, info.module, content)
    players = [player for filename, content in yamls for player in split_yaml(content, filename)]
    if not players:
        return "Choose the new players' YAMLs."
    if len(players) > MAX_PLAYERS:
        return f"At most {MAX_PLAYERS} players can be added at a time."
    room_names = {info.name.casefold() for info in _decompress(room.seed.multidata)["slot_info"].values()}
    new_names: set[str] = set()
    checked_players: list[tuple[str, str, bytes]] = []
    for label, content in players:
        checked = check_yaml(content, room_names, set(custom))
        if not isinstance(checked, str) and checked[0].casefold() in new_names:
            checked = f"More than one of the new players is called {checked[0]}."
        if isinstance(checked, str):
            problems.append(f"{label}: {checked}" if len(players) > 1 else checked)
            continue
        new_names.add(checked[0].casefold())
        checked_players.append((*checked, content))
    if len(checked_players) == len(players):
        played = {game for _, game, _ in checked_players}
        problems += [f"{filename} is for {game}, which none of the YAMLs play."
                     for game, (filename, _, _) in custom.items() if game not in played]
    if problems:
        return "\n".join(problems)

    # Every upload gets files of its own: nothing that was handed on before is ever written to again
    uploads = os.path.join(folder(room.id), UPLOADS)
    shutil.rmtree(uploads, ignore_errors=True)
    for name in (OLD_YAML, OLD_WORLD):
        if os.path.exists(os.path.join(folder(room.id), name)):
            os.remove(os.path.join(folder(room.id), name))
    batch = f"{UPLOADS}/{uuid4().hex}"
    os.makedirs(os.path.join(folder(room.id), batch))

    def keep(name: str, content: bytes) -> str:
        with open(os.path.join(folder(room.id), batch, name), "xb") as file:
            file.write(content)
        return f"{batch}/{name}"

    world_paths = {game: keep(f"{index}.apworld", content)
                   for index, (game, (_, _, content)) in enumerate(custom.items())}
    queue = [{"name": name, "game": game, "yaml": keep(f"{index}.yaml", content),
              "world_module": custom[game][1] if game in custom else None, "world": world_paths.get(game)}
             for index, (name, game, content) in enumerate(checked_players)]
    _write_state(room.id, {**queue[0], "state": QUEUED, "requested": utcnow().isoformat(),
                           "move_local": bool(move_local), "queue": queue[1:], "results": []})
    return None


def _result(state: dict[str, Any]) -> dict[str, Any]:
    return {key: state.get(key) for key in ("name", "game", "state", "slot", "summary", "error")}


def _next_player(room_id: UUID, state: dict[str, Any]) -> dict[str, Any]:
    """Once a newcomer is in (or couldn't be added), it's the next one's turn. They start with a clean state."""
    fresh = {**state["queue"][0], "state": QUEUED, "requested": utcnow().isoformat(),
             "move_local": state.get("move_local", False), "queue": state["queue"][1:],
             "results": [*state.get("results", []), _result(state)]}
    _write_state(room_id, fresh)
    return fresh


# Picking the spots to hand over

def pick_spots(multidata: dict[str, Any], save: dict[str, Any], rng: random.Random, total: int,
               open_spots: dict[int, set[int]] | None = None, excluded: dict[int, set[int]] | None = None,
               movable_own: set[int] | None = None, newcomer_size: int | None = None,
               locked: dict[int, set[int]] | None = None,
               spheres: dict[tuple[int, int], int] | None = None) -> dict[int, list[list[int]]]:
    """Up to `total` spots that can change hands, drawn from the whole room: {slot: [[location, kind], ...]}. A spot
    qualifies when it's unchecked, unhinted, in the world of a slot that hasn't finished, and holds an item of a
    player (not an item link group); one holding its own slot's item only if that slot is in `movable_own` (by
    default: its game clients get their own items from the server). `open_spots` (from the logic tracker) are
    reachable right now; `excluded` are the slots' excluded spots, as far as known. Progression that moves can only go
    to open spots or the newcomer's world (`newcomer_size` locations, about), so only as many spots holding
    progression are picked as leaves room there for the newcomer's own progression too; more and the fill fails. A slot the tracker knows nothing
    about counts every spot holding filler or a trap as excluded, to be safe.

    Spots a world filled on purpose before the shuffle (`locked`, from the tracker: a goal item on the final boss,
    say) never move. For a slot the tracker can't tell that for, no spot holding its own progression moves.

    `spheres` (see proven_spheres) says in which sphere spots open: those can take progression too, so then there's
    no need to hold back spots holding progression."""
    from NetUtils import ClientStatus, SlotType
    slot_info = multidata["slot_info"]
    players = {slot for slot, info in slot_info.items() if info.type == SlotType.player}
    checked = {slot: set(locations) for (team, slot), locations in save.get("location_checks", {}).items()
               if team == 0}
    finished = {slot for (team, slot), status in save.get("client_game_state", {}).items()
                if team == 0 and status == ClientStatus.CLIENT_GOAL}
    if movable_own is None:
        movable_own = own_items_from_server(save)
    open_spots, excluded, locked = open_spots or {}, excluded or {}, locked or {}
    hinted: set[tuple[int, int]] = set()
    for hints in list(save.get("hints", {}).values()) + list(multidata.get("precollected_hints", {}).values()):
        hinted.update((hint.finding_player, hint.location) for hint in hints)

    def kind(slot: int, location: int, flags: int) -> int:
        if slot in excluded:
            if location in excluded[slot]:
                return EXCLUDED
        elif not flags & 0b011:
            return EXCLUDED
        if location in open_spots.get(slot, ()):
            return OPEN
        return LATER if spheres and (slot, location) in spheres else CLOSED

    pool: list[tuple[int, int, int, int]] = []
    for slot in sorted(players - finished):
        own_ok = slot in movable_own
        pool += [(slot, location, kind(slot, location, flags), flags & 0b001)
                 for location, (item, owner, flags) in multidata["locations"].get(slot, {}).items()
                 if (owner != slot or own_ok) and owner in players
                 and location not in checked.get(slot, ()) and (slot, location) not in hinted
                 and (location not in locked[slot] if slot in locked else not (owner == slot and flags & 0b001))]
    rng.shuffle(pool)
    # The newcomer's own progression may take up most of their world, so moved progression mainly needs open
    # spots: half of them, the rest left for the newcomer's progression, and a quarter of the newcomer's world
    open_count = sum(1 for _, _, spot_kind, _ in pool[:total] if spot_kind == OPEN)
    progression_cap = open_count // 2 + (newcomer_size or 0) // 4 if newcomer_size is not None and not spheres else total
    picked: dict[int, list[list[int]]] = {}
    count = progression = 0
    for slot, location, spot_kind, holds_progression in pool:
        if count >= total:
            break
        if holds_progression and progression >= progression_cap:
            continue
        spots = picked.setdefault(slot, [])
        if len(spots) < MAX_SPOTS_PER_SLOT:
            spots.append([location, spot_kind])
            count += 1
            progression += holds_progression
    return {slot: spots for slot, spots in picked.items() if spots}


def own_items_from_server(save: dict[str, Any]) -> set[int]:
    """Slots whose game clients all got their own items from the server (items_handling 0b010), as the room saw."""
    return {slot for team, slot, value in save.get("game_items_handling", ()) if team == 0 and value & 0b010}


def movable_own(multidata: dict[str, Any], save: dict[str, Any], move_local: bool) -> set[int]:
    """The slots whose own items may move: all of them if the host chose so."""
    if move_local:
        return set(multidata["slot_info"])
    return own_items_from_server(save)


def nothing_to_swap(multidata: dict[str, Any], save: dict[str, Any], locked: dict[int, set[int]]) -> str:
    """Why pick_spots found nothing, and what the host can do about it."""
    could_move = pick_spots(multidata, save, random.Random(), MAX_SPOTS, movable_own=set(multidata["slot_info"]),
                            locked=locked)
    if not could_move:
        return ("Nothing in this room can be swapped anymore: what's left has been found or hinted, has to stay where "
                "it is, or belongs to someone who has finished. They'd be playing on their own.")
    known = {slot for team, slot, _ in save.get("game_items_handling", ()) if team == 0}
    names = {slot: multidata["slot_info"][slot].name for slot in sorted(could_move)}
    waiting = [name for slot, name in names.items() if slot not in known]
    problem = "Nothing would be mixed, so they weren't added. The only items left to swap are players' own, and "
    override = "\"Also move items in games that hand out their own items themselves\""
    if waiting:
        return (problem + f"the room doesn't know yet whether their games allow that. Have {_some_names(waiting)} "
                f"connect with their game, wait a minute and add the player again. Or tick {override}.")
    return (problem + f"these games hand those out themselves ({_some_names(list(names.values()))}). To move them "
            f"anyway, tick {override}; read the note below it first.")


def _some_names(names: list[str], most: int = 3) -> str:
    """"A", "A or B", "A, B or C", "A, B, C or someone else"."""
    shown = names[:most] + (["someone else"] if len(names) > most else [])
    return " or ".join(filter(None, (", ".join(shown[:-1]), shown[-1])))


def world_size(game: str) -> int:
    """About how many locations the newcomer's world has (its game's location count, capped)."""
    import worlds
    from worlds.AutoWorld import AutoWorldRegister
    if game not in AutoWorldRegister.world_types and hasattr(worlds, "ensure_worlds_loaded"):
        worlds.ensure_worlds_loaded()
    world = AutoWorldRegister.world_types.get(game)
    return min(len(getattr(world, "location_name_to_id", {}) or {}) or 200, 800)


def spot_count(multidata: dict[str, Any], game: str) -> int:
    """How many spots to offer: the newcomer's items should end up spread over the room like everyone else's, which
    in a game of n players is about (n - 1) items elsewhere for every one at home."""
    from NetUtils import SlotType
    size = world_size(game)
    players = sum(1 for info in multidata["slot_info"].values() if info.type == SlotType.player)
    return min(MAX_SPOTS, max(1, players) * size)


def open_spots_of(room: Room) -> tuple[dict[int, set[int]], dict[int, set[int]], dict[int, set[int]]]:
    """The spots the logic tracker last found reachable (they stay reachable), the slots' excluded spots, and the
    spots their worlds filled on purpose before the shuffle (locked)."""
    from .lobbies import logic
    try:
        with open(os.path.join(logic.folder(room.seed.id), logic.RESULT), encoding="utf-8") as file:
            answer = json.load(file).get("answer") or {}
    except (OSError, ValueError):
        return {}, {}, {}
    reachable, excluded, locked = {}, {}, {}  # slots that joined late can have answers when the room's own replay failed
    for slot, found in (answer.get("slots") or {}).items():
        if "in_logic_ids" in found and "excluded_ids" in found:
            excluded[int(slot)] = set(found["excluded_ids"])
            reachable[int(slot)] = set(found["in_logic_ids"]) - excluded[int(slot)]
        if "locked_ids" in found:
            locked[int(slot)] = set(found["locked_ids"])
    return reachable, excluded, locked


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
        "locked_ids" in found or "error" in found for found in (answer.get("slots") or {}).values())
    if not fresh:
        _update(room_id, step="Working out which spots are reachable right now")
        logic._run(app.config, seed_id, data, fingerprint)
        _update(room_id, step=None)


def proven_spheres(multidata: dict[str, Any], first_slots: int) -> dict[tuple[int, int], int]:
    """In which sphere of the room each spot opens, {(slot, location): sphere}: it needs nothing but progression from
    earlier spheres. The last sphere is left out, as it may be the locations that can't be reached at all. Joins from
    before the spheres were kept up (`first_slots`, how many slots the room had before its first join) moved items
    without updating them, so rooms with one have none."""
    spheres = multidata.get("spheres") or []
    count = multidata.get(PROVEN)
    if count is None:
        count = max(1, len(spheres) - 1) if len(multidata["slot_info"]) <= first_slots else 0
    return {(slot, location): number for number, sphere in enumerate(spheres[:count])
            for slot, locations in sphere.items() for location in locations}


def _first_slots(room_id: UUID, multidata: dict[str, Any]) -> int:
    try:
        with open(os.path.join(folder(room_id), "original.archipelago"), "rb") as file:
            return len(_decompress(file.read())["slot_info"])
    except OSError:
        return len(multidata["slot_info"])  # nobody has joined yet


def stand_in_yamls(multidata: dict[str, Any], picked: dict[int, list[list[int]]], own: set[int],
                   player_yaml: bytes, spheres: dict[tuple[int, int], int] | None = None) -> dict[str, bytes]:
    """The YAMLs for the generation: a stand-in for every slot of the room (groups too, so the numbers line up),
    then the newcomer. Generate.py numbers players by file name."""
    yamls = {}
    for slot, info in sorted(multidata["slot_info"].items()):
        spots = picked.get(slot, [])
        contents = [multidata["locations"][slot][location] for location, _ in spots]
        options = {"exchange_spots": len(spots), "spot_kinds": [spot_kind for _, spot_kind in spots],
                   "spot_spheres": [(spheres or {}).get((slot, location), -1) for location, _ in spots],
                   "gift_owners": [owner for _, owner, _ in contents],
                   "gift_flags": [flags for _, _, flags in contents],
                   "own_items_from_server": slot in own}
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
        if state.get("state") in (DONE, FAILED) and state.get("queue"):
            with _lock:
                if room_id in _working:
                    continue
            state = _next_player(room_id, state)
        if state.get("state") == QUEUED:
            with _lock:
                if room_id in _working:
                    continue
                _working.add(room_id)
            threading.Thread(target=_work, args=(room_id,), name=f"latejoin-{room_id}", daemon=True).start()
        elif state.get("state") == JOINING:
            with db_session:
                _check_live_join(room_id, state)
        elif state.get("state") == STOPPING:
            with db_session:
                _merge_when_stopped(room_id, state)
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
    state = _update(room_id, state=GENERATING, started=utcnow().isoformat(), step=None)
    with db_session:
        room = Room.get(id=room_id)
        if room is None:
            _update(room_id, state=FAILED, error="The room is gone.")
            return
        if len(room.seed.rooms) > 1:  # made since this was asked for
            _update(room_id, state=FAILED, error=problem_with_room(room))
            return
        multidata = _decompress(room.seed.multidata)
        save = _save(room)
    _refresh_tracker(room_id)
    with db_session:
        open_spots, excluded, locked = open_spots_of(Room[room_id])
    with open(os.path.join(folder(room_id), state.get("yaml", OLD_YAML)), "rb") as file:
        player_yaml = file.read()
    own = movable_own(multidata, save, state.get("move_local", False))
    spheres = proven_spheres(multidata, _first_slots(room_id, multidata))
    picked = pick_spots(multidata, save, random.Random(), spot_count(multidata, state["game"]), open_spots,
                        excluded, own, world_size(state["game"]), locked, spheres)
    if not picked:
        _update(room_id, state=FAILED, error=nothing_to_swap(multidata, save, locked))
        return
    with open(os.path.join(folder(room_id), "picked.json"), "w", encoding="utf-8") as file:
        json.dump({str(slot): spots for slot, spots in picked.items()}, file)
    world_files, replaced = [], set()
    if state.get("world_module"):
        from .lobbies.service import site_has_game
        world_files = [(state["world_module"], os.path.join(folder(room_id), state.get("world", OLD_WORLD)))]
        replaced = {state["game"]} if site_has_game(state["game"]) else set()
    from BaseClasses import get_seed
    seed = get_seed()  # a known seed lets the logic tracker replay the generation for the newcomer
    meta = {"server_options": {}, "generator_options": {"spoiler": 0}}
    job = runner.Run(yamls=stand_in_yamls(multidata, picked, own, player_yaml, spheres), kind="latejoin",
                     world_files=world_files, replaced_games=replaced, meta=meta, seed=seed,
                     extra_files={"latejoin_input.json": json.dumps(
                         {"seed_name": multidata["seed_name"], "games": [GAME, state["game"]]}).encode("utf-8")})
    result = runner.run(app.config, job)
    if not result.ok or not result.archive:
        _update(room_id, state=FAILED, error=_last_lines(result.log) or "The generator gave no answer.",
                log=result.log[-20000:])
        return
    with open(os.path.join(folder(room_id), "generated.zip"), "wb") as file:
        file.write(result.archive)
    picked = kept_spots(result.archive, picked)
    if not any(picked.values()):
        _update(room_id, state=FAILED, log=result.log[-20000:],
                error="The generator found no way to mix their items with the room's, so they weren't added. Trying "
                      "again can work, as the items to swap are picked at random.")
        return
    with open(os.path.join(folder(room_id), "picked.json"), "w", encoding="utf-8") as file:
        json.dump({str(slot): spots for slot, spots in picked.items()}, file)
    # The attempt that worked had only the kept spots, so these are its YAMLs
    keep_for_tracker(room_id, max(multidata["slot_info"]) + 1, state, multidata["seed_name"], seed, meta,
                     stand_in_yamls(multidata, picked, own, player_yaml, spheres), world_files, replaced)
    with open(os.path.join(folder(room_id), "generation.log"), "w", encoding="utf-8") as file:
        file.write(result.log[-200000:])  # how many tries it took, for looking into a small exchange
    with db_session:
        room = Room.get(id=room_id)
        if room is None:
            _update(room_id, state=FAILED, error="The room is gone.")
        elif not _prepare(room_id):
            pass
        elif _running(room):
            # The room takes the newcomer in itself, so it sees every check and nobody is disconnected
            Command(room=room, commandtext=f"/latejoin {base()}")
            commit()
            _update(room_id, state=JOINING, join_requested=utcnow().isoformat(), step="Adding them to the room")
        else:
            _apply(room_id, restart=False)


def keep_for_tracker(room_id: UUID, newcomer: int, state: dict[str, Any], seed_name: str, seed: int,
                     meta: dict[str, Any], yamls: dict[str, bytes], world_files: list[tuple[str, str]],
                     replaced: set[str]) -> None:
    """Keeps the join's generation for the logic tracker, so it covers the newcomer too. A failure only costs that."""
    from .lobbies import logic
    try:
        with db_session:
            seed_id = Room[room_id].seed.id
        logic.save_join_inputs(seed_id, newcomer, name=state["name"], game=state["game"], seed=seed,
                               seed_name=seed_name, meta=meta, yamls=yamls, world_files=world_files,
                               replaced_games=replaced)
    except Exception:
        logger.exception("Couldn't keep the late join's inputs for the logic tracker")


def _running(room: Room) -> bool:
    return room.last_activity >= utcnow() - timedelta(seconds=room.timeout) and bool(room.last_port) \
        and room.last_port > 0


def _merge_when_stopped(room_id: UUID, state: dict[str, Any]) -> None:
    from datetime import datetime
    room = Room.get(id=room_id)
    if room is None:
        _update(room_id, state=FAILED, error="The room is gone.")
        return
    waited = utcnow() - datetime.fromisoformat(state["stop_requested"]) > RESTART_WAIT
    if _running(room) and not waited:
        return
    _apply(room_id, restart=True)


def _check_live_join(room_id: UUID, state: dict[str, Any]) -> None:
    """A running room that doesn't take the newcomer in (it stopped, or can't) gets them the old way."""
    from datetime import datetime
    room = Room.get(id=room_id)
    if room is None:
        _update(room_id, state=FAILED, error="The room is gone.")
        return
    if _running(room) and utcnow() - datetime.fromisoformat(state["join_requested"]) < JOIN_WAIT:
        return
    for command in select(c for c in Command if c.room == room and c.commandtext.startswith("/latejoin")):
        command.delete()
    if _running(room):
        Command(room=room, commandtext="/exit")
        commit()
        _update(room_id, state=STOPPING, stop_requested=utcnow().isoformat(), step="Stopping the room")
    else:
        commit()
        _apply(room_id, restart=True)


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
            if info.is_dir() or name.endswith(".txt") or name == "latejoin_kept.json":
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


def kept_spots(archive: bytes, picked: dict[int, list[list[int]]]) -> dict[int, list[list[int]]]:
    """The picked spots the generation kept (it drops some when they don't all fit), in the generation's order."""
    with zipfile.ZipFile(io.BytesIO(archive)) as zfile:
        if "latejoin_kept.json" not in zfile.namelist():
            return picked  # cut short at the end, if at all
        kept = json.loads(zfile.read("latejoin_kept.json"))
    return {slot: [spots[index] for index in kept.get(str(slot), range(len(spots)))]
            for slot, spots in picked.items()}


class Unplaceable(ValueError):
    pass


def merge(room_data: dict[str, Any], join_data: dict[str, Any], picked: dict[int, list[list[int]]],
          checked: dict[int, set[int]], own: set[int] = frozenset(),
          first_slots: int = 0) -> tuple[dict[str, Any], int, dict[str, int]]:
    """The room's multidata with the newcomer added. `join_data` is the newcomer's generation, its datapackage
    already reduced to checksums; `own` the slots whose own items may move. Returns it, the new slot and a summary."""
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

    original = room_data["locations"]
    kinds = {(slot, location): kind for slot, spots in picked.items() for location, kind in spots}
    proven = proven_spheres(room_data, first_slots)
    # Where everything ends up: picked spots and the newcomer's world, and where each picked spot's item went
    placed: dict[tuple[int, int], tuple[int, int, int]] = {}
    went: dict[tuple[int, int], tuple[int, int]] = {}
    # Which item that is: the spot it came from, or ("new", where the generation put it) for the newcomer's
    holds: dict[tuple[int, int], tuple] = {}
    started: set[tuple] = set()  # the ones that become starting items
    for slot, spots in [*picked.items(), (newcomer, None)]:
        generated = join_data["locations"].get(slot, {})
        if spots is not None and len(generated) > len(spots):
            raise ValueError("The generation has more exchange spots than were picked.")
        for address, (item, owner, flags) in generated.items():
            where = (slot, address) if spots is None else (slot, spots[address - SPOT_BASE][0])
            if owner == newcomer:
                placed[where] = (item, owner, flags)
                holds[where] = ("new", where)
                continue
            index = item - GIFT_BASE
            if owner not in picked or not 0 <= index < len(picked[owner]):
                raise ValueError(f"The generation placed something unexpected: {(item, owner, flags)}")
            origin = (owner, picked[owner][index][0])
            if origin in went:
                raise ValueError("The generation placed an item twice.")
            went[origin] = where
            holds[where] = origin
            placed[where] = tuple(original[owner][origin[1]])

    def problem(where: tuple[int, int], content: tuple[int, int, int]) -> str | None:
        slot, location = where
        item, owner, flags = content
        if slot == newcomer or content == tuple(original[slot][location]):
            return None
        kind = kinds[where]
        if flags & 0b001 and kind not in (OPEN, LATER):
            return "progression where it may not be reachable"
        if flags & 0b011 and kind == EXCLUDED:
            return "a useful item in an excluded spot"
        if owner == slot and slot not in own and content != tuple(original[slot][location]):
            return "a player's own item where their game may not hand it out"
        return None

    for where, content in placed.items():
        if problem(where, content):
            raise ValueError(f"The generation put {problem(where, content)}.")

    def is_checked(where: tuple[int, int]) -> bool:
        return where[0] != newcomer and where[1] in checked.get(where[0], ())

    def fits(where: tuple[int, int], content: tuple[int, int, int]) -> bool:
        slot, location = where
        if slot != newcomer:
            return content == tuple(original[slot][location]) or problem(where, content) is None
        if content[2] & 0b011 and not placed[where][2] & 0b011:
            return False  # may be one of the newcomer's excluded locations
        return not content[2] & 0b001  # might be locked behind itself

    def opens(where: tuple[int, int]) -> float:
        """The sphere a room's spot opens in: the first for one that's reachable now, whatever sphere it was in."""
        return 0 if kinds.get(where) == OPEN else proven.get(where, float("inf"))

    def in_time(where: tuple[int, int], spot: tuple[int, int], content: tuple[int, int, int]) -> bool:
        """Whether `where` opens no later than `spot`, for progression the generation counted on finding there."""
        return not content[2] & 0b001 or (where[0] != newcomer and opens(where) < float("inf")
                                          and opens(where) <= opens(spot))

    def put(where: tuple[int, int], content: tuple[int, int, int], token: tuple) -> None:
        if went.get(holds.get(where)) == where:
            del went[holds[where]]  # what was here isn't any more, so this place isn't its free one either
        placed[where], holds[where] = content, token
        if token[0] != "new":
            went[token] = where

    def settle(spot: tuple[int, int], free: tuple[int, int] | None, content: tuple[int, int, int],
               token: tuple) -> bool:
        """Finds the item meant for `spot` another place: the free one, or a spot whose filler takes the free one."""
        if free is None:
            return False
        if fits(free, content) and in_time(free, spot, content):
            put(free, content, token)
            return True
        for where, filler in placed.items():
            if where[0] != newcomer and not filler[2] & 0b001 and not is_checked(where) \
                    and problem(where, content) is None and in_time(where, spot, content) and fits(free, filler):
                put(free, filler, holds[where])
                put(where, content, token)
                return True
        return False

    # A picked spot checked while the newcomer was generated has handed out its old item already: it keeps that,
    # and the item meant for it goes where the old one went (that place is free, its item is out), or to a spot whose
    # filler goes there. Progression may not turn up later than planned, so it may fit neither. Then it goes back
    # where it came from, and the same goes for the item meant for that spot, and so on. That ends at the free place,
    # or at one of the newcomer's items, which becomes a starting item (the free place then hands out its item twice).
    kept = 0
    start_with: list[int] = []
    for spot in [spot for spot in kinds if is_checked(spot)]:
        content, token = placed.get(spot), holds.get(spot)
        if content is None:
            continue
        kept += 1
        if token == spot:
            continue
        free, seen = went.get(spot), {spot}
        while free is not None and free not in seen and is_checked(free):
            seen.add(free)
            free = went.get(free)
        if free in seen:
            free = None
        placed[spot], holds[spot] = tuple(original[spot[0]][spot[1]]), spot
        while True:
            if token[0] != "new" and is_checked(token):
                break  # that item is out already
            if settle(spot, free, content, token):
                break
            if token[0] == "new":
                start_with.append(content[0])
                started.add(token)
                break
            displaced = placed[token], holds[token]
            put(token, content, token)
            if token == free:
                break
            spot, (content, token) = token, displaced

    locations = {slot: dict(spots) for slot, spots in original.items()}
    locations[newcomer] = {}
    for (slot, location), content in placed.items():
        locations[slot][location] = content
    if set(locations[newcomer]) != set(join_data["locations"][newcomer]):
        raise ValueError("The new player's locations don't line up.")

    merged = dict(room_data)
    merged["locations"] = locations
    merged["slot_info"] = {**room_data["slot_info"], newcomer: info}
    # Besides their name, the ones ROM games connect with (made by their world, and stored in the ROM)
    merged["connect_names"] = {**{name: (0, newcomer) for name, slot in join_data["connect_names"].items()
                                  if tuple(slot) == (0, newcomer)},
                               **room_data["connect_names"], info.name: (0, newcomer)}
    merged["slot_data"] = {**room_data["slot_data"], newcomer: join_data["slot_data"][newcomer]}
    merged["er_hint_data"] = {**room_data.get("er_hint_data", {})}
    if newcomer in join_data.get("er_hint_data", {}):
        merged["er_hint_data"][newcomer] = join_data["er_hint_data"][newcomer]
    merged["precollected_items"] = {**room_data["precollected_items"],
                                    newcomer: list(join_data["precollected_items"].get(newcomer, [])) + start_with}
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
    if proven:
        spheres, count, given = play_through(original, join_data, picked, newcomer, proven, holds, started, checked, kinds)
        merged["spheres"], merged[PROVEN] = spheres, count
        start_with += [placed[where][0] for where, token in holds.items() if token in given]
        merged["precollected_items"][newcomer] = \
            list(join_data["precollected_items"].get(newcomer, [])) + start_with
    elif room_data.get("spheres"):
        # Hints sort by sphere: the newcomer's locations take their spheres from their own generation
        spheres = [{player: set(found) for player, found in sphere.items()} for sphere in room_data["spheres"]]
        found_any = set()
        for number, sphere in enumerate(join_data.get("spheres") or []):
            if sphere.get(newcomer):
                while len(spheres) <= number:
                    spheres.append({})
                spheres[number][newcomer] = set(sphere[newcomer])
                found_any |= set(sphere[newcomer])
        rest = set(locations[newcomer]) - found_any
        if rest:
            spheres.append({newcomer: rest})
        merged["spheres"] = spheres

    elsewhere = [content for (slot, _), content in placed.items() if slot != newcomer]
    moved = [content for (slot, location), content in placed.items()
             if content[1] != newcomer and content != tuple(original.get(slot, {}).get(location, ()))]
    return merged, newcomer, {
        "handed_over": sum(1 for content in elsewhere if content[1] == newcomer),
        "progression_out": sum(1 for content in elsewhere if content[1] == newcomer and content[2] & 0b001),
        "received": sum(1 for content in locations[newcomer].values() if content[1] != newcomer),
        "progression_in": sum(1 for content in locations[newcomer].values()
                              if content[1] != newcomer and content[2] & 0b001),
        "moved_progression": sum(1 for content in moved if content[2] & 0b001),
        "kept": kept,
        "starting_items": len(start_with),
    }


def play_through(original: dict[int, dict[int, tuple[int, int, int]]], join_data: dict[str, Any],
                 picked: dict[int, list[list[int]]], newcomer: int, proven: dict[tuple[int, int], int],
                 holds: dict[tuple[int, int], tuple], started: set[tuple], checked: dict[int, set[int]],
                 kinds: dict[tuple[int, int], int]) -> tuple[list[dict[int, set[int]]], int, list[tuple]]:
    """Plays the merged game in order, to make sure no progression ended up waiting for itself. Returns its spheres
    and how many of them are proven (what's left, possibly out of reach from the start, comes last), and which of the
    newcomer's items they have to start with for that.

    A room's spot opens once all progression that was in the room's earlier spheres is out, wherever it is now; a
    location of the newcomer once all of their progression in earlier spheres of their own generation is."""
    # (whose order, sphere) per location, and per progression item; items of unproven spheres gate nothing proven
    opens: dict[tuple[int, int], tuple[str, int]] = {}
    gates: dict[tuple, tuple[str, int]] = {}
    for (slot, location), number in proven.items():
        opens[slot, location] = ("room", 0 if kinds.get((slot, location)) == OPEN else number)
        if original[slot][location][2] & 0b001:
            gates[slot, location] = ("room", number)
    opens.update({where: ("room", 0) for where, kind in kinds.items() if kind == OPEN})
    join_spheres = join_data.get("spheres") or []
    for number, sphere in enumerate(join_spheres[:max(1, len(join_spheres) - 1)]):
        for slot, addresses in sphere.items():
            for address in addresses:
                where = (slot, address) if slot == newcomer else (slot, picked[slot][address - SPOT_BASE][0])
                if slot == newcomer:
                    opens[where] = ("new", number)
                _, owner, flags = join_data["locations"][slot][address]
                if owner == newcomer and flags & 0b001:
                    gates["new", where] = ("new", number)
    if len(join_spheres) > 1:
        # Of the last one, only what holds others' progression is sure to be in reach: the stand-ins' goal asks for it
        opens.update({(newcomer, address): ("new", len(join_spheres) - 1)
                      for address in join_spheres[-1].get(newcomer, ())
                      if join_data["locations"][newcomer][address][1] != newcomer
                      and join_data["locations"][newcomer][address][2] & 0b001})

    waiting: dict[str, Counter[int]] = {"room": Counter(), "new": Counter()}
    for order, number in gates.values():
        waiting[order][number] += 1
    out: set[tuple] = set()

    def collect(token: tuple) -> None:
        if token in gates and token not in out:
            out.add(token)
            order, number = gates[token]
            waiting[order][number] -= 1

    for token in started:
        collect(token)
    for slot, locations in checked.items():
        for location in locations:
            collect(holds.get((slot, location), (slot, location)))
    given: list[tuple] = []
    result: list[dict[int, set[int]]] = []
    closed = dict(opens)
    while closed:
        reach = {order: min((number for number, count in counts.items() if count), default=float("inf"))
                 for order, counts in waiting.items()}
        opening = [where for where, (order, number) in closed.items() if number <= reach[order]]
        if not opening:
            # Items put back meanwhile can make this order (coarser than the newcomer's real rules) wait for itself
            stuck = next((token for token, (order, number) in gates.items()
                          if order == "new" and number == reach["new"] and token not in out), None)
            if stuck is None:
                raise Unplaceable("Adding the new player would leave an item out of reach. Try again.")
            given.append(stuck)
            collect(stuck)
            continue
        sphere: dict[int, set[int]] = {}
        for where in opening:
            del closed[where]
            sphere.setdefault(where[0], set()).add(where[1])
        for where in opening:
            collect(holds.get(where, where))
        result.append(sphere)
    count = len(result)
    rest: dict[int, set[int]] = {}
    for slot, locations in [*original.items(), (newcomer, join_data["locations"][newcomer])]:
        left = {location for location in locations if (slot, location) not in opens}
        if left:
            rest[slot] = left
    return result + ([rest] if rest else []), count, given


def _prepare(room_id: UUID) -> bool:
    """Stores the newcomer's datapackage and patch file, and their merge input (join.multidata), once. Their Slot
    stays without a seed until they're in. Returns whether it worked."""
    from .upload import process_multidata
    state = read_state(room_id) or {}
    if state.get("join_slot_id") and os.path.exists(os.path.join(folder(room_id), "join.multidata")):
        return True
    room = Room[room_id]
    backup = os.path.join(folder(room_id), "original.archipelago")
    if not os.path.exists(backup):
        with open(backup, "wb") as file:
            file.write(room.seed.multidata)
    with open(os.path.join(folder(room_id), "generated.zip"), "rb") as file:
        join_blob, files = read_archive(file.read())
    stray_slots, join_blob = process_multidata(join_blob, files)
    newcomer = max(_decompress(room.seed.multidata)["slot_info"]) + 1
    join_slot = None
    for slot in stray_slots:
        if slot.player_id == newcomer and join_slot is None:
            join_slot = slot
        else:
            slot.delete()  # the stand-ins
    if join_slot is None:
        commit()
        _update(room_id, state=FAILED, error="The generation doesn't hold the new player where expected.")
        return False
    commit()
    with open(os.path.join(folder(room_id), "join.multidata"), "wb") as file:
        file.write(join_blob)
    _update(room_id, join_slot_id=join_slot.id)
    return True


def finish(room_id: UUID, checked: dict[int, set[int]], own_from_server: set[int],
           take_in: Any = None) -> tuple[dict[str, Any], int, dict[str, int]] | str:
    """Merges the newcomer into the seed with the checks made so far, and calls take_in(merged, newcomer) (a running
    room taking them in) before committing. Returns the merge, or what went wrong (nothing changed then)."""
    room = Room[room_id]
    state = read_state(room_id) or {}
    seed = room.seed
    original = seed.multidata
    room_data = _decompress(original)
    if state.get("name") in room_data["connect_names"]:
        return "They're in already."
    with open(os.path.join(folder(room_id), "picked.json"), encoding="utf-8") as file:
        picked = {int(slot): spots for slot, spots in json.load(file).items()}
    with open(os.path.join(folder(room_id), "join.multidata"), "rb") as file:
        join_data = _decompress(file.read())
    own = set(room_data["slot_info"]) if state.get("move_local") else own_from_server
    try:
        merged, newcomer, summary = merge(room_data, join_data, picked, checked, own,
                                          _first_slots(room_id, room_data))
    except ValueError as error:
        return str(error)
    from .models import Slot
    join_slot = Slot.get(id=state.get("join_slot_id"))
    if join_slot is None:
        return "The new player's files are gone."
    blob = _compress(original, merged)
    if take_in is not None:
        take_in(merged, newcomer)
    join_slot.seed = seed
    seed.multidata = blob
    commit()
    return merged, newcomer, summary


def _drop_join_slot(room_id: UUID) -> None:
    from .models import Slot
    state = read_state(room_id) or {}
    join_slot = Slot.get(id=state.get("join_slot_id"))
    if join_slot is not None and join_slot.seed is None:
        join_slot.delete()
        commit()


def _apply(room_id: UUID, restart: bool) -> None:
    """Merges with the room stopped (or not running)."""
    if not _prepare(room_id):
        return
    room = Room[room_id]
    save = _save(room)
    checked = {slot: set(locations) for (team, slot), locations in save.get("location_checks", {}).items()
               if team == 0}
    result = finish(room_id, checked, own_items_from_server(save))
    if isinstance(result, str):
        _drop_join_slot(room_id)
        _update(room_id, state=RESTARTING if restart else FAILED, error=result, failed=True, step=None,
                restart_requested=utcnow().isoformat())
        return
    merged, newcomer, summary = result
    _update(room_id, state=RESTARTING if restart else DONE, slot=newcomer, summary=summary, step=None,
            restart_requested=utcnow().isoformat(), finished=None if restart else utcnow().isoformat())
    logger.info("Added %s to room %s as slot %s: %s", merged["slot_info"][newcomer].name, room_id, newcomer, summary)


def join_live(ctx: Any, where: str) -> None:
    """In the room's process, between two messages: takes the newcomer in without disconnecting anybody. If that
    can't be done, the room is stopped and the site adds them while it's down (see _merge_when_stopped)."""
    global _base
    _base = where
    room_id = ctx.room_id
    state = read_state(room_id) or {}
    if state.get("state") != JOINING:
        return
    checked = {slot: set(locations) for (team, slot), locations in ctx.location_checks.items() if team == 0}
    own = {slot for (team, slot), value in ctx.game_items_handling.items() if team == 0 and value & 0b010}
    try:
        with db_session:
            result = finish(room_id, checked, own, take_in=ctx.take_in_late_player)
    except Exception:
        logger.exception("Room %s couldn't take in the new player", room_id)
        ctx.logger.exception("Couldn't take in the new player; restarting to add them")
        # nothing was committed: the site adds them while the room is down
        _update(room_id, state=STOPPING, stop_requested=utcnow().isoformat(), step="Stopping the room")
        try:
            ctx.server.ws_server.close()
        finally:
            ctx.exit_event.set()
        return
    if isinstance(result, str):
        with db_session:
            _drop_join_slot(room_id)
        _update(room_id, state=FAILED, error=result, step=None, finished=utcnow().isoformat())
        return
    merged, newcomer, summary = result
    ctx.save()
    _update(room_id, state=DONE, slot=newcomer, summary=summary, step=None, live=True,
            finished=utcnow().isoformat())
    logger.info("Room %s took in %s as slot %s: %s", room_id, merged["slot_info"][newcomer].name, newcomer, summary)


def _wake(room_id: UUID, state: dict[str, Any]) -> None:
    """Starts the room again once it has shut down, with the new player (or unchanged, if adding them failed)."""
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
    _update(room_id, state=FAILED if state.get("failed") else DONE, finished=utcnow().isoformat())


# The host's page and API

def status(room: Room) -> dict[str, Any]:
    state = read_state(room.id) or {}
    return {
        "available": problem_with_room(room) is None or is_busy(state),
        "problem": problem_with_room(room) if not is_busy(state) else None,
        "busy": is_busy(state),
        "state": state.get("state"),
        "name": state.get("name"),
        "game": state.get("game"),
        "error": state.get("error"),
        "step": state.get("step"),
        "slot": state.get("slot"),
        "summary": state.get("summary"),
        "results": state.get("results") or [],  # the ones sent along who had their turn already
        "waiting": [{"name": player["name"], "game": player["game"]} for player in state.get("queue") or []],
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
    uploads = [upload for upload in request.files.getlist("yaml") if upload.filename]
    if not uploads:
        return jsonify(error="Choose the new players' YAMLs."), 400
    if len(uploads) > MAX_PLAYERS:
        return jsonify(error=f"At most {MAX_PLAYERS} players can be added at a time."), 400
    from .lobbies.files import MAX_APWORLD_BYTES
    worlds = [(upload.filename, upload.read(MAX_APWORLD_BYTES + 1))
              for upload in request.files.getlist("apworld") if upload.filename]
    yamls = [(upload.filename, upload.read(MAX_YAMLS_BYTES + 1)) for upload in uploads]
    problem = request_joins(room, yamls, worlds, request.form.get("move_local") in ("1", "true", "on"))
    if problem:
        return jsonify(error=problem), 400
    return jsonify(status(room))


@app.post("/api/rooms/<suuid:room_id>/late-join/dismiss")
def api_late_join_dismiss(room_id: UUID) -> Any:
    if request.headers.get("X-Lobby") != "1":
        return jsonify(error="Missing X-Lobby header."), 400
    room = _host_room(room_id)
    state = read_state(room.id)
    if state and not is_busy(state):
        _write_state(room.id, {})
    return jsonify(status(room))

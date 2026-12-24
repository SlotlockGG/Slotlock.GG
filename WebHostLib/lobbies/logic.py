"""The logic tracker: for a room generated on the website, which unchecked locations each slot can reach right now.

When the website generates a game (in a lobby or on the Generate page), what went into it is kept: the seed number,
the YAMLs, APWorlds and settings, or the website's rolled options, plus a snapshot of the game code of that moment
(hard links, so it costs next to no space). The tracker replays that generation in the lobby runner, without network,
up to the point where items are placed (deploy/lobby-runner/logic.py), and checks the room's current progress against
the rebuilt rules. Only the room's owner can see it. Race games can't be replayed, so they have none.

Layout of the folder: seeds/<seed id>/ (one generation), worlds/<sha256>.apworld (uploaded APWorlds, shared),
code/<version>/ (game code snapshots, shared).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import threading
import time
from datetime import timedelta
from typing import Any
from uuid import UUID

from flask import abort, jsonify, render_template, request, session
from pony.orm import db_session

from Utils import local_path, restricted_loads, utcnow
from . import runner
from .. import app
from ..models import Command, Room, Seed

logger = logging.getLogger("lobby_logic")

INPUTS = "inputs.json"
RESULT = "result.json"
LATE_JOIN_GAME = "Late Join Exchange"  # worlds/late_join, the stand-ins of a late join's generation
REPLAY_CHECKS = 2  # bumped when deploy/lobby-runner/logic.py checks differently, so kept answers are worked out anew
JOINS = "joins"  # joins/<slot>/: the inputs of a late join's generation, for the slot that joined
SLOW_RELEASE = "slow_release.json"
SLOW_RELEASE_PACES = (0, 5, 10, 15, 30, 60)  # minutes between batches; 0 sends each batch once it's in logic
RESEND_AFTER = timedelta(minutes=10)  # a sent check the room hasn't registered by then is sent again
MIN_SECONDS_BETWEEN_RUNS = 45
UNUSED_KEPT = timedelta(days=1)  # inputs of a generation that never became a seed

_running: dict[UUID, float] = {}  # seed id -> when its run started
_finished_at: dict[UUID, float] = {}
_lock = threading.Lock()
_store_lock = threading.Lock()  # saving inputs and cleaning up never overlap
_STARTED = int(time.time())


def base() -> str:
    return app.config.get("LOBBY_LOGIC_PATH") or os.path.join(os.path.dirname(app.config["LOBBY_FILES_PATH"]),
                                                              "lobby_logic")


def folder(seed_id: UUID) -> str:
    return os.path.join(base(), "seeds", str(seed_id))


def _world_path(sha256: str) -> str:
    return os.path.join(base(), "worlds", f"{sha256}.apworld")


def _code_path(version: str) -> str:
    return os.path.join(base(), "code", version)


def code_version() -> str:
    """The running code: its git commit, plus when this process started, since files can change between commits."""
    git = local_path(".git")
    commit = "nogit"
    try:
        with open(os.path.join(git, "HEAD"), encoding="utf-8") as file:
            head = file.read().strip()
        if head.startswith("ref: "):
            ref = head[5:]
            try:
                with open(os.path.join(git, *ref.split("/")), encoding="utf-8") as file:
                    commit = file.read().strip()
            except OSError:
                with open(os.path.join(git, "packed-refs"), encoding="utf-8") as file:
                    commit = next((line.split()[0] for line in file if line.rstrip().endswith(" " + ref)), "nogit")
        else:
            commit = head
    except OSError:
        pass
    return f"{commit[:12]}-{_STARTED}"


def _snapshot_code() -> str:
    """A snapshot of the game code as it is now, made once per version."""
    version = code_version()
    target = _code_path(version)
    if not os.path.isdir(target):
        partial = target + ".partial"
        shutil.rmtree(partial, ignore_errors=True)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        runner._copy_code(partial, set())
        os.replace(partial, target)
    return version


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def save_inputs(seed_id: UUID, *, seed: int, meta: dict[str, Any], meta_yaml: str = "",
                yamls: dict[str, bytes] | None = None, world_files: list[tuple[str, str]] | None = None,
                replaced_games: set[str] | frozenset[str] = frozenset(), rolled_options: bytes | None = None) -> None:
    """Keeps what a generation used, so the tracker can replay it. `yamls` with `world_files` for a generation in the
    lobby runner, `rolled_options` for one by the website's own generator."""
    with _store_lock:
        _save_inputs(seed_id, seed, meta, meta_yaml, yamls, world_files, replaced_games, rolled_options)


def _save_inputs(seed_id: UUID, seed: int, meta: dict[str, Any], meta_yaml: str, yamls: dict[str, bytes] | None,
                 world_files: list[tuple[str, str]] | None, replaced_games: set[str] | frozenset[str],
                 rolled_options: bytes | None) -> None:
    _store(folder(seed_id), seed, meta, meta_yaml, yamls, world_files, replaced_games, rolled_options, {})


def save_join_inputs(seed_id: UUID, slot: int, *, name: str, game: str, seed: int, seed_name: str,
                     meta: dict[str, Any], yamls: dict[str, bytes], world_files: list[tuple[str, str]],
                     replaced_games: set[str]) -> None:
    """Keeps what a late join's generation used (WebHostLib/latejoin.py), so the tracker can replay it for the slot
    that joined: that slot isn't part of the room's own generation."""
    with _store_lock:
        _store(join_folder(seed_id, slot), seed, meta, "", yamls, world_files, replaced_games, None,
               {"slot": slot, "name": name, "game": game, "seed_name": seed_name})


def join_folder(seed_id: UUID, slot: int) -> str:
    return os.path.join(folder(seed_id), JOINS, str(slot))


def _joins(seed_id: UUID) -> dict[int, dict[str, Any]]:
    """The kept late joins of a seed, by slot."""
    joins = {}
    path = os.path.join(folder(seed_id), JOINS)
    for name in os.listdir(path) if os.path.isdir(path) else []:
        inputs = _read_json(os.path.join(path, name, INPUTS)) if name.isdigit() else None
        if inputs:
            joins[int(name)] = inputs
    return joins


def _store(target: str, seed: int, meta: dict[str, Any], meta_yaml: str, yamls: dict[str, bytes] | None,
           world_files: list[tuple[str, str]] | None, replaced_games: set[str] | frozenset[str],
           rolled_options: bytes | None, more: dict[str, Any]) -> None:
    version = _snapshot_code()
    worlds = []
    for module, path in world_files or []:
        sha256 = _sha256(path)
        stored = _world_path(sha256)
        # A copy of its own, so nothing done to the given file later changes it. One that got damaged is replaced.
        if not os.path.exists(stored) or _sha256(stored) != sha256:
            os.makedirs(os.path.dirname(stored), exist_ok=True)
            shutil.copyfile(path, stored + ".partial")
            os.replace(stored + ".partial", stored)
        worlds.append([module, sha256])

    partial = target + ".partial"
    shutil.rmtree(partial, ignore_errors=True)
    os.makedirs(os.path.join(partial, "Players"))
    try:
        for name, content in (yamls or {}).items():
            with open(os.path.join(partial, "Players", name), "wb") as file:
                file.write(content)
        if rolled_options is not None:
            with open(os.path.join(partial, "rolled_options.pickle"), "wb") as file:
                file.write(rolled_options)
        with open(os.path.join(partial, INPUTS), "w", encoding="utf-8") as file:
            json.dump({"mode": "rolled" if rolled_options is not None else "yamls", "seed": seed, "meta": meta,
                       "meta_yaml": meta_yaml, "replaced_games": sorted(replaced_games), "worlds": worlds,
                       "code": version, **more}, file)
        joins = os.path.join(target, JOINS)
        if os.path.isdir(joins):  # a seed's own inputs saved after its late joins (not expected) keep them
            os.replace(joins, os.path.join(partial, JOINS))
        shutil.rmtree(target, ignore_errors=True)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        os.replace(partial, target)
    except Exception:
        shutil.rmtree(partial, ignore_errors=True)
        raise


def keep(seed_id: UUID, **inputs: Any) -> None:
    """save_inputs, but a failure only costs the game its tracker."""
    try:
        save_inputs(seed_id, **inputs)
    except Exception:
        logger.exception("Couldn't keep the generation's inputs for the logic tracker")
        discard(seed_id)


def discard(seed_id: UUID) -> None:
    shutil.rmtree(folder(seed_id), ignore_errors=True)


def _read_json(path: str) -> dict[str, Any] | None:
    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def _race(seed: Seed) -> bool:
    try:
        return bool(json.loads(seed.meta).get("race"))
    except ValueError:
        return False


def available(room: Room) -> bool:
    return (runner.enabled(app.config) and not _race(room.seed)
            and (os.path.exists(os.path.join(folder(room.seed.id), INPUTS)) or bool(_joins(room.seed.id))))


def progress(room: Room) -> tuple[dict[str, Any], dict[str, Any], str]:
    """The room's multidata, the replay's view of its progress, and a fingerprint of that progress."""
    from MultiServer import Context
    multidata = Context.decompress(room.seed.multidata)
    try:
        save = restricted_loads(room.multisave) if room.multisave else {}
    except Exception:
        save = {}
    checks = save.get("location_checks", {})
    sent = save.get("received_items")
    members = {slot: tuple(info.group_members) for slot, info in multidata["slot_info"].items()
               if info.group_members}
    slots, received = {}, []
    for slot, locations in multidata["locations"].items():
        checked = sorted(location for location in checks.get((0, slot), ()) if location in locations)
        slots[str(slot)] = {"locations": sorted(locations), "checked": checked,
                            "items": {str(location): [item[0], item[1]] for location, item in locations.items()}}
        if sent is None:  # a save from before the server kept them: go by the checked locations instead
            for location in checked:
                item, receiver = locations[location][0], locations[location][1]
                received += [[item, player] for player in members.get(receiver, (receiver,))]
    if sent is not None:
        # Everything the server handed out, including !getitem and item link copies, but not the starting
        # inventory, which the rebuilt world has already
        for slot in multidata["locations"]:
            received += [[item[0], slot] for item in sent.get((0, slot, True), ())]
    games = sorted({info.game for info in multidata["slot_info"].values()})
    data = {"seed_name": multidata["seed_name"], "slots": slots, "received": received,
            "games": games, "world_folders": _world_folders(games),
            "names": {str(slot): info.name for slot, info in multidata["slot_info"].items()},
            "game_of": {str(slot): info.game for slot, info in multidata["slot_info"].items()}}
    fingerprint = hashlib.sha256(json.dumps([[slots[slot]["checked"] for slot in sorted(slots)],
                                             sorted(map(tuple, received))]).encode()).hexdigest()
    return multidata, data, fingerprint


def _world_folders(games: list[str]) -> list[str]:
    """The folders of the website's worlds for these games, so the replay loads only those."""
    import worlds
    from worlds.AutoWorld import AutoWorldRegister
    worlds.ensure_worlds_loaded()
    folders = set()
    for game in games:
        parts = getattr(AutoWorldRegister.world_types.get(game), "__module__", "").split(".")
        if len(parts) >= 2 and parts[0] == "worlds":
            folders.add(parts[1])
    return sorted(folders)


def _run(config: dict[str, Any], seed_id: UUID, data: dict[str, Any], fingerprint: str) -> None:
    try:
        seed_folder = folder(seed_id)
        inputs = _read_json(os.path.join(seed_folder, INPUTS))
        joins = {slot: join for slot, join in _joins(seed_id).items()
                 if data.get("names", {}).get(str(slot)) == join.get("name")
                 and data.get("game_of", {}).get(str(slot)) == join.get("game")}
        if inputs is None and not joins:
            return
        if inputs is not None:
            # The slots that joined late aren't in the room's own generation: leave their worlds out of its replay
            own = {slot: found for slot, found in data["slots"].items() if int(slot) not in joins}
            games = sorted({game for slot, game in data["game_of"].items() if int(slot) not in joins}) \
                if joins else data["games"]
            answer = _replay(config, seed_folder, inputs,
                             {**data, "slots": own, "games": games, "world_folders": _world_folders(games),
                              "mode": inputs["mode"], "seed": inputs["seed"], "meta": inputs["meta"]}, str(seed_id))
        else:
            answer = {"ok": True, "slots": {}}  # a room whose own generation can't be replayed
        if joins:
            slots = answer.setdefault("slots", {})
            for slot, join in sorted(joins.items()):
                slots[str(slot)] = _join_answer(config, seed_id, slot, join, data)
        if os.path.isdir(seed_folder):
            with open(os.path.join(seed_folder, RESULT), "w", encoding="utf-8") as file:
                json.dump({"fingerprint": fingerprint, "at": utcnow().isoformat(), "answer": answer}, file)
    except Exception:
        logger.exception("Logic run for %s failed", seed_id)
    finally:
        with _lock:
            _running.pop(seed_id, None)
            _finished_at[seed_id] = time.monotonic()


def _join_answer(config: dict[str, Any], seed_id: UUID, slot: int, join: dict[str, Any],
                 data: dict[str, Any]) -> dict[str, Any]:
    """What a slot that joined late can reach, from a replay of its own join's generation. That only depends on its
    own checks and items, so the last answer is reused while those stay the same."""
    progress_of = data["slots"][str(slot)]
    received = [entry for entry in data["received"] if entry[1] == slot]
    games = [LATE_JOIN_GAME, join["game"]]
    job_data = {"seed_name": data["seed_name"], "slots": {str(slot): progress_of}, "received": received,
                "games": games, "world_folders": _world_folders(games), "mode": "yamls", "seed": join["seed"],
                "meta": join["meta"], "outputname": join["seed_name"]}
    fingerprint = hashlib.sha256(json.dumps([progress_of["checked"], sorted(map(tuple, received)),
                                             join["seed"], join.get("code"), REPLAY_CHECKS]).encode()).hexdigest()
    stored_path = os.path.join(join_folder(seed_id, slot), RESULT)
    stored = _read_json(stored_path)
    if stored and stored.get("fingerprint") == fingerprint:
        return stored["found"]
    answer = _replay(config, join_folder(seed_id, slot), join, job_data, f"{seed_id} slot {slot}")
    if answer.get("ok"):
        found = (answer.get("slots") or {}).get(str(slot)) or {"error": "the replay gave no answer for it"}
    else:
        found = {"error": answer.get("error") or "its world couldn't be rebuilt"}
    with open(stored_path, "w", encoding="utf-8") as file:
        json.dump({"fingerprint": fingerprint, "found": found}, file)
    return found


def _replay(config: dict[str, Any], inputs_folder: str, inputs: dict[str, Any], job_data: dict[str, Any],
            label: str) -> dict[str, Any]:
    """Runs one replay in the lobby runner and returns its answer (see deploy/lobby-runner/logic.py)."""
    players = os.path.join(inputs_folder, "Players")
    yamls = {}
    for name in sorted(os.listdir(players)):
        with open(os.path.join(players, name), "rb") as file:
            yamls[name] = file.read()
    extra = {"logic_input.json": json.dumps(job_data).encode()}
    for name in ("rolled_options.pickle", "slot_options.json"):
        path = os.path.join(inputs_folder, name)
        if os.path.exists(path):
            with open(path, "rb") as file:
                extra[name] = file.read()
    code = _code_path(inputs.get("code", ""))
    job = runner.Run(yamls=yamls, kind="logic", meta=inputs["meta"], meta_yaml=inputs["meta_yaml"],
                     world_files=[(module, _world_path(sha256)) for module, sha256 in inputs["worlds"]],
                     replaced_games=set(inputs["replaced_games"]), extra_files=extra,
                     code_root=code if inputs.get("code") and os.path.isdir(code) else None)
    result = runner.run(config, job)
    answer = None
    if result.ok and result.archive:
        try:
            answer = json.loads(result.archive)
        except ValueError:
            answer = None
    if answer is None:
        if result.timed_out:
            answer = {"ok": False, "error": "Rebuilding the world took too long."}
        else:
            answer = {"ok": False, "error": "The world couldn't be rebuilt."}
        logger.warning("Logic run for %s failed:\n%s", label, result.log[-5000:])
    elif not answer.get("ok"):
        logger.warning("Logic run for %s: %s\n%s", label, answer.get("error"), result.log[-5000:])
    return answer


def _start(seed_id: UUID, data: dict[str, Any], fingerprint: str, forced: bool) -> bool:
    with _lock:
        if seed_id in _running:
            return False
        since = time.monotonic() - _finished_at.get(seed_id, float("-inf"))
        if not forced and since < MIN_SECONDS_BETWEEN_RUNS:
            return False
        if forced and since < 10:
            return False
        _running[seed_id] = time.monotonic()
    threading.Thread(target=_run, args=(app.config, seed_id, data, fingerprint),
                     name="lobby-logic", daemon=True).start()
    return True


def status(room: Room, refresh: bool = False) -> dict[str, Any]:
    multidata, data, fingerprint = progress(room)
    seed_id = room.seed.id
    stored = _read_json(os.path.join(folder(seed_id), RESULT))
    stale = stored is None or stored.get("fingerprint") != fingerprint
    if stale or refresh:
        _start(seed_id, data, fingerprint, forced=refresh)
    with _lock:
        working = seed_id in _running
    answer = (stored or {}).get("answer") or {}
    slots = []
    for slot, info in sorted(multidata["slot_info"].items()):
        if str(slot) not in data["slots"]:
            continue  # item link groups have no locations
        progress_of = data["slots"][str(slot)]
        found = dict((answer.get("slots") or {}).get(str(slot)) or {})
        if found.get("error") == "missing":
            found["error"] = ("it joined after the start (Add a player) before the tracker kept late joins, so there's "
                              "nothing to replay for it")
        slots.append({"slot": slot, "name": info.name, "game": info.game,
                      "checked": len(progress_of["checked"]), "total": len(progress_of["locations"]),
                      "in_logic": found.get("in_logic"), "out_of_logic": found.get("out_of_logic"),
                      "goal": found.get("goal"), "error": found.get("error")})
    releases = _read_json(os.path.join(folder(seed_id), SLOW_RELEASE)) or {}
    for entry in slots:
        release = (releases.get("slots") or {}).get(str(entry["slot"]))
        if release:
            entry["slow_release"] = {"every_minutes": release["every_minutes"],
                                     "finish_on_goal": release["finish_on_goal"], "sent": release["sent_count"],
                                     "last_batch": release.get("last_batch"), "done": release.get("done", False)}
    return {"working": working, "stale": stale, "at": (stored or {}).get("at"),
            "error": None if not stored or answer.get("ok") else answer.get("error"), "slots": slots,
            "paces": list(SLOW_RELEASE_PACES)}


# Slow release: a host can release a slot gradually instead of all at once. Whenever the tracker's answer is up to date,
# the slot's locations that are in logic are sent out through the room's own /send_location command, as if the player
# had kept playing and checked everything they could reach. What the others then send back can bring more into logic.

_release_lock = threading.Lock()


def _release_path(seed_id: UUID) -> str:
    return os.path.join(folder(seed_id), SLOW_RELEASE)


def _write_releases(seed_id: UUID, releases: dict[str, Any]) -> None:
    path = _release_path(seed_id)
    if not releases.get("slots"):
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path + ".partial", "w", encoding="utf-8") as file:
        json.dump(releases, file)
    os.replace(path + ".partial", path)


def start_slow_release(room: Room, slot: int, every_minutes: int, finish_on_goal: bool) -> str | None:
    """Starts (or changes) a slow release of a slot. Returns why it can't, if it can't."""
    if every_minutes not in SLOW_RELEASE_PACES:
        return "Pick one of the offered paces."
    multidata, _, _ = progress(room)
    if slot not in multidata["locations"]:
        return "That slot has no locations to release."
    stored = _read_json(os.path.join(folder(room.seed.id), RESULT)) or {}
    found = ((stored.get("answer") or {}).get("slots") or {}).get(str(slot)) or {}
    if found.get("error"):
        return "This slot's logic can't be worked out, so it can't be released slowly."
    with _release_lock:
        releases = _read_json(_release_path(room.seed.id)) or {"slots": {}}
        current = releases["slots"].get(str(slot)) or {"sent": {}, "sent_count": 0,
                                                       "started": utcnow().isoformat(), "last_batch": None}
        current.update({"every_minutes": every_minutes, "finish_on_goal": bool(finish_on_goal), "done": False})
        releases["slots"][str(slot)] = current
        _write_releases(room.seed.id, releases)
    logger.info("Slow release of slot %s started in room %s", slot, room.id)
    return None


def stop_slow_release(room: Room, slot: int) -> None:
    with _release_lock:
        releases = _read_json(_release_path(room.seed.id)) or {"slots": {}}
        releases["slots"].pop(str(slot), None)
        _write_releases(room.seed.id, releases)


def _location_ids(multidata: dict[str, Any], slot: int, found: dict[str, Any]) -> list[int]:
    if found.get("in_logic_ids") is not None:
        return list(found["in_logic_ids"])
    # From a rebuild made before the ids were part of the answer: look the names up
    from worlds.AutoWorld import AutoWorldRegister
    game = multidata["slot_info"][slot].game
    names = (multidata.get("datapackage") or {}).get(game, {}).get("location_name_to_id") or \
        getattr(AutoWorldRegister.world_types.get(game), "location_name_to_id", {})
    return [names[name] for name in found.get("in_logic") or () if name in names]


_last_tick = 0.0
TICK_SECONDS = 20


def slow_release_tick(force: bool = False) -> None:
    """Moves every slow release along; called every few seconds by the lobby maintenance thread."""
    global _last_tick
    if not force and time.monotonic() - _last_tick < TICK_SECONDS:
        return
    _last_tick = time.monotonic()
    seeds = os.path.join(base(), "seeds")
    for name in os.listdir(seeds) if os.path.isdir(seeds) else []:
        if not os.path.exists(os.path.join(seeds, name, SLOW_RELEASE)):
            continue
        try:
            with db_session:
                _advance(UUID(name))
        except Exception:
            logger.exception("Slow release in seed %s failed", name)


def _advance(seed_id: UUID) -> None:
    room = Room.select(lambda room: room.seed.id == seed_id).first()
    if room is None or not available(room):
        return
    multidata, data, fingerprint = progress(room)
    stored = _read_json(os.path.join(folder(seed_id), RESULT))
    if stored is None or stored.get("fingerprint") != fingerprint:
        _start(seed_id, data, fingerprint, forced=False)  # not up to date: work it out first
        return
    answer = stored.get("answer") or {}
    if not answer.get("ok"):
        return
    if Command.select(lambda command: command.room == room).exists():
        return  # the room hasn't taken the last commands yet (it may be asleep): don't pile more on
    now = utcnow()
    commands = []
    with _release_lock:
        releases = _read_json(_release_path(seed_id)) or {"slots": {}}
        for slot_key, release in releases["slots"].items():
            slot = int(slot_key)
            if release.get("done") or slot not in multidata["locations"]:
                continue
            progress_of = data["slots"][slot_key]
            unchecked = set(progress_of["locations"]) - set(progress_of["checked"])
            name = multidata["slot_info"][slot].name
            if not unchecked:
                release["done"] = True
                continue
            found = (answer.get("slots") or {}).get(slot_key) or {}
            if found.get("error"):
                continue
            if found.get("goal") and release["finish_on_goal"]:
                commands.append(f"/release {name}")  # takes the rest of the line as the name
                release["done"] = True
                release["sent_count"] += len(unchecked)
                release["last_batch"] = now.isoformat()
                continue
            if release["every_minutes"] and release.get("last_batch") and \
                    now - _parse_time(release["last_batch"]) < timedelta(minutes=release["every_minutes"]):
                continue
            recently_sent = {int(location) for location, at in release["sent"].items()
                             if now - _parse_time(at) < RESEND_AFTER}
            batch = sorted(location for location in _location_ids(multidata, slot, found)
                           if location in unchecked and location not in recently_sent)
            if not batch:
                continue
            for location in batch:
                commands.append(f"/send_location {_quote(name)} {location}")
                release["sent"][str(location)] = now.isoformat()
            release["sent"] = {location: at for location, at in release["sent"].items()
                               if int(location) in unchecked}  # forget what the room has registered
            release["sent_count"] += len(batch)
            release["last_batch"] = now.isoformat()
            logger.info("Slow release in room %s: sending %d checks of %s", room.id, len(batch), name)
        if commands:
            for text in commands:
                Command(room=room, commandtext=text)
        _write_releases(seed_id, releases)


def _quote(name: str) -> str:
    import shlex
    return shlex.quote(name)


def _parse_time(iso: str) -> Any:
    from datetime import datetime
    return datetime.fromisoformat(iso)


def _host_room(room_id: UUID) -> Room:
    room = Room.get(id=room_id)
    if room is None or room.owner != session.get("_id") or not available(room):
        abort(404)
    return room


@app.route("/room/<suuid:room_id>/logic")
def room_logic(room_id: UUID) -> str:
    room = _host_room(room_id)
    return render_template("lobbies/logic.html", room=room)


@app.get("/api/rooms/<suuid:room_id>/logic")
def api_room_logic(room_id: UUID) -> Any:
    return jsonify(status(_host_room(room_id)))


@app.post("/api/rooms/<suuid:room_id>/logic/slow-release")
def api_room_slow_release(room_id: UUID) -> Any:
    if request.headers.get("X-Lobby") != "1":
        return jsonify(error="Missing X-Lobby header."), 400
    room = _host_room(room_id)
    body = request.get_json(silent=True) or {}
    try:
        slot = int(body["slot"])
        every_minutes = int(body.get("every_minutes", 0))
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Say which slot and how fast."), 400
    if body.get("stop"):
        stop_slow_release(room, slot)
    else:
        problem = start_slow_release(room, slot, every_minutes, bool(body.get("finish_on_goal", True)))
        if problem:
            return jsonify(error=problem), 400
    return jsonify(status(room))


@app.post("/api/rooms/<suuid:room_id>/logic")
def api_room_logic_refresh(room_id: UUID) -> Any:
    if request.headers.get("X-Lobby") != "1":  # only the page's own script, not a form on another site
        return jsonify(error="Missing X-Lobby header."), 400
    return jsonify(status(_host_room(room_id), refresh=True))


def clean_up() -> None:
    """Keeps a generation's inputs for as long as its seed exists. Shared APWorlds and code snapshots go once no kept
    generation needs them (the snapshot of the running code stays)."""
    with _store_lock:
        _clean_up()


def _clean_up() -> None:
    seeds = os.path.join(base(), "seeds")
    used_worlds, used_code = set(), {code_version()}
    for name in os.listdir(seeds) if os.path.isdir(seeds) else []:
        path = os.path.join(seeds, name)
        try:
            seed_id = UUID(name.removesuffix(".partial"))
        except ValueError:
            continue
        with db_session:
            exists = Seed.exists(id=seed_id)
        young = time.time() - os.path.getmtime(path) < UNUSED_KEPT.total_seconds()
        if not exists and not young:
            shutil.rmtree(path, ignore_errors=True)
            continue
        kept = [_read_json(os.path.join(path, INPUTS)) or {}]
        joins = os.path.join(path, JOINS)
        kept += [_read_json(os.path.join(joins, join, INPUTS)) or {}
                 for join in (os.listdir(joins) if os.path.isdir(joins) else [])]
        for inputs in kept:
            used_worlds.update(sha256 for _, sha256 in inputs.get("worlds", []))
            if inputs.get("code"):
                used_code.add(inputs["code"])
    worlds = os.path.join(base(), "worlds")
    for name in os.listdir(worlds) if os.path.isdir(worlds) else []:
        if name.removesuffix(".apworld") not in used_worlds:
            os.remove(os.path.join(worlds, name))
    code = os.path.join(base(), "code")
    for name in os.listdir(code) if os.path.isdir(code) else []:
        if name not in used_code and not (name.endswith(".partial") and name[:-8] in used_code):
            shutil.rmtree(os.path.join(code, name), ignore_errors=True)

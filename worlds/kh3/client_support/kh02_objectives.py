"""Opt-in 0.2 objective observations and durable, seed-scoped check transport.

No reward grants or save-file inspection. A campaign must be explicitly bound;
merely launching a vanilla 0.2 save must never check locations for a KH3 seed.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

OBJECTIVE_KEYS = tuple(f"KH02:Objective:{n:03}" for n in range(1, 52))
DEFAULT_ROOT = Path(r"D:\Steam\steamapps\common\KINGDOM HEARTS HD 2.8 Final Chapter Prologue\KINGDOM HEARTS 0.2 Birth by Sleep\Binaries\Win64\kh02_bridge")


def read_json(path: Path) -> dict:
    if path.stat().st_size > 65536:
        raise ValueError("Oversized 0.2 bridge file")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Invalid 0.2 bridge object")
    return value


def write_json(path: Path, payload: dict) -> None:
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def completed_objectives(root: Path, *, now_ms: int | None = None) -> set[str]:
    status = read_json(root / "state.json")
    observation = read_json(root / "objectives.json")
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    timestamp = observation.get("observed_at_ms")
    states = observation.get("states")
    if (status.get("ready") is not True or observation.get("ready") is not True
            or observation.get("protocol") != 1 or observation.get("game") != "kh02"
            or not status.get("session") or observation.get("session") != status["session"]
            or type(timestamp) is not int or not 0 <= now_ms - timestamp <= 5000
            or not isinstance(states, list) or len(states) != len(OBJECTIVE_KEYS)
            or any(type(state) is not int or state not in (0, 1, 2) for state in states)):
        raise ValueError("0.2 objective snapshot is stale, unavailable, or invalid")
    return {key for key, state in zip(OBJECTIVE_KEYS, states) if state == 2}


def bind_campaign(root: Path, seed_name: str, slot: int, *, local_test: bool = False, team: int = 0) -> dict:
    """Explicit enrollment; exclude already-completed objectives from a new run."""
    if not seed_name.strip() or type(slot) is not int or slot < 0 or (not local_test and slot == 0) or type(team) is not int or team < 0:
        raise ValueError("A seed name and valid slot are required")
    path = root / "objective_binding.json"
    if path.exists():
        old = read_json(path)
        if old.get("seed_name") == seed_name and old.get("slot") == slot and old.get("local_test") == local_test and old.get("team", 0) == team:
            return old  # Rebinding cannot erase the baseline or replay checks.
        raise ValueError("A different campaign is bound; archive its binding explicitly before rebinding")
    binding = dict(protocol=1, binding_id=uuid.uuid4().hex, seed_name=seed_name,
                   slot=slot, team=team, local_test=local_test, excluded=sorted(completed_objectives(root)))
    write_json(path, binding)
    return binding


def collect(root: Path, *, seed_name: str, slot: int, local_test: bool = False, team: int = 0) -> set[str]:
    """Merge native completion flags into a monotonic journal before sending."""
    # CLI and interactive client share the journal. Never race read/modify/write.
    lock = root / "objective_journal.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(descriptor)
    try:
        binding = read_json(root / "objective_binding.json")
        if (binding.get("protocol") != 1 or binding.get("seed_name") != seed_name
                or binding.get("slot") != slot or binding.get("team", 0) != team or binding.get("local_test") is not local_test
                or not isinstance(binding.get("binding_id"), str) or not binding["binding_id"]):
            raise ValueError("0.2 campaign does not match this seed/slot")
        excluded = binding.get("excluded")
        if not isinstance(excluded, list) or any(key not in OBJECTIVE_KEYS for key in excluded):
            raise ValueError("Invalid objective baseline")
        journal_path = root / ("objective_journal_" + uuid.UUID(hex=binding["binding_id"]).hex + ".json")
        journal = read_json(journal_path) if journal_path.exists() else {
            "protocol": 1, "binding_id": binding["binding_id"], "seed_name": seed_name,
            "slot": slot, "team": team, "checked_locations": [],
        }
        if (journal.get("binding_id") != binding["binding_id"] or journal.get("seed_name") != seed_name
                or journal.get("slot") != slot or journal.get("team", 0) != team or journal.get("protocol") != 1
                or not isinstance(journal.get("checked_locations"), list)
                or any(key not in OBJECTIVE_KEYS for key in journal["checked_locations"])):
            raise ValueError("Invalid objective journal; refusing to discard its history")
        previous = set(journal["checked_locations"])
        current = previous | (completed_objectives(root) - set(excluded))
        if current != previous or not journal_path.exists():
            journal["checked_locations"] = sorted(current)
            write_json(journal_path, journal)
        return current
    finally:
        lock.unlink(missing_ok=True)


class ObjectiveTransport:
    """Send only seed-declared objective IDs, retrying until server confirmation."""
    def __init__(self) -> None:
        self.next_attempt = 0.0

    async def synchronize(self, context) -> None:
        if time.monotonic() < self.next_attempt:
            return
        self.next_attempt = time.monotonic() + 5
        mapping = {key: value for key, value in getattr(context, "location_key_to_id", {}).items()
                   if key in OBJECTIVE_KEYS and type(value) is int}
        if (not mapping or not context._is_ap_connected()
                or not getattr(context, "kh3_check_reporting_enabled", False)):
            return
        # Local path is a client setting, never a server-supplied path.
        root = Path(os.environ.get("KH02_BRIDGE_ROOT", str(DEFAULT_ROOT)))
        scope = (context.seed_name, context.slot, context.server, getattr(context, "team", 0))
        try:
            checks = collect(root, seed_name=scope[0], slot=scope[1], team=scope[3])
        except (OSError, ValueError, TypeError):
            return  # Unbound/stale/corrupt input must never become AP checks.
        pending = sorted({mapping[key] for key in checks if key in mapping}
                         - set(getattr(context, "checked_locations", ())))
        if not pending or not context.is_installed_pak_compatible() or not context.refresh_save_seed_guard():
            return
        if scope == (context.seed_name, context.slot, context.server, getattr(context, "team", 0)):
            await context.send_msgs([{"cmd": "LocationChecks", "locations": pending}])

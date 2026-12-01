"""Operator recovery commands over the active live transport (never file mailboxes)."""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path

from ..PackageResources import read_package_text
from ..transport.pipe_transport import transport_for

GAMEFLOW = "runtime_gameflow_command.json"
WARP = "runtime_warp_command.json"
RESULTS = {GAMEFLOW: "runtime_gameflow_result.json", WARP: "runtime_warp_result.json"}


def gameflow_name(name: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        raise ValueError("Usage: /gameflow <gameflow_name> [integer value]")
    return name if name.startswith("gameflow_") else f"gameflow_{name}"


def map_path(name: str) -> str:
    if re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", name):
        return name
    entries = json.loads(read_package_text(
        "data/runtime_map_ap_grant_classification.json", module_file=__file__,
    ))["entries"]
    matches = {row["path"] for row in entries if row["map"].casefold() == name.casefold()}
    if len(matches) != 1:
        raise ValueError(f"Unknown or ambiguous map '{name}'. Supply the full /Game/... map path.")
    return matches.pop()


class RecoveryCommandService:
    """One bounded operation, advanced by the client's existing bridge watcher."""

    def __init__(self, ctx, output, *, timeout=90.0):
        self.ctx = ctx
        self.output = output
        self.timeout = timeout
        self.active = None

    def gameflow(self, name: str, value: str = "") -> bool:
        try:
            name = gameflow_name(name)
            if value and not re.fullmatch(r"[+-]?[0-9]+", value):
                raise ValueError("Gameflow values must be integers.")
            number = int(value) if value else None
            if number is not None and not -(2**31) <= number < 2**31:
                raise ValueError("Gameflow values must fit a signed 32-bit integer.")
            return self._start(GAMEFLOW, dict(flag_name=name, target=number), "read")
        except ValueError as exc:
            self.output(str(exc))
            return False

    def mapjump(self, name: str, playerstart: str) -> bool:
        try:
            if not name or not re.fullmatch(r"[A-Za-z0-9_.-]+", playerstart):
                raise ValueError("Usage: /mapjump <mapname> <playerstart>")
            return self._start(WARP, dict(map_name=map_path(name), target_tag=playerstart), "warp")
        except (ValueError, OSError, KeyError) as exc:
            self.output(str(exc))
            return False

    def _start(self, channel, details, phase):
        self.poll()
        if self.active:
            self.output("A KH3 recovery command is already pending. Wait for its result.")
            return False
        root = self.ctx.bridge_dir
        transport = transport_for(Path(root) / channel) if root is not None else None
        if transport is None:
            self.output("KH3 recovery requires an initialized bridge and a running, connected game.")
            return False
        with transport.lock:
            if not transport.connected or transport.closed:
                self.output("KH3 is not connected to the live bridge. Start the game and wait for it to connect.")
                return False
            context = transport.read("runtime_context.json") or {}
            pid = context.get("process_id")
            if context.get("recovery_protocol") != 1 or type(pid) is not int or pid <= 0:
                self.output("The running KH3 probe does not support client recovery commands. Update it and restart KH3.")
                return False
            self.active = dict(
                channel=channel, transport=transport, root=Path(root).absolute(),
                epoch=transport.epoch, generation=transport.connection_generation,
                pid=pid, deadline=time.monotonic() + self.timeout,
                expires=int((time.time() + self.timeout) * 1000), **details,
            )
            self._send(phase)
        self.output("KH3 recovery command queued; waiting for the game.")
        return True

    def _send(self, phase):
        op = self.active
        op.update(phase=phase, request_id=str(uuid.uuid4()), waiting=None)
        request = dict(request_schema="kh3ap.runtime_control.v1", request_id=op["request_id"],
                       process_id=op["pid"], expires_unix_ms=op["expires"])
        if phase == "warp":
            request.update(map_name=op["map_name"], target_tag=op["target_tag"], fade_kind="fadeout")
        else:
            request.update(command="set_game_flag" if phase == "set" else "get_game_flag",
                           flag_name=op["flag_name"])
            if phase == "set":
                request["flag_value"] = op["target"]
        op["transport"].write(op["channel"], request)

    def cancel(self, reason="Client shutting down"):
        op = self.active
        if op is None:
            return
        transport = op["transport"]
        with transport.lock:
            request = transport.read(op["channel"]) or {}
            if request.get("request_id") == op["request_id"]:
                transport.delete(op["channel"])
        self.active = None
        self.output(f"KH3 recovery stopped: {reason}. It will not be retried automatically; "
                    "a dispatched action may already have taken effect.")

    def poll(self):
        op = self.active
        if op is None:
            return
        transport = op["transport"]
        root = self.ctx.bridge_dir
        with transport.lock:
            if (root is None or Path(root).absolute() != op["root"]
                    or transport_for(op["root"] / op["channel"]) is not transport
                    or not transport.connected or transport.closed
                    or transport.epoch != op["epoch"]
                    or transport.connection_generation != op["generation"]):
                self.cancel("The game connection or bridge changed")
                return
            if time.monotonic() >= op["deadline"]:
                self.cancel("Timed out waiting for the game")
                return
            result = transport.read(RESULTS[op["channel"]]) or {}
            if result.get("request_id") != op["request_id"] or result.get("process_id") != op["pid"]:
                return
            status = result.get("status")
            if status == "waiting":
                reason = result.get("reason", "game not ready")
                if reason != op["waiting"]:
                    self.output(f"KH3 recovery waiting: {reason}.")
                    op["waiting"] = reason
                return
            if status not in {"completed", "failed", "error"}:
                self.cancel("Invalid response from the game")
                return
            # The native handler publishes its result before removing the request.
            # Wait for that removal before sending the next phase into its mailbox.
            if transport.read(op["channel"]) is not None:
                return
            if status != "completed":
                self.cancel(f"Game reported {result.get('reason', status)}")
                return
            phase = op["phase"]
            if phase == "warp":
                self.output(f"Map jump dispatched: {op['map_name']} -> {op['target_tag']}. "
                            "Wait for the map to finish loading.")
                self.active = None
            elif phase == "set":
                if result.get("game_flag_set") is not True:
                    self.cancel("Game did not confirm the gameflow write")
                else:
                    self._send("verify")
            else:
                value = result.get("flag_value")
                if (result.get("game_flag_read") is not True or type(value) is not int
                        or result.get("flag_name") != op["flag_name"]):
                    self.cancel("Game did not return a valid gameflow value")
                elif phase == "verify":
                    self.output(f"{op['flag_name']}: {op['original']} -> {value} "
                                + ("(verified)." if value == op["target"]
                                   else f"(requested {op['target']}; readback does not match)."))
                    self.active = None
                elif op["target"] is None or op["target"] == value:
                    self.output(f"{op['flag_name']} = {value}"
                                + (" (already set)." if op["target"] is not None else "."))
                    self.active = None
                else:
                    op["original"] = value
                    self.output(f"{op['flag_name']}: original value {value}; setting {op['target']}.")
                    self._send("set")

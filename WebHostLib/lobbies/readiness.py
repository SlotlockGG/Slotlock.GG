from __future__ import annotations

import json
from typing import Any

from . import runner, service
from ..models import GameLobby, LobbyEntry


def missing_games(lobby: GameLobby, entry: LobbyEntry, sources: dict[str, Any]) -> list[str]:
    return [game for game in json.loads(entry.games)
            if game not in sources and not service.site_has_game(game)
            and not any(w.game == game and w.status == "pending" for w in lobby.world_files)]


def entry_problems(lobby: GameLobby, entry: LobbyEntry, sources: dict[str, Any]) -> tuple[list[str], list[str]]:
    blockers: list[str] = []
    warnings: list[str] = []
    games = json.loads(entry.games)
    for game in games:
        if game in sources or service.site_has_game(game):
            continue
        pending = [w for w in lobby.world_files if w.game == game and w.status == "pending"]
        blockers.append(f"The APWorld for {game} waits for the host's approval." if pending
                        else f"{game} needs an APWorld.")
    blockers.extend(service.tag_problems(lobby, games))
    check = entry.check
    if check is not None:
        if check.state == "failed":
            blockers.append(f"Its test generation failed: {check.message or 'see the log'}")
        elif check.state in ("queued", "running"):
            warnings.append("Its test generation hasn't finished yet.")
    return blockers, warnings


def report(lobby: GameLobby) -> dict[str, Any]:
    sources = service.world_sources(lobby)
    checks_on = _checks_enabled()
    members = []
    blockers: list[str] = []
    warnings: list[str] = []
    entries_total = 0
    players_with_entries = 0
    ready_players = 0
    for member in sorted((m for m in lobby.members if not m.banned), key=lambda m: m.id):
        entries = sorted(member.entries, key=lambda e: e.id)
        entry_reports = []
        for entry in entries:
            entry_blockers, entry_warnings = entry_problems(lobby, entry, sources)
            entry_reports.append({"id": entry.id, "blockers": entry_blockers, "warnings": entry_warnings,
                                  "missing_games": missing_games(lobby, entry, sources)})
            blockers.extend(f"{entry.slot_name}: {problem}" for problem in entry_blockers)
        if entries:
            players_with_entries += 1
            entries_total += len(entries)
            if member.ready:
                ready_players += 1
            else:
                warnings.append(f"{member.name} isn't ready.")
        entry_warning_count = sum(len(report["warnings"]) for report in entry_reports)
        if entry_warning_count:
            warnings.append(f"{member.name}: {entry_warning_count} test generation"
                            f"{'s' if entry_warning_count != 1 else ''} still running.")
        status = ("blocked" if any(r["blockers"] for r in entry_reports) else
                  "no-yaml" if not entries else
                  "ready" if member.ready else "not-ready")
        members.append({"id": member.id, "status": status, "entries": entry_reports})
    if not entries_total:
        blockers.insert(0, "Nobody has added a YAML yet.")
    pending = [w for w in lobby.world_files if w.status == "pending"]
    if pending:
        warnings.append(f"{len(pending)} APWorld{'s wait' if len(pending) != 1 else ' waits'} for your approval.")
    custom = any(source for game, source in sources.items()
                 if any(game in json.loads(e.games) for e in lobby.entries))
    if custom and not _runner_enabled():
        blockers.append("This lobby uses uploaded APWorlds, which this website can't generate with. "
                        "Download the package, generate it on your computer and upload the result.")
    return {
        "can_generate": not blockers and lobby.state in (service.OPEN, service.LOCKED),
        "blockers": blockers,
        "warnings": warnings,
        "members": members,
        "players": players_with_entries,
        "ready": ready_players,
        "entries": entries_total,
        "checks": checks_on,
    }


def _runner_enabled() -> bool:
    from .. import app
    return runner.enabled(app.config)


def _checks_enabled() -> bool:
    from .. import app
    return runner.enabled(app.config) and bool(app.config.get("LOBBY_CHECKS_ENABLED", True))

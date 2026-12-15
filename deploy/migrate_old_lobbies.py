from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import sys
from datetime import datetime
from typing import Any
from uuid import UUID

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

OLD_TABLES = ("LobbyYamlTest", "LobbyApworldRequest", "LobbyApworld", "LobbyMessage", "LobbyMetaYaml",
              "LobbyAuxiliaryApworld", "LobbyLibraryApworld", "LobbyYaml", "LobbyPlayer", "Lobby")
OLD_OPEN, OLD_LOCKED = 0, 3


def as_uuid(value: Any) -> UUID:
    if isinstance(value, UUID):
        return value
    if isinstance(value, bytes):
        return UUID(bytes=value)
    return UUID(str(value))


def as_time(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value)
    for pattern in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            pass
    return datetime.fromisoformat(text)


def as_bytes(value: Any) -> bytes:
    if isinstance(value, bytes):
        return value
    if isinstance(value, memoryview):
        return value.tobytes()
    return str(value or "").encode("utf-8")


def old_settings(row: dict[str, Any], meta: dict[str, Any], meta_yaml: str) -> dict[str, Any]:
    if not row["allow_custom_apworlds"]:
        custom = "off"
    elif meta.get("host_apworlds_only"):
        custom = "host"
    else:
        custom = "open"
    server = {key: value for key, value in (meta.get("server_options") or {}).items()
              if key in ("hint_cost", "release_mode", "collect_mode", "remaining_mode", "countdown_mode",
                         "hint_mode", "release_threshold", "item_cheat", "server_password")}
    if server.get("server_password") is None:
        server.pop("server_password", None)
    generator = dict(meta.get("generator_options") or {})
    extra = meta.get("extra_slots") or {}
    return {
        "max_players": max(0, min(1000, int(row["max_players"] or 0))),
        "max_entries": max(1, min(25, int(row["max_yamls_per_player"] or 1))),
        "idle_hours": max(1, min(24 * 28, math.ceil(int(row["timeout_minutes"] or 60) / 60))),
        "custom_worlds": custom,
        "after_dark": bool(meta.get("allow_after_dark")),
        "nsfw": bool(meta.get("allow_nsfw")),
        "server": server,
        "generator": {
            "spoiler": generator.get("spoiler", 3),
            "race": bool(row["race"] or generator.get("race")),
            "progression_equalization": generator.get("progression_equalization", 0),
            "plando": list(meta.get("plando_options") or []),
        },
        "extra": {key: extra[key] for key in ("no_logic", "slotlock", "slotlock_unlocked", "slotlock_copies")
                  if key in extra},
        "meta_yaml": meta_yaml,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy open lobbies from the previous lobby system into the new one.")
    parser.add_argument("--dry-run", action="store_true", help="say what would happen, change nothing")
    parser.add_argument("--keep-old-tables", action="store_true", help="don't drop the previous system's tables")
    args, _ = parser.parse_known_args()

    from WebHost import get_app
    app = get_app()
    moved = migrate(app.config["LOBBY_FILES_PATH"], dry_run=args.dry_run, keep_old_tables=args.keep_old_tables)
    if moved is not None and not args.dry_run:
        print(f"Moved {moved} lobbies. The previous APWorld files are still in "
              f"{os.path.join(app.config['UPLOAD_FOLDER'], 'lobby_apworlds')}; delete that folder once all is well.")
    return 0


def migrate(storage: str, dry_run: bool = False, keep_old_tables: bool = False) -> int | None:
    from pony.orm import commit, db_session, rollback
    from WebHostLib.lobbies import files, service, settings as lobby_settings
    from WebHostLib.models import (GameLobby, LobbyChat, LobbyEntry, LobbyMember, LobbyWorldFile, db)

    with db_session:
        tables = {row[0] for row in db.execute("select name from sqlite_master where type = 'table'").fetchall()}
        if "Lobby" not in tables:
            print("The previous lobby tables are gone already: nothing to do.")
            return None

        def rows(sql: str, *params: Any) -> list[dict[str, Any]]:
            values_by_name = {}
            for number, value in enumerate(params):
                sql = sql.replace("?", f"$p{number}", 1)
                values_by_name[f"p{number}"] = value
            cursor = db.execute(sql, values_by_name)
            names = [column[0] for column in cursor.description]
            return [dict(zip(names, values)) for values in cursor.fetchall()]

        lobbies = rows('select * from "Lobby" where state in (?, ?)', OLD_OPEN, OLD_LOCKED)
        print(f"{len(lobbies)} open or locked lobbies to move.")
        copied_files: list[str] = []
        moved = 0
        for row in lobbies:
            lobby_id = as_uuid(row["id"])
            if GameLobby.get(id=lobby_id):
                print(f"  {row['title']}: moved already, skipped")
                continue
            meta = json.loads(row["meta"] or "{}")
            meta_rows = rows('select content from "LobbyMetaYaml" where lobby = ?', row["id"]) \
                if "LobbyMetaYaml" in tables else []
            meta_yaml = as_bytes(meta_rows[0]["content"]).decode("utf-8", "replace") if meta_rows else ""
            try:
                settings = lobby_settings.clean(old_settings(row, meta, meta_yaml))
            except lobby_settings.SettingsError as error:
                print(f"  {row['title']}: settings reset to defaults ({error})")
                settings = lobby_settings.defaults()
            host = as_uuid(row["owner"])
            lobby = GameLobby(id=lobby_id, title=str(row["title"])[:service.MAX_TITLE] or "Lobby", host=host,
                              password_hash=row["password_hash"] or "", listed=bool(row["listed"]),
                              state=service.LOCKED if row["state"] == OLD_LOCKED else service.OPEN,
                              settings=lobby_settings.dump(settings), revision=1,
                              created_at=as_time(row["creation_time"]), active_at=as_time(row["last_activity"]))

            members: dict[Any, LobbyMember] = {}
            for player in rows('select * from "LobbyPlayer" where lobby = ? order by id', row["id"]):
                session_id = as_uuid(player["session_id"])
                if any(member.session_id == session_id for member in members.values()):
                    continue
                members[player["id"]] = LobbyMember(
                    lobby=lobby, session_id=session_id, name=str(player["player_name"])[:service.MAX_NAME] or "Player",
                    ready=bool(player["is_ready"]), joined_at=as_time(player["joined_at"]))
            host_member = next((member for member in members.values() if member.session_id == host), None)
            if host_member is None:
                host_member = LobbyMember(lobby=lobby, session_id=host,
                                          name=str(meta.get("host_display_name") or "Host")[:service.MAX_NAME])

            entry_count = 0
            for old in rows('select * from "LobbyYaml" where lobby = ? order by id', row["id"]):
                member = members.get(old["player"])
                if member is None:
                    continue
                content = as_bytes(old["content"])
                try:
                    slots = files.read_yamls(content, old["filename"] or "player.yaml")
                except files.FileProblem:
                    slots = [files.SlotYaml(name=old["yaml_player_name"] or "Player",
                                            games=[old["yaml_game"] or "Unknown"], content=content,
                                            required_versions={})]
                for slot in slots:
                    LobbyEntry(lobby=lobby, member=member, filename=old["filename"] or "player.yaml",
                               slot_name=slot.name, games=json.dumps(slot.games), content=slot.content,
                               source="upload", created_at=as_time(old["uploaded_at"]),
                               updated_at=as_time(old["uploaded_at"]))
                    entry_count += 1

            folder = os.path.join(storage, str(lobby_id))
            known: set[tuple[str, str]] = set()
            world_count = 0

            def add_world(path: str, game: str, version: Any, member: LobbyMember, for_everyone: bool,
                          status: str, uploaded: Any) -> None:
                nonlocal world_count
                if not path or not os.path.isfile(path):
                    print(f"    APWorld for {game} is missing on disk ({path}), skipped")
                    return
                with open(path, "rb") as file:
                    data = file.read()
                try:
                    info = files.read_apworld(data, os.path.basename(path))
                    module, sha, game_name, version_text = info.module, info.sha256, info.game, info.version
                except files.FileProblem:
                    module = os.path.splitext(os.path.basename(path))[0]
                    sha = hashlib.sha256(data).hexdigest()
                    game_name, version_text = game, version
                if (game_name, sha) in known:
                    return
                known.add((game_name, sha))
                target = os.path.join(folder, f"{sha}.apworld")
                if not dry_run:
                    os.makedirs(folder, exist_ok=True)
                    if not os.path.exists(target):
                        shutil.copyfile(path, target)
                        copied_files.append(target)
                LobbyWorldFile(lobby=lobby, member=member, for_everyone=for_everyone, game=game_name,
                               version=version_text or None, filename=f"{module}.apworld", path=target,
                               size=len(data), sha256=sha, status=status, created_at=as_time(uploaded))
                world_count += 1

            if "LobbyLibraryApworld" in tables:
                for old in rows('select * from "LobbyLibraryApworld" where lobby = ? order by id', row["id"]):
                    add_world(old["storage_path"], old["game_name"], old["world_version"], host_member, True,
                              "approved", old["uploaded_at"])
            for old in rows('select a.*, y.player as owner from "LobbyApworld" a join "LobbyYaml" y on a.yaml = y.id '
                            'where a.lobby = ? order by a.id', row["id"]):
                member = members.get(old["owner"])
                if member is not None:
                    add_world(old["storage_path"], old["game_name"], old["world_version"], member, False,
                              "approved", old["uploaded_at"])
            if "LobbyApworldRequest" in tables:
                for old in rows('select * from "LobbyApworldRequest" where lobby = ? order by id', row["id"]):
                    member = members.get(old["requester"])
                    if member is not None:
                        add_world(old["storage_path"], old["game_name"], old["world_version"], member, False,
                                  "pending", old["submitted_at"])

            messages = rows('select * from "LobbyMessage" where lobby = ? order by id desc limit 200', row["id"])
            for old in reversed(messages):
                member = members.get(old["player"])
                body = str(old["content"] or "").strip()[:service.MAX_CHAT]
                if not body:
                    continue
                LobbyChat(lobby=lobby, member=member, author=old["sender_name"] if member else "Lobby", body=body,
                          created_at=as_time(old["sent_at"]))
            LobbyChat(lobby=lobby, member=None, author="Lobby",
                      body="This lobby moved to the new lobby page. Everything you added is still here; "
                           "please check your ready mark.")
            moved += 1
            print(f"  {row['title']}: {len(members)} players, {entry_count} YAMLs, {world_count} APWorlds, "
                  f"{len(messages)} messages")

        if dry_run:
            rollback()
            print("Dry run: nothing was changed.")
            return moved
        if not keep_old_tables:
            for table in OLD_TABLES:
                if table in tables:
                    db.execute(f'drop table "{table}"')
            print("Dropped the previous lobby tables.")
        try:
            commit()
        except Exception:
            for path in copied_files:
                try:
                    os.remove(path)
                except OSError:
                    pass
            raise
    return moved


if __name__ == "__main__":
    sys.exit(main())

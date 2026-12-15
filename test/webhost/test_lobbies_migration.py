import importlib.util
import io
import json
import os
import tempfile
import zipfile
from uuid import uuid4

from pony.orm import db_session

from . import TestBase

OLD_SCHEMA = """
create table "Lobby" (id blob primary key, title text, owner blob, password_hash text, creation_time text,
    last_activity text, timeout_minutes integer, max_yamls_per_player integer, race integer, meta text, state integer,
    max_players integer, allow_custom_apworlds integer, listed integer, seed blob, room blob, generation_id blob);
create table "LobbyPlayer" (id integer primary key, lobby blob, session_id blob, player_name text, joined_at text,
    is_ready integer);
create table "LobbyYaml" (id integer primary key, lobby blob, player integer, filename text, yaml_player_name text,
    yaml_game text, is_custom integer, requires_game_version text, content blob, uploaded_at text);
create table "LobbyApworld" (id integer primary key, lobby blob, yaml integer, game_name text, original_filename text,
    storage_path text, file_size integer, world_version text, uploaded_at text);
create table "LobbyLibraryApworld" (id integer primary key, lobby blob, game_name text, world_version text,
    original_filename text, storage_path text, file_size integer, uploaded_at text);
create table "LobbyApworldRequest" (id integer primary key, lobby blob, yaml integer, requester integer, game_name text,
    original_filename text, storage_path text, file_size integer, world_version text, submitted_at text);
create table "LobbyMessage" (id integer primary key, lobby blob, player integer, sender_name text, content text,
    sent_at text);
create table "LobbyMetaYaml" (id integer primary key, lobby blob, content blob, uploaded_at text);
create table "LobbyYamlTest" (id integer primary key, yaml integer, state integer, fingerprint text, error text,
    updated_at text);
create table "LobbyAuxiliaryApworld" (id integer primary key, lobby blob, game_name text, uploader blob,
    original_filename text, storage_path text, file_size integer, uploaded_at text);
"""
NOW = "2026-12-14 10:00:00.000000"


def load_migration():
    path = os.path.join(os.path.dirname(__file__), "..", "..", "deploy", "migrate_old_lobbies.py")
    spec = importlib.util.spec_from_file_location("migrate_old_lobbies", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestLobbyMigration(TestBase):
    def setUp(self) -> None:
        super().setUp()
        from WebHostLib.models import db
        self.storage = tempfile.mkdtemp(prefix="lobby-migrate-")
        self.open_id, self.done_id, self.owner, self.guest = uuid4(), uuid4(), uuid4(), uuid4()
        apworld = os.path.join(self.storage, "old.apworld")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("my_game/__init__.py", "game = 'My Game'\n")
            archive.writestr("my_game/archipelago.json", json.dumps({"game": "My Game", "world_version": "2.0.0"}))
        with open(apworld, "wb") as file:
            file.write(buffer.getvalue())
        meta = {"server_options": {"hint_cost": 5, "release_mode": "goal", "server_password": None},
                "plando_options": ["items"], "generator_options": {"spoiler": 1, "progression_equalization": 20},
                "host_display_name": "Host", "allow_after_dark": True, "host_apworlds_only": True,
                "extra_slots": {"slotlock": True, "slotlock_unlocked": 3}}
        with db_session:
            for statement in OLD_SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute('insert into "Lobby" values ($a, $t, $o, $p, $n, $n, 600, 2, 0, $m, 0, 10, 1, 1, null, null, null)',
                       {"a": self.open_id.bytes, "t": "Old lobby", "o": self.owner.bytes, "p": "hash", "n": NOW,
                        "m": json.dumps(meta)})
            db.execute('insert into "Lobby" values ($a, $t, $o, "", $n, $n, 60, 1, 0, "{}", 2, 0, 0, 1, null, null, null)',
                       {"a": self.done_id.bytes, "t": "Finished", "o": self.owner.bytes, "n": NOW})
            db.execute('insert into "LobbyPlayer" values (1, $l, $s, "Guest", $n, 1)',
                       {"l": self.open_id.bytes, "s": self.guest.bytes, "n": NOW})
            db.execute('insert into "LobbyYaml" values (1, $l, 1, "g.yaml", "Gus", "Clique", 0, null, $c, $n)',
                       {"l": self.open_id.bytes, "c": b"name: Gus\ngame: Clique\n", "n": NOW})
            db.execute('insert into "LobbyLibraryApworld" values (1, $l, "My Game", "2.0.0", "my_game.apworld", $p, 10, $n)',
                       {"l": self.open_id.bytes, "p": apworld, "n": NOW})
            db.execute('insert into "LobbyMessage" values (1, $l, 1, "Guest", "hi all", $n)',
                       {"l": self.open_id.bytes, "n": NOW})
            db.execute('insert into "LobbyMessage" values (2, $l, null, "System", "Guest joined", $n)',
                       {"l": self.open_id.bytes, "n": NOW})

    def tearDown(self) -> None:
        from WebHostLib.models import db
        with db_session:
            for table in load_migration().OLD_TABLES:
                db.execute(f'drop table if exists "{table}"')

    def test_dry_run_changes_nothing(self) -> None:
        from WebHostLib.models import GameLobby, db
        self.assertEqual(load_migration().migrate(self.storage, dry_run=True), 1)
        with db_session:
            self.assertEqual(GameLobby.select().count(), 0)
            self.assertTrue(db.select("select name from sqlite_master where name = 'Lobby'"))

    def test_migrate(self) -> None:
        from WebHostLib.lobbies import service
        from WebHostLib.models import GameLobby, db
        migration = load_migration()
        self.assertEqual(migration.migrate(self.storage), 1)
        with db_session:
            self.assertEqual(GameLobby.select().count(), 1)
            lobby = GameLobby[self.open_id]
            self.assertEqual((lobby.title, lobby.host, lobby.password_hash, lobby.state),
                             ("Old lobby", self.owner, "hash", "open"))
            settings = service.settings_of(lobby)
            self.assertEqual(settings["custom_worlds"], "host")
            self.assertEqual(settings["max_entries"], 2)
            self.assertEqual(settings["idle_hours"], 10)
            self.assertEqual(settings["server"]["hint_cost"], 5)
            self.assertEqual(settings["generator"]["plando"], ["items"])
            self.assertTrue(settings["extra"]["slotlock"])
            self.assertEqual(settings["extra"]["slotlock_unlocked"], 3)
            self.assertTrue(settings["after_dark"])
            names = sorted(member.name for member in lobby.members)
            self.assertEqual(names, ["Guest", "Host"])
            guest = next(member for member in lobby.members if member.name == "Guest")
            self.assertTrue(guest.ready)
            entry = list(lobby.entries)[0]
            self.assertEqual((entry.slot_name, json.loads(entry.games), entry.member), ("Gus", ["Clique"], guest))
            world = list(lobby.world_files)[0]
            self.assertEqual((world.game, world.version, world.for_everyone), ("My Game", "2.0.0", True))
            self.assertTrue(os.path.isfile(world.path))
            bodies = [message.body for message in sorted(lobby.chat, key=lambda m: m.id)]
            self.assertEqual(bodies[:2], ["hi all", "Guest joined"])
            self.assertIn("moved", bodies[-1])
            self.assertFalse(db.select("select name from sqlite_master where name = 'Lobby'"))
        self.assertIsNone(migration.migrate(self.storage))

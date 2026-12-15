import json
import tempfile
from uuid import uuid4

from pony.orm import db_session

from . import TestBase

HEADERS = {"X-Lobby": "1"}


def yaml_for(name: str, game: str = "Clique") -> str:
    return f"name: {name}\ngame: {game}\n{game}: {{}}\n"


class LobbyTestBase(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config["LOBBY_FILES_PATH"] = tempfile.mkdtemp(prefix="lobby-test-")
        self.app.config["LOBBY_RUNNER"] = "off"
        self.host_id, self.player_id = uuid4(), uuid4()
        self.host = self.app.test_client()
        self.player = self.app.test_client()
        for client, session_id in ((self.host, self.host_id), (self.player, self.player_id)):
            with client.session_transaction() as session:
                session["_id"] = session_id

    def create(self, **changes) -> str:
        data = {"title": "Test lobby", "name": "Hosty", "settings": {}}
        data.update(changes)
        response = self.host.post("/api/lobbies", json=data, headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["id"]

    def act(self, client, method: str, path: str, expect: int = 200, **kwargs):
        response = client.open(path, method=method, headers=HEADERS, **kwargs)
        self.assertEqual(response.status_code, expect, response.get_data(as_text=True))
        return response.get_json()

    def join(self, lobby: str, name: str = "Playa", **kwargs):
        return self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": name, **kwargs})

    def add(self, client, lobby: str, content: str, expect: int = 200):
        return self.act(client, "POST", f"/api/lobbies/{lobby}/entries",
                        json={"content": content, "filename": "p.yaml"}, expect=expect)


class TestLobbyBasics(LobbyTestBase):
    def test_create_and_snapshot(self) -> None:
        lobby = self.create()
        snap = self.host.get(f"/api/lobbies/{lobby}").get_json()
        self.assertEqual(snap["title"], "Test lobby")
        self.assertEqual(snap["state"], "open")
        self.assertTrue(snap["me"]["is_host"])
        self.assertEqual([m["name"] for m in snap["members"]], ["Hosty"])
        self.assertIn("Nobody has added a YAML yet.", snap["readiness"]["blockers"])
        self.assertFalse(snap["readiness"]["can_generate"])

    def test_changes_need_the_header(self) -> None:
        response = self.host.post("/api/lobbies", json={"title": "x", "name": "y"})
        self.assertEqual(response.status_code, 400)

    def test_join_and_add_yaml(self) -> None:
        lobby = self.create()
        snap = self.join(lobby)
        self.assertEqual(snap["me"]["name"], "Playa")
        snap = self.add(self.player, lobby, yaml_for("Alice"))
        entry = snap["entries"][0]
        self.assertEqual((entry["slot_name"], entry["games"], entry["mine"]), ("Alice", ["Clique"], True))
        error = self.add(self.host, lobby, yaml_for("alice"), expect=409)
        self.assertIn("already", error["error"])

    def test_names_must_be_unique(self) -> None:
        lobby = self.create()
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": "Hosty"}, expect=409)

    def test_entry_limit(self) -> None:
        lobby = self.create(settings={"max_entries": 1})
        self.join(lobby)
        self.add(self.player, lobby, yaml_for("One"))
        error = self.add(self.player, lobby, yaml_for("Two"), expect=400)
        self.assertIn("at most 1", error["error"])

    def test_multi_document_file(self) -> None:
        lobby = self.create()
        self.join(lobby)
        content = yaml_for("One") + "---\n" + yaml_for("Two")
        snap = self.add(self.player, lobby, content)
        self.assertEqual([e["slot_name"] for e in snap["entries"]], ["One", "Two"])

    def test_unknown_game_in_website_only_lobby(self) -> None:
        lobby = self.create(settings={"custom_worlds": "off"})
        self.join(lobby)
        error = self.add(self.player, lobby, yaml_for("Alice", "Not A Real Game"), expect=400)
        self.assertIn("isn't on this website", error["error"])

    def test_unknown_game_needs_apworld(self) -> None:
        lobby = self.create()
        self.join(lobby)
        snap = self.add(self.player, lobby, yaml_for("Alice", "Not A Real Game"))
        self.assertIn("Alice: Not A Real Game needs an APWorld.", snap["readiness"]["blockers"])
        self.assertEqual(snap["members"][1]["status"], "blocked")
        self.assertEqual(snap["entries"][0]["missing_games"], ["Not A Real Game"])
        known = self.add(self.player, lobby, yaml_for("Bob"))["entries"]
        self.assertEqual([e["missing_games"] for e in known if e["slot_name"] == "Bob"], [[]])

    def test_edit_and_remove_own_yaml_only(self) -> None:
        lobby = self.create()
        self.join(lobby)
        entry = self.add(self.player, lobby, yaml_for("Alice"))["entries"][0]["id"]
        snap = self.act(self.player, "PUT", f"/api/lobbies/{lobby}/entries/{entry}", json={"content": yaml_for("Alicia")})
        self.assertEqual(snap["entries"][0]["slot_name"], "Alicia")
        self.act(self.host, "PUT", f"/api/lobbies/{lobby}/entries/{entry}", json={"content": yaml_for("Hm")}, expect=403)
        text = self.player.get(f"/api/lobbies/{lobby}/entries/{entry}").get_data(as_text=True)
        self.assertIn("Alicia", text)
        snap = self.act(self.host, "DELETE", f"/api/lobbies/{lobby}/entries/{entry}")
        self.assertEqual(snap["entries"], [])

    def test_ready_needs_a_yaml_and_resets_on_change(self) -> None:
        lobby = self.create()
        self.join(lobby)
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/ready", json={"ready": True}, expect=400)
        entry = self.add(self.player, lobby, yaml_for("Alice"))["entries"][0]["id"]
        snap = self.act(self.player, "POST", f"/api/lobbies/{lobby}/ready", json={"ready": True})
        self.assertEqual((snap["readiness"]["ready"], snap["readiness"]["players"]), (1, 1))
        self.assertTrue(snap["readiness"]["can_generate"])
        snap = self.act(self.player, "PUT", f"/api/lobbies/{lobby}/entries/{entry}", json={"content": yaml_for("Bob")})
        self.assertEqual(snap["readiness"]["ready"], 0)

    def test_kick_bans(self) -> None:
        lobby = self.create()
        member = self.join(lobby)["me"]["member_id"]
        self.add(self.player, lobby, yaml_for("Alice"))
        snap = self.act(self.host, "POST", f"/api/lobbies/{lobby}/members/{member}/kick")
        self.assertEqual(len(snap["members"]), 1)
        self.assertEqual(snap["entries"], [])
        error = self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": "Again"}, expect=403)
        self.assertIn("removed", error["error"])
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/members/{member}/kick", expect=403)

    def test_password(self) -> None:
        lobby = self.create(password="hunter2")
        snap = self.player.get(f"/api/lobbies/{lobby}").get_json()
        self.assertTrue(snap["locked_out"])
        self.assertNotIn("entries", snap)
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": "P", "password": "nope"}, expect=403)
        snap = self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": "Playa", "password": "hunter2"})
        self.assertFalse(snap["locked_out"])
        self.assertEqual(snap["me"]["name"], "Playa")

    def test_lock_stops_joining_and_adding(self) -> None:
        lobby = self.create()
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/lock", json={"locked": True}, expect=403)
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/lock", json={"locked": True})
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/join", json={"name": "Late"}, expect=409)
        self.add(self.host, lobby, yaml_for("Hosted"), expect=409)

    def test_settings_are_host_only_and_checked(self) -> None:
        lobby = self.create()
        self.join(lobby)
        self.act(self.player, "PATCH", f"/api/lobbies/{lobby}", json={"max_entries": 5}, expect=403)
        error = self.act(self.host, "PATCH", f"/api/lobbies/{lobby}", json={"max_entries": 99}, expect=400)
        self.assertIn("YAMLs per player", error["error"])
        snap = self.act(self.host, "PATCH", f"/api/lobbies/{lobby}",
                        json={"generator": {"race": True, "spoiler": 3}, "server": {"server_password": "pw"}})
        self.assertEqual(snap["settings"]["generator"]["spoiler"], 0)
        self.assertIn("Race", snap["labels"])
        snap = self.player.get(f"/api/lobbies/{lobby}").get_json()
        self.assertIs(snap["settings"]["server"]["server_password"], True)

    def test_chat(self) -> None:
        lobby = self.create()
        self.join(lobby)
        snap = self.act(self.player, "POST", f"/api/lobbies/{lobby}/chat", json={"body": "hello <b>there</b>"})
        message = snap["chat"][-1]
        self.assertEqual((message["author"], message["body"]), ("Playa", "hello <b>there</b>"))
        self.act(self.player, "DELETE", f"/api/lobbies/{lobby}/chat/{snap['chat'][0]['id']}", expect=403)
        snap = self.act(self.host, "DELETE", f"/api/lobbies/{lobby}/chat/{message['id']}")
        self.assertTrue(snap["chat"][-1]["deleted"])

    def test_tagged_games(self) -> None:
        from WebHostLib.models import GameTag
        with db_session:
            GameTag(game="Clique", after_dark=True, nsfw=False)
        lobby = self.create()
        self.join(lobby)
        error = self.add(self.player, lobby, yaml_for("Alice"), expect=400)
        self.assertIn("After Dark", error["error"])
        self.act(self.host, "PATCH", f"/api/lobbies/{lobby}", json={"after_dark": True})
        self.add(self.player, lobby, yaml_for("Alice"))

    def test_leave(self) -> None:
        lobby = self.create()
        self.join(lobby)
        self.add(self.player, lobby, yaml_for("Alice"))
        snap = self.act(self.player, "POST", f"/api/lobbies/{lobby}/leave")
        self.assertIsNone(snap["me"])
        self.assertTrue(snap["locked_out"])
        self.assertEqual(self.host.get(f"/api/lobbies/{lobby}").get_json()["entries"], [])
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/leave", expect=409)

    def test_only_members_see_the_lobby(self) -> None:
        lobby = self.create()
        snap = self.player.get(f"/api/lobbies/{lobby}").get_json()
        self.assertTrue(snap["locked_out"])
        self.assertNotIn("members", snap)
        self.assertIsNone(snap["adult"])
        self.assertEqual(self.player.get(f"/api/lobbies/{lobby}/yamls.zip").status_code, 403)
        self.assertFalse(self.join(lobby)["locked_out"])

    def test_adult_lobby_is_flagged_before_joining(self) -> None:
        lobby = self.create(settings={"after_dark": True})
        self.assertEqual(self.player.get(f"/api/lobbies/{lobby}").get_json()["adult"], "After Dark (PEGI 18)")
        lobby = self.create(settings={"after_dark": True, "nsfw": True})
        self.assertEqual(self.player.get(f"/api/lobbies/{lobby}").get_json()["adult"], "NSFW")

    def test_pages(self) -> None:
        lobby = self.create()
        for url in ("/lobbies", "/lobby/new", f"/lobby/{lobby}", "/", "/user-content", "/start-playing"):
            response = self.host.get(url)
            self.assertEqual(response.status_code, 200, url)
        self.assertIn(b"Test lobby", self.host.get("/lobbies").data)
        self.assertEqual(self.host.get(f"/lobby/{uuid4().hex[:22]}").status_code, 404)
        listed = self.host.get("/api/lobbies").get_json()["lobbies"]
        self.assertEqual([item["title"] for item in listed], ["Test lobby"])

    def test_snapshot_in_page_is_escaped(self) -> None:
        lobby = self.create(title="</script><script>alert(1)</script>")
        page = self.host.get(f"/lobby/{lobby}").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)", page)

    def test_options_page_saves_to_lobby(self) -> None:
        lobby = self.create()
        self.join(lobby)
        response = self.player.post("/games/Clique/generate-yaml", data={
            "name": "Builder", "intent-lobby": "Save to lobby", "lobby-id": lobby, "game-options-preset": "default"})
        self.assertEqual(response.status_code, 302)
        snap = self.player.get(f"/api/lobbies/{lobby}").get_json()
        entry = snap["entries"][0]
        self.assertEqual((entry["slot_name"], entry["source"]), ("Builder", "builder"))


class TestLobbyGeneration(LobbyTestBase):
    def ready_lobby(self, **settings) -> str:
        lobby = self.create(settings=settings)
        self.join(lobby)
        self.add(self.player, lobby, yaml_for("Alice"))
        self.add(self.host, lobby, yaml_for("Hosty1"))
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/ready", json={"ready": True})
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/ready", json={"ready": True})
        return lobby

    def lobby_id(self, key: str):
        return self.app.url_map.converters["suuid"](self.app.url_map).to_python(key)

    def test_warnings_need_confirmation(self) -> None:
        lobby = self.create()
        self.join(lobby)
        self.add(self.player, lobby, yaml_for("Alice"))
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate", expect=428)
        snap = self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate", json={"confirm": True})
        self.assertEqual(snap["state"], "generating")

    def test_only_the_host_generates(self) -> None:
        lobby = self.ready_lobby()
        self.act(self.player, "POST", f"/api/lobbies/{lobby}/generate", expect=403)

    def test_generation_through_the_queue(self) -> None:
        from WebHostLib.lobbies import generation
        from WebHostLib.models import GameLobby, Generation, Seed
        lobby = self.ready_lobby(extra={"slotlock": True})
        snap = self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        self.assertEqual(snap["state"], "generating")
        with db_session:
            record = GameLobby[self.lobby_id(lobby)]
            queued = Generation[record.generation_id]
            options = __import__("pickle").loads(queued.options)
            self.assertEqual(len(options), 3)
            self.assertEqual(json.loads(queued.meta)["server_options"]["hint_cost"], 10)
            Seed(id=queued.id, multidata=b"", owner=self.host_id)
            queued.delete()
        with db_session:
            generation.poll_generations()
        snap = self.host.get(f"/api/lobbies/{lobby}").get_json()
        self.assertEqual(snap["state"], "done")
        self.assertTrue(snap["generation"]["room"].startswith("/room/"))
        snap = self.act(self.host, "POST", f"/api/lobbies/{lobby}/reopen")
        self.assertEqual(snap["state"], "open")
        self.assertEqual(snap["readiness"]["ready"], 0)
        with db_session:
            from WebHostLib.models import Room
            self.assertEqual(Room.select().count(), 1)

    def test_failed_generation(self) -> None:
        from WebHostLib.lobbies import generation
        from WebHostLib.models import STATE_ERROR, GameLobby, Generation
        lobby = self.ready_lobby()
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        with db_session:
            queued = Generation[GameLobby[self.lobby_id(lobby)].generation_id]
            queued.state = STATE_ERROR
            queued.meta = json.dumps({"error": "FillError: no luck"})
        with db_session:
            generation.poll_generations()
        snap = self.host.get(f"/api/lobbies/{lobby}").get_json()
        self.assertEqual(snap["state"], "open")
        self.assertEqual(snap["generation"]["error"], "FillError: no luck")
        self.assertIn("Generation failed", snap["chat"][-1]["body"])

    def test_cancel(self) -> None:
        lobby = self.ready_lobby()
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        snap = self.act(self.host, "POST", f"/api/lobbies/{lobby}/cancel")
        self.assertEqual(snap["state"], "open")

    def test_package(self) -> None:
        import io
        import zipfile
        lobby = self.ready_lobby(extra={"no_logic": True})
        response = self.host.get(f"/api/lobbies/{lobby}/package.zip")
        self.assertEqual(response.status_code, 200)
        names = zipfile.ZipFile(io.BytesIO(response.data)).namelist()
        self.assertIn("Players/extra_no_logic.yaml", names)
        self.assertIn("host_settings.yaml", names)
        self.assertEqual(sum(name.startswith("Players/0") for name in names), 2)
        self.assertEqual(self.player.get(f"/api/lobbies/{lobby}/package.zip").status_code, 403)

    def test_idle_lobbies_close(self) -> None:
        from datetime import timedelta
        from Utils import utcnow
        from WebHostLib.models import GameLobby
        lobby = self.create(settings={"idle_hours": 1})
        with db_session:
            GameLobby[self.lobby_id(lobby)].active_at = utcnow() - timedelta(hours=2)
        snap = self.host.get(f"/api/lobbies/{lobby}").get_json()
        self.assertEqual(snap["state"], "closed")
        self.assertEqual(self.host.get("/api/lobbies").get_json()["lobbies"], [])

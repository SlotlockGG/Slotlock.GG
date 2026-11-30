import io
from uuid import uuid4

from pony.orm import db_session

from . import TestBase

GAME = "Neon White"
YAML = f"name: Tester\ngame: {GAME}\n{GAME}: {{}}\n".encode()


class TestYamlGames(TestBase):
    def test_reads_every_game_that_can_roll(self) -> None:
        from WebHostLib.game_tags import yaml_games
        self.assertEqual(yaml_games(YAML), {GAME})
        weighted = b"name: T\ngame:\n  A: 0\n  B: 5\n  C: 1\n---\nname: U\ngame: D\n"
        self.assertEqual(yaml_games(weighted), {"B", "C", "D"})
        self.assertEqual(yaml_games(b": not yaml : ["), set())


class TestGameTags(TestBase):
    def setUp(self) -> None:
        super().setUp()
        from test.webhost.test_apworld_submissions import TestApworldSubmissions
        self.app.config.update(ADMIN_DISCORD_IDS=["111"])
        with self.client.session_transaction() as session:
            session["_id"] = uuid4()
        TestApworldSubmissions.sign_in_as(self, "111")

    def tag(self, after_dark: bool = False, nsfw: bool = False) -> None:
        page = self.client.get("/admin/games").data.decode()
        self.assertIn(GAME, page)
        csrf = page.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        form = {"csrf": csrf, "after_dark": [GAME] if after_dark else [], "nsfw": [GAME] if nsfw else []}
        self.assertEqual(self.client.post("/admin/games", data=form).status_code, 302)

    def create_lobby(self, **options) -> str:
        form = {"title": "Tag test", "player_name": "Host", "timeout_minutes": "60", "max_yamls_per_player": "3",
                **{key: "1" for key, value in options.items() if value}}
        response = self.client.post("/lobby/create", data=form)
        self.assertEqual(response.status_code, 302)
        return response.headers["Location"].rsplit("/", 1)[-1]

    def upload(self, lobby: str):
        return self.client.post(f"/api/lobby/{lobby}/upload", content_type="multipart/form-data",
                                data={"file": (io.BytesIO(YAML), "tester.yaml")})

    def test_admin_tags_show_on_games_page(self) -> None:
        from WebHostLib.models import GameTag
        self.tag(after_dark=True, nsfw=True)
        with db_session:
            tag = GameTag[GAME]
            self.assertEqual((tag.after_dark, tag.nsfw), (True, True))
        page = self.client.get("/games").data.decode()
        self.assertIn('game-tag-after-dark', page)
        self.assertIn('game-tag-nsfw', page)
        self.tag()
        with db_session:
            self.assertEqual((GameTag[GAME].after_dark, GameTag[GAME].nsfw), (False, False))

    def test_lobby_options_are_saved(self) -> None:
        import json
        from WebHostLib import to_python
        from WebHostLib.models import Lobby
        lobby = self.create_lobby(allow_nsfw=True)  # NSFW without After Dark doesn't count
        with db_session:
            meta = json.loads(Lobby[to_python(lobby)].meta)
            self.assertEqual((meta["allow_after_dark"], meta["allow_nsfw"]), (False, False))
        lobby = self.create_lobby(allow_after_dark=True, allow_nsfw=True)
        with db_session:
            meta = json.loads(Lobby[to_python(lobby)].meta)
            self.assertEqual((meta["allow_after_dark"], meta["allow_nsfw"]), (True, True))

    def test_upload_needs_the_lobby_to_allow_the_tag(self) -> None:
        self.tag(after_dark=True)
        response = self.upload(self.create_lobby())
        self.assertEqual(response.status_code, 400)
        self.assertIn("After Dark", response.get_json()["error"])
        response = self.upload(self.create_lobby(allow_after_dark=True))
        self.assertNotIn("After Dark", (response.get_json() or {}).get("error", ""))

    def test_nsfw_needs_both_options(self) -> None:
        self.tag(nsfw=True)
        response = self.upload(self.create_lobby(allow_after_dark=True))
        self.assertEqual(response.status_code, 400)
        self.assertIn("NSFW", response.get_json()["error"])
        response = self.upload(self.create_lobby(allow_after_dark=True, allow_nsfw=True))
        self.assertNotIn("NSFW", (response.get_json() or {}).get("error", ""))

    def test_tagging_after_upload_blocks_disabling_and_generation(self) -> None:
        lobby = self.create_lobby(allow_after_dark=True)
        self.assertIn(self.upload(lobby).status_code, (200, 201), "the untagged game uploads normally")
        self.tag(after_dark=True)
        response = self.client.patch(f"/api/lobby/{lobby}/settings", json={"allow_after_dark": False})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Remove those YAMLs first", response.get_json()["error"])
        self.client.patch(f"/api/lobby/{lobby}/settings", json={"allow_after_dark": True})
        self.tag(nsfw=True)  # now it needs NSFW, which this lobby doesn't allow
        response = self.client.post(f"/api/lobby/{lobby}/generate")
        self.assertEqual(response.status_code, 400)
        self.assertIn("NSFW", response.get_json()["error"])

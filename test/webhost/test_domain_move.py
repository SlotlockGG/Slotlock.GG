from urllib.parse import urlparse
from uuid import uuid4

from .test_lobbies_api import HEADERS, LobbyTestBase

OLD, NEW = "slotlockgg.com", "slotlock.gg"


class TestDomainMove(LobbyTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.saved = {key: self.app.config[key] for key in ("HOST_ADDRESS", "LEGACY_HOST_ADDRESS")}
        self.app.config.update(HOST_ADDRESS=NEW, LEGACY_HOST_ADDRESS=OLD)

    def tearDown(self) -> None:
        self.app.config.update(self.saved)
        super().tearDown()

    def lobby_of(self, client, base: str) -> str:
        response = client.post("/api/lobbies", json={"title": "Mine", "name": "Me", "settings": {}},
                               headers=HEADERS, base_url=f"https://{base}")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["id"]

    def test_move_keeps_both_domains_content(self) -> None:
        old_lobby = self.lobby_of(self.host, OLD)
        new_lobby = self.lobby_of(self.player, NEW)
        with self.host.session_transaction(base_url=f"https://{OLD}") as session:
            old_id = session["_id"]
        page = self.host.get("/user-content", base_url=f"https://{OLD}").get_data(as_text=True)
        self.assertIn("Move my rooms, games and lobbies there", page)
        start = self.host.get("/move-domain", base_url=f"https://{OLD}")
        target = urlparse(start.headers["Location"])
        self.assertEqual((target.netloc, target.path), (NEW, "/move-domain/in"))
        landed = self.player.get(f"{target.path}?{target.query}", base_url=f"https://{NEW}")
        self.assertEqual(urlparse(landed.headers["Location"]).path, "/user-content")
        self.assertEqual(landed.headers["Referrer-Policy"], "no-referrer")
        with self.player.session_transaction(base_url=f"https://{NEW}") as session:
            self.assertEqual(session["_id"], old_id)
        for lobby in (old_lobby, new_lobby):
            snap = self.player.get(f"/api/lobbies/{lobby}", base_url=f"https://{NEW}").get_json()
            self.assertTrue(snap["me"]["is_host"], lobby)

    def test_used_or_bad_token_changes_nothing(self) -> None:
        start = urlparse(self.host.get("/move-domain", base_url=f"https://{OLD}").headers["Location"])
        self.player.get(f"{start.path}?{start.query}", base_url=f"https://{NEW}")
        other = self.app.test_client()
        with other.session_transaction(base_url=f"https://{NEW}") as session:
            session["_id"] = mine = uuid4()
        other.get(f"{start.path}?{start.query}", base_url=f"https://{NEW}")
        other.get("/move-domain/in?token=forged", base_url=f"https://{NEW}")
        with other.session_transaction(base_url=f"https://{NEW}") as session:
            self.assertEqual(session["_id"], mine)

    def test_starting_on_the_new_domain_goes_to_the_old_one(self) -> None:
        response = self.player.get("/move-domain", base_url=f"https://{NEW}")
        self.assertEqual(urlparse(response.headers["Location"]).netloc, OLD)

import io
import json
from uuid import uuid4

from pony.orm import db_session

from . import TestBase


class TestLobbyPlayerLimits(TestBase):
    """Lobbies have no player limit: big lobbies generate on the website and Max Players isn't capped."""

    def setUp(self) -> None:
        super().setUp()
        with self.client.session_transaction() as session:
            session["_id"] = uuid4()

    def create(self, **form) -> str:
        data = {"title": "Big lobby", "player_name": "Host", "timeout_minutes": "60", "max_yamls_per_player": "40",
                **form}
        response = self.client.post("/lobby/create", data=data)
        self.assertEqual(response.status_code, 302)
        return response.headers["Location"].rsplit("/", 1)[-1]

    def test_max_players_is_not_capped(self) -> None:
        from WebHostLib import to_python
        from WebHostLib.models import Lobby
        lobby = self.create(max_players="500")
        with db_session:
            self.assertEqual(Lobby[to_python(lobby)].max_players, 500)
        response = self.client.patch(f"/api/lobby/{lobby}/settings", json={"max_players": 1000})
        self.assertEqual(response.status_code, 200)
        with db_session:
            self.assertEqual(Lobby[to_python(lobby)].max_players, 1000)

    def test_thirty_yamls_generate_on_the_website(self) -> None:
        lobby = self.create()
        yamls = "\n---\n".join(f"name: Player{i}\ngame: Neon White\nNeon White: {{}}" for i in range(30))
        upload = self.client.post(f"/api/lobby/{lobby}/upload", content_type="multipart/form-data",
                                  data={"file": (io.BytesIO(yamls.encode()), "players.yaml")})
        self.assertIn(upload.status_code, (200, 201), upload.get_json())
        status = self.client.get(f"/api/lobby/{lobby}/status").get_json()
        self.assertEqual(status["total_yamls"], 30)
        self.assertFalse(status["force_local_generation"])
        response = self.client.post(f"/api/lobby/{lobby}/generate")
        error = (response.get_json() or {}).get("error", "")
        self.assertNotIn("Too many YAMLs", error)
        self.assertNotIn("must be generated locally", error)
        self.assertLess(response.status_code, 400, error)

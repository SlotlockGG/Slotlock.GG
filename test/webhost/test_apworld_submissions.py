import hashlib
import io
import json
import zipfile
from datetime import timedelta
from unittest import mock

from . import TestBase


def make_apworld(module: str = "my_game", game: str = "My Game", init: bool = True) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        if init:
            archive.writestr(f"{module}/__init__.py", "")
        archive.writestr(f"{module}/archipelago.json", json.dumps({"game": game, "world_version": "1.2.3"}))
    return buffer.getvalue()


class TestApworldSubmissions(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config.update(APWORLD_TESTS_ENABLED=True, APWORLD_TESTS_MAX_PENDING=3,
                               DISCORD_CLIENT_ID="client", DISCORD_CLIENT_SECRET="secret",
                               ADMIN_DISCORD_IDS=["111"])

    def submit(self, data: bytes, name: str = "my_game.apworld"):
        return self.client.post("/apworlds/submit", data={"file": (io.BytesIO(data), name), "contact": "me"},
                                content_type="multipart/form-data")

    def test_submit_queues_and_shows_status(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission, SUBMISSION_QUEUED
        response = self.submit(make_apworld())
        self.assertEqual(response.status_code, 302)
        with db_session:
            submission = ApworldSubmission.select().first()
            self.assertEqual((submission.module, submission.game, submission.world_version, submission.state),
                             ("my_game", "My Game", "1.2.3", SUBMISSION_QUEUED))
        page = self.client.get(response.headers["Location"])
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"My Game", page.data)
        self.assertIn(b"in the queue", page.data)
        self.assertNotIn(b"Download .apworld", page.data, "non-admins must not see admin links")

    def test_rejects_bad_uploads(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        for data, name in ((b"not a zip", "x.apworld"), (make_apworld(init=False), "x.apworld"),
                           (make_apworld(module="tracker"), "x.apworld"), (make_apworld(module="bad-name"), "x.apworld"),
                           (make_apworld(), "x.zip")):
            with self.subTest(name=name):
                self.assertEqual(self.submit(data, name).status_code, 302)
        with db_session:
            self.assertEqual(ApworldSubmission.select().count(), 0)

    def test_pending_limit(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        for number in range(5):
            self.submit(make_apworld(module=f"game_{number}"))
        with db_session:
            self.assertEqual(ApworldSubmission.select().count(), 3)

    def test_disabled(self) -> None:
        self.app.config["APWORLD_TESTS_ENABLED"] = False
        self.assertEqual(self.submit(make_apworld()).status_code, 404)
        self.assertIn(b"closed", self.client.get("/apworlds/submit").data)

    def sign_in_as(self, discord_id: str) -> str:
        from pony.orm import db_session
        from Utils import utcnow
        from WebHostLib.models import AdminSession
        token = f"token-{discord_id}"
        with db_session:
            AdminSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), discord_id=discord_id,
                         discord_name="Admin", expires=utcnow() + timedelta(days=1))
        with self.client.session_transaction() as session:
            session["admin_token"] = token
        return token

    def test_admin_pages_need_admin(self) -> None:
        response = self.client.get("/admin/apworlds")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login", response.headers["Location"])
        self.sign_in_as("222")  # valid session, but not in ADMIN_DISCORD_IDS
        self.assertEqual(self.client.get("/admin/apworlds").status_code, 302)
        self.sign_in_as("111")
        self.assertEqual(self.client.get("/admin/apworlds").status_code, 200)

    def test_admin_actions_need_csrf(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        from WebHostLib import to_url
        self.submit(make_apworld())
        with db_session:
            submission_id = ApworldSubmission.select().first().id
        self.sign_in_as("111")
        delete_url = f"/admin/apworlds/{to_url(submission_id)}/delete"
        self.assertEqual(self.client.post(delete_url).status_code, 400)
        download = self.client.get(f"/admin/apworlds/{to_url(submission_id)}/apworld")
        self.assertEqual(download.data, make_apworld())
        page = self.client.get(f"/apworlds/test/{to_url(submission_id)}").data.decode()
        csrf = page.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        self.assertEqual(self.client.post(delete_url, data={"csrf": csrf}).status_code, 302)
        with db_session:
            self.assertEqual(ApworldSubmission.select().count(), 0)

    def test_discord_sign_in(self) -> None:
        login = self.client.get("/admin/login")
        self.assertEqual(login.status_code, 302)
        self.assertTrue(login.headers["Location"].startswith("https://discord.com/oauth2/authorize?"))
        with self.client.session_transaction() as session:
            state = session["discord_oauth_state"]
        self.assertEqual(self.client.get("/admin/discord/callback?code=x&state=wrong").status_code, 400)

        def fake_discord(user_id):
            token = mock.Mock(**{"json.return_value": {"access_token": "abc"}})
            user = mock.Mock(**{"json.return_value": {"id": user_id, "username": "someone"}})
            return mock.patch("WebHostLib.apworld_tests.requests.post", return_value=token), \
                mock.patch("WebHostLib.apworld_tests.requests.get", return_value=user)

        post, get = fake_discord("999")
        with post, get:
            self.client.get("/admin/login")
            with self.client.session_transaction() as session:
                state = session["discord_oauth_state"]
            self.assertEqual(self.client.get(f"/admin/discord/callback?code=x&state={state}").status_code, 403)
        post, get = fake_discord("111")
        with post, get:
            self.client.get("/admin/login")
            with self.client.session_transaction() as session:
                state = session["discord_oauth_state"]
            response = self.client.get(f"/admin/discord/callback?code=x&state={state}")
            self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/admin/apworlds").status_code, 200)

    def test_login_without_discord_config(self) -> None:
        self.app.config["DISCORD_CLIENT_ID"] = ""
        self.assertEqual(self.client.get("/admin/login").status_code, 503)

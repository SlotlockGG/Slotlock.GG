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

    def test_sign_in_starts_on_the_callback_domain(self) -> None:
        saved = self.app.config["DISCORD_REDIRECT_URI"]
        self.app.config["DISCORD_REDIRECT_URI"] = "https://slotlock.gg/admin/discord/callback"
        try:
            old = self.client.get("/admin/login?next=/admin/apworlds", base_url="https://slotlockgg.com")
            self.assertEqual(old.headers["Location"], "https://slotlock.gg/admin/login?next=/admin/apworlds")
            new = self.client.get("/admin/login", base_url="https://slotlock.gg")
            self.assertTrue(new.headers["Location"].startswith("https://discord.com/oauth2/authorize?"))
        finally:
            self.app.config["DISCORD_REDIRECT_URI"] = saved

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


class TestReleaseInclusion(TestBase):
    """"Include in next release" against a local repository standing in for GitHub."""

    def setUp(self) -> None:
        import os
        import subprocess
        import tempfile
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.remote = os.path.join(self.tmp.name, "remote.git")
        seed = os.path.join(self.tmp.name, "seed")
        git = lambda *args, cwd=seed: subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
        os.makedirs(os.path.join(seed, "worlds", "generic"))
        open(os.path.join(seed, "worlds", "generic", "__init__.py"), "w").close()
        git("init", "--quiet", "-b", "main")
        git("add", ".")
        git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "--quiet", "-m", "start")
        git("clone", "--quiet", "--bare", seed, self.remote, cwd=self.tmp.name)
        self.app.config.update(APWORLD_TESTS_ENABLED=True, ADMIN_DISCORD_IDS=["111"], APWORLD_RELEASE_ENABLED=True,
                               APWORLD_RELEASE_REPO=self.remote, APWORLD_RELEASE_BRANCH="main", APWORLD_RELEASE_SSH_KEY="",
                               APWORLD_RELEASE_CHECKOUT=os.path.join(self.tmp.name, "checkout"))
        self.addCleanup(self.app.config.update, APWORLD_RELEASE_ENABLED=False)
        TestApworldSubmissions.sign_in_as(self, "111")

    def remote_files(self) -> set:
        import subprocess
        out = subprocess.run(["git", "ls-tree", "-r", "--name-only", "main"], cwd=self.remote, check=True,
                             capture_output=True, text=True).stdout
        return set(out.split())

    def remote_file(self, path: str) -> str:
        import subprocess
        return subprocess.run(["git", "show", f"main:{path}"], cwd=self.remote, check=True,
                              capture_output=True, text=True).stdout

    def make_submission(self, state: int, data: bytes | None = None):
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        from WebHostLib import to_url
        from uuid import uuid4
        data = data or make_apworld()
        with db_session:
            submission = ApworldSubmission(owner=uuid4(), file_name="my_game.apworld", module="my_game", game="My Game",
                                           world_version="1.2.3", apworld=data, sha256="x", file_size=len(data),
                                           state=state)
            return to_url(submission.id)

    def admin_post(self, url: str):
        page = self.client.get(url.rsplit("/", 1)[0].replace("/admin/apworlds/", "/apworlds/test/")).data.decode()
        csrf = page.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        return self.client.post(url, data={"csrf": csrf})

    def test_include_and_remove(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ReleaseInclusion, SUBMISSION_PASSED
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("my_game/__init__.py", "x = 1\n")
            archive.writestr("my_game/__pycache__/junk.pyc", "junk")
            archive.writestr("my_game/archipelago.json", json.dumps({"game": "My Game", "version": 7,
                                                                     "compatible_version": 7, "authors": ["a"]}))
        sid = self.make_submission(SUBMISSION_PASSED, buffer.getvalue())

        self.assertEqual(self.admin_post(f"/admin/apworlds/{sid}/include").status_code, 302)
        self.assertEqual(self.remote_files(), {"worlds/generic/__init__.py", "worlds/my_game/__init__.py",
                                               "worlds/my_game/archipelago.json"})
        self.assertEqual(json.loads(self.remote_file("worlds/my_game/archipelago.json")),
                         {"game": "My Game", "authors": ["a"]}, "build-only manifest keys must be dropped")
        with db_session:
            self.assertEqual(ReleaseInclusion.get().state, "included")
        listing = self.client.get("/admin/apworlds?show=release").data
        self.assertIn(b"My Game", listing)

        self.assertEqual(self.admin_post(f"/admin/apworlds/{sid}/include").status_code, 302)  # no change: no new commit

        self.assertEqual(self.admin_post(f"/admin/apworlds/{sid}/exclude").status_code, 302)
        self.assertEqual(self.remote_files(), {"worlds/generic/__init__.py"})
        with db_session:
            self.assertEqual(ReleaseInclusion.get().state, "removed")

    def test_only_passed_worlds(self) -> None:
        from WebHostLib.models import SUBMISSION_FAILED
        sid = self.make_submission(SUBMISSION_FAILED)
        self.admin_post(f"/admin/apworlds/{sid}/include")
        self.assertEqual(self.remote_files(), {"worlds/generic/__init__.py"})

    def test_refuses_paths_outside_the_world(self) -> None:
        import os
        from WebHostLib.release_inclusion import ReleaseError, _extract
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("my_game/__init__.py", "")
            archive.writestr("my_game/../evil.py", "")
        with self.assertRaises(ReleaseError):
            _extract(buffer.getvalue(), os.path.join(self.tmp.name, "worlds"), "my_game")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "worlds", "evil.py")))


class TestStopTest(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config.update(APWORLD_TESTS_ENABLED=True, ADMIN_DISCORD_IDS=["111"])
        TestApworldSubmissions.sign_in_as(self, "111")

    def make(self, state: int):
        from uuid import uuid4
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        data = make_apworld()
        with db_session:
            return ApworldSubmission(owner=uuid4(), file_name="my_game.apworld", module="my_game", game="My Game",
                                     apworld=data, sha256="x", file_size=len(data), state=state).id

    def stop(self, submission_id):
        from WebHostLib import to_url
        page = self.client.get(f"/apworlds/test/{to_url(submission_id)}").data.decode()
        self.assertIn("Stop test" if "Testing" in page else "Take out of the queue", page)
        csrf = page.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        return self.client.post(f"/admin/apworlds/{to_url(submission_id)}/stop", data={"csrf": csrf})

    def test_stop_queued(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission, SUBMISSION_FAILED, SUBMISSION_QUEUED
        submission_id = self.make(SUBMISSION_QUEUED)
        self.assertEqual(self.stop(submission_id).status_code, 302)
        with db_session:
            submission = ApworldSubmission[submission_id]
            self.assertEqual((submission.state, submission.progress), (SUBMISSION_FAILED, "Stopped by an admin"))

    def test_stop_running_marks_and_signals(self) -> None:
        from pony.orm import db_session
        from WebHostLib import apworld_tester
        from WebHostLib.models import ApworldSubmission, SUBMISSION_RUNNING
        submission_id = self.make(SUBMISSION_RUNNING)
        with mock.patch.object(apworld_tester, "request_stop") as request_stop:
            self.assertEqual(self.stop(submission_id).status_code, 302)
        request_stop.assert_called_once()
        self.assertEqual(request_stop.call_args.args[1], submission_id)
        with db_session:
            self.assertEqual(ApworldSubmission[submission_id].progress, apworld_tester.STOPPING_PROGRESS)

    def test_runner_kills_and_records_a_stop(self) -> None:
        # The test database is per thread, so the stop marker is read through a stand-in here.
        import sys
        import threading
        import time
        from uuid import uuid4
        from WebHostLib import apworld_tester
        from WebHostLib.models import SUBMISSION_FAILED
        submission_id = uuid4()
        stopped = threading.Event()
        config = {**self.app.config, "APWORLD_TESTS_RUNNER": "local", "APWORLD_TESTS_MAX_SECONDS": 60}
        sleeper = [sys.executable, "-c", "import sys, time; sys.stdin.buffer.read(); time.sleep(60)"]
        outcome = []
        with mock.patch.object(apworld_tester, "build_command", return_value=sleeper),                 mock.patch.object(apworld_tester, "_stop_was_requested", side_effect=lambda _: stopped.is_set()),                 mock.patch.object(apworld_tester, "_set_progress"):
            worker = threading.Thread(target=lambda: outcome.append(
                apworld_tester._run(config, submission_id, b"data", None)))
            started = time.monotonic()
            worker.start()
            while submission_id not in apworld_tester._running and time.monotonic() - started < 10:
                time.sleep(0.05)
            self.assertIn(submission_id, apworld_tester._running)
            stopped.set()
            apworld_tester.request_stop(config, submission_id)
            worker.join(30)
        self.assertFalse(worker.is_alive())
        self.assertLess(time.monotonic() - started, 30, "the test process should be stopped right away")
        state, progress, result, report, error = outcome[0]
        self.assertEqual((state, progress, error), (SUBMISSION_FAILED, "Stopped by an admin", apworld_tester.STOPPED_ERROR))
        self.assertNotIn(submission_id, apworld_tester._running)


class TestPassedByAdmin(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config.update(APWORLD_TESTS_ENABLED=True, ADMIN_DISCORD_IDS=["111"])
        TestApworldSubmissions.sign_in_as(self, "111")

    def post(self, submission_id, action: str):
        from WebHostLib import to_url
        page = self.client.get(f"/apworlds/test/{to_url(submission_id)}").data.decode()
        csrf = page.split('name="csrf" value="', 1)[1].split('"', 1)[0]
        return self.client.post(f"/admin/apworlds/{to_url(submission_id)}/{action}", data={"csrf": csrf})

    def test_mark_and_undo(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import SUBMISSION_ADMIN_PASSED, SUBMISSION_FAILED
        submission_id = TestStopTest.make(self, SUBMISSION_FAILED)
        self.assertEqual(self.post(submission_id, "mark-passed").status_code, 302)
        with db_session:
            from WebHostLib.models import ApworldSubmission
            self.assertEqual(ApworldSubmission[submission_id].state, SUBMISSION_ADMIN_PASSED)
        listing = self.client.get("/admin/apworlds?show=passed").data.decode()
        self.assertIn("Passed by Admin", listing)
        self.assertIn("apworld-state-5", listing)
        self.assertEqual(self.post(submission_id, "unmark-passed").status_code, 302)
        with db_session:
            self.assertEqual(ApworldSubmission[submission_id].state, SUBMISSION_FAILED)

    def test_only_failed_worlds_can_be_marked(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission, SUBMISSION_QUEUED
        submission_id = TestStopTest.make(self, SUBMISSION_QUEUED)
        self.post(submission_id, "mark-passed")
        with db_session:
            self.assertEqual(ApworldSubmission[submission_id].state, SUBMISSION_QUEUED)


class TestManifestNextToTheWorld(TestBase):
    """Archipelago reads archipelago.json at the top of the zip first, so that layout must be accepted."""

    @staticmethod
    def build(extra_root_file: bool = False) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("archipelago.json", json.dumps({"game": "Top Game", "world_version": "0.7.5",
                                                             "version": 7, "compatible_version": 7}))
            archive.writestr("top_game/__init__.py", "")
            if extra_root_file:
                archive.writestr("README.md", "")
        return buffer.getvalue()

    def test_upload_accepts_it(self) -> None:
        from WebHostLib.apworld_tests import InvalidApworld, inspect_apworld
        module, manifest = inspect_apworld(self.build())
        self.assertEqual((module, manifest["game"], manifest["world_version"]), ("top_game", "Top Game", "0.7.5"))
        with self.assertRaises(InvalidApworld):
            inspect_apworld(self.build(extra_root_file=True))

    def test_release_puts_the_manifest_in_the_folder(self) -> None:
        import os
        import tempfile
        from WebHostLib.release_inclusion import _extract
        with tempfile.TemporaryDirectory() as worlds:
            _extract(self.build(), worlds, "top_game")
            self.assertEqual(sorted(os.listdir(os.path.join(worlds, "top_game"))), ["__init__.py", "archipelago.json"])
            with open(os.path.join(worlds, "top_game", "archipelago.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"game": "Top Game", "world_version": "0.7.5"})


class TestDuplicates(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config.update(APWORLD_TESTS_ENABLED=True, APWORLD_TESTS_MAX_PENDING=50)

    @staticmethod
    def apworld(version: str | None, body: str = "") -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("my_game/__init__.py", body)
            manifest = {"game": "My Game"}
            if version:
                manifest["world_version"] = version
            archive.writestr("my_game/archipelago.json", json.dumps(manifest))
        return buffer.getvalue()

    def submit(self, data: bytes):
        response = self.client.post("/apworlds/submit", data={"file": (io.BytesIO(data), "my_game.apworld")},
                                    content_type="multipart/form-data")
        return response.headers["Location"]

    def states(self) -> dict:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        with db_session:
            return {s.world_version or s.sha256[:6]: s.state for s in ApworldSubmission.select()}

    def test_version_key(self) -> None:
        from WebHostLib.models import version_key
        self.assertEqual(version_key("0.7.5"), (0, 7, 5))
        self.assertEqual(version_key("1.2.0"), version_key("1.2"))
        self.assertLess(version_key("0.9.9"), version_key("0.10.0"))
        self.assertIsNone(version_key(None))
        self.assertIsNone(version_key("beta"))

    def test_same_or_older_version_is_rejected(self) -> None:
        from WebHostLib.models import SUBMISSION_QUEUED
        self.assertIn("/apworlds/test/", self.submit(self.apworld("1.2.0")))
        self.assertTrue(self.submit(self.apworld("1.2.0", "changed")).endswith("/apworlds/submit"))
        self.assertTrue(self.submit(self.apworld("1.1.9")).endswith("/apworlds/submit"))
        self.assertEqual(self.states(), {"1.2.0": SUBMISSION_QUEUED})

    def test_newer_version_replaces_older(self) -> None:
        from WebHostLib.models import SUBMISSION_QUEUED, SUBMISSION_REPLACED
        old_page = self.submit(self.apworld("1.2.0"))
        self.assertIn("/apworlds/test/", self.submit(self.apworld("1.10.0")))
        old = self.client.get(old_page).data.decode()
        self.assertIn("A newer version of this world was submitted", old)
        self.assertIn("version 1.10.0", old)
        self.assertEqual(self.states(), {"1.2.0": SUBMISSION_REPLACED, "1.10.0": SUBMISSION_QUEUED})
        page = self.client.get("/apworlds/submit").data.decode()
        self.assertIn("Replaced by a newer version", page)

    def test_without_version_only_exact_copies_are_rejected(self) -> None:
        self.assertIn("/apworlds/test/", self.submit(self.apworld(None, "a")))
        self.assertTrue(self.submit(self.apworld(None, "a")).endswith("/apworlds/submit"))
        self.assertIn("/apworlds/test/", self.submit(self.apworld(None, "b")))
        self.assertEqual(len(self.states()), 2)


class TestReleasedInclusions(TestReleaseInclusion):
    """Included worlds show as released once a published release contains them."""

    def test_marked_released_by_the_release_that_contains_them(self) -> None:
        import subprocess
        from pony.orm import db_session
        from WebHostLib import apworld_tester
        from WebHostLib.models import ReleaseInclusion, SUBMISSION_PASSED
        git = lambda *args: subprocess.run(["git", *args], cwd=self.remote, check=True, capture_output=True)
        git("tag", "0.1.2", "main")  # a release from before the world was added
        sid = self.make_submission(SUBMISSION_PASSED)
        self.admin_post(f"/admin/apworlds/{sid}/include")

        with mock.patch("WebHostLib.release_inclusion.published_release_tags", return_value=["0.1.2"]):
            self.assertEqual(apworld_tester.mark_released(self.app.config), 0)
        with db_session:
            self.assertEqual(ReleaseInclusion.get().state, "included")

        git("tag", "0.1.3", "main")
        with mock.patch("WebHostLib.release_inclusion.published_release_tags", return_value=["0.1.2", "0.1.3"]):
            self.assertEqual(apworld_tester.mark_released(self.app.config), 1)
        with db_session:
            self.assertEqual(ReleaseInclusion.get().state, "released:0.1.3")
        listing = self.client.get("/admin/apworlds?show=release").data.decode()
        self.assertIn("In the next release (0)", listing)
        self.assertIn("Released (1)", listing)
        released = self.client.get("/admin/apworlds?show=released").data.decode()
        self.assertIn("Released in 0.1.3", released)
        page = self.client.get(f"/apworlds/test/{sid}").data.decode()
        self.assertIn("Released in 0.1.3", page)
        self.assertNotIn("Remove from next release", page)

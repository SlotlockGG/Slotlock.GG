import hashlib
import io
import json
import zipfile
from unittest import mock

from . import TestBase


def make_apworld(module: str, version: str, game: str = "My Game") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{module}/__init__.py", "")
        archive.writestr(f"{module}/archipelago.json", json.dumps({"game": game, "world_version": version}))
    return buffer.getvalue()


class TestNewestRelease(TestBase):
    def test_picks_newest_for_the_core(self) -> None:
        from WebHostLib.apworld_index import newest_release
        data = {"default_url": "https://example.com/{{version}}/w.apworld",
                "versions": {"1.0.0": {}, "1.1.0": {}, "1.2.0-pre1": {}},
                "releases": {"1.1.0": {"max_ap_version": "0.6.7"}, "2.0.0": {"min_ap_version": "0.7.0"}}}
        self.assertEqual(newest_release(data, "0.6.9"), ("1.2.0-pre1", "https://example.com/1.2.0-pre1/w.apworld"))
        data["versions"]["1.2.0"] = {"url": "https://other/1.2.0.apworld"}
        self.assertEqual(newest_release(data, "0.6.9"), ("1.2.0", "https://other/1.2.0.apworld"))
        self.assertEqual(newest_release(data, "0.7.1")[0], "2.0.0")

    def test_disabled_worlds_only_use_releases_for_newer_cores(self) -> None:
        from WebHostLib.apworld_index import newest_release
        data = {"disabled": True, "default_url": "https://e/{{version}}", "versions": {"1.0.0": {}},
                "releases": {"1.1.0": {"min_ap_version": "0.6.8"}}, "base": {">=0.6.8": {"disabled": False}}}
        self.assertEqual(newest_release(data, "0.6.9")[0], "1.1.0")


class TestUpdatesTab(TestBase):
    def setUp(self) -> None:
        super().setUp()
        from test.webhost.test_apworld_submissions import TestApworldSubmissions
        self.app.config.update(APWORLD_TESTS_ENABLED=True, ADMIN_DISCORD_IDS=["111"], APWORLD_RELEASE_ENABLED=False)
        TestApworldSubmissions.sign_in_as(self, "111")
        self.update = make_apworld("my_game", "1.1.0")
        index = {"my_game": "index/my_game.toml", "other_impl": "index/other_impl.toml"}
        entries = {"index/my_game.toml": {"name": "My Game", "default_url": "https://example.com/{{version}}/my_game.apworld",
                                          "versions": {"1.0.0": {}, "1.1.0": {}}},
                   "index/other_impl.toml": {"name": "Other Game", "versions": {"9.0.0": {"url": "https://x"}}}}
        lock = {"my_game": {"1.1.0": hashlib.sha256(self.update).hexdigest()}}
        installed = [{"module": "my_game", "game": "My Game", "world_version": "1.0.0"},
                     {"module": "other_impl", "game": "Other Implementation", "world_version": "1.0.0"},
                     {"module": "not_listed", "game": None, "world_version": None}]
        for name, value in (("index_files", index), ("lock_file", lock)):
            patcher = mock.patch(f"WebHostLib.apworld_index.{name}", return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("WebHostLib.apworld_index.entry", side_effect=lambda config, path, refresh=False: entries[path])
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch("WebHostLib.apworld_tests._installed_worlds", return_value=installed)
        patcher.start()
        self.addCleanup(patcher.stop)

    def csrf(self) -> str:
        page = self.client.get("/admin/apworlds/updates").data.decode()
        return page.split('name="csrf" value="', 1)[1].split('"', 1)[0]

    def test_page_lists_worlds(self) -> None:
        page = self.client.get("/admin/apworlds/updates").data.decode()
        self.assertIn("Update available", page)
        self.assertIn("Index has a different world with this name", page)
        self.assertIn("Not in the Index", page)
        self.assertIn("Test all 1 updates", page)

    def test_queue_an_update(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission, SUBMISSION_QUEUED
        with mock.patch("WebHostLib.apworld_index._get") as get:
            get.return_value.iter_content.return_value = [self.update]
            response = self.client.post("/admin/apworlds/updates/test", data={"csrf": self.csrf(), "module": "my_game"})
        self.assertEqual(response.status_code, 302)
        get.assert_called_once()
        self.assertEqual(get.call_args.args[0], "https://example.com/1.1.0/my_game.apworld")
        with db_session:
            submission = ApworldSubmission.get()
            self.assertEqual((submission.module, submission.world_version, submission.state),
                             ("my_game", "1.1.0", SUBMISSION_QUEUED))
        page = self.client.get("/admin/apworlds/updates").data.decode()
        self.assertIn("Queued", page)
        self.assertNotIn("Test all", page)

    def test_checksum_mismatch_is_refused(self) -> None:
        from pony.orm import db_session
        from WebHostLib.models import ApworldSubmission
        with mock.patch("WebHostLib.apworld_index._get") as get:
            get.return_value.iter_content.return_value = [make_apworld("my_game", "1.1.0", game="Tampered")]
            self.client.post("/admin/apworlds/updates/test", data={"csrf": self.csrf(), "module": "*"})
        with db_session:
            self.assertEqual(ApworldSubmission.select().count(), 0)


class TestGuideLinks(TestBase):
    def test_archipelago_release_links_point_to_slotlock(self) -> None:
        from WebHostLib.markdown import use_slotlock_releases
        self.assertEqual(use_slotlock_releases("[x](https://github.com/ArchipelagoMW/Archipelago/releases)"),
                         "[x](https://github.com/SlotlockGG/Slotlock.GG/releases)")
        self.assertEqual(use_slotlock_releases("https://github.com/ArchipelagoMW/Archipelago/releases/latest"),
                         "https://github.com/SlotlockGG/Slotlock.GG/releases/latest")
        self.assertEqual(use_slotlock_releases("see https://github.com/ArchipelagoMW/Archipelago/releases/tag/0.6.2."),
                         "see https://github.com/SlotlockGG/Slotlock.GG/releases.")
        other = "https://github.com/ArchipelagoMW/Archipelago/blob/main/docs/setup.md"
        self.assertEqual(use_slotlock_releases(other), other)

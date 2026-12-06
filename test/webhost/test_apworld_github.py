import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
from unittest import mock
from uuid import uuid4

from . import TestBase
from .test_apworld_submissions import make_apworld

SECRET = "runner-secret"


def make_part(part: str, passed: bool = True, error: str | None = None) -> bytes:
    """A part as the tester gives it with --only."""
    result: dict = {"schema": 1, "settings": {"jobs": 4, "only": part}, "passed": passed and not error}
    files: dict[str, bytes] = {}
    if error:
        result["error"] = error
    elif part == "unit":
        result.update(module="my_game", game="My Game", unit={"passed": passed, "tests_run": 3, "game": "My Game"})
        files["unit.log"] = b"unit log"
    else:
        result.update(module="my_game", fuzz=[{"variant": part, "passed": passed, "runs": 10, "notes": []}])
        files[f"fuzz/{part}/fuzz.log"] = f"{part} log".encode()
    files["result.json"] = json.dumps(result).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(f"./{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class TestGithubRunner(TestBase):
    def setUp(self) -> None:
        super().setUp()
        self.workdir = tempfile.mkdtemp()
        self.app.config.update(APWORLD_TESTS_ENABLED=True, APWORLD_TESTS_RUNNER="github",
                               APWORLD_TESTS_GITHUB_TOKEN="token", APWORLD_TESTS_GITHUB_SECRET=SECRET,
                               APWORLD_TESTS_GITHUB_SITE="https://example.test",
                               APWORLD_TESTS_GITHUB_WORKDIR=self.workdir, APWORLD_TESTS_GITHUB_POLL_SECONDS=1,
                               APWORLD_TESTS_MAX_SECONDS=30)

    def tearDown(self) -> None:
        import shutil
        shutil.rmtree(self.workdir, ignore_errors=True)
        super().tearDown()

    def run_test(self, runner, run_status: str = "in_progress"):
        """Run a submission's test with GitHub replaced by runner(key), which plays the workflow's jobs."""
        from WebHostLib import apworld_github, apworld_tester
        calls = []
        run_info = {"id": 7, "status": run_status, "conclusion": None, "html_url": "https://github.test/run/7"}

        def fake_api(config, method, path, **kwargs):
            calls.append((method, path, kwargs))
            response = mock.Mock()
            if path.endswith("/dispatches"):
                key = kwargs["json"]["inputs"]["key"]
                run_info["display_title"] = f"apworld submission {key}"
                threading.Thread(target=runner, args=(key, run_info), daemon=True).start()
            elif path.endswith("/runs"):
                response.json.return_value = {"workflow_runs": [run_info]}
            else:
                response.json.return_value = run_info
            return response

        with mock.patch.object(apworld_github, "_api", side_effect=fake_api), \
                mock.patch.object(apworld_tester, "_set_progress"), \
                mock.patch.object(apworld_tester, "_stop_was_requested", return_value=False):
            outcome = apworld_tester._run(self.app.config, uuid4(), make_apworld(), None)
        return outcome, calls

    def deliver(self, key: str, part: str, data: bytes, failed: bool = False) -> None:
        """What the part endpoint stores (the test database can't serve requests from the runner's thread)."""
        with open(os.path.join(self.workdir, key, "parts", f"{part}.{'failed' if failed else 'tar.gz'}"), "wb") as f:
            f.write(data)

    def post_part(self, key: str, part: str, data: bytes, secret: str = SECRET, failed: bool = False):
        url = f"/api/apworld-tests/github/{key}/part/{part}" + ("?failed=1" if failed else "")
        return self.client.post(url, data=data, headers={"Authorization": f"Bearer {secret}"},
                                content_type="application/octet-stream")

    def test_parts_are_merged_into_one_result(self) -> None:
        from WebHostLib import apworld_github
        from WebHostLib.models import SUBMISSION_PASSED
        downloads = []

        def runner(key, run_info):
            with open(os.path.join(self.workdir, key, "submission.apworld"), "rb") as f:
                downloads.append(f.read())
            for part in apworld_github.PARTS:
                self.deliver(key, part, make_part(part))
            run_info["status"] = "completed"

        (state, progress, result, report, error), calls = self.run_test(runner)
        self.assertEqual((state, progress, error), (SUBMISSION_PASSED, "Passed", None))
        self.assertEqual(downloads, [make_apworld()])
        dispatch = calls[0]
        self.assertTrue(dispatch[1].endswith("/actions/workflows/apworld-submission.yml/dispatches"))
        inputs = dispatch[2]["json"]["inputs"]
        self.assertEqual(inputs["site"], "https://example.test")
        self.assertIn("--runs-full", inputs["tester_args"])
        self.assertNotIn("--jobs", inputs["tester_args"])
        self.assertEqual([variant["variant"] for variant in result["fuzz"]], apworld_github.PARTS[1:])
        self.assertEqual(result["game"], "My Game")
        self.assertEqual(result["settings"]["runner"], "github")
        with tarfile.open(fileobj=io.BytesIO(report), mode="r:gz") as tar:
            names = set(tar.getnames())
            self.assertEqual(json.load(tar.extractfile("./result.json"))["passed"], True)
        self.assertTrue({"./unit.log", "./fuzz/default/fuzz.log", "./fuzz/check-ut/fuzz.log"} <= names)
        self.assertEqual(os.listdir(self.workdir), [], "the run's folder is removed")

    def test_one_failed_check_fails_the_submission(self) -> None:
        from WebHostLib import apworld_github
        from WebHostLib.models import SUBMISSION_FAILED

        def runner(key, run_info):
            for part in apworld_github.PARTS:
                self.deliver(key, part, make_part(part, passed=part != "check-determinism"))

        (state, progress, result, report, error), _ = self.run_test(runner)
        self.assertEqual((state, progress), (SUBMISSION_FAILED, "Failed"))
        self.assertFalse(result["passed"])

    def test_an_invalid_apworld_fails_with_its_error(self) -> None:
        from WebHostLib import apworld_github
        from WebHostLib.models import SUBMISSION_FAILED

        def runner(key, run_info):
            for part in apworld_github.PARTS:
                self.deliver(key, part, make_part(part, error="my_game/__init__.py is missing."))

        (state, progress, result, report, error), _ = self.run_test(runner)
        self.assertEqual((state, error), (SUBMISSION_FAILED, "my_game/__init__.py is missing."))
        self.assertEqual(result["fuzz"], [])

    def test_missing_parts_are_a_tester_error(self) -> None:
        from WebHostLib.models import SUBMISSION_ERROR

        def runner(key, run_info):
            self.deliver(key, "unit", make_part("unit"))
            self.deliver(key, "default", b"docker: out of space", failed=True)
            run_info["status"], run_info["conclusion"] = "completed", "failure"

        (state, progress, result, report, error), _ = self.run_test(runner)
        self.assertEqual(state, SUBMISSION_ERROR)
        self.assertIn("check-ut", error)
        self.assertIn("https://github.test/run/7", error)

    def test_a_stop_cancels_the_run(self) -> None:
        from WebHostLib import apworld_github, apworld_tester
        from WebHostLib.models import SUBMISSION_FAILED
        paths = []

        def fake_api(config, method, path, **kwargs):
            paths.append(path)
            response = mock.Mock()
            response.json.return_value = {"workflow_runs": [{"id": 9, "status": "queued", "display_title": ""}]}
            return response

        with mock.patch.object(apworld_github, "_api", side_effect=fake_api), \
                mock.patch.object(apworld_github, "_find_run", return_value={"id": 9, "status": "queued"}), \
                mock.patch.object(apworld_tester, "_set_progress"), \
                mock.patch.object(apworld_tester, "_stop_was_requested", return_value=True):
            state, progress, *_ = apworld_tester._run(self.app.config, uuid4(), make_apworld(), None)
        self.assertEqual((state, progress), (SUBMISSION_FAILED, "Stopped by an admin"))
        self.assertIn("/actions/runs/9/cancel", paths)

    def test_endpoints_need_the_secret_and_a_live_run(self) -> None:
        os.makedirs(os.path.join(self.workdir, "a" * 24, "parts"))
        with open(os.path.join(self.workdir, "a" * 24, "submission.apworld"), "wb") as f:
            f.write(b"zip")
        good = {"Authorization": f"Bearer {SECRET}"}
        self.assertEqual(self.client.get(f"/api/apworld-tests/github/{'a' * 24}/apworld", headers=good).data, b"zip")
        self.assertEqual(self.client.get(f"/api/apworld-tests/github/{'a' * 24}/apworld").status_code, 404)
        self.assertEqual(self.client.get(f"/api/apworld-tests/github/{'a' * 24}/apworld",
                                         headers={"Authorization": "Bearer wrong"}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/apworld-tests/github/{'b' * 24}/apworld", headers=good).status_code, 404)
        self.assertEqual(self.client.get("/api/apworld-tests/github/..%2F..%2Fx/apworld", headers=good).status_code, 404)
        self.assertEqual(self.post_part("a" * 24, "nonsense", b"x").status_code, 404)
        self.assertEqual(self.post_part("a" * 24, "unit", b"x", secret="wrong").status_code, 404)
        self.assertEqual(self.post_part("a" * 24, "unit", b"x").status_code, 200)
        self.app.config["APWORLD_TESTS_RUNNER"] = "docker"
        self.assertEqual(self.client.get(f"/api/apworld-tests/github/{'a' * 24}/apworld", headers=good).status_code, 404)

    def test_not_set_up(self) -> None:
        from WebHostLib import apworld_tester
        from WebHostLib.models import SUBMISSION_ERROR
        self.app.config["APWORLD_TESTS_GITHUB_TOKEN"] = ""
        state, progress, *_ = apworld_tester._run(self.app.config, uuid4(), make_apworld(), None)
        self.assertEqual((state, progress), (SUBMISSION_ERROR, "The GitHub tester is not set up"))


class TestTesterParts(TestBase):
    def test_only_runs_one_part(self) -> None:
        from Utils import local_path
        with tempfile.TemporaryDirectory() as folder:
            apworld = os.path.join(folder, "bad.apworld")
            with open(apworld, "wb") as f:
                f.write(b"not a zip")
            output = subprocess.run([sys.executable, local_path("deploy", "apworld-tester", "run_tests.py"),
                                     "--only", "check-ut", "--input", apworld, "--ap-root", folder],
                                    capture_output=True, timeout=120).stdout
        with tarfile.open(fileobj=io.BytesIO(output), mode="r:gz") as tar:
            result = json.load(tar.extractfile("./result.json"))
        self.assertEqual(result["settings"]["only"], "check-ut")
        self.assertIn("not a valid .apworld", result["error"])

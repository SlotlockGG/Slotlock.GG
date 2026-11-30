"""Unit tests for one submitted apworld, run inside the tester container.

Mirrors the Archipelago Index's harness (ionium-ap/Archipelago-lobby ap-worker/ap_tests.py, MIT):
the WorldTestBase battery for the world plus Archipelago's test/general suite, with every world
except the one under test (and the core "Archipelago" world) unloaded.

Usage (from the Archipelago root): python unit_tests.py <apworld module name> <output json>
"""
import json
import os
import sys
import traceback
import unittest
import warnings

MAX_TRACEBACK = 6000


def main() -> int:
    module_name, output_path = sys.argv[1], sys.argv[2]
    sys.path.insert(0, os.getcwd())
    warnings.simplefilter("ignore")

    import test  # noqa: F401  # sets up settings for tests (no gui, no autosave)
    import worlds
    from worlds.AutoWorld import AutoWorldRegister
    from worlds.Files import AutoPatchRegister
    from test.bases import WorldTestBase

    worlds.ensure_worlds_loaded(write_launcher_cache=False)
    result: dict = {"module": module_name, "load_errors": dict(worlds.failed_world_loads)}

    under_test = [world for world in AutoWorldRegister.world_types.values()
                  if world.__module__.split(".")[1] == module_name]
    if len(under_test) != 1:
        result["error"] = (f"Expected the apworld to register exactly one world, found {len(under_test)}. "
                           f"Load errors: {result['load_errors'] or 'none'}")
        write(output_path, result)
        return 2
    game = under_test[0].game
    result["game"] = game

    for loaded in list(AutoWorldRegister.world_types):
        if loaded not in (game, "Archipelago", "Test Game"):
            del AutoWorldRegister.world_types[loaded]
            AutoPatchRegister.patch_types.pop(loaded, None)
    AutoWorldRegister.testable_worlds = dict(AutoWorldRegister.world_types)

    class WorldTest(WorldTestBase):
        pass
    WorldTest.game = game

    suite = unittest.TestSuite()
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(WorldTest))
    suite.addTests(unittest.defaultTestLoader.discover("test/general", top_level_dir="."))

    class Result(unittest.TextTestResult):
        def addSubTest(self, test, subtest, err):
            if err is None:
                return
            if issubclass(err[0], test.failureException):
                self.addFailure(subtest, err)
            else:
                self.addError(subtest, err)

    with open(os.devnull, "w") as devnull:
        outcome = unittest.TextTestRunner(stream=devnull, verbosity=0, resultclass=Result).run(suite)

    def describe(items):
        return [{"test": test.id(), "traceback": text[-MAX_TRACEBACK:]} for test, text in items]

    result.update({
        "tests_run": outcome.testsRun,
        "failures": describe(outcome.failures),
        "errors": describe(outcome.errors),
        "skipped": len(outcome.skipped),
        "passed": outcome.wasSuccessful(),
    })
    write(output_path, result)
    return 0 if outcome.wasSuccessful() else 1


def write(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        write(sys.argv[2], {"module": sys.argv[1], "error": traceback.format_exc()[-MAX_TRACEBACK:], "passed": False})
        sys.exit(2)

import io
import json
import unittest
import zipfile

import yaml


class TestSettings(unittest.TestCase):
    def test_defaults_are_complete(self) -> None:
        from WebHostLib.lobbies import settings
        self.assertEqual(settings.load(None), settings.defaults())
        self.assertEqual(settings.load("not json"), settings.defaults())

    def test_defaults_match_the_sample_host_settings(self) -> None:
        from WebHostLib.lobbies import settings
        server, generator = settings.defaults()["server"], settings.defaults()["generator"]
        self.assertEqual((server["hint_cost"], server["release_mode"], server["collect_mode"], server["remaining_mode"],
                          server["countdown_mode"], server["item_cheat"], server["server_password"]),
                         (5, "enabled", "disabled", "goal", "auto", True, ""))
        self.assertEqual((generator["spoiler"], generator["race"], sorted(generator["plando"])),
                         (0, False, ["bosses", "connections", "items", "texts"]))

    def test_partial_changes(self) -> None:
        from WebHostLib.lobbies import settings
        result = settings.clean({"server": {"hint_cost": "25"}, "max_players": 8})
        self.assertEqual(result["server"]["hint_cost"], 25)
        self.assertEqual(result["server"]["release_mode"], "enabled")
        self.assertEqual(result["max_players"], 8)

    def test_invalid_values(self) -> None:
        from WebHostLib.lobbies import settings
        with self.assertRaises(settings.SettingsError) as raised:
            settings.clean({"server": {"release_mode": "always", "hint_cost": 500}})
        self.assertIn("Release mode", str(raised.exception))
        self.assertIn("Hint cost", str(raised.exception))

    def test_rules(self) -> None:
        from WebHostLib.lobbies import settings
        result = settings.clean({"nsfw": True})
        self.assertFalse(result["nsfw"])
        result = settings.clean({"generator": {"race": True}, "server": {"item_cheat": True}})
        self.assertEqual((result["generator"]["spoiler"], result["server"]["item_cheat"],
                          result["server"]["remaining_mode"]), (0, False, "disabled"))
        result = settings.clean({"generator": {"plando": ["texts", "nonsense", "bosses"]}})
        self.assertEqual(result["generator"]["plando"], ["bosses", "texts"])


class TestFiles(unittest.TestCase):
    def test_weighted_games(self) -> None:
        from WebHostLib.lobbies import files
        slots = files.read_yamls(b"name: A\ngame:\n  Clique: 1\n  ChecksFinder: 0\n  Hollow Knight: 3\n", "a.yaml")
        self.assertEqual(slots[0].games, ["Clique", "Hollow Knight"])

    def test_problems(self) -> None:
        from WebHostLib.lobbies import files
        for content in (b"name: [\n", b"game: Clique\n", b"just text", b""):
            with self.assertRaises(files.FileProblem):
                files.read_yamls(content, "a.yaml")
        self.assertIsNotNone(files.slot_name_problem("x" * 17))
        self.assertIsNone(files.slot_name_problem("Player{number}"))

    def test_apworld(self) -> None:
        from WebHostLib.lobbies import files
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("my_game/__init__.py", "class W(World):\n    game = \"My Game\"\n")
            archive.writestr("my_game/archipelago.json", json.dumps({"game": "My Game", "world_version": "1.2.3"}))
        info = files.read_apworld(buffer.getvalue(), "my_game.apworld")
        self.assertEqual((info.game, info.version, info.module), ("My Game", "1.2.3", "my_game"))
        with self.assertRaises(files.FileProblem):
            files.read_apworld(b"not a zip", "x.apworld")

    def test_apworld_game_name(self) -> None:
        """The manifest may be next to the world folder, and names read from the code may hold quotes."""
        from WebHostLib.lobbies import files

        def read(source: str, **manifests: dict) -> files.WorldInfo:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                archive.writestr("my_game/__init__.py", f"class W(World):\n    {source}\n")
                for where, manifest in manifests.items():
                    archive.writestr({"root": "", "inside": "my_game/"}[where] + "archipelago.json",
                                     json.dumps(manifest))
            return files.read_apworld(buffer.getvalue(), "my_game.apworld")

        info = read("game = NAME", root={"game": "Nubby's Number Factory", "world_version": "1.0.0"})
        self.assertEqual((info.game, info.version), ("Nubby's Number Factory", "1.0.0"))
        info = read("game = NAME", root={"compatible_version": 7}, inside={"game": "Inside", "world_version": "2.0.0"})
        self.assertEqual((info.game, info.version), ("Inside", "2.0.0"))
        self.assertEqual(read("game = NAME", root={"game": "Root"}, inside={"game": "Inside"}).game, "Root")
        for source, game in (('game = "Nubby\'s Number Factory"', "Nubby's Number Factory"),
                             ("game: str = 'Nubby\\'s Number Factory'", "Nubby's Number Factory"),
                             ("game: ClassVar[str] = 'The \"Best\" Game'", 'The "Best" Game'),
                             ('game = "Plain"  # not "this"', "Plain")):
            with self.subTest(source):
                self.assertEqual(read(source).game, game)

    def test_manual_apworld_uses_game_json(self) -> None:
        from WebHostLib.lobbies import files
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("manual_w101_garbo/__init__.py", "class ManualWorld(World):\n    game: str = \"Manual\"\n")
            archive.writestr("manual_w101_garbo/data/game.json", json.dumps({"game": "W101", "creator": "Garbo"}))
        info = files.read_apworld(buffer.getvalue(), "manual_w101_garbo.apworld")
        self.assertEqual(info.game, "Manual_W101_Garbo")


class TestExtraSlots(unittest.TestCase):
    def test_slotlock_locks_everyone(self) -> None:
        from WebHostLib.lobbies import extra_slots, settings
        config = settings.clean({"extra": {"slotlock": True, "no_logic": True, "slotlock_unlocked": 5,
                                           "slotlock_copies": 2}})
        result = extra_slots.slot_yamls(config, ["SlotLock", "Alice"])
        slotlock = yaml.safe_load(result["extra_slotlock.yaml"])
        no_logic = yaml.safe_load(result["extra_no_logic.yaml"])
        self.assertEqual(slotlock["name"], "SlotLock2")
        self.assertEqual(slotlock["SlotLock"]["slots_whitelist"], False)
        self.assertEqual(slotlock["SlotLock"]["slots_to_lock"], [no_logic["name"]])
        self.assertEqual(slotlock["SlotLock"]["random_unlocked_slots"], 2)
        self.assertEqual(slotlock["SlotLock"]["unlock_item_copies"], 2)
        self.assertEqual(no_logic["game"], "No Logic")

    def test_none(self) -> None:
        from WebHostLib.lobbies import extra_slots, settings
        self.assertEqual(extra_slots.slot_yamls(settings.defaults(), ["A"]), {})


class TestChecks(unittest.TestCase):
    def test_failure_reason(self) -> None:
        from WebHostLib.lobbies.checks import failure_reason
        log = "Generating...\nTraceback (most recent call last):\n  File x\nOptions.OptionError: bad value for goal\n"
        self.assertEqual(failure_reason(log), "Options.OptionError: bad value for goal")
        self.assertEqual(failure_reason("x\nGeneration took longer than 5 minutes and was stopped."),
                         "Generation took longer than 5 minutes and was stopped.")
        self.assertTrue(failure_reason(""))


class TestRunner(unittest.TestCase):
    def test_host_settings(self) -> None:
        from WebHostLib.lobbies import runner
        meta = {"server_options": {"hint_cost": 5, "release_mode": "goal", "item_cheat": False,
                                   "server_password": "pw"},
                "generator_options": {"spoiler": 1, "race": False, "progression_equalization": 20},
                "plando_options": ["bosses", "texts"]}
        result = runner._host_settings(meta)
        self.assertEqual(result["server_options"]["hint_cost"], 5)
        self.assertTrue(result["server_options"]["disable_item_cheat"])
        self.assertEqual(result["server_options"]["server_password"], "pw")
        self.assertEqual(result["generator"], {"spoiler": 1, "race": 0, "plando_options": "bosses, texts",
                                               "progression_equalization": 20})

    def test_turns_put_generations_first(self) -> None:
        import threading
        import time
        from WebHostLib.lobbies import runner
        order = []
        first = runner._Turn(generation=False)
        first.__enter__()

        def take(generation: bool, name: str) -> None:
            with runner._Turn(generation):
                order.append(name)

        check = threading.Thread(target=take, args=(False, "check"))
        check.start()
        time.sleep(0.05)
        gen = threading.Thread(target=take, args=(True, "generation"))
        gen.start()
        time.sleep(0.05)
        first.__exit__()
        check.join(2)
        gen.join(2)
        self.assertEqual(order, ["generation", "check"])

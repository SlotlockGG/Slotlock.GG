import json
import os
import pickle
import tempfile
import time

from pony.orm import db_session

from .test_lobbies_api import HEADERS, LobbyTestBase, yaml_for


class TestLogicTracker(LobbyTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.app.config["LOBBY_LOGIC_PATH"] = tempfile.mkdtemp(prefix="lobby-logic-test-")

    def ready_lobby(self, game: str = "Clique", **settings) -> str:
        lobby = self.create(settings=settings)
        self.join(lobby)
        self.add(self.player, lobby, yaml_for("Alice", game))
        self.add(self.host, lobby, yaml_for("Hosty1", "ChecksFinder"))
        for client in (self.player, self.host):
            self.act(client, "POST", f"/api/lobbies/{lobby}/ready", json={"ready": True})
        return lobby

    def lobby_id(self, key: str):
        return self.app.url_map.converters["suuid"](self.app.url_map).to_python(key)

    def queued(self, lobby: str):
        from WebHostLib.models import GameLobby, Generation
        with db_session:
            generation = Generation[GameLobby[self.lobby_id(lobby)].generation_id]
            return generation.id, pickle.loads(generation.options), json.loads(generation.meta)

    def test_generation_keeps_its_inputs(self) -> None:
        from WebHostLib.lobbies import logic
        lobby = self.ready_lobby()
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        generation_id, _, meta = self.queued(lobby)
        self.assertIsInstance(meta["seed"], int)
        with open(os.path.join(logic.folder(generation_id), "inputs.json")) as file:
            inputs = json.load(file)
        self.assertEqual((inputs["mode"], inputs["seed"]), ("rolled", meta["seed"]))
        self.assertTrue(os.path.exists(os.path.join(logic.folder(generation_id), "rolled_options.pickle")))
        snapshot = os.path.join(logic.base(), "code", inputs["code"])
        self.assertTrue(os.path.exists(os.path.join(snapshot, "Generate.py")))
        self.assertTrue(os.path.isdir(os.path.join(snapshot, "worlds", "clique")))
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/cancel")
        self.assertFalse(os.path.exists(logic.folder(generation_id)))

    def test_race_lobbies_keep_nothing(self) -> None:
        from WebHostLib.lobbies import logic
        lobby = self.ready_lobby(generator={"race": True})
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        generation_id, _, meta = self.queued(lobby)
        self.assertNotIn("seed", meta)
        self.assertFalse(os.path.exists(logic.folder(generation_id)))

    def test_tracker_for_a_generated_room(self) -> None:
        """Generates for real, then lets the tracker replay it in the local runner."""
        from Utils import restricted_dumps, restricted_loads
        from Generate import website_generation_args
        from Main import main as ERmain
        from WebHostLib.generate import upload_to_db
        from WebHostLib.lobbies import generation, logic
        from WebHostLib.models import GameLobby, Room
        self.app.config["LOBBY_RUNNER"] = "local"
        self.app.config["LOBBY_RUNNER_WORKDIR"] = tempfile.mkdtemp(prefix="lobby-logic-runs-")
        self.app.config["LOBBY_CHECKS_ENABLED"] = False
        lobby = self.ready_lobby(game="ChecksFinder")
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        generation_id, options, meta = self.queued(lobby)
        # What gen_game does, on this thread (the test database lives in this thread's connection)
        output = tempfile.mkdtemp(prefix="lobby-logic-seed-")
        ERmain(website_generation_args(options, meta, meta["seed"], output), meta["seed"],
               baked_server_options=meta["server_options"], baked_generator_options=meta["generator_options"])
        with self.app.test_request_context():
            upload_to_db(output, generation_id, self.host_id, False)
        with db_session:
            generation.poll_generations()
        with db_session:
            room = GameLobby[self.lobby_id(lobby)].room
            room_key = self.app.jinja_env.filters["suuid"](room.id)
            from MultiServer import Context
            locations = Context.decompress(room.seed.multidata)["locations"]
            first = min(locations[1])
            from NetUtils import NetworkItem
            item, receiver, flags = locations[1][first]
            cheat = next(iter(sorted(locations[2].values())))[0]  # one of Hosty1's own items, as if from !getitem
            received = {(0, slot, True): [] for slot in (1, 2)}
            received[(0, receiver, True)].append(NetworkItem(item, first, 1, flags))
            received[(0, 2, True)].append(NetworkItem(cheat, -1, 2, 0))
            room.multisave = restricted_dumps({"location_checks": {(0, 1): {first}}, "received_items": received})
            _, data, _ = logic.progress(room)
            self.assertIn([cheat, 2], data["received"])
            self.assertIn([item, receiver], data["received"])

        page = self.host.get(f"/room/{room_key}")
        self.assertIn(f"/room/{room_key}/logic", page.get_data(as_text=True))
        self.assertEqual(self.player.get(f"/room/{room_key}/logic").status_code, 404)
        self.assertEqual(self.player.get(f"/api/rooms/{room_key}/logic").status_code, 404)
        self.assertEqual(self.host.post(f"/api/rooms/{room_key}/logic").status_code, 400)

        used_code = []
        real_run = logic.runner.run

        def record(config, job):
            used_code.append(job.code_root)
            return real_run(config, job)
        logic.runner.run = record
        self.addCleanup(setattr, logic.runner, "run", real_run)
        status = self.host.get(f"/api/rooms/{room_key}/logic").get_json()
        self.assertTrue(status["working"])
        deadline = time.monotonic() + 600
        while status["working"] and time.monotonic() < deadline:
            time.sleep(1)
            status = self.host.get(f"/api/rooms/{room_key}/logic").get_json()
        self.assertIsNone(status["error"])
        self.assertFalse(status["stale"])
        by_name = {slot["name"]: slot for slot in status["slots"]}
        self.assertEqual(set(by_name), {"Alice", "Hosty1"})
        self.assertEqual(by_name["Alice"]["checked"], 1)
        self.assertTrue(by_name["Alice"]["in_logic"])
        self.assertTrue(by_name["Hosty1"]["in_logic"])
        self.assertEqual(len(by_name["Alice"]["in_logic"]) + len(by_name["Alice"]["out_of_logic"]),
                         by_name["Alice"]["total"] - 1)
        self.assertTrue(used_code and used_code[0] and used_code[0].startswith(logic.base()))
        self.assertEqual(self.host.get(f"/room/{room_key}/logic").status_code, 200)

        # Slow release: Alice's checks go out a batch at a time, as they come into her logic
        from WebHostLib.models import Command
        alice = by_name["Alice"]["slot"]
        release_url = f"/api/rooms/{room_key}/logic/slow-release"
        self.assertEqual(self.player.post(release_url, json={"slot": alice}, headers=HEADERS).status_code, 404)
        self.assertEqual(self.host.post(release_url, json={"slot": alice}).status_code, 400)  # no X-Lobby header
        self.assertEqual(self.host.post(release_url, json={"slot": alice, "every_minutes": 7},
                                        headers=HEADERS).status_code, 400)
        response = self.host.post(release_url, json={"slot": alice, "every_minutes": 0, "finish_on_goal": False},
                                  headers=HEADERS)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        released = {slot["name"]: slot for slot in response.get_json()["slots"]}["Alice"]["slow_release"]
        self.assertEqual((released["sent"], released["done"]), (0, False))

        def commands() -> list[str]:
            with db_session:
                return sorted(command.commandtext for command in Command.select())

        def wait_for_answer() -> dict:
            answer = self.host.get(f"/api/rooms/{room_key}/logic").get_json()
            deadline = time.monotonic() + 600
            while (answer["working"] or answer["stale"]) and time.monotonic() < deadline:
                time.sleep(1)
                answer = self.host.get(f"/api/rooms/{room_key}/logic").get_json()
            return answer

        logic.slow_release_tick(force=True)
        first_batch = commands()
        self.assertTrue(first_batch)
        self.assertTrue(all(text.startswith("/send_location Alice ") for text in first_batch))
        sent = {int(text.rsplit(" ", 1)[1]) for text in first_batch}
        self.assertEqual(len(sent), len(by_name["Alice"]["in_logic"]))
        logic.slow_release_tick(force=True)
        self.assertEqual(commands(), first_batch)  # nothing more while the room hasn't taken them

        # The room takes the commands and registers the checks; the tracker catches up, then the next batch goes out
        with db_session:
            for command in Command.select():
                command.delete()
            room = Room.select().first()
            save = restricted_loads(room.multisave)
            save["location_checks"][(0, alice)] = set(save["location_checks"].get((0, alice), set())) | sent
            room.multisave = restricted_dumps(save)
        logic.slow_release_tick(force=True)
        self.assertEqual(commands(), [])  # first the tracker works out the new state
        after = {slot["name"]: slot for slot in wait_for_answer()["slots"]}["Alice"]
        self.assertEqual(after["checked"], 1 + len(sent - {first}))
        logic.slow_release_tick(force=True)
        second_batch = {int(text.rsplit(" ", 1)[1]) for text in commands()}
        self.assertFalse(second_batch & sent)
        self.assertEqual(len(second_batch), len(after["in_logic"]))

        # With its goal in logic, the rest goes out at once if the host asked for that
        with db_session:
            for command in Command.select():
                command.delete()
        self.host.post(release_url, json={"slot": alice, "every_minutes": 0, "finish_on_goal": True}, headers=HEADERS)
        result_path = os.path.join(logic.folder(generation_id), logic.RESULT)
        stored = json.load(open(result_path))
        stored["answer"]["slots"][str(alice)]["goal"] = True
        json.dump(stored, open(result_path, "w"))
        logic.slow_release_tick(force=True)
        self.assertEqual(commands(), ["/release Alice"])
        status = self.host.get(f"/api/rooms/{room_key}/logic").get_json()
        self.assertTrue({slot["name"]: slot for slot in status["slots"]}["Alice"]["slow_release"]["done"])
        self.host.post(release_url, json={"slot": alice, "stop": True}, headers=HEADERS)
        self.assertFalse(os.path.exists(os.path.join(logic.folder(generation_id), logic.SLOW_RELEASE)))
        with db_session:
            for command in Command.select():
                command.delete()

        # Kept for as long as the seed exists, however old its rooms are
        with db_session:
            from datetime import timedelta
            from Utils import utcnow
            for each in Room.select():
                each.last_activity = utcnow() - timedelta(days=400)
        logic.clean_up()
        self.assertTrue(os.path.exists(logic.folder(generation_id)))
        with db_session:
            seed = Room.select().first().seed
            for each in seed.rooms:
                each.delete()
            for each in GameLobby.select():
                each.seed = None
            seed.delete()
        logic.clean_up()
        self.assertTrue(os.path.exists(logic.folder(generation_id)))  # a day's grace for generations still running
        two_days_ago = time.time() - 2 * 86400
        os.utime(logic.folder(generation_id), (two_days_ago, two_days_ago))
        logic.clean_up()
        self.assertFalse(os.path.exists(logic.folder(generation_id)))

    def test_generate_page_keeps_inputs(self) -> None:
        from WebHostLib.lobbies import logic
        from WebHostLib.models import Generation
        self.app.config["JOB_THRESHOLD"] = 0  # through the queue
        response = self.host.post("/generate", data={"file": (__import__("io").BytesIO(
            yaml_for("Solo").encode()), "solo.yaml")}, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302, response.get_data(as_text=True)[:500])
        with db_session:
            generation = max(Generation.select(), key=lambda g: json.loads(g.meta).get("seed", -1))
            meta = json.loads(generation.meta)
            inputs = json.load(open(os.path.join(logic.folder(generation.id), "inputs.json")))
        self.assertEqual(inputs["seed"], meta["seed"])
        self.assertEqual(inputs["mode"], "rolled")

    def test_unused_snapshots_and_worlds_are_removed(self) -> None:
        from WebHostLib.lobbies import logic
        old_code = os.path.join(logic.base(), "code", "old-1")
        stray_world = os.path.join(logic.base(), "worlds", "abc.apworld")
        os.makedirs(old_code)
        os.makedirs(os.path.dirname(stray_world))
        open(stray_world, "wb").close()
        logic.clean_up()
        self.assertFalse(os.path.exists(old_code))
        self.assertFalse(os.path.exists(stray_world))

    def test_mismatched_rebuild_is_reported(self) -> None:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "deploy", "lobby-runner"))
        try:
            import logic as replay
        finally:
            sys.path.pop(0)

        class World:
            seed_name = "1"
            worlds = {1: None}
            player_name = {1: "Alice"}

            @staticmethod
            def get_locations(player):
                return []

        answer = replay.reachable(World, {"seed_name": "2", "slots": {"1": {"locations": [5], "checked": []}},
                                          "received": []})
        self.assertFalse(answer["ok"])
        self.assertIn("the rebuilt seed is 1, the room's is 2", answer["error"])
        # Every slot differing makes the whole rebuild unusable; the report names one
        answer = replay.reachable(World, {"seed_name": "1", "slots": {"1": {"locations": [5], "checked": []}},
                                          "received": []})
        self.assertFalse(answer["ok"])
        self.assertIn("Alice: its locations differ", answer["error"])

    def test_replay_from_each_slots_options(self) -> None:
        """A game generated elsewhere can be replayed from each slot's final options instead of its YAML; a slot that
        doesn't rebuild the same world is reported on its own."""
        import Generate
        import Main
        from WebHostLib.lobbies import runner
        players = tempfile.mkdtemp(prefix="logic-options-yamls-")
        for name in ("Alpha", "Beta"):
            with open(os.path.join(players, f"{name}.yaml"), "w", encoding="utf-8") as file:
                file.write(f"name: {name}\ngame: ChecksFinder\nChecksFinder: {{}}\n")
        output = tempfile.mkdtemp(prefix="logic-options-out-")
        args, seed = Generate.main(Generate.mystery_argparse(
            ["--player_files_path", players, "--outputpath", output, "--seed", "4242"]))
        multiworld = Main.main(args, seed)
        slots = {}
        for player, world in multiworld.worlds.items():
            locations = sorted(location.address for location in multiworld.get_locations(player)
                               if location.address is not None)
            items = {str(location.address): [location.item.code, location.item.player]
                     for location in multiworld.get_locations(player) if location.address is not None}
            slots[str(player)] = {"locations": locations, "checked": [], "items": items}
        options = {str(player): {"name": multiworld.player_name[player], "game": world.game,
                                 "options": {key: getattr(world.options, key).value
                                             for key in world.options_dataclass.type_hints}}
                   for player, world in multiworld.worlds.items()}
        slots["2"]["locations"] = slots["2"]["locations"][:-1]  # as if Beta's options gave it a location more
        data = {"seed_name": multiworld.seed_name, "slots": slots, "received": [], "mode": "options", "seed": seed,
                "meta": {"plando_options": []}, "games": ["ChecksFinder"], "world_folders": ["checksfinder"]}
        config = {"LOBBY_RUNNER": "local", "LOBBY_CHECK_TIMEOUT": 600,
                  "LOBBY_RUNNER_WORKDIR": tempfile.mkdtemp(prefix="logic-options-runs-")}
        result = runner.run(config, runner.Run(yamls={}, kind="logic", extra_files={
            "logic_input.json": json.dumps(data).encode(), "slot_options.json": json.dumps(options, default=sorted).encode()}))
        self.assertTrue(result.ok, result.log[-3000:])
        answer = json.loads(result.archive)
        self.assertTrue(answer["ok"], answer)
        self.assertIn("in_logic", answer["slots"]["1"])
        self.assertTrue(answer["slots"]["1"]["in_logic"])
        self.assertIn("error", answer["slots"]["2"])

    def test_late_join_runs_the_tracker_first(self) -> None:
        """A late join in a room the tracker has never looked at runs it, to know which spots are reachable."""
        from Generate import website_generation_args
        from Main import main as ERmain
        from WebHostLib import latejoin
        from WebHostLib.generate import upload_to_db
        from WebHostLib.lobbies import generation, logic
        from WebHostLib.models import GameLobby
        self.app.config["LOBBY_RUNNER"] = "local"
        self.app.config["LOBBY_RUNNER_WORKDIR"] = tempfile.mkdtemp(prefix="lobby-logic-runs-")
        self.app.config["LOBBY_CHECKS_ENABLED"] = False
        lobby = self.ready_lobby(game="ChecksFinder")
        self.act(self.host, "POST", f"/api/lobbies/{lobby}/generate")
        generation_id, options, meta = self.queued(lobby)
        output = tempfile.mkdtemp(prefix="lobby-logic-seed-")
        ERmain(website_generation_args(options, meta, meta["seed"], output), meta["seed"],
               baked_server_options=meta["server_options"], baked_generator_options=meta["generator_options"])
        with self.app.test_request_context():
            upload_to_db(output, generation_id, self.host_id, False)
        with db_session:
            generation.poll_generations()
        with db_session:
            room = GameLobby[self.lobby_id(lobby)].room
            room_id = room.id
            self.assertFalse(os.path.exists(os.path.join(logic.folder(room.seed.id), logic.RESULT)))
        latejoin._write_state(room_id, {"state": latejoin.GENERATING, "name": "x", "game": "ChecksFinder"})
        latejoin._refresh_tracker(room_id)
        with db_session:
            open_spots, excluded, locked = latejoin.open_spots_of(GameLobby[self.lobby_id(lobby)].room)
        self.assertTrue(open_spots and all(open_spots.values()), open_spots)
        self.assertEqual(set(excluded), set(open_spots))  # known for every slot, even if empty
        self.assertEqual(set(locked), set(open_spots))
        self.assertIsNone(latejoin.read_state(room_id).get("step"))

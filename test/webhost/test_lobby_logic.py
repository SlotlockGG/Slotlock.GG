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
        from Utils import restricted_dumps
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
        self.assertIn("doesn't match", answer["error"])
        self.assertIn("Alice's locations differ", answer["error"])

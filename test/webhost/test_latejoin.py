import asyncio
import io
import json
import os
import random
import tempfile
import zipfile
from datetime import timedelta
from uuid import uuid4

from pony.orm import db_session

from Utils import utcnow

from .test_lobbies_api import HEADERS, LobbyTestBase, yaml_for


class TestLateJoin(LobbyTestBase):
    """Adds a player to a room that was generated for real, through the local lobby runner."""

    def setUp(self) -> None:
        super().setUp()
        self.app.config["LOBBY_LOGIC_PATH"] = tempfile.mkdtemp(prefix="latejoin-test-")
        self.app.config["LOBBY_RUNNER"] = "local"
        self.app.config["LOBBY_RUNNER_WORKDIR"] = tempfile.mkdtemp(prefix="latejoin-runs-")

    def make_room(self, games: dict[str, str]):
        from WebHostLib.lobbies import runner
        from WebHostLib.models import Room
        from WebHostLib.upload import upload_zip_to_db
        yamls = {f"{index}.yaml": yaml_for(name, game).encode() for index, (name, game) in enumerate(games.items())}
        result = runner.run(self.app.config, runner.Run(yamls=yamls, kind="generation", seed=77))
        self.assertTrue(result.ok, result.log[-3000:])
        with self.app.test_request_context(), db_session:
            with zipfile.ZipFile(io.BytesIO(result.archive)) as archive:
                seed = upload_zip_to_db(archive, owner=self.host_id)
            room = Room(seed=seed, owner=self.host_id, tracker=uuid4())
            room_id = room.id
        return room_id, self.app.jinja_env.filters["suuid"](room_id)

    def wait(self, room_id, room_key: str) -> dict:
        """What the maintenance loop does, on this thread (the test database lives in this thread's connection)."""
        from WebHostLib import latejoin
        if latejoin.read_state(room_id)["state"] == latejoin.QUEUED:
            latejoin._work(room_id)
        return self.host.get(f"/api/rooms/{room_key}/late-join").get_json()

    def send(self, client, room_key: str, content: str, headers=HEADERS):
        return client.post(f"/api/rooms/{room_key}/late-join", headers=headers,
                           data={"yaml": (io.BytesIO(content.encode()), "new.yaml")},
                           content_type="multipart/form-data")

    def test_pick_spots(self) -> None:
        from NetUtils import ClientStatus, Hint, NetworkSlot, SlotType
        from WebHostLib.latejoin import pick_spots
        multidata = {
            "slot_info": {1: NetworkSlot("A", "G", SlotType.player), 2: NetworkSlot("B", "G", SlotType.player),
                          3: NetworkSlot("C", "G", SlotType.player), 4: NetworkSlot("L", "G", SlotType.group)},
            "locations": {
                1: {10: (1, 2, 0), 11: (1, 2, 0), 12: (1, 2, 1), 13: (1, 1, 0), 14: (1, 4, 0), 15: (1, 3, 0)},
                2: {20: (1, 1, 0), 21: (1, 1, 2)},
                3: {30: (1, 1, 0)},
            },
            "precollected_hints": {1: set(), 2: set(), 3: set()},
        }
        save = {"location_checks": {(0, 1): {11}}, "client_game_state": {(0, 3): ClientStatus.CLIENT_GOAL},
                "hints": {(0, 2): {Hint(2, 1, 15, 1, False)}}}
        picked = pick_spots(multidata, save, random.Random(1), 100)
        # 11 checked, 13 own item, 14 for a group, 15 hinted, slot 3 finished. Progression (12) moves too.
        # Nothing known from the tracker: spots holding filler may be excluded ones (2), the others are closed (0)
        self.assertEqual({slot: sorted(spots) for slot, spots in picked.items()},
                         {1: [[10, 2], [12, 0]], 2: [[20, 2], [21, 0]]})
        self.assertEqual(sum(map(len, pick_spots(multidata, save, random.Random(1), 1).values())), 1)
        # a slot whose game clients get their own items from the server may hand over its own items too;
        # what the tracker knows: spots reachable now are open (1), excluded ones excluded
        save["game_items_handling"] = [[0, 1, 0b111], [0, 2, 0b101]]
        picked = pick_spots(multidata, save, random.Random(1), 100, {1: {13}}, {1: {12}})
        self.assertEqual(sorted(picked[1]), [[10, 0], [12, 2], [13, 1]])
        # only as much progression as fits into open spots and the newcomer's world, with room to spare
        many = {"slot_info": {1: NetworkSlot("A", "G", SlotType.player), 2: NetworkSlot("B", "G", SlotType.player)},
                "locations": {1: {location: (1, 2, 1) for location in range(100)},
                              2: {location: (1, 1, 0) for location in range(100, 200)}},
                "precollected_hints": {}}
        picked = pick_spots(many, {}, random.Random(1), 150, {1: set(range(30))}, {1: set(), 2: set()},
                            newcomer_size=60)
        self.assertTrue(20 <= len(picked[1]) <= 30 // 2 + 60 // 4, picked[1])  # half the open spots, a quarter of the world
        self.assertEqual(len(picked[2]), 100)  # the rest of the picks hold other items
        # the host may move every world's own items
        from WebHostLib.latejoin import movable_own
        self.assertEqual(movable_own(multidata, save, True), {1, 2, 3, 4})
        self.assertIn(21, [location for location, _ in pick_spots(multidata, save, random.Random(1), 100,
                                                                   movable_own=movable_own(multidata, save, True))[2]])
        # a spot its world filled on purpose (a goal item on the final boss) never moves, not even its own item;
        # without the tracker, no spot holding a slot's own progression moves
        goal = {**multidata, "locations": {**multidata["locations"], 1: {**multidata["locations"][1], 16: (9, 1, 1)}}}
        everyone = movable_own(goal, save, True)
        self.assertNotIn(16, [location for location, _ in pick_spots(goal, save, random.Random(1), 100,
                                                                     movable_own=everyone)[1]])
        tracked = pick_spots(goal, save, random.Random(1), 100, {1: {13, 16}}, {1: set()}, everyone, locked={1: {10}})
        self.assertEqual(sorted(location for location, _ in tracked[1]), [12, 13, 16])

    def test_why_nothing_can_be_swapped(self) -> None:
        from NetUtils import ClientStatus, NetworkSlot, SlotType
        from WebHostLib.latejoin import _some_names, nothing_to_swap
        room = {"slot_info": {1: NetworkSlot("Ann", "G", SlotType.player), 2: NetworkSlot("Bob", "G", SlotType.player)},
                "locations": {1: {10: (1, 1, 0)}, 2: {20: (1, 2, 0)}}, "precollected_hints": {}}
        self.assertIn("Have Ann or Bob connect", nothing_to_swap(room, {}, {}))
        # Ann's game hands out its own items, so connecting again won't help; Bob's isn't known yet
        save = {"game_items_handling": [[0, 1, 0b001]]}
        self.assertIn("Have Bob connect", nothing_to_swap(room, save, {}))
        save["game_items_handling"].append([0, 2, 0b101])
        self.assertIn("hand those out themselves (Ann or Bob)", nothing_to_swap(room, save, {}))
        # not even the host's choice would help
        save = {"location_checks": {(0, 1): {10}}, "client_game_state": {(0, 2): ClientStatus.CLIENT_GOAL}}
        self.assertIn("can be swapped anymore", nothing_to_swap(room, save, {}))
        self.assertIn("can be swapped anymore", nothing_to_swap(room, {}, {1: {10}, 2: {20}}))
        self.assertEqual(_some_names(["A"]), "A")
        self.assertEqual(_some_names(list("ABC")), "A, B or C")
        self.assertEqual(_some_names(list("ABCDE")), "A, B, C or someone else")

    def test_a_join_that_would_mix_nothing_is_stopped(self) -> None:
        """One player who never connected: nothing may move, so nobody is added until that changes."""
        import pickle
        from unittest.mock import patch
        from WebHostLib import latejoin
        from WebHostLib.lobbies import runner
        from WebHostLib.models import Room
        room_id, room_key = self.make_room({"Ann": "APQuest"})
        with db_session:
            before = Room[room_id].seed.multidata
        with patch.object(runner, "run", side_effect=AssertionError("generated for nothing")):
            self.assertEqual(self.send(self.host, room_key, yaml_for("Newt", "APQuest")).status_code, 200)
            status = self.wait(room_id, room_key)
        self.assertEqual(status["state"], "failed", status)
        self.assertIn("Have Ann connect", status["error"])
        self.assertTrue(status["available"])  # they can try again right away
        with db_session:
            self.assertEqual(Room[room_id].seed.multidata, before)
            self.assertEqual(len(Room[room_id].seed.slots), 1)
            # Ann connects, and her game gets its own items from the server
            Room[room_id].multisave = pickle.dumps({"game_items_handling": [(0, 1, 0b111)]})
        # the generator dropping every swap is no mix either
        with patch.object(latejoin, "kept_spots", side_effect=lambda archive, picked: {slot: [] for slot in picked}):
            self.assertEqual(self.send(self.host, room_key, yaml_for("Newt", "APQuest")).status_code, 200)
            status = self.wait(room_id, room_key)
        self.assertEqual(status["state"], "failed", status)
        self.assertIn("no way to mix", status["error"])
        self.assertEqual(self.send(self.host, room_key, yaml_for("Newt", "APQuest")).status_code, 200)
        status = self.wait(room_id, room_key)
        self.assertEqual(status["state"], "done", status)
        self.assertGreater(status["summary"]["handed_over"], 0)

    def test_progression_may_go_to_later_spheres(self) -> None:
        from NetUtils import NetworkSlot, SlotType
        from WebHostLib.latejoin import CLOSED, LATER, OPEN, PROVEN, pick_spots, proven_spheres
        room = {"slot_info": {1: NetworkSlot("A", "G", SlotType.player), 2: NetworkSlot("B", "G", SlotType.player)},
                "locations": {1: {10: (1, 2, 1), 11: (2, 2, 1)}, 2: {20: (1, 1, 1), 21: (2, 1, 2)}},
                "precollected_hints": {}, "spheres": [{1: {10}}, {2: {20}, 1: {11}}, {2: {21}}]}
        spheres = proven_spheres(room, 2)
        self.assertEqual(spheres, {(1, 10): 0, (2, 20): 1, (1, 11): 1})  # the last may be out of reach for good
        picked = pick_spots(room, {}, random.Random(1), 10, {1: {10}}, newcomer_size=1, spheres=spheres)
        self.assertEqual({(slot, *spot) for slot, spots in picked.items() for spot in spots},
                         {(1, 10, OPEN), (1, 11, LATER), (2, 20, LATER), (2, 21, CLOSED)})
        # someone joined before the spheres were kept up: they can't be trusted; since then, they can
        self.assertEqual(proven_spheres(room, 1), {})
        self.assertEqual(set(proven_spheres({**room, PROVEN: 1}, 1)), {(1, 10)})

    def test_checks_while_joining_lose_nothing(self) -> None:
        """Whatever players check while the newcomer is generated: nothing is lost or left waiting for itself."""
        from collections import Counter
        from NetUtils import NetworkSlot, SlotType
        from WebHostLib import latejoin
        count = 12
        info = {slot: NetworkSlot(name, "G", SlotType.player) for slot, name in ((1, "A"), (2, "B"))}
        for seed in range(150):
            rng = random.Random(seed)
            owners = {slot: [3 - slot] * count for slot in info}
            room = {"seed_name": "s", "slot_info": info, "connect_names": {}, "slot_data": {}, "precollected_items": {},
                    "precollected_hints": {}, "minimum_versions": {"server": (0, 6, 0), "clients": {}},
                    "locations": {slot: {slot * 100 + n: (slot * 1000 + n, owners[slot][n], rng.choice((0, 1, 1)))
                                         for n in range(count)} for slot in info},
                    "spheres": [{slot: {slot * 100 + n for n in range(count) if n // 3 == sphere} for slot in info}
                                for sphere in range(5) if sphere < 4]}
            spheres = latejoin.proven_spheres(room, 2)
            # in a game under way, spots of later spheres are often reachable already
            reachable = {slot: {slot * 100 + n for n in range(count) if seed % 2 and rng.random() < 0.4} for slot in info}
            picked = latejoin.pick_spots(room, {}, rng, 100, reachable, {1: set(), 2: set()}, {1, 2}, spheres=spheres)
            sphere_of = {(slot, latejoin.SPOT_BASE + index): spheres.get((slot, location))
                         for slot, spots in picked.items() for index, (location, _) in enumerate(spots)}
            stage = {(slot, latejoin.SPOT_BASE + index): 0 if kind == latejoin.OPEN else spheres.get((slot, location))
                     for slot, spots in picked.items() for index, (location, kind) in enumerate(spots)}
            # a stand-in generation: items swapped around with the newcomer's as its rules allow
            places = [*stage, *((3, 300 + n) for n in range(count))]
            contents = {(slot, latejoin.SPOT_BASE + index):
                        (latejoin.GIFT_BASE + index, slot, room["locations"][slot][location][2])
                        for slot, spots in picked.items() for index, (location, _) in enumerate(spots)}
            source = {contents[where][:2]: sphere_of[where] for where in contents}
            contents.update({(3, 300 + n): (3000 + n, 3, int(n < 6)) for n in range(count)})

            def spheres_of(contents):
                left, found, result = dict(contents), set(), []
                while left:
                    def is_open(where):
                        if where[0] == 3:  # the newcomer's n-th location needs their first n // 4 * 2 items
                            return {(3000 + n, 3) for n in range((where[1] - 300) // 4 * 2)} <= found
                        needed = {gift for gift, sphere in source.items() if sphere is not None and
                                  flags_of[gift] & 1 and sphere < (4 if stage[where] is None else stage[where])}
                        return needed <= found
                    now = [where for where in left if is_open(where)]
                    if not now:
                        return None
                    found |= {left.pop(where)[:2] for where in now}
                    result.append({slot: {a for s, a in now if s == slot} for slot in {s for s, _ in now}})
                return result
            flags_of = {content[:2]: content[2] for content in contents.values()}
            for _ in range(150):
                a, b = rng.sample(places, 2)
                swapped = {**contents, a: contents[b], b: contents[a]}
                if all(not swapped[w][2] & 1 or w[0] == 3 or stage[w] is not None for w in (a, b)) \
                        and spheres_of(swapped):
                    contents = swapped
            join = {"seed_name": "s", "slot_info": {**info, 3: NetworkSlot("N", "H", SlotType.player)},
                    "connect_names": {"A": (0, 1), "B": (0, 2), "N": (0, 3), "rom of N": (0, 3), "rom of A": (0, 1)},
                    "slot_data": {3: {}}, "precollected_items": {}, "precollected_hints": {},
                    "minimum_versions": {"server": (0, 6, 0), "clients": {3: (0, 6, 0)}},
                    "spheres": spheres_of(contents), "locations": {1: {}, 2: {}, 3: {}}}
            for (slot, address), content in contents.items():
                join["locations"][slot][address] = content
            depth = rng.randrange(3)  # reachable checks: the first spheres, and some of the next
            checked = {slot: {location for (s, location), sphere in spheres.items()
                              if s == slot and (sphere < depth or (sphere == depth and rng.random() < 0.5)
                                                or (location in reachable[slot] and rng.random() < 0.3))}
                       for slot in info}
            merged, _, _ = latejoin.merge(room, join, picked, checked, {1, 2}, 2)
            self.assertEqual(merged["connect_names"], {"N": (0, 3), "rom of N": (0, 3)})  # the room has no others here
            before = Counter(item for spots in room["locations"].values() for item in spots.values())
            after = Counter(item for spots in merged["locations"].values() for item in spots.values())
            self.assertFalse(before - after, seed)
            mine = {item[0] for spots in merged["locations"].values() for item in spots.values() if item[1] == 3}
            self.assertEqual(mine | set(merged["precollected_items"][3]), {3000 + n for n in range(count)}, seed)
            for slot, locations in checked.items():
                for location in locations:
                    self.assertEqual(merged["locations"][slot][location], room["locations"][slot][location])

    def test_the_room_remembers_what_game_clients_ask_for(self) -> None:
        from types import SimpleNamespace
        from MultiServer import Context
        from WebHostLib.latejoin import own_items_from_server
        ctx = Context("", 0, "", "", 1, 40, True, "enabled", "enabled", "default", "auto", "enabled", 0, 0)
        ctx.save = lambda *args, **kwargs: True

        def client(slot, value, tracker=False):
            return SimpleNamespace(team=0, slot=slot, items_handling=value, no_locations=tracker)
        ctx.note_items_handling(client(1, 0b111))
        ctx.note_items_handling(client(2, 0b111))
        ctx.note_items_handling(client(2, 0b001))  # another client of the same slot keeps its own items
        ctx.note_items_handling(client(3, 0b000, tracker=True))  # trackers don't count
        self.assertEqual(ctx.game_items_handling, {(0, 1): 0b111, (0, 2): 0b001})
        saved = [list(entry) for entry in [[0, 1, 0b111], [0, 2, 0b001]]]
        self.assertEqual(own_items_from_server({"game_items_handling": saved}), {1})

    def send_all(self, room_key: str, yamls: dict[str, str], worlds: dict[str, bytes]):
        return self.host.post(f"/api/rooms/{room_key}/late-join", headers=HEADERS, content_type="multipart/form-data",
                              data={"yaml": [(io.BytesIO(text.encode()), name) for name, text in yamls.items()],
                                    "apworld": [(io.BytesIO(data), name) for name, data in worlds.items()]})

    @staticmethod
    def apworld_of(module: str) -> bytes:
        """A bundled world as an uploaded APWorld."""
        from Utils import local_path
        root, output = local_path("worlds"), io.BytesIO()
        with zipfile.ZipFile(output, "w") as archive:
            for path, folders, names in os.walk(os.path.join(root, module)):
                folders[:] = [name for name in folders if name not in ("__pycache__", "test", "docs")]
                for name in names:
                    full = os.path.join(path, name)
                    archive.write(full, os.path.relpath(full, root).replace(os.sep, "/"))
        return output.getvalue()

    def test_several_players_at_once(self) -> None:
        """They join one after another, each with their own APWorld, and one that fails doesn't stop the rest."""
        import hashlib
        import pickle
        from types import SimpleNamespace
        from unittest.mock import patch
        from MultiServer import Context
        from WebHostLib import latejoin
        from WebHostLib.lobbies import logic, runner
        from WebHostLib.models import Room
        room_id, room_key = self.make_room({"Ann": "Risk of Rain 2", "Bob": "Risk of Rain 2"})
        with db_session:
            Room[room_id].multisave = pickle.dumps({"game_items_handling": [(0, 1, 0b111), (0, 2, 0b111)]})
        quest, finder = self.apworld_of("apquest"), self.apworld_of("checksfinder")

        # every problem is told at once, and nobody is queued
        error = self.send_all(room_key, {"a.yaml": yaml_for("ann", "APQuest"), "b.yaml": yaml_for("New", "Nope"),
                                         "c.yaml": yaml_for("Newt", "APQuest"), "d.yaml": yaml_for("newt", "APQuest")},
                              {}).get_json()["error"]
        self.assertIn("a.yaml: Someone in the room is already called ann", error)
        self.assertIn("b.yaml: The site doesn't have Nope", error)
        self.assertIn("d.yaml: More than one of the new players is called newt", error)
        self.assertNotIn("c.yaml", error)
        error = self.send_all(room_key, {"a.yaml": yaml_for("Newt", "APQuest")},
                              {"q.apworld": quest, "q2.apworld": quest, "f.apworld": finder}).get_json()["error"]
        self.assertIn("q.apworld and q2.apworld are both for APQuest", error)
        self.assertIn("f.apworld is for ChecksFinder, which none of the YAMLs play", error)
        many = {f"{index}.yaml": yaml_for(f"P{index}", "APQuest") for index in range(latejoin.MAX_PLAYERS + 1)}
        self.assertIn("At most", self.send_all(room_key, many, {}).get_json()["error"])
        self.assertIsNone(latejoin.read_state(room_id))

        both = yaml_for("Newt", "APQuest") + "---\n" + yaml_for("Broken", "APQuest")  # one file can hold several
        response = self.send_all(room_key, {"two.yaml": both, "zoe.yaml": yaml_for("Zoe", "ChecksFinder")},
                                 {"apquest.apworld": quest, "checksfinder.apworld": finder})
        status = response.get_json()
        self.assertEqual(response.status_code, 200, status)
        self.assertEqual((status["name"], [player["name"] for player in status["waiting"]]),
                         ("Newt", ["Broken", "Zoe"]))
        self.assertIn("Newt and 2 more are still being added",
                      self.send(self.host, room_key, yaml_for("Other", "APQuest")).get_json()["error"])

        class Inline:  # the test database lives in this thread's connection
            def __init__(self, target, args, **_) -> None:
                self.start = lambda: target(*args)

        def run(config, job):
            if b"Broken" in job.yamls["99999-player.yaml"]:
                return runner.Result(False, None, "It broke")
            return real_run(config, job)
        real_run = runner.run
        seen = []
        with patch.object(latejoin, "threading", SimpleNamespace(Thread=Inline)), \
                patch.object(runner, "run", side_effect=run):
            for _ in range(6):
                latejoin.tick()
                status = self.host.get(f"/api/rooms/{room_key}/late-join").get_json()
                seen.append((status["name"], status["busy"]))
        self.assertEqual(seen[:3], [("Newt", True), ("Broken", True), ("Zoe", False)], status)
        self.assertEqual(seen[3:], [("Zoe", False)] * 3)
        self.assertEqual([(player["name"], player["state"], player["slot"]) for player in status["results"]],
                         [("Newt", "done", 3), ("Broken", "failed", None)], status)
        self.assertEqual((status["state"], status["slot"], status["waiting"]), ("done", 4, []), status)
        with db_session:
            room = Room[room_id]
            data, seed_id = Context.decompress(room.seed.multidata), room.seed.id
            self.assertEqual(len(room.seed.slots), 4)
        self.assertEqual({info.name: info.game for info in data["slot_info"].values()},
                         {"Ann": "Risk of Rain 2", "Bob": "Risk of Rain 2", "Newt": "APQuest", "Zoe": "ChecksFinder"})

        # the logic tracker's copies of both APWorlds are whole
        for slot, content in ((3, quest), (4, finder)):
            with open(os.path.join(logic.join_folder(seed_id, slot), logic.INPUTS), encoding="utf-8") as file:
                (_, sha256), = json.load(file)["worlds"]
            self.assertEqual(sha256, hashlib.sha256(content).hexdigest())
            with open(logic._world_path(sha256), "rb") as file:
                self.assertEqual(file.read(), content)

        self.act(self.host, "POST", f"/api/rooms/{room_key}/late-join/dismiss")
        status = self.host.get(f"/api/rooms/{room_key}/late-join").get_json()
        self.assertEqual((status["state"], status["results"]), (None, []))

    def test_a_big_room_gets_progression_in_later_spheres(self) -> None:
        """With many players every round of the fill used to hold back an early gift, which closed all later spots."""
        import subprocess
        import sys
        import yaml
        from MultiServer import Context
        from WebHostLib import latejoin
        work = tempfile.mkdtemp(prefix="latejoin-spheres-")
        os.makedirs(os.path.join(work, "Players"))
        # Half of the spots are open now and hold progression (more than the newcomer has), half are in the next sphere
        players, spots = 6, 80
        kinds = [latejoin.OPEN] * (spots // 2) + [latejoin.LATER] * (spots // 2)
        for slot in range(1, players + 1):
            options = {"exchange_spots": spots, "spot_kinds": kinds, "own_items_from_server": True,
                       "spot_spheres": [int(kind == latejoin.LATER) for kind in kinds],
                       "gift_owners": [slot] * spots, "gift_flags": [int(kind == latejoin.OPEN) for kind in kinds]}
            with open(os.path.join(work, "Players", f"{slot:05d}.yaml"), "w", encoding="utf-8") as file:
                yaml.safe_dump({"name": f"P{slot}", "game": latejoin.GAME, latejoin.GAME: options}, file)
        with open(os.path.join(work, "Players", "99999-player.yaml"), "w", encoding="utf-8") as file:
            file.write(yaml_for("Newt", "Risk of Rain 2"))
        with open(os.path.join(work, "latejoin_input.json"), "w", encoding="utf-8") as file:
            json.dump({"seed_name": "1", "games": [latejoin.GAME, "Risk of Rain 2"]}, file)
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        run = subprocess.run([sys.executable, os.path.join(root, "deploy", "lobby-runner", "latejoin.py"),
                              "--work", work, "--seed", "1"], capture_output=True, text=True, cwd=root,
                             env={**os.environ, "SKIP_REQUIREMENTS_UPDATE": "true"})
        self.assertEqual(run.returncode, 0, run.stderr[-3000:])
        with zipfile.ZipFile(os.path.join(work, "output", "AP_1.zip")) as archive:
            data, = [archive.read(name) for name in archive.namelist() if name.endswith(".archipelago")]
        later = [owner for slot, found in Context.decompress(data)["locations"].items() if slot <= players
                 for address, (_, owner, flags) in found.items()
                 if flags & 0b001 and kinds[address - latejoin.SPOT_BASE] == latejoin.LATER]
        self.assertIn(players + 1, later)

    def test_a_rom_game_can_connect(self) -> None:
        """ROM games connect with a name stored in the ROM instead of the slot's, which the room has to know."""
        import base64
        import pickle
        from MultiServer import Context
        from WebHostLib import latejoin
        from WebHostLib.models import Room
        room_id, room_key = self.make_room({"Ann": "Risk of Rain 2", "Bob": "Risk of Rain 2"})
        with db_session:
            Room[room_id].multisave = pickle.dumps({"game_items_handling": [(0, 1, 0b111), (0, 2, 0b111)]})
        self.assertEqual(self.send(self.host, room_key, yaml_for("Kong", "Donkey Kong Toluca")).status_code, 200)
        status = self.wait(room_id, room_key)
        self.assertEqual(status["state"], "done", status)
        with db_session:
            seed = Room[room_id].seed
            names = Context.decompress(seed.multidata)["connect_names"]
            patch, = [slot.data for slot in seed.slots if slot.player_id == 3]
        self.assertEqual({name: slot for name, slot in names.items() if slot[1] != 3}, {"Ann": (0, 1), "Bob": (0, 2)})
        rom_name, = [name for name, slot in names.items() if tuple(slot) == (0, 3) and name != "Kong"]
        self.assertIn("Kong", names)
        with zipfile.ZipFile(io.BytesIO(patch)) as archive:
            self.assertTrue(any(base64.b64decode(rom_name) in archive.read(name) for name in archive.namelist()))

    def test_kept_apworlds_stay_whole(self) -> None:
        """Changing the given file later doesn't change the kept copy, and giving it again repairs a damaged one."""
        import hashlib
        from WebHostLib.lobbies import logic
        given = os.path.join(tempfile.mkdtemp(prefix="latejoin-world-"), "world.apworld")
        kept = logic._world_path(hashlib.sha256(b"first").hexdigest())

        def store() -> None:
            with open(given, "wb") as file:
                file.write(b"first")
            logic.save_join_inputs(uuid4(), 3, name="Newt", game="Game", seed=1, seed_name="s", meta={}, yamls={},
                                   world_files=[("game", given)], replaced_games=set())

        def content() -> bytes:
            with open(kept, "rb") as file:
                return file.read()
        store()
        with open(given, "wb") as file:
            file.write(b"second")
        self.assertEqual(content(), b"first")
        with open(kept, "wb") as file:
            file.write(b"damaged")
        store()
        self.assertEqual(content(), b"first")

    def test_adding_a_player(self) -> None:
        from MultiServer import Context
        from WebHostLib import latejoin
        from WebHostLib.models import Room
        room_id, room_key = self.make_room({"Ann": "Risk of Rain 2", "Bob": "Risk of Rain 2", "Cat": "APQuest"})
        with db_session:
            before_blob = Room[room_id].seed.multidata
            before = Context.decompress(before_blob)

        self.assertEqual(self.player.get(f"/api/rooms/{room_key}/late-join").status_code, 404)
        self.assertEqual(self.send(self.player, room_key, yaml_for("Newt", "Risk of Rain 2")).status_code, 404)
        self.assertEqual(self.send(self.host, room_key, yaml_for("Newt", "Risk of Rain 2"), headers={}).status_code,
                         400)
        self.assertIn("already called", self.send(self.host, room_key, yaml_for("ann", "APQuest")).get_json()["error"])
        many = yaml_for("Newt", "APQuest") + "quantity: 2\n"
        self.assertIn("quantity", self.send(self.host, room_key, many).get_json()["error"])
        self.assertIn("doesn't have", self.send(self.host, room_key, yaml_for("Newt", "Nope")).get_json()["error"])
        self.assertIn("can't be added", self.send(self.host, room_key, yaml_for("Newt", latejoin.GAME)).get_json()["error"])
        world = io.BytesIO()
        with zipfile.ZipFile(world, "w") as archive:
            archive.writestr("other_game/__init__.py", "")
            archive.writestr("other_game/archipelago.json", json.dumps({"game": "Other Game"}))
        answer = self.host.post(f"/api/rooms/{room_key}/late-join", headers=HEADERS, content_type="multipart/form-data",
                                data={"yaml": (io.BytesIO(yaml_for("Newt", "Nope").encode()), "new.yaml"),
                                      "apworld": (io.BytesIO(world.getvalue()), "other_game.apworld")}).get_json()
        self.assertIn("doesn't have Nope", answer["error"])
        self.assertIsNone(latejoin.read_state(room_id))  # nobody was queued
        page = self.host.get(f"/room/{room_key}").get_data(as_text=True)
        self.assertIn("Add players to this game", page)
        self.assertNotIn("Add players to this game", self.player.get(f"/room/{room_key}").get_data(as_text=True))

        response = self.send(self.host, room_key, yaml_for("Newt", "Risk of Rain 2"))
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertIn("still being added", self.send(self.host, room_key, yaml_for("Other", "APQuest")).get_json()["error"])
        with db_session:  # as if the room is being played
            Room[room_id].last_port = 38281
            Room[room_id].last_activity = utcnow()
        status = self.wait(room_id, room_key)
        self.assertEqual(status["state"], "joining", status)  # the running room takes them in itself
        with db_session:
            self.assertEqual([c.commandtext for c in Room[room_id].commands],
                             [f"/latejoin {latejoin.base()}"])
            self.assertEqual(Room[room_id].seed.multidata, before_blob)
            for command in Room[room_id].commands:
                command.delete()

        import logging
        from apmw.webhost.customserver.gamespackagecache import DBGamesPackageCache
        from WebHostLib.customserver import DBCommandProcessor, WebHostContext, get_static_server_data
        static = get_static_server_data()
        sent = []

        def context() -> WebHostContext:
            return WebHostContext(dict(static), DBGamesPackageCache(static["games_package"]), logging.getLogger("test"))

        async def live() -> None:
            ctx = context()
            ctx.load(room_id)
            ctx.location_checks[0, 1] = set(sorted(before["locations"][1])[:2])  # checks the site hasn't seen
            ctx.broadcast_all = sent.append
            DBCommandProcessor(ctx)(f"/latejoin {latejoin.base()}")
            self.assertEqual(ctx.player_names[0, 4], "Newt")
            self.assertEqual(ctx.connect_names["Newt"], (0, 4))
            self.assertIn("Risk of Rain 2", ctx.played_games)
            self.assertTrue(ctx.locations[4])
            for location in ctx.locations[4]:
                ctx.get_sphere(4, location)
            for location in ctx.location_checks[0, 1]:  # checked meanwhile: kept what they had
                self.assertEqual(tuple(ctx.locations[1][location]), tuple(before["locations"][1][location]))
            self.assertTrue(ctx.item_names["Risk of Rain 2"])
        asyncio.run(live())
        self.assertIn("joined the game", str(sent))
        status = self.host.get(f"/api/rooms/{room_key}/late-join").get_json()
        self.assertEqual(status["state"], "done", status)
        self.assertEqual(status["slot"], 4)
        self.assertGreater(status["summary"]["handed_over"], 0)

        with db_session:
            room = Room[room_id]
            after = Context.decompress(room.seed.multidata)
            slots = sorted((slot.player_id, slot.player_name, slot.game) for slot in room.seed.slots)
        self.assertEqual(slots[-1], (4, "Newt", "Risk of Rain 2"))
        self.assertEqual(len(slots), 4)  # the stand-ins are gone
        self.assertEqual(after["seed_name"], before["seed_name"])
        self.assertEqual(after["connect_names"]["Newt"], (0, 4))
        self.assertNotIn(latejoin.GAME, after["world_versions"])
        self.assertTrue(after[latejoin.PROVEN])  # the next one can go by the spheres again
        self.assertGreater(status["summary"]["progression_out"], 0)
        for slot, locations in before["locations"].items():
            self.assertEqual(set(after["locations"][slot]), set(locations))
        self.assertTrue(any(4 in sphere for sphere in after.get("spheres", [{4: 1}])))
        self.assertTrue(os.path.exists(os.path.join(latejoin.folder(room_id), "original.archipelago")))

        # the logic tracker covers the newcomer, by replaying their join's generation (the room's own isn't kept here)
        from WebHostLib.lobbies import logic
        with db_session:
            room = Room[room_id]
            self.assertTrue(logic.available(room))
            _, data, fingerprint = logic.progress(room)
            seed_id = room.seed.id
        logic._run(self.app.config, seed_id, data, fingerprint)
        with open(os.path.join(logic.folder(seed_id), logic.RESULT), encoding="utf-8") as file:
            found = json.load(file)["answer"]["slots"]["4"]
        self.assertNotIn("error", found)
        self.assertTrue(found["in_logic_ids"])
        self.assertTrue(set(found["in_logic_ids"]) <= set(after["locations"][4]))
        cached = os.path.getmtime(os.path.join(logic.join_folder(seed_id, 4), logic.RESULT))
        logic._run(self.app.config, seed_id, data, fingerprint)  # nothing changed for them: no replay
        self.assertEqual(os.path.getmtime(os.path.join(logic.join_folder(seed_id, 4), logic.RESULT)), cached)
        with db_session:
            open_spots, _, locked = latejoin.open_spots_of(Room[room_id])
        self.assertEqual(open_spots[4], set(found["in_logic_ids"]) - set(found["excluded_ids"]))
        self.assertEqual(locked[4], set(found["locked_ids"]))

        # the room server takes it, with a save from before (which doesn't know the new name yet)
        with db_session:
            after_blob = Room[room_id].seed.multidata

        async def load() -> None:
            old = context()
            old._load(Context.decompress(before_blob), True)
            old_save = old.get_save()
            ctx = context()
            with db_session:
                ctx._load(Context.decompress(after_blob), True)
            self.assertEqual(ctx.player_names[0, 4], "Newt")
            ctx.set_save(ctx.allow_joined_players(old_save))
            stranger = {**old_save, "connect_names": {**old_save["connect_names"], "Zed": (0, 9)}}
            self.assertIn("Zed", ctx.allow_joined_players(stranger)["connect_names"])  # not a save of this game
            with self.assertRaises(Exception):
                ctx.set_save(stranger)
        asyncio.run(load())

        # a room that doesn't take the next one in is restarted with them instead
        self.act(self.host, "POST", f"/api/rooms/{room_key}/late-join/dismiss")
        self.assertEqual(self.send(self.host, room_key, yaml_for("Zoe", "APQuest")).status_code, 200)
        with db_session:
            Room[room_id].last_activity = utcnow()
        self.assertEqual(self.wait(room_id, room_key)["state"], "joining")
        latejoin._update(room_id, join_requested=(utcnow() - timedelta(minutes=5)).isoformat())
        latejoin.tick()
        self.assertEqual(latejoin.read_state(room_id)["state"], "stopping")
        with db_session:
            self.assertEqual([c.commandtext for c in Room[room_id].commands], ["/exit"])
            room = Room[room_id]
            room.last_activity = utcnow() - timedelta(minutes=1, seconds=room.timeout)
            for command in room.commands:
                command.delete()
        latejoin.tick()  # merges while it's down
        self.assertEqual(latejoin.read_state(room_id)["state"], "restarting")
        latejoin.tick()  # starts it again
        status = self.host.get(f"/api/rooms/{room_key}/late-join").get_json()
        self.assertEqual((status["state"], status["slot"]), ("done", 5), status)
        with db_session:
            self.assertGreater(Room[room_id].last_activity, utcnow() - timedelta(seconds=30))
            self.assertEqual(Context.decompress(Room[room_id].seed.multidata)["connect_names"]["Zoe"], (0, 5))
            self.assertEqual(len(Room[room_id].seed.slots), 5)

        self.act(self.host, "POST", f"/api/rooms/{room_key}/late-join/dismiss")
        self.assertIsNone(self.host.get(f"/api/rooms/{room_key}/late-join").get_json()["state"])

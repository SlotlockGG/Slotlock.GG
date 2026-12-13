import pickle
import zlib
from uuid import uuid4

from pony.orm import db_session

from NetUtils import NetworkItem, NetworkSlot, SlotType

from . import TestBase

ALICE, BOB, SLOTLOCK = 1, 2, 3


def multidata() -> bytes:
    data = {
        "slot_info": {ALICE: NetworkSlot("Alice", "Clique", SlotType.player),
                      BOB: NetworkSlot("Bob", "Clique", SlotType.player),
                      SLOTLOCK: NetworkSlot("SlotLock", "SlotLock", SlotType.player)},
        "slot_data": {ALICE: {}, BOB: {}, SLOTLOCK: {"locked_slots": ["Alice", "Bob"]}},
        "precollected_items": {},
        "world_versions": {},
    }
    return bytes([3]) + zlib.compress(pickle.dumps(data))


class TestRoomHostControls(TestBase):
    def setUp(self) -> None:
        super().setUp()
        from WebHostLib.models import Room, Seed, Slot
        self.host = uuid4()
        with db_session:
            seed = Seed(multidata=multidata(), owner=self.host)
            for player_id, name, game in ((ALICE, "Alice", "Clique"), (BOB, "Bob", "Clique"),
                                          (SLOTLOCK, "SlotLock", "SlotLock")):
                Slot(player_id=player_id, player_name=name, game=game, seed=seed)
            # Alice is unlocked, Bob's DeathLink is off
            save = {"received_items": {(0, SLOTLOCK, True): [NetworkItem(ALICE + 1001, 5, BOB)]},
                    "deathlink_banned": [(0, BOB)]}
            room = Room(seed=seed, owner=self.host, tracker=uuid4(), last_port=38281,
                        multisave=pickle.dumps(save))
            self.room_id = room.id
        from WebHostLib import to_url
        self.room_url = to_url(self.room_id)

    def as_session(self, session_id):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["_id"] = session_id
        return client

    def page(self, session_id) -> str:
        return self.as_session(session_id).get(f"/room/{self.room_url}?update",
                                               headers={"User-Agent": "Mozilla"}).get_data(as_text=True)

    def test_host_sees_the_controls(self) -> None:
        html = self.page(self.host)
        self.assertIn("download the .archipelago file", html)
        self.assertIn("pasta-ap.ch", html)
        self.assertEqual(html.count("Unlock Slot</button>"), 1)  # Bob; Alice is already unlocked
        self.assertEqual(html.count('class="slot-unlocked">Unlocked</span>'), 1)  # Alice
        self.assertEqual(html.count('class="slot-locked">Locked</span>'), 1)  # Bob
        self.assertIn("/unlock_slot", html)
        self.assertEqual(html.count("Ban from DeathLink</button>"), 1)  # Alice; not the SlotLock slot
        self.assertEqual(html.count("Allow DeathLink</button>"), 1)  # Bob

    def test_others_do_not(self) -> None:
        html = self.page(uuid4())
        self.assertNotIn(".archipelago file", html)
        self.assertNotIn("Unlock Slot", html)
        self.assertNotIn("DeathLink</button>", html)
        self.assertIn("pasta-ap.ch", html)

    def test_everyone_sees_which_slots_are_unlocked(self) -> None:
        html = self.page(uuid4())
        self.assertIn("<th>SlotLock</th>", html)
        self.assertEqual(html.count('class="slot-unlocked">Unlocked</span>'), 1)  # Alice
        self.assertEqual(html.count('class="slot-locked">Locked</span>'), 1)  # Bob

    def test_no_slotlock_column_without_slotlock(self) -> None:
        from WebHostLib.models import Room, Seed, Slot
        data = {"slot_info": {ALICE: NetworkSlot("Alice", "Clique", SlotType.player)},
                "slot_data": {ALICE: {}}, "precollected_items": {}, "world_versions": {}}
        with db_session:
            seed = Seed(multidata=bytes([3]) + zlib.compress(pickle.dumps(data)), owner=self.host)
            Slot(player_id=ALICE, player_name="Alice", game="Clique", seed=seed)
            room = Room(seed=seed, owner=self.host, tracker=uuid4(), last_port=38282)
            room_id = room.id
        from WebHostLib import to_url
        html = self.as_session(uuid4()).get(f"/room/{to_url(room_id)}?update",
                                            headers={"User-Agent": "Mozilla"}).get_data(as_text=True)
        self.assertIn("Alice", html)
        self.assertNotIn("<th>SlotLock</th>", html)

    def test_only_the_host_downloads_the_archipelago_file(self) -> None:
        response = self.as_session(self.host).get(f"/room/{self.room_url}/archipelago")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, multidata())
        self.assertIn(".archipelago", response.headers["Content-Disposition"])
        self.assertEqual(self.as_session(uuid4()).get(f"/room/{self.room_url}/archipelago").status_code, 403)

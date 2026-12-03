import types
import unittest
import urllib.parse
from uuid import uuid4

from flask import render_template_string

from . import TestBase

SLOT_TABLE = "{% import 'macros.html' as macros %}{{ macros.list_patches_room(room, {}, is_owner) }}"


def fake_room(name: str = "Player One"):
    slot = types.SimpleNamespace(player_id=1, player_name=name, game="Clique", data=None, id=uuid4())
    seed = types.SimpleNamespace(slots=[slot])
    return types.SimpleNamespace(id=uuid4(), seed=seed, last_port=38281, tracker=uuid4())


class TestRoomSlotTable(TestBase):
    def render(self, is_owner: bool, name: str = "Player One") -> str:
        with self.app.test_request_context():
            return render_template_string(SLOT_TABLE, room=fake_room(name), is_owner=is_owner)

    def test_connect_link_has_no_password(self) -> None:
        html = self.render(False, "Who & Me")
        self.assertNotIn(":None@", html)
        self.assertIn("sllk://Who%20%26%20Me@", html)

    def test_only_the_host_sees_reset_password(self) -> None:
        self.assertIn("Reset Password", self.render(True))
        self.assertIn('data-player="Player One"', self.render(True))
        self.assertNotIn("Reset Password", self.render(False))


class TestConnectLinkPassword(unittest.TestCase):
    def test_none_is_no_password(self) -> None:
        from CommonClient import url_password
        self.assertIsNone(url_password(urllib.parse.urlparse("sllk://Name:None@host:1234")))
        self.assertIsNone(url_password(urllib.parse.urlparse("sllk://Name@host:1234")))
        self.assertEqual(url_password(urllib.parse.urlparse("sllk://Name:se%20cret@host:1234")), "se cret")

    def test_url_arg_ignores_none(self) -> None:
        import argparse
        from CommonClient import handle_url_arg
        args = handle_url_arg(argparse.Namespace(url="sllk://Name:None@host:1234", connect=None, password=None))
        self.assertEqual(args.name, "Name")
        self.assertIsNone(args.password)

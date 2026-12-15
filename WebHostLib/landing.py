from datetime import timedelta

from flask import render_template
from pony.orm import count

from Utils import utcnow
from WebHostLib import app, cache
from .lobbies.service import ACTIVE as ACTIVE_LOBBY_STATES
from .models import GameLobby, Room, Seed


@app.route('/', methods=['GET', 'POST'])
@cache.cached(timeout=300)  # cache has to appear under app route for caching to work
def landing():
    rooms = count(room for room in Room if room.creation_time >= utcnow() - timedelta(days=7))
    seeds = count(seed for seed in Seed if seed.creation_time >= utcnow() - timedelta(days=7))
    lobbies = count(lobby for lobby in GameLobby if lobby.listed and lobby.state in ACTIVE_LOBBY_STATES)
    from .misc import get_visible_worlds
    return render_template("landing.html", rooms=rooms, seeds=seeds, lobbies=lobbies,
                           games=len(get_visible_worlds()))

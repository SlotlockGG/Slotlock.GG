from datetime import datetime
from uuid import UUID, uuid4
from pony.orm import Database, PrimaryKey, Required, Set, Optional, buffer, LongStr, db_session

from Utils import utcnow

db = Database()

STATE_QUEUED = 0
STATE_STARTED = 1
STATE_ERROR = -1


class Slot(db.Entity):
    id = PrimaryKey(int, auto=True)
    player_id = Required(int)
    player_name = Required(str)
    data = Optional(bytes, lazy=True)
    seed = Optional('Seed', index=True)
    game = Required(str, index=True)


class Room(db.Entity):
    id = PrimaryKey(UUID, default=uuid4)
    last_activity: datetime = Required(datetime, default=lambda: utcnow(), index=True)
    creation_time: datetime = Required(datetime, default=lambda: utcnow(), index=True)  # index used by landing page
    owner = Required(UUID, index=True)
    commands = Set('Command')
    seed = Required('Seed', index=True)
    multisave = Optional(buffer, lazy=True)
    show_spoiler = Required(int, default=0)  # 0 -> never, 1 -> after completion, -> 2 always
    timeout = Required(int, default=lambda: 4 * 60 * 60)  # seconds since last activity to shutdown
    tracker = Optional(UUID, index=True)
    # Port special value -1 means the server errored out. Another attempt can be made with a page refresh
    last_port = Optional(int, default=lambda: 0)
    game_lobbies = Set('GameLobby')


class Seed(db.Entity):
    id = PrimaryKey(UUID, default=uuid4)
    rooms = Set(Room)
    multidata = Required(bytes, lazy=True)
    owner = Required(UUID, index=True)
    creation_time: datetime = Required(datetime, default=lambda: utcnow(), index=True)  # index used by landing page
    slots = Set(Slot)
    spoiler = Optional(LongStr, lazy=True)
    meta = Required(LongStr, default=lambda: "{\"race\": false}")  # additional meta information/tags
    game_lobbies = Set('GameLobby')


class Command(db.Entity):
    id = PrimaryKey(int, auto=True)
    room = Required(Room)
    commandtext = Required(str)


class Generation(db.Entity):
    id = PrimaryKey(UUID, default=uuid4)
    owner = Required(UUID)
    options = Required(buffer, lazy=True)
    meta = Required(LongStr, default=lambda: "{\"race\": false}")
    state = Required(int, default=0, index=True)


class GameDataPackage(db.Entity):
    checksum = PrimaryKey(str)
    data = Required(bytes)


# Apworld submissions, tested in the apworld tester container (see WebHostLib/apworld_tester.py)
SUBMISSION_QUEUED = 0
SUBMISSION_RUNNING = 1
SUBMISSION_PASSED = 2
SUBMISSION_FAILED = 3
SUBMISSION_ERROR = 4  # the tester itself broke, not the apworld
SUBMISSION_ADMIN_PASSED = 5  # failed its tests, but an admin marked it as passed
PASSED_STATES = (SUBMISSION_PASSED, SUBMISSION_ADMIN_PASSED)
SUBMISSION_REPLACED = 6  # a newer version of the same world was submitted


def version_key(version: str | None) -> tuple[int, ...] | None:
    """Comparable form of a world_version such as "0.7.5"; None when there is no number to compare."""
    import re
    numbers = [int(part) for part in re.findall(r"\d+", version or "")]
    if not numbers:
        return None
    while len(numbers) > 1 and numbers[-1] == 0:
        numbers.pop()  # 1.2 and 1.2.0 are the same version
    return tuple(numbers)


class ApworldSubmission(db.Entity):
    id = PrimaryKey(UUID, default=uuid4)
    owner = Required(UUID, index=True)  # session id of the submitter
    file_name = Required(str)
    module = Required(str)  # world folder name inside the .apworld
    game = Optional(str, nullable=True)
    world_version = Optional(str, nullable=True)
    contact = Optional(str, nullable=True)
    notes = Optional(LongStr, nullable=True)
    apworld = Required(bytes, lazy=True)
    sha256 = Required(str, index=True)
    file_size = Required(int)
    created = Required(datetime, default=lambda: utcnow(), index=True)
    started = Optional(datetime, nullable=True)
    finished = Optional(datetime, nullable=True)
    state = Required(int, default=SUBMISSION_QUEUED, index=True)
    progress = Optional(str, nullable=True)
    result = Optional(LongStr, nullable=True)  # result.json from the tester
    report = Optional(bytes, lazy=True, nullable=True)  # tar.gz with logs and fuzz reports
    error = Optional(LongStr, nullable=True)


class AdminSession(db.Entity):
    token_hash = PrimaryKey(str)  # sha256 of the random token kept in the admin's session cookie
    discord_id = Required(str)
    discord_name = Required(str)
    created = Required(datetime, default=lambda: utcnow())
    expires = Required(datetime, index=True)


class ReleaseInclusion(db.Entity):
    """A passed apworld an admin committed to the repository for the next release."""
    id = PrimaryKey(int, auto=True)
    submission_id = Required(UUID, unique=True)
    module = Required(str, index=True)
    game = Required(str)
    world_version = Optional(str, nullable=True)
    state = Required(str, default="included")  # included, replaced (a newer submission of it), removed
    commit = Optional(str, nullable=True)
    marked_by = Required(str)
    marked_at = Required(datetime, default=lambda: utcnow())


class GameTag(db.Entity):
    """Content tags admins set on games: After Dark (PEGI 18) and NSFW. Lobbies have to allow tagged games."""
    game = PrimaryKey(str)
    after_dark = Required(bool, default=False)
    nsfw = Required(bool, default=False)
    updated_by = Optional(str, nullable=True)
    updated_at = Required(datetime, default=lambda: utcnow())


class GameLobby(db.Entity):
    id = PrimaryKey(UUID, default=uuid4)
    title = Required(str)
    host = Required(UUID, index=True)
    password_hash = Optional(str)
    listed = Required(bool, default=True)
    state = Required(str, default="open", index=True)
    settings = Required(LongStr, default="{}")
    revision = Required(int, default=0, optimistic=False)
    created_at = Required(datetime, default=lambda: utcnow(), index=True)
    active_at = Required(datetime, default=lambda: utcnow(), index=True, optimistic=False)
    generation_id = Optional(UUID, nullable=True)
    generation_error = Optional(LongStr, nullable=True)
    seed = Optional(Seed)
    room = Optional(Room)
    members = Set('LobbyMember', cascade_delete=True)
    entries = Set('LobbyEntry', cascade_delete=True)
    world_files = Set('LobbyWorldFile', cascade_delete=True)
    chat = Set('LobbyChat', cascade_delete=True)


class LobbyMember(db.Entity):
    id = PrimaryKey(int, auto=True)
    lobby = Required(GameLobby, index=True)
    session_id = Required(UUID, index=True)
    name = Required(str)
    ready = Required(bool, default=False)
    banned = Required(bool, default=False)
    joined_at = Required(datetime, default=lambda: utcnow())
    seen_at = Required(datetime, default=lambda: utcnow(), optimistic=False)
    entries = Set('LobbyEntry')
    world_files = Set('LobbyWorldFile')
    chat = Set('LobbyChat')


class LobbyEntry(db.Entity):
    id = PrimaryKey(int, auto=True)
    lobby = Required(GameLobby, index=True)
    member = Required(LobbyMember, index=True)
    filename = Required(str)
    slot_name = Required(str)
    games = Required(str)
    content = Required(bytes, lazy=True)
    source = Required(str, default="upload")
    created_at = Required(datetime, default=lambda: utcnow())
    updated_at = Required(datetime, default=lambda: utcnow())
    check = Optional('LobbyCheck', cascade_delete=True)


class LobbyWorldFile(db.Entity):
    id = PrimaryKey(int, auto=True)
    lobby = Required(GameLobby, index=True)
    member = Required(LobbyMember, index=True)
    for_everyone = Required(bool, default=False)
    game = Required(str, index=True)
    version = Optional(str, nullable=True)
    filename = Required(str)
    path = Required(str)
    size = Required(int)
    sha256 = Required(str)
    status = Required(str, default="approved")
    created_at = Required(datetime, default=lambda: utcnow())


class LobbyCheck(db.Entity):
    id = PrimaryKey(int, auto=True)
    entry = Required(LobbyEntry, unique=True)
    state = Required(str, default="queued", index=True)
    fingerprint = Required(str)
    attempts = Required(int, default=0)
    message = Optional(LongStr, nullable=True)
    log = Optional(LongStr, nullable=True, lazy=True)
    updated_at = Required(datetime, default=lambda: utcnow())


class LobbyChat(db.Entity):
    id = PrimaryKey(int, auto=True)
    lobby = Required(GameLobby, index=True)
    member = Optional(LobbyMember)
    author = Required(str)
    body = Required(str)
    deleted = Required(bool, default=False)
    created_at = Required(datetime, default=lambda: utcnow(), index=True)

import base64
import os
import socket
import typing
import uuid

from flask import Flask, session
from flask_caching import Cache
from flask_compress import Compress
from flask_limiter import Limiter
from pony.flask import Pony
from werkzeug.routing import BaseConverter

from Utils import title_sorted, get_file_safe_name,world_list_sorted
from .cli import CLI

UPLOAD_FOLDER = os.path.relpath('uploads')
LOGS_FOLDER = os.path.relpath('logs')
os.makedirs(LOGS_FOLDER, exist_ok=True)
LOBBY_APWORLD_FOLDER = os.path.join(UPLOAD_FOLDER, "lobby_apworlds")                                                   
os.makedirs(LOBBY_APWORLD_FOLDER, exist_ok=True)

app = Flask(__name__)
Pony(app)

app.jinja_env.filters['any'] = any
app.jinja_env.filters['all'] = all
app.jinja_env.filters['get_file_safe_name'] = get_file_safe_name

# overwrites of flask default config
app.config["DEBUG"] = False
app.config["PORT"] = 80
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["LOBBY_APWORLD_PATH"] = os.path.abspath(LOBBY_APWORLD_FOLDER)
# YAML game-name prefixes allowed up to five auxiliary APWorlds per world per lobby.
app.config["LOBBY_AUXILIARY_APWORLD_GAMES"] = []
# Exact YAML game names whose lobby uploads show a licensing disclaimer.
app.config["REMOVED_WORLD_LOBBY_INFO"] = []
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  # 64 megabyte limit
# if you want to deploy, make sure you have a non-guessable secret key
app.config["SECRET_KEY"] = bytes(socket.gethostname(), encoding="utf-8")
app.config["SESSION_PERMANENT"] = True
app.config["MAX_FORM_MEMORY_SIZE"] = 2 * 1024 * 1024  # 2 MB, needed for large option pages such as SC2
app.config["MAX_FORM_PARTS"] = 15_000  # Werkzeug 3.x default is 1000; games with many items can exceed this

# custom config
app.config["SELFHOST"] = True  # application process is in charge of running the websites
app.config["GENERATORS"] = 8  # maximum concurrent world gens
app.config["HOSTERS"] = 8  # maximum concurrent room hosters
app.config["SELFLAUNCH"] = True  # application process is in charge of launching Rooms.
app.config["SELFLAUNCHCERT"] = None  # can point to a SSL Certificate to encrypt Room websocket connections
app.config["SELFLAUNCHKEY"] = None  # can point to a SSL Certificate Key to encrypt Room websocket connections
app.config["SELFGEN"] = True  # application process is in charge of scheduling Generations.
app.config["GAME_PORTS"] = ["49152-65535", 0]
# at what amount of worlds should scheduling be used, instead of rolling in the web-thread
app.config["JOB_THRESHOLD"] = 1
# after what time in seconds should generation be aborted, freeing the queue slot. Can be set to None to disable.
app.config["JOB_TIME"] = 600
# maximum time in seconds since last activity for a room to be hosted
app.config["MAX_ROOM_TIMEOUT"] = 259200
# minimum time in days since last activity for a room to be deleted. 0 to disable.
app.config["ROOM_AUTO_DELETE"] = 0
# memory limit for generator processes in bytes
app.config["GENERATOR_MEMORY_LIMIT"] = 4294967296
app.config['SESSION_PERMANENT'] = True
# set worlds requested to be removed by maintainer as hidden by default
# Games left out of the website's games list, setup guides and options pages
app.config['HIDDEN_WEBWORLDS'] = []

# waitress uses one thread for I/O, these are for processing of views that then get sent
app.config["WAITRESS_THREADS"] = 10
# a default that just works
app.config["PONY"] = {
    'provider': 'sqlite',
    'filename': os.path.abspath('ap.db3'),
    'create_db': True
}
app.config["MAX_ROLL"] = 20  # players per game on the generate page (lobbies have no limit)
# Lobbies with more YAMLs than this must be generated locally; 0 means no limit
app.config["LOBBY_SERVER_GENERATION_YAML_LIMIT"] = 0
app.config["CACHE_TYPE"] = "SimpleCache"
app.config["CACHE_DEFAULT_TIMEOUT"] = 300  # 5 minutes default
app.config["CACHE_KEY_PREFIX"] = "multiworld_"
app.config["HOST_ADDRESS"] = ""
app.config["ASSET_RIGHTS"] = False
app.config["MONITORING_ADMIN_TOKEN"] = None  # Admin token for monitoring API endpoints

# Apworld submissions: visitors upload an .apworld, which is tested in a Docker container
# (deploy/apworld-tester) with the Archipelago Index's unit tests and fuzz checks.
# Lobbies with custom APWorlds: generated on the website in a container (deploy/lobby-generator) without network
# access, instead of only locally from the lobby package.
app.config["LOBBY_SANDBOX_ENABLED"] = False
app.config["LOBBY_SANDBOX_RUNNER"] = "docker"  # "docker", or "local" for development only: runs the code unsandboxed
app.config["LOBBY_SANDBOX_DOCKER"] = "docker"  # docker command
app.config["LOBBY_SANDBOX_IMAGE"] = "slotlock-lobby-generator:latest"
app.config["LOBBY_SANDBOX_VENV"] = ""  # the website's virtualenv, mounted read-only; empty: the running one
app.config["LOBBY_SANDBOX_WORKDIR"] = ""  # temporary job folders, on the same disk as the website for hard links
app.config["LOBBY_SANDBOX_CPUS"] = 3  # container CPU limit
app.config["LOBBY_SANDBOX_MEMORY"] = "3g"  # container memory limit
app.config["LOBBY_SANDBOX_TIMEOUT"] = 900  # seconds per generation
app.config["LOBBY_SANDBOX_CONCURRENCY"] = 1  # generations at the same time; more wait their turn
# With the sandbox on, every lobby YAML is also test generated on its own (see WebHostLib/lobby_tests.py)
app.config["LOBBY_YAML_TESTS_ENABLED"] = True
app.config["LOBBY_YAML_TEST_TIMEOUT"] = 300  # seconds
app.config["LOBBY_YAML_TEST_CPUS"] = 2
app.config["LOBBY_YAML_TEST_MEMORY"] = "2g"
app.config["LOBBY_YAML_TEST_ATTEMPTS"] = 3  # tries for a YAML that fails by chance (a fill error), each a new seed

app.config["APWORLD_TESTS_ENABLED"] = False
# "docker"; "github": on GitHub Actions, every check on its own runner (see WebHostLib/apworld_github.py);
# or "local" for development only: runs the code unsandboxed
app.config["APWORLD_TESTS_RUNNER"] = "docker"
# "github" runner: a fine-grained token with Actions read and write on the repository below,
app.config["APWORLD_TESTS_GITHUB_TOKEN"] = ""
# a long random value, also saved as the repository's APWORLD_TESTS_GITHUB_SECRET secret,
app.config["APWORLD_TESTS_GITHUB_SECRET"] = ""
# and this website's address, which the runners download the apworld from and send results to
app.config["APWORLD_TESTS_GITHUB_SITE"] = ""
app.config["APWORLD_TESTS_GITHUB_REPO"] = "SlotlockGG/Slotlock.GG"
app.config["APWORLD_TESTS_GITHUB_REF"] = "main"  # branch whose workflow and tester image are used
app.config["APWORLD_TESTS_GITHUB_WORKDIR"] = ""  # folder for runs in progress; empty: apworld-github-runs
app.config["APWORLD_TESTS_GITHUB_POLL_SECONDS"] = 15
app.config["APWORLD_TESTS_DOCKER"] = "docker"  # docker command
app.config["APWORLD_TESTS_FUZZER_DIR"] = ""  # "local" runner only: a checkout of ionium-ap/Archipelago-fuzzer
app.config["APWORLD_TESTS_IMAGE"] = "slotlock-apworld-tester:latest"
app.config["APWORLD_TESTS_CPUS"] = 4  # container CPU limit
app.config["APWORLD_TESTS_CPU_SHARES"] = 256  # container CPU priority; 1024 is normal
app.config["APWORLD_TESTS_MEMORY"] = "4g"  # container memory limit
app.config["APWORLD_TESTS_JOBS"] = 4  # parallel fuzzer generations
app.config["APWORLD_TESTS_GENERATION_TIMEOUT"] = 30  # seconds per fuzzer generation, as in the Index
app.config["APWORLD_TESTS_RUNS_FULL"] = 500  # default fuzz variants; the Index uses 5000
app.config["APWORLD_TESTS_RUNS_CHECK"] = 50  # the 9 check variants; the Index uses 500
# Share of generations a fuzz check may fail (the Index allows under 1% everywhere); others use 1%
app.config["APWORLD_TESTS_FAILURE_LIMITS"] = {"default": 0.10}
# Fuzz checks that are reported but can't fail a submission on their own
app.config["APWORLD_TESTS_ADVISORY_CHECKS"] = ["check-ut"]
app.config["APWORLD_TESTS_MAX_SECONDS"] = 3 * 60 * 60  # a submission's whole test run is stopped after this
app.config["APWORLD_TESTS_CONCURRENCY"] = 1  # submissions tested at the same time
app.config["APWORLD_TESTS_MAX_UPLOAD_MB"] = 32
app.config["APWORLD_TESTS_MAX_PENDING"] = 3  # queued or running submissions per visitor
# "Include in next release": admins commit a passed apworld into worlds/ on the release branch.
# Releases are built from version tags only, so these commits don't start one.
app.config["APWORLD_RELEASE_ENABLED"] = False
app.config["APWORLD_RELEASE_REPO"] = "git@github.com:SlotlockGG/Slotlock.GG.git"
app.config["APWORLD_RELEASE_BRANCH"] = "main"
app.config["APWORLD_RELEASE_CHECKOUT"] = os.path.abspath("release-checkout")  # a clone kept just for this
app.config["APWORLD_RELEASE_SSH_KEY"] = ""  # private key of a deploy key with write access
app.config["APWORLD_RELEASE_GIT_NAME"] = "Slotlock.GG website"
app.config["APWORLD_RELEASE_GIT_EMAIL"] = "website@slotlockgg.com"
# Included worlds show as "Released" once a published release on this GitHub repository contains them
app.config["APWORLD_RELEASE_GITHUB"] = "SlotlockGG/Slotlock.GG"
app.config["APWORLD_RELEASE_CHECK_SECONDS"] = 600
# "Updateable APWorlds": bundled worlds are compared with this Archipelago Index
app.config["APWORLD_INDEX_REPO"] = "ionium-ap/Archipelago-index"
app.config["APWORLD_INDEX_BRANCH"] = "main"
# Admin pages (/admin/apworlds) sign in with Discord. Create an application at
# https://discord.com/developers/applications and add <site>/admin/discord/callback as a redirect.
app.config["DISCORD_CLIENT_ID"] = ""
app.config["DISCORD_CLIENT_SECRET"] = ""
app.config["DISCORD_REDIRECT_URI"] = ""  # defaults to this site's /admin/discord/callback
app.config["ADMIN_DISCORD_IDS"] = []  # Discord user ids (as strings) allowed into the admin pages

cache = Cache()
Compress(app)
CLI(app)

# Basic Rate Limiter for lobbies
limiter = Limiter(
    key_func=lambda s=session: s.get("_id", "") or "",
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

def to_python(value: str) -> uuid.UUID:
    if "=" in value or any(c.isspace() for c in value):
        raise ValueError("Invalid UUID format")
    return uuid.UUID(bytes=base64.urlsafe_b64decode(value + '=' * (-len(value) % 4)))


def to_url(value: uuid.UUID) -> str:
    return base64.urlsafe_b64encode(value.bytes).rstrip(b'=').decode('ascii')


class B64UUIDConverter(BaseConverter):

    def to_python(self, value: str) -> uuid.UUID:
        return to_python(value)

    def to_url(self, value: typing.Any) -> str:
        assert isinstance(value, uuid.UUID)
        return to_url(value)


# short UUID
app.url_map.converters["suuid"] = B64UUIDConverter
app.jinja_env.filters["suuid"] = to_url
app.jinja_env.filters["title_sorted"] = title_sorted
app.jinja_env.filters["world_list_sorted"] = world_list_sorted


def register() -> None:
    """Import submodules, triggering their registering on flask routing.
    Note: initializes worlds subsystem."""
    import importlib

    from werkzeug.utils import find_modules
    # has automatic patch integration
    import worlds.Files
    app.jinja_env.filters['is_applayercontainer'] = worlds.Files.is_ap_player_container

    from WebHostLib.customserver import run_server_process

    for module in find_modules("WebHostLib", include_packages=True):
        importlib.import_module(module)

    from . import api
    app.register_blueprint(api.api_endpoints)

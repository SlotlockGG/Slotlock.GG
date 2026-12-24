from __future__ import annotations

import ast
import hashlib
import io
import json
import os
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

import yaml

MAX_YAML_BYTES = 512 * 1024
MAX_APWORLD_BYTES = 64 * 1024 * 1024
MAX_SLOT_NAME = 16


class FileProblem(ValueError):
    pass


@dataclass
class SlotYaml:
    name: str
    games: list[str]
    content: bytes
    required_versions: dict[str, str] = field(default_factory=dict)


def read_yamls(data: bytes, filename: str) -> list[SlotYaml]:
    if filename.lower().endswith(".apworld"):
        raise FileProblem(f"{filename} is an APWorld. Upload it with “Add APWorld” instead.")
    if len(data) > MAX_YAML_BYTES:
        raise FileProblem(f"{filename} is too big for a YAML.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileProblem(f"{filename} isn't a text file.") from None
    try:
        documents = [document for document in yaml.safe_load_all(text) if document is not None]
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" (line {mark.line + 1})" if mark is not None else ""
        raise FileProblem(f"{filename} isn't valid YAML{where}.") from None
    if not documents:
        raise FileProblem(f"{filename} is empty.")
    raw_parts = re.split(r"(?m)^---[ \t]*$", text) if len(documents) > 1 else [text]
    raw_parts = [part for part in raw_parts if part.strip() and yaml.safe_load(part) is not None]
    slots = []
    for index, document in enumerate(documents):
        label = filename if len(documents) == 1 else f"{filename} (document {index + 1})"
        if not isinstance(document, dict):
            raise FileProblem(f"{label} isn't a player YAML.")
        name = document.get("name")
        if not isinstance(name, str) or not name.strip():
            raise FileProblem(f"{label} has no name.")
        games = weighted_games(document.get("game"))
        if not games:
            raise FileProblem(f"{label} has no game.")
        part = raw_parts[index] if len(raw_parts) == len(documents) else yaml.safe_dump(document, sort_keys=False)
        slots.append(SlotYaml(name=name.strip(), games=games, content=part.strip().encode("utf-8") + b"\n",
                              required_versions=_required_versions(document)))
    return slots


def weighted_games(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, dict):
        games = []
        for name, weight in value.items():
            try:
                if float(weight) <= 0:
                    continue
            except (TypeError, ValueError):
                pass
            if str(name).strip():
                games.append(str(name).strip())
        return sorted(set(games))
    return []


def _required_versions(document: dict) -> dict[str, str]:
    requires = document.get("requires")
    if not isinstance(requires, dict) or not isinstance(requires.get("game"), dict):
        return {}
    return {str(game): str(version) for game, version in requires["game"].items() if version is not None}


def slot_name_problem(name: str) -> str | None:
    if len(name) > MAX_SLOT_NAME:
        return f"The name “{name}” is longer than {MAX_SLOT_NAME} characters."
    if name in ("Archipelago", "Slotlock.GG"):
        return f"“{name}” can't be used as a name."
    return None


@dataclass
class WorldInfo:
    game: str
    version: str | None
    module: str
    sha256: str


def read_apworld(data: bytes, filename: str) -> WorldInfo:
    if not filename.lower().endswith(".apworld"):
        raise FileProblem(f"{filename} isn't an .apworld file.")
    if len(data) > MAX_APWORLD_BYTES:
        raise FileProblem(f"{filename} is too big.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise FileProblem(f"{filename} isn't a valid .apworld (it must be a zip file).") from None
    with archive:
        names = [name for name in archive.namelist() if not name.startswith("__MACOSX/")]
        modules = {name.split("/", 1)[0] for name in names if "/" in name}
        modules = {module for module in modules if f"{module}/__init__.py" in names}
        if len(modules) != 1:
            raise FileProblem(f"{filename} must contain exactly one world folder with an __init__.py.")
        module = modules.pop()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", module):
            raise FileProblem(f"{filename}'s world folder “{module}” isn't a valid Python name.")
        game, version = None, None
        # The manifest can be next to the world folder too; the world loader looks there first
        for manifest_name in ("archipelago.json", f"{module}/archipelago.json"):
            if manifest_name not in names:
                continue
            try:
                manifest = json.loads(archive.read(manifest_name))
            except ValueError:
                continue
            if isinstance(manifest, dict):
                if not game and isinstance(manifest.get("game"), str):
                    game = manifest["game"].strip()
                if not version and manifest.get("world_version"):
                    version = str(manifest["world_version"])
        if not game:
            game = _manual_game(archive, module, names)
        if not game:
            game = _game_from_source(archive, module, names)
    if not game:
        raise FileProblem(f"Couldn't tell which game {filename} is for. "
                          "Its archipelago.json should name the game.")
    return WorldInfo(game=game.strip(), version=version, module=module, sha256=hashlib.sha256(data).hexdigest())


# The name may hold the other kind of quote ("Nubby's Number Factory") or escaped ones
_GAME_ASSIGNMENT = re.compile(
    r"""^\s+game\s*(?::\s*[\w\[\]."']+\s*)?=\s*(?P<text>(?P<quote>["'])(?:\\.|(?!(?P=quote))[^\\\n])+(?P=quote))""",
    re.MULTILINE)


def _manual_game(archive: zipfile.ZipFile, module: str, names: list[str]) -> str | None:
    # Manual worlds name their game "Manual_<game>_<creator>" from data/game.json; the code only says "Manual".
    if f"{module}/data/game.json" not in names:
        return None
    try:
        table = json.loads(archive.read(f"{module}/data/game.json"))
    except ValueError:
        return None
    if not isinstance(table, dict):
        return None
    game, creator = table.get("game"), table.get("creator", table.get("player"))
    if isinstance(game, str) and isinstance(creator, str) and game and creator:
        return f"Manual_{game}_{creator}"
    return None


def _game_from_source(archive: zipfile.ZipFile, module: str, names: list[str]) -> str | None:
    candidates = [f"{module}/__init__.py"] + sorted(name for name in names
                                                    if name.startswith(f"{module}/") and name.endswith(".py"))
    for name in candidates:
        try:
            source = archive.read(name).decode("utf-8", "replace")
        except KeyError:
            continue
        match = _GAME_ASSIGNMENT.search(source)
        if match:
            try:
                return ast.literal_eval(match["text"])
            except (SyntaxError, ValueError):
                continue
    return None


def safe_filename(name: str, fallback: str = "file") -> str:
    name = os.path.basename(name.replace("\\", "/")).strip()
    name = re.sub(r"[^\w.\- ()\[\]]", "_", name)[:100]
    return name.lstrip(".") or fallback

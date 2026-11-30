"""Reads the Archipelago Index (ionium-ap/Archipelago-index) to find newer versions of bundled worlds.

Each world has index/<apworld>.toml with its versions (and where to download them), and index.lock holds
the sha256 of every version. Only the entries of bundled worlds are fetched, and results are cached.
"""
from __future__ import annotations

import re
import threading
import time
import tomllib
from typing import Any

import requests

CACHE_SECONDS = 60 * 60
_cache: dict[str, tuple[float, Any]] = {}
_cache_lock = threading.Lock()
SEMVER = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")


class IndexError_(Exception):
    pass


def _cached(key: str, fetch, refresh: bool = False):
    with _cache_lock:
        hit = _cache.get(key)
        if hit and not refresh and time.monotonic() - hit[0] < CACHE_SECONDS:
            return hit[1]
    value = fetch()
    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
    return value


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()


def _get(url: str, **kwargs) -> requests.Response:
    try:
        response = requests.get(url, timeout=30, headers={"User-Agent": "Slotlock.GG website"}, **kwargs)
        response.raise_for_status()
        return response
    except requests.RequestException as e:
        raise IndexError_(f"Could not read the Archipelago Index ({url}): {e}")


def _raw(config: dict[str, Any], path: str) -> str:
    repo, branch = config["APWORLD_INDEX_REPO"], config["APWORLD_INDEX_BRANCH"]
    return _get(f"https://raw.githubusercontent.com/{repo}/{branch}/{path}").text


def index_files(config: dict[str, Any], refresh: bool = False) -> dict[str, str]:
    """apworld name (lowercase) -> path of its toml in the Index."""
    def fetch():
        repo, branch = config["APWORLD_INDEX_REPO"], config["APWORLD_INDEX_BRANCH"]
        tree = _get(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1").json()
        return {path[len("index/"):-len(".toml")].lower(): path for path in (item["path"] for item in tree["tree"])
                if path.startswith("index/") and path.endswith(".toml") and path.count("/") == 1}
    return _cached("files", fetch, refresh)


def lock_file(config: dict[str, Any], refresh: bool = False) -> dict[str, dict[str, str]]:
    """apworld name -> {version: sha256}"""
    return _cached("lock", lambda: tomllib.loads(_raw(config, "index.lock")), refresh)


def entry(config: dict[str, Any], path: str, refresh: bool = False) -> dict:
    return _cached(f"entry:{path}", lambda: tomllib.loads(_raw(config, path)), refresh)


def semver_key(version: str) -> tuple | None:
    match = SEMVER.match(version.strip())
    if not match:
        return None
    major, minor, patch, pre = match.groups()
    # a pre-release sorts before its release
    return int(major), int(minor), int(patch), 0 if pre else 1, pre or ""


def _ap_version_key(version: str | None) -> tuple[int, ...] | None:
    return tuple(int(part) for part in re.findall(r"\d+", version))[:3] if version else None


def newest_release(data: dict, core_version: str) -> tuple[str, str] | None:
    """(version, download url) of the newest release that runs on core_version, or None."""
    core = _ap_version_key(core_version)
    candidates: dict[str, dict] = {}
    for version, source in (data.get("versions") or {}).items():
        candidates[version] = dict(source or {})
    for version, source in (data.get("releases") or {}).items():
        candidates.setdefault(version, {}).update(source or {})
    disabled = data.get("disabled", False)
    for base, overrides in (data.get("base") or {}).items():
        minimum = re.match(r">=\s*([\d.]+)", base)
        if minimum and core >= _ap_version_key(minimum.group(1)) and "disabled" in (overrides or {}):
            disabled = overrides["disabled"]
    best = None
    for version, source in candidates.items():
        key = semver_key(version)
        if key is None:
            continue
        minimum, maximum = _ap_version_key(source.get("min_ap_version")), _ap_version_key(source.get("max_ap_version"))
        if (minimum and core < minimum) or (maximum and core > maximum):
            continue
        if disabled and version in (data.get("versions") or {}) and "min_ap_version" not in source:
            continue
        url = source.get("url") or (data.get("default_url") or "").replace("{{version}}", version)
        if url and (best is None or key > best[0]):
            best = (key, version, url)
    return (best[1], best[2]) if best else None


def compare(installed: list[dict], config: dict[str, Any], core_version: str, refresh: bool = False) -> list[dict]:
    """One row per bundled world: its version, the Index's newest, and whether that is an update."""
    files = index_files(config, refresh)
    lock = lock_file(config, refresh)
    rows = []
    for world in installed:
        row = {**world, "index_name": None, "index_version": None, "url": None, "sha256": None, "home": None,
               "display_name": world.get("game") or world["module"], "status": "missing"}
        path = files.get(world["module"].lower())
        if path is None and world.get("game"):
            path = files.get(world["game"].lower())
        if path is None:
            rows.append(row)
            continue
        name = path[len("index/"):-len(".toml")]
        try:
            data = entry(config, path, refresh)
        except (IndexError_, tomllib.TOMLDecodeError) as e:
            rows.append({**row, "status": "error", "error": str(e)})
            continue
        row.update(index_name=name, home=data.get("home"), index_game=data.get("name"),
                   display_name=data.get("display_name") or data.get("name") or row["display_name"])
        if world.get("game") and data.get("name") and data["name"] != world["game"]:
            # Same folder name, but another world (for example a different implementation of the game)
            row["status"] = "different"
            rows.append(row)
            continue
        newest = newest_release(data, core_version)
        if newest is None:
            row["status"] = "no_release"
            rows.append(row)
            continue
        version, url = newest
        row.update(index_version=version, url=url, sha256=(lock.get(name) or {}).get(version))
        installed_key = semver_key(world["world_version"]) if world.get("world_version") else None
        if installed_key is None and world.get("world_version"):
            # versions like "1.2" that aren't full semver
            numbers = [int(part) for part in re.findall(r"\d+", world["world_version"])][:3]
            installed_key = (*numbers, *([0] * (3 - len(numbers))), 1, "")
        row["status"] = "update" if installed_key is None or semver_key(version) > installed_key else "current"
        rows.append(row)
    return rows


def download(url: str, sha256: str | None, max_bytes: int) -> bytes:
    """Download a release and check it against the Index's lock file."""
    import hashlib
    response = _get(url, stream=True)
    data = bytearray()
    for chunk in response.iter_content(65536):
        data.extend(chunk)
        if len(data) > max_bytes:
            raise IndexError_(f"The download is larger than {max_bytes // (1024 * 1024)} MB.")
    if sha256 and hashlib.sha256(data).hexdigest() != sha256.lower():
        raise IndexError_("The download doesn't match the checksum in the Index's lock file.")
    return bytes(data)

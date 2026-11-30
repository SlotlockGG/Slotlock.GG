"""Commits tested apworlds into the repository, so the next release bundles them.

Admins mark a passed submission for the next release; this unpacks it into worlds/<name> in a
separate checkout of the repository and pushes one commit. Releases are only built from version
tags, so pushing here never starts a release by itself.
"""
from __future__ import annotations

import io
import json
import os
import posixpath
import shutil
import stat
import subprocess
import threading
import zipfile
from typing import Any

_lock = threading.Lock()
GIT_TIMEOUT = 180
BUILD_ONLY_MANIFEST_KEYS = ("version", "compatible_version")


class ReleaseError(Exception):
    pass


def enabled(config: dict[str, Any]) -> bool:
    return bool(config["APWORLD_RELEASE_ENABLED"] and config["APWORLD_RELEASE_REPO"])


def _env(config: dict[str, Any]) -> dict[str, str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    key = config["APWORLD_RELEASE_SSH_KEY"]
    if key:
        env["GIT_SSH_COMMAND"] = f"ssh -i {key} -o IdentitiesOnly=yes -o BatchMode=yes"
    return env


def _git(config: dict[str, Any], *args: str, cwd: str | None = None, check: bool = True) -> str:
    try:
        result = subprocess.run(["git", *args], cwd=cwd or config["APWORLD_RELEASE_CHECKOUT"], env=_env(config),
                                capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ReleaseError(f"git {args[0]} failed: {e}")
    if check and result.returncode:
        raise ReleaseError(f"git {args[0]} failed: {(result.stderr or result.stdout).strip()[-1500:]}")
    return result.stdout.strip()


def _prepare_checkout(config: dict[str, Any]) -> str:
    """A clean copy of the release branch, as it is on GitHub right now."""
    checkout = config["APWORLD_RELEASE_CHECKOUT"]
    branch = config["APWORLD_RELEASE_BRANCH"]
    if not os.path.isdir(os.path.join(checkout, ".git")):
        os.makedirs(os.path.dirname(os.path.abspath(checkout)), exist_ok=True)
        _git(config, "clone", "--quiet", "--branch", branch, config["APWORLD_RELEASE_REPO"],
             checkout, cwd=os.path.dirname(os.path.abspath(checkout)))
    if os.path.isfile(os.path.join(checkout, ".git", "shallow")):
        # full history is needed to tell which release tags contain a commit
        _git(config, "fetch", "--quiet", "--unshallow", "origin")
    _git(config, "fetch", "--quiet", "origin", branch)
    _git(config, "checkout", "--quiet", "-B", branch, f"origin/{branch}")
    _git(config, "reset", "--quiet", "--hard", f"origin/{branch}")
    _git(config, "clean", "--quiet", "-fdx")
    return checkout


def _extract(data: bytes, worlds_dir: str, module: str) -> None:
    """Unpack the apworld's single world folder, refusing anything that would land outside it."""
    target_root = os.path.realpath(os.path.join(worlds_dir, module))
    root_manifest = None
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            name = posixpath.normpath(info.filename)
            if name in (".", module) or info.is_dir():
                continue
            if name == "archipelago.json":
                root_manifest = archive.read(info)  # Archipelago reads this one first; it goes in the folder
                continue
            if name.startswith(("/", "../")) or not name.startswith(module + "/") or "\\" in info.filename:
                raise ReleaseError(f"Refusing to unpack {info.filename!r}.")
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ReleaseError(f"Refusing to unpack the link {info.filename!r}.")
            parts = name.split("/")
            if "__pycache__" in parts or name.endswith((".pyc", ".pyo")):
                continue
            destination = os.path.realpath(os.path.join(worlds_dir, *parts))
            if not destination.startswith(target_root + os.sep):
                raise ReleaseError(f"Refusing to unpack {info.filename!r}.")
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            with archive.open(info) as source, open(destination, "wb") as target:
                shutil.copyfileobj(source, target)
    manifest_path = os.path.join(target_root, "archipelago.json")
    if root_manifest is not None:
        os.makedirs(target_root, exist_ok=True)
        with open(manifest_path, "wb") as f:
            f.write(root_manifest)
    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
        if any(key in manifest for key in BUILD_ONLY_MANIFEST_KEYS):
            # The build writes these into each packaged apworld; a source folder must not have them.
            for key in BUILD_ONLY_MANIFEST_KEYS:
                manifest.pop(key, None)
            with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
                json.dump(manifest, f, indent=2, ensure_ascii=False)
                f.write("\n")


def _commit_and_push(config: dict[str, Any], message: str) -> str:
    _git(config, "-c", f"user.name={config['APWORLD_RELEASE_GIT_NAME']}",
         "-c", f"user.email={config['APWORLD_RELEASE_GIT_EMAIL']}", "commit", "--quiet", "-m", message)
    branch = config["APWORLD_RELEASE_BRANCH"]
    try:
        _git(config, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
    except ReleaseError:
        # Someone pushed in the meantime: replay this commit on top and try once more.
        _git(config, "pull", "--quiet", "--rebase", "origin", branch)
        _git(config, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")
    return _git(config, "rev-parse", "HEAD")


RELEASED_PREFIX = "released:"


def released_tag(state: str | None) -> str | None:
    """The release an inclusion shipped in ("released:0.1.3" -> "0.1.3"), or None."""
    return state[len(RELEASED_PREFIX):] if state and state.startswith(RELEASED_PREFIX) else None


def published_release_tags(config: dict[str, Any]) -> list[str]:
    """Tags of the published (not draft) releases on GitHub, oldest version first."""
    import re
    import requests
    response = requests.get(f"https://api.github.com/repos/{config['APWORLD_RELEASE_GITHUB']}/releases?per_page=100",
                            timeout=30, headers={"User-Agent": "Slotlock.GG website"})
    response.raise_for_status()
    tags = [release["tag_name"] for release in response.json() if not release.get("draft")]

    def version(tag: str) -> tuple[int, ...]:
        return tuple(int(part) for part in re.findall(r"\d+", tag))
    return sorted(tags, key=version)


def released_in(config: dict[str, Any], commits: list[str]) -> dict[str, str]:
    """For each commit, the first published release whose tag contains it (commits not released yet are left out)."""
    if not commits:
        return {}
    tags = published_release_tags(config)
    found: dict[str, str] = {}
    with _lock:
        _prepare_checkout(config)
        _git(config, "fetch", "--quiet", "--tags", "--force", "origin")
        for commit in commits:
            for tag in tags:
                result = subprocess.run(["git", "merge-base", "--is-ancestor", commit, f"refs/tags/{tag}"],
                                        cwd=config["APWORLD_RELEASE_CHECKOUT"], env=_env(config),
                                        capture_output=True, timeout=GIT_TIMEOUT)
                if result.returncode == 0:
                    found[commit] = tag
                    break
    return found


CORE_WORLD_FOLDERS = {"generic", "tracker", "tracker_addons"}


def list_worlds(config: dict[str, Any], worlds_dir: str | None = None) -> list[dict]:
    """The bundled worlds and their manifests: from the release branch when pushing is set up (that is what
    the next release ships), otherwise from worlds_dir."""
    if worlds_dir is None:
        with _lock:
            worlds_dir = os.path.join(_prepare_checkout(config), "worlds")
            return _read_worlds(worlds_dir)
    return _read_worlds(worlds_dir)


def _read_worlds(worlds_dir: str) -> list[dict]:
    worlds = []
    for module in sorted(os.listdir(worlds_dir)):
        folder = os.path.join(worlds_dir, module)
        if module.startswith(("_", ".")) or module in CORE_WORLD_FOLDERS or not os.path.isdir(folder) \
                or not os.path.isfile(os.path.join(folder, "__init__.py")):
            continue
        manifest: dict = {}
        try:
            with open(os.path.join(folder, "archipelago.json"), encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError):
            pass
        worlds.append({"module": module, "game": manifest.get("game"), "world_version": manifest.get("world_version")})
    return worlds


def include(config: dict[str, Any], data: bytes, module: str, game: str, world_version: str | None,
            submission_id: str, admin_name: str) -> tuple[str, bool]:
    """Commit the world to the release branch. Returns (commit, whether anything changed)."""
    if not enabled(config):
        raise ReleaseError("Pushing to the repository is not set up (APWORLD_RELEASE_ENABLED).")
    with _lock:
        checkout = _prepare_checkout(config)
        worlds_dir = os.path.join(checkout, "worlds")
        folder = os.path.join(worlds_dir, module)
        existed = os.path.isdir(folder)
        shutil.rmtree(folder, ignore_errors=True)
        _extract(data, worlds_dir, module)
        _git(config, "add", "--all", "--", f"worlds/{module}")
        if not _git(config, "status", "--porcelain", "--", f"worlds/{module}"):
            return _git(config, "rev-parse", "HEAD"), False
        name = f"{game} {world_version}" if world_version else game
        title = f"{'Update' if existed else 'Add'} {name} for the next release"
        body = (f"Passed the apworld tests on the website (submission {submission_id}).\n"
                f"Marked for the next release by {admin_name}.")
        return _commit_and_push(config, f"{title}\n\n{body}"), True


def remove(config: dict[str, Any], module: str, game: str, admin_name: str) -> str | None:
    """Take the world out of the release branch again. Returns the commit, or None if it wasn't there."""
    if not enabled(config):
        raise ReleaseError("Pushing to the repository is not set up (APWORLD_RELEASE_ENABLED).")
    with _lock:
        checkout = _prepare_checkout(config)
        if not os.path.isdir(os.path.join(checkout, "worlds", module)):
            return None
        _git(config, "rm", "-r", "--quiet", "--", f"worlds/{module}")
        return _commit_and_push(config, f"Remove {game} from the next release\n\nRemoved by {admin_name}.")

"""Garden of Assemblage release discovery, validation, and installation."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import ssl
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import Utils

from ..platform_support.download_tls import create_download_ssl_context

from ..Bridge import KH3_WORLD_VERSION
from ..bridge_support.files import atomic_write_json, load_optional_json_file
from .seed_paks import _installed_kh3_apworld_version
from .settings import load_kh3_client_settings

logger = logging.getLogger("Client")

KH3_GOA_MOD_FILE_NAME = "pakchunk99-GardenOfAssemblageRandomizer_99_P.pak"
KH3_GOA_MOD_MANIFEST_FILE_NAME = "goa-manifest.json"
KH3_GOA_MOD_GITHUB_OWNER = "ashandarei"
KH3_GOA_MOD_GITHUB_REPO = "AP-GOA-KH3"
KH3_GOA_MOD_RELEASE_TAG = _installed_kh3_apworld_version()
KH3_GOA_MOD_RELEASE_TAG_QUOTED = urllib.parse.quote(KH3_GOA_MOD_RELEASE_TAG, safe="")
KH3_GOA_MOD_GITHUB_RELEASE_API_URL = (
    f"https://api.github.com/repos/{KH3_GOA_MOD_GITHUB_OWNER}/{KH3_GOA_MOD_GITHUB_REPO}"
    f"/releases/tags/{KH3_GOA_MOD_RELEASE_TAG_QUOTED}"
)
KH3_GOA_MOD_GITHUB_RELEASES_API_URL = (
    f"https://api.github.com/repos/{KH3_GOA_MOD_GITHUB_OWNER}/{KH3_GOA_MOD_GITHUB_REPO}/releases?per_page=100"
)
KH3_GOA_MOD_DEFAULT_DOWNLOAD_URL = (
    f"https://github.com/{KH3_GOA_MOD_GITHUB_OWNER}/{KH3_GOA_MOD_GITHUB_REPO}/releases/download/"
    f"{KH3_GOA_MOD_RELEASE_TAG_QUOTED}/{KH3_GOA_MOD_FILE_NAME}"
)
KH3_GOA_MOD_GITHUB_USER_AGENT = f"Archipelago-KH3-Client/{KH3_GOA_MOD_RELEASE_TAG or KH3_WORLD_VERSION}"
_IMPORTED_CLIENT_SETTINGS = load_kh3_client_settings()
KH3_GOA_MOD_MANIFEST_URL = _IMPORTED_CLIENT_SETTINGS.kh3_goa_mod_manifest_url
KH3_GOA_MOD_DOWNLOAD_URL = _IMPORTED_CLIENT_SETTINGS.kh3_goa_mod_download_url or KH3_GOA_MOD_DEFAULT_DOWNLOAD_URL
KH3_GOA_MOD_PATTERN = "pakchunk99-GardenOfAssemblageRandomizer*.pak"
KH3_GOA_STATUS_CACHE_FORMAT = "kh3_goa_status_cache"
KH3_GOA_STATUS_CACHE_VERSION = 1
KH3_GOA_MANIFEST_CACHE_TTL_SECONDS = max(
    60.0,
    float(os.environ.get("KH3_GOA_MANIFEST_CACHE_TTL_SECONDS", "86400")),
)

_GOA_STATUS_CACHE_LOCK = threading.Lock()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def _goa_mod_ssl_context() -> ssl.SSLContext:
    return create_download_ssl_context()


def _is_certificate_verification_error(exc: BaseException) -> bool:
    checked: set[int] = set()
    pending: list[Any] = [exc]
    while pending:
        current = pending.pop()
        if current is None or id(current) in checked:
            continue
        checked.add(id(current))
        if isinstance(current, ssl.SSLCertVerificationError):
            return True
        if "CERTIFICATE_VERIFY_FAILED" in str(current).upper():
            return True
        pending.extend(
            [
                getattr(current, "reason", None),
                getattr(current, "__cause__", None),
                getattr(current, "__context__", None),
            ]
        )
    return False


def _format_goa_mod_download_error(exc: BaseException) -> str:
    message = str(exc)
    if _is_certificate_verification_error(exc):
        return (
            f"{message}. TLS certificate verification failed while downloading the Garden of Assemblage pak; "
            "check the system's trusted certificates or install the supported GoA pak manually from the KH3 setup page."
        )
    return message


def _open_goa_mod_url(url: str, *, timeout: float, headers: dict[str, str] | None = None):
    request = urllib.request.Request(url, headers=headers or {})
    return urllib.request.urlopen(request, timeout=timeout, context=_goa_mod_ssl_context())


def _download_goa_mod_file(url: str, destination: Path) -> None:
    with _open_goa_mod_url(url, timeout=60) as response, destination.open("wb") as output:
        shutil.copyfileobj(response, output)


def _installed_goa_mod_paths(kh3_mods_dir: Path) -> list[Path]:
    if not kh3_mods_dir.is_dir():
        return []
    return sorted(
        (path for path in kh3_mods_dir.glob(KH3_GOA_MOD_PATTERN) if path.is_file()),
        key=lambda path: (path.name.casefold() != KH3_GOA_MOD_FILE_NAME.casefold(), path.name.casefold()),
    )


def goa_mod_status_cache_path() -> Path:
    """Return the user-scoped cache used by the KH3 client startup path."""

    return Path(Utils.user_path("kh3", "cache", "goa-status.json")).resolve()


def _new_goa_status_cache() -> dict[str, Any]:
    return {
        "format": KH3_GOA_STATUS_CACHE_FORMAT,
        "version": KH3_GOA_STATUS_CACHE_VERSION,
        "release_tag": KH3_GOA_MOD_RELEASE_TAG,
        "manifest_url": KH3_GOA_MOD_MANIFEST_URL,
        "download_url": KH3_GOA_MOD_DOWNLOAD_URL,
        "manifest_checked_at": 0.0,
        "manifest": None,
        "file_hashes": {},
    }


def _load_goa_status_cache(cache_path: Path | None) -> dict[str, Any]:
    if cache_path is None:
        return _new_goa_status_cache()
    payload = load_optional_json_file(cache_path)
    if not isinstance(payload, dict):
        return _new_goa_status_cache()
    expected = _new_goa_status_cache()
    if any(
        payload.get(key) != expected[key]
        for key in ("format", "version", "release_tag", "manifest_url", "download_url")
    ):
        return expected
    if not isinstance(payload.get("file_hashes"), dict):
        payload["file_hashes"] = {}
    return payload


def _write_goa_status_cache(cache_path: Path | None, payload: dict[str, Any]) -> None:
    if cache_path is None:
        return
    try:
        atomic_write_json(cache_path, payload)
    except OSError as exc:
        logger.debug("Could not update KH3 GoA status cache %s: %s", cache_path, exc)


def _goa_cache_file_key(path: Path) -> str:
    try:
        resolved = path.expanduser().resolve()
    except OSError:
        resolved = path.expanduser()
    return os.path.normcase(str(resolved))


def _goa_file_signature(path: Path) -> tuple[int, int, int] | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


def _cached_goa_file_sha256(path: Path, cache: dict[str, Any]) -> str | None:
    signature = _goa_file_signature(path)
    if signature is None:
        return None
    entry = cache.get("file_hashes", {}).get(_goa_cache_file_key(path))
    if not isinstance(entry, dict):
        return None
    sha256 = entry.get("sha256")
    if (
        entry.get("mtime_ns") != signature[0]
        or entry.get("ctime_ns") != signature[1]
        or entry.get("size") != signature[2]
        or not isinstance(sha256, str)
        or re.fullmatch(r"[0-9A-F]{64}", sha256) is None
    ):
        return None
    return sha256


def _store_goa_file_sha256(path: Path, sha256: str, cache: dict[str, Any]) -> None:
    signature = _goa_file_signature(path)
    if signature is None:
        return
    hashes = cache.setdefault("file_hashes", {})
    hashes[_goa_cache_file_key(path)] = {
        "path": str(path),
        "mtime_ns": signature[0],
        "ctime_ns": signature[1],
        "size": signature[2],
        "sha256": sha256,
    }
    if len(hashes) > 8:
        ordered = sorted(
            hashes.items(),
            key=lambda entry: int(entry[1].get("mtime_ns", 0)) if isinstance(entry[1], dict) else 0,
            reverse=True,
        )
        cache["file_hashes"] = dict(ordered[:8])


def _normalize_goa_mod_release_asset(asset: Any, version: str) -> dict[str, Any] | None:
    if not isinstance(asset, dict):
        return None
    asset_name = asset.get("name")
    if not isinstance(asset_name, str) or asset_name.casefold() != KH3_GOA_MOD_FILE_NAME.casefold():
        return None
    download_url = asset.get("browser_download_url")
    if not isinstance(download_url, str) or not download_url.strip():
        version_quoted = urllib.parse.quote(version, safe="")
        download_url = (
            f"https://github.com/{KH3_GOA_MOD_GITHUB_OWNER}/{KH3_GOA_MOD_GITHUB_REPO}/releases/download/"
            f"{version_quoted}/{KH3_GOA_MOD_FILE_NAME}"
        )
    size = asset.get("size")
    if isinstance(size, str) and size.isdigit():
        size = int(size)
    if not isinstance(size, int) or size < 0:
        size = None
    digest = asset.get("digest")
    if not isinstance(digest, str):
        return None
    digest_match = re.fullmatch(r"sha256:([0-9A-Fa-f]{64})", digest.strip())
    if digest_match is None:
        return None
    return {
        "version": version,
        "fileName": asset_name,
        "size": size,
        "sha256": digest_match.group(1).upper(),
        "url": download_url.strip(),
    }


def _normalize_goa_mod_github_release(
    raw_release: Any,
    *,
    expected_tag: str | None,
) -> dict[str, Any] | None:
    if not isinstance(raw_release, dict):
        return None
    tag_name = raw_release.get("tag_name")
    if not isinstance(tag_name, str) or not tag_name.strip():
        return None
    if expected_tag is not None and tag_name.strip() != expected_tag:
        return None
    assets = raw_release.get("assets")
    if not isinstance(assets, list):
        return None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        asset_name = asset.get("name")
        if not isinstance(asset_name, str) or asset_name.casefold() != KH3_GOA_MOD_FILE_NAME.casefold():
            continue
        return _normalize_goa_mod_release_asset(asset, tag_name.strip())
    return None


def _parse_goa_mod_release_version(version: str) -> tuple[int, int, int] | None:
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", version.strip(), flags=re.IGNORECASE)
    if match is None:
        return None
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def _select_goa_mod_github_release_manifest(
    raw_releases: Any,
    *,
    maximum_version: str,
) -> dict[str, Any] | None:
    maximum_version_tuple = _parse_goa_mod_release_version(maximum_version)
    if maximum_version_tuple is None or not isinstance(raw_releases, list):
        return None
    selected: tuple[tuple[int, int, int], dict[str, Any]] | None = None
    for raw_release in raw_releases:
        if not isinstance(raw_release, dict) or raw_release.get("draft") or raw_release.get("prerelease"):
            continue
        manifest = _normalize_goa_mod_github_release(raw_release, expected_tag=None)
        if manifest is None:
            continue
        release_version_tuple = _parse_goa_mod_release_version(manifest["version"])
        if release_version_tuple is None or release_version_tuple > maximum_version_tuple:
            continue
        if selected is None or release_version_tuple > selected[0]:
            selected = release_version_tuple, manifest
    return selected[1] if selected is not None else None


def _request_goa_mod_github_release_manifest(
    api_url: str,
    *,
    expected_tag: str | None,
) -> dict[str, Any]:
    with _open_goa_mod_url(
        api_url,
        timeout=15,
        headers={"Accept": "application/vnd.github+json", "User-Agent": KH3_GOA_MOD_GITHUB_USER_AGENT},
    ) as response:
        payload = response.read(1024 * 1024 + 1)
    if len(payload) > 1024 * 1024:
        raise ValueError("GitHub release response is larger than 1 MiB")
    manifest = _normalize_goa_mod_github_release(
        json.loads(payload.decode("utf-8")),
        expected_tag=expected_tag,
    )
    if manifest is None:
        raise ValueError(f"release is missing {KH3_GOA_MOD_FILE_NAME} with a valid sha256 digest")
    return manifest


def _request_compatible_goa_mod_github_release_manifest(
    api_url: str,
    *,
    maximum_version: str,
) -> dict[str, Any]:
    with _open_goa_mod_url(
        api_url,
        timeout=15,
        headers={"Accept": "application/vnd.github+json", "User-Agent": KH3_GOA_MOD_GITHUB_USER_AGENT},
    ) as response:
        payload = response.read(4 * 1024 * 1024 + 1)
    if len(payload) > 4 * 1024 * 1024:
        raise ValueError("GitHub releases response is larger than 4 MiB")
    manifest = _select_goa_mod_github_release_manifest(
        json.loads(payload.decode("utf-8")),
        maximum_version=maximum_version,
    )
    if manifest is None:
        raise ValueError(f"no usable release is at or below version {maximum_version}")
    return manifest


def _fetch_goa_mod_github_release_manifest() -> dict[str, Any] | None:
    if KH3_GOA_MOD_DOWNLOAD_URL != KH3_GOA_MOD_DEFAULT_DOWNLOAD_URL:
        return None
    try:
        return _request_goa_mod_github_release_manifest(
            KH3_GOA_MOD_GITHUB_RELEASE_API_URL,
            expected_tag=KH3_GOA_MOD_RELEASE_TAG,
        )
    except Exception as matching_exc:
        try:
            manifest = _request_compatible_goa_mod_github_release_manifest(
                KH3_GOA_MOD_GITHUB_RELEASES_API_URL,
                maximum_version=KH3_GOA_MOD_RELEASE_TAG,
            )
        except Exception as compatible_exc:
            logger.warning(
                "Could not find a Garden of Assemblage release for Archipelago KH3 %s. "
                "Exact-release lookup: %s. Compatible-release lookup: %s.",
                KH3_GOA_MOD_RELEASE_TAG,
                _format_goa_mod_download_error(matching_exc),
                _format_goa_mod_download_error(compatible_exc),
            )
            return None
        logger.info(
            "Garden of Assemblage: selected release %s for Archipelago KH3 %s.",
            manifest["version"],
            KH3_GOA_MOD_RELEASE_TAG,
        )
        logger.debug(
            "No Garden of Assemblage release matched Archipelago KH3 %s; release lookup details: %s",
            KH3_GOA_MOD_RELEASE_TAG,
            _format_goa_mod_download_error(matching_exc),
        )
        return manifest


def _normalize_goa_mod_manifest(raw_manifest: Any) -> dict[str, Any] | None:
    if not isinstance(raw_manifest, dict):
        return None
    file_name = raw_manifest.get("fileName")
    if not isinstance(file_name, str) or Path(file_name).name != file_name:
        file_name = KH3_GOA_MOD_FILE_NAME
    sha256 = raw_manifest.get("sha256")
    if not isinstance(sha256, str) or re.fullmatch(r"[0-9A-F]{64}", sha256.strip().upper()) is None:
        return None
    size = raw_manifest.get("size")
    if isinstance(size, str) and size.isdigit():
        size = int(size)
    if not isinstance(size, int) or size < 0:
        size = None
    download_url = raw_manifest.get("url")
    if not isinstance(download_url, str) or not download_url.strip():
        download_url = KH3_GOA_MOD_DOWNLOAD_URL
    version = raw_manifest.get("version")
    return {
        "version": version.strip() if isinstance(version, str) else "",
        "fileName": file_name,
        "size": size,
        "sha256": sha256.strip().upper(),
        "url": urllib.parse.urljoin(KH3_GOA_MOD_MANIFEST_URL, download_url.strip()),
    }


def _fetch_goa_mod_manifest() -> dict[str, Any] | None:
    if not KH3_GOA_MOD_MANIFEST_URL:
        return _fetch_goa_mod_github_release_manifest()
    try:
        with _open_goa_mod_url(KH3_GOA_MOD_MANIFEST_URL, timeout=15) as response:
            payload = response.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            raise ValueError("manifest is larger than 1 MiB")
        manifest = _normalize_goa_mod_manifest(json.loads(payload.decode("utf-8")))
        if manifest is None:
            raise ValueError("manifest is missing a valid sha256")
        return manifest
    except Exception as exc:
        logger.warning(
            "Could not check Garden of Assemblage mod manifest %s: %s",
            KH3_GOA_MOD_MANIFEST_URL,
            _format_goa_mod_download_error(exc),
        )
        return None


def _cached_goa_manifest(cache: dict[str, Any]) -> dict[str, Any] | None:
    raw_manifest = cache.get("manifest")
    return _normalize_goa_mod_manifest(raw_manifest) if isinstance(raw_manifest, dict) else None


def _goa_manifest_for_operation(
    *,
    cache_path: Path | None,
    allow_network: bool,
    force_refresh: bool,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    with _GOA_STATUS_CACHE_LOCK:
        cache = _load_goa_status_cache(cache_path)
    cached_manifest = _cached_goa_manifest(cache)
    if not allow_network:
        return cached_manifest, cache

    try:
        checked_at = float(cache.get("manifest_checked_at") or 0.0)
    except (TypeError, ValueError):
        checked_at = 0.0
    cache_age = time.time() - checked_at
    if not force_refresh and 0.0 <= cache_age < KH3_GOA_MANIFEST_CACHE_TTL_SECONDS:
        return cached_manifest, cache

    fetched_manifest = _fetch_goa_mod_manifest()
    with _GOA_STATUS_CACHE_LOCK:
        cache = _load_goa_status_cache(cache_path)
        cache["manifest_checked_at"] = time.time()
        if fetched_manifest is not None:
            cache["manifest"] = fetched_manifest
        _write_goa_status_cache(cache_path, cache)
    return fetched_manifest or _cached_goa_manifest(cache), cache


def _goa_mod_path_matches_manifest(
    path: Path,
    manifest: dict[str, Any],
    *,
    cache: dict[str, Any] | None = None,
    allow_hash: bool = True,
) -> bool | None:
    if path.name.casefold() != str(manifest["fileName"]).casefold():
        return False
    try:
        if manifest.get("size") is not None and path.stat().st_size != int(manifest["size"]):
            return False
        actual_sha256 = _cached_goa_file_sha256(path, cache) if cache is not None else None
        if actual_sha256 is None:
            if not allow_hash:
                return None
            actual_sha256 = _sha256_file(path)
            if cache is not None:
                _store_goa_file_sha256(path, actual_sha256, cache)
        return actual_sha256 == manifest["sha256"]
    except OSError as exc:
        logger.warning("Could not hash installed Garden of Assemblage mod %s: %s", path, exc)
        return False


def goa_mod_install_status(
    kh3_mods_dir: Path,
    *,
    cache_path: Path | None = None,
    allow_network: bool = True,
    allow_hash: bool = True,
    force_manifest_refresh: bool = False,
) -> dict[str, Any]:
    installed_goa_paths = _installed_goa_mod_paths(kh3_mods_dir)
    manifest, cache = _goa_manifest_for_operation(
        cache_path=cache_path,
        allow_network=allow_network,
        force_refresh=force_manifest_refresh,
    )
    status: dict[str, Any] = {
        "status": "missing",
        "installed": bool(installed_goa_paths),
        "installed_paths": installed_goa_paths,
        "expected_version": "",
        "expected_file_name": KH3_GOA_MOD_FILE_NAME,
        "expected_size": None,
        "expected_sha256": "",
        "expected_url": KH3_GOA_MOD_DOWNLOAD_URL,
    }
    if installed_goa_paths:
        status["installed_path"] = installed_goa_paths[0]
        try:
            status["installed_size"] = installed_goa_paths[0].stat().st_size
        except OSError:
            status["installed_size"] = None
    if manifest is None:
        status["status"] = "unknown" if installed_goa_paths else "missing"
        return status
    status.update(
        {
            "expected_version": manifest.get("version") or "",
            "expected_file_name": manifest.get("fileName") or KH3_GOA_MOD_FILE_NAME,
            "expected_size": manifest.get("size"),
            "expected_sha256": manifest.get("sha256") or "",
            "expected_url": manifest.get("url") or KH3_GOA_MOD_DOWNLOAD_URL,
        }
    )
    path_matches = [
        (
            path,
            _goa_mod_path_matches_manifest(
                path,
                manifest,
                cache=cache,
                allow_hash=allow_hash,
            ),
        )
        for path in installed_goa_paths
    ]
    current_path = next((path for path, matches in path_matches if matches is True), None)
    verification_deferred = any(matches is None for _path, matches in path_matches)
    status["status"] = (
        "current"
        if current_path is not None
        else "unknown"
        if verification_deferred
        else "outdated"
        if installed_goa_paths
        else "missing"
    )
    if verification_deferred:
        status["verification_deferred"] = True
    if current_path is not None:
        status["installed_path"] = current_path
        try:
            status["installed_size"] = current_path.stat().st_size
        except OSError:
            status["installed_size"] = None
    if cache_path is not None and allow_hash:
        with _GOA_STATUS_CACHE_LOCK:
            latest_cache = _load_goa_status_cache(cache_path)
            latest_cache["manifest_checked_at"] = cache.get("manifest_checked_at", 0.0)
            latest_cache["manifest"] = cache.get("manifest")
            latest_cache["file_hashes"] = cache.get("file_hashes", {})
            _write_goa_status_cache(cache_path, latest_cache)
    return status


def _remove_existing_goa_mods(kh3_mods_dir: Path, *, keep_path: Path | None = None) -> int:
    removed = 0
    keep_resolved = keep_path.resolve() if keep_path is not None else None
    for existing_path in _installed_goa_mod_paths(kh3_mods_dir):
        if keep_resolved is not None and existing_path.resolve() == keep_resolved:
            continue
        try:
            existing_path.unlink(missing_ok=True)
            removed += 1
        except OSError as exc:
            logger.warning("Could not remove stale Garden of Assemblage pak %s: %s", existing_path, exc)
    return removed


def _validate_downloaded_goa_mod(path: Path, manifest: dict[str, Any] | None) -> None:
    if manifest is None:
        return
    if manifest.get("size") is not None and path.stat().st_size != int(manifest["size"]):
        raise RuntimeError(f"downloaded GoA pak size mismatch: expected {manifest['size']}, got {path.stat().st_size}")
    actual_sha256 = _sha256_file(path)
    if actual_sha256 != manifest["sha256"]:
        raise RuntimeError(f"downloaded GoA pak sha256 mismatch: expected {manifest['sha256']}, got {actual_sha256}")


def download_goa_mod(kh3_mods_dir: Path, *, cache_path: Path | None = None) -> None:
    kh3_mods_dir.mkdir(parents=True, exist_ok=True)
    manifest, cache = _goa_manifest_for_operation(
        cache_path=cache_path,
        allow_network=True,
        force_refresh=True,
    )
    installed_goa_paths = _installed_goa_mod_paths(kh3_mods_dir)
    if manifest is not None:
        current_path = next(
            (
                path
                for path in installed_goa_paths
                if _goa_mod_path_matches_manifest(path, manifest, cache=cache) is True
            ),
            None,
        )
        if current_path is not None:
            if cache_path is not None:
                with _GOA_STATUS_CACHE_LOCK:
                    _write_goa_status_cache(cache_path, cache)
            removed = _remove_existing_goa_mods(kh3_mods_dir, keep_path=current_path)
            logger.info(
                "Garden of Assemblage mod is ready (version %s, verified); no update needed.",
                manifest.get("version") or "unknown",
            )
            logger.debug(
                "Verified Garden of Assemblage mod at %s (sha256 %s).",
                current_path,
                manifest["sha256"][:8],
            )
            if removed:
                logger.info("Removed %s older Garden of Assemblage pak(s).", removed)
            return
    elif installed_goa_paths:
        logger.info(
            "Garden of Assemblage mod is installed under %s, but the version manifest could not be checked; "
            "leaving the existing GoA pak in place.",
            kh3_mods_dir,
        )
        return

    file_name = str(manifest["fileName"]) if manifest is not None else KH3_GOA_MOD_FILE_NAME
    download_url = str(manifest["url"]) if manifest is not None else KH3_GOA_MOD_DOWNLOAD_URL
    target_path = kh3_mods_dir / file_name
    temp_path = kh3_mods_dir / f"{file_name}.download"
    try:
        temp_path.unlink(missing_ok=True)
        logger.info("Downloading Garden of Assemblage mod to %s", target_path)
        _download_goa_mod_file(download_url, temp_path)
        _validate_downloaded_goa_mod(temp_path, manifest)
        temp_path.replace(target_path)
        if manifest is not None and cache_path is not None:
            _store_goa_file_sha256(target_path, manifest["sha256"], cache)
            with _GOA_STATUS_CACHE_LOCK:
                _write_goa_status_cache(cache_path, cache)
        removed = _remove_existing_goa_mods(kh3_mods_dir, keep_path=target_path)
        if manifest is not None:
            logger.info(
                "Garden of Assemblage mod installed and verified (version %s).",
                manifest.get("version") or "unknown",
            )
        else:
            logger.info("Garden of Assemblage mod installed successfully.")
        logger.debug("Installed Garden of Assemblage mod at %s.", target_path)
        if removed:
            logger.info("Removed %s older Garden of Assemblage pak(s).", removed)
    except Exception as exc:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        logger.warning(
            "Could not download Garden of Assemblage mod to %s: %s",
            target_path,
            _format_goa_mod_download_error(exc),
        )


__all__ = [
    "KH3_GOA_MOD_DEFAULT_DOWNLOAD_URL",
    "KH3_GOA_MOD_DOWNLOAD_URL",
    "KH3_GOA_MOD_FILE_NAME",
    "KH3_GOA_MOD_GITHUB_OWNER",
    "KH3_GOA_MOD_GITHUB_RELEASE_API_URL",
    "KH3_GOA_MOD_GITHUB_RELEASES_API_URL",
    "KH3_GOA_MOD_GITHUB_REPO",
    "KH3_GOA_MOD_GITHUB_USER_AGENT",
    "KH3_GOA_MOD_MANIFEST_FILE_NAME",
    "KH3_GOA_MOD_MANIFEST_URL",
    "KH3_GOA_MOD_PATTERN",
    "KH3_GOA_MOD_RELEASE_TAG",
    "KH3_GOA_MOD_RELEASE_TAG_QUOTED",
    "KH3_GOA_STATUS_CACHE_FORMAT",
    "KH3_GOA_STATUS_CACHE_VERSION",
    "download_goa_mod",
    "goa_mod_install_status",
    "goa_mod_status_cache_path",
]

"""Headless KH3 save planning, backup, restore, and cleanup operations."""

from __future__ import annotations

import filecmp
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

KH3_SAFE_SAVE_FILE_SUFFIXES = {".cfg", ".ini", ".json", ".log", ".txt", ".vdf", ".xml"}
KH3_MODLOADER_SAVE_FILE_NAME = "ModLoaderSaves.sav"
KH3_SAFE_SAVE_FILE_NAMES = {"steam_autocloud.vdf", KH3_MODLOADER_SAVE_FILE_NAME.casefold()}
KH3_VANILLA_SAVE_BACKUP_SUFFIX = "vanilla-backup"
_KH3_ACCOUNT_DIRECTORY_PATTERN = re.compile(r"(?:\d{16,32}|[0-9a-f]{32})", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class PlannedMove:
    """One explicit source-to-destination move in a save operation."""

    source: Path
    destination: Path


@dataclass(frozen=True, slots=True)
class SaveCleanupPlan:
    """Read-only calculation of every target in a save cleanup or backup."""

    operation: str
    status: str
    save_dir: Path
    archive_dir: Path | None = None
    moves: tuple[PlannedMove, ...] = ()
    deletes: tuple[Path, ...] = ()
    kept_files: tuple[Path, ...] = ()
    dirs_to_remove: tuple[Path, ...] = ()
    remove_root: bool = False
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SaveRestorePlan:
    """Read-only calculation of current-save archival and vanilla restore."""

    status: str
    save_dir: Path
    backup_dir: Path
    current_cleanup: SaveCleanupPlan | None = None
    restores: tuple[PlannedMove, ...] = ()
    deletes: tuple[Path, ...] = ()
    dirs_to_remove: tuple[Path, ...] = ()
    remove_backup_root: bool = False
    errors: tuple[str, ...] = ()


def safe_save_archive_label(value: str | None) -> str:
    label = str(value or "Vanilla").strip() or "Vanilla"
    label = re.sub(r"[^A-Za-z0-9._-]+", "_", label).strip("._-")
    return label or "Vanilla"


def is_safe_kh3_save_file(path: Path) -> bool:
    return path.name.casefold() in KH3_SAFE_SAVE_FILE_NAMES or path.suffix.casefold() in KH3_SAFE_SAVE_FILE_SUFFIXES


def is_modloader_save_file(path: Path) -> bool:
    return path.name.casefold() == KH3_MODLOADER_SAVE_FILE_NAME.casefold()


def modloader_shared_save_path(save_dir: Path) -> Path:
    """Return the persistent ModLoader save path outside a store account-id directory."""

    save_dir = save_dir.expanduser().resolve()
    shared_root = save_dir.parent
    if (
        save_dir.name.casefold() == "savegames"
        and _KH3_ACCOUNT_DIRECTORY_PATTERN.fullmatch(save_dir.parent.name) is not None
    ):
        shared_root = save_dir.parent.parent
    return shared_root / KH3_MODLOADER_SAVE_FILE_NAME


def _legacy_modloader_save_candidates(save_dir: Path) -> list[Path]:
    if not save_dir.parent.is_dir():
        return []
    prefix = f"{save_dir.name}-".casefold()
    candidates: list[Path] = []
    try:
        siblings = tuple(save_dir.parent.iterdir())
    except OSError:
        return []
    for sibling in siblings:
        if not sibling.is_dir() or not sibling.name.casefold().startswith(prefix):
            continue
        candidate = sibling / KH3_MODLOADER_SAVE_FILE_NAME
        if candidate.is_file():
            candidates.append(candidate)

    def newest_first(path: Path) -> tuple[int, int, str]:
        archive_timestamp = 0
        timestamp_match = re.search(r"(\d{8})-(\d{6})(?:-\d+)?$", path.parent.name)
        if timestamp_match is not None:
            archive_timestamp = int("".join(timestamp_match.groups()))
        try:
            modified = path.stat().st_mtime_ns
        except OSError:
            modified = 0
        return archive_timestamp, modified, path.parent.name.casefold()

    return sorted(candidates, key=newest_first, reverse=True)


def _atomic_copy_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )
    os.close(descriptor)
    temporary_path = Path(temporary_name)
    try:
        shutil.copy2(source, temporary_path)
        os.replace(temporary_path, destination)
    finally:
        try:
            temporary_path.unlink()
        except OSError:
            pass


def sync_modloader_save_file(save_dir: Path) -> dict[str, Any]:
    """Synchronize ModLoader settings while treating the active SaveGames copy as authoritative."""

    save_dir = save_dir.expanduser().resolve()
    active_path = save_dir / KH3_MODLOADER_SAVE_FILE_NAME
    shared_path = modloader_shared_save_path(save_dir)
    copied_to_active = False
    copied_to_shared = False
    source_path: Path | None = None
    status = "missing"
    errors: list[str] = []

    try:
        if active_path.exists():
            if not active_path.is_file():
                raise OSError(f"Active ModLoader save is not a file: {active_path}")
            source_path = active_path
            if shared_path.exists() and not shared_path.is_file():
                raise OSError(f"Shared ModLoader save is not a file: {shared_path}")
            if shared_path.is_file() and filecmp.cmp(active_path, shared_path, shallow=False):
                status = "current"
            else:
                _atomic_copy_file(active_path, shared_path)
                copied_to_shared = True
                status = "updated_shared"
        elif shared_path.exists():
            if not shared_path.is_file():
                raise OSError(f"Shared ModLoader save is not a file: {shared_path}")
            source_path = shared_path
            _atomic_copy_file(shared_path, active_path)
            copied_to_active = True
            status = "restored"
        else:
            candidates = _legacy_modloader_save_candidates(save_dir)
            if candidates:
                source_path = candidates[0]
                _atomic_copy_file(source_path, shared_path)
                copied_to_shared = True
                _atomic_copy_file(shared_path, active_path)
                copied_to_active = True
                status = "migrated"
    except OSError as exc:
        status = "partial" if copied_to_active or copied_to_shared else "error"
        errors.append(f"ModLoader save sync: {exc}")

    return {
        "status": status,
        "active_path": str(active_path),
        "shared_path": str(shared_path),
        "source_path": str(source_path) if source_path is not None else None,
        "copied_to_active": copied_to_active,
        "copied_to_shared": copied_to_shared,
        "errors": errors,
    }


def _attach_modloader_sync_result(result: dict[str, Any], sync_result: dict[str, Any]) -> dict[str, Any]:
    merged = dict(result)
    merged["modloader_save"] = sync_result
    sync_errors = sync_result.get("errors") if isinstance(sync_result.get("errors"), list) else []
    if sync_errors:
        merged["errors"] = [*sync_errors, *list(merged.get("errors", []))]
        merged["status"] = "partial"
    return merged


def _unique_save_archive_dir(save_dir: Path, label: str, *, now: datetime | None = None) -> Path:
    timestamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    base = save_dir.parent / f"{save_dir.name}-{safe_save_archive_label(label)}-{timestamp}"
    if not base.exists():
        return base
    index = 2
    while True:
        candidate = base.with_name(f"{base.name}-{index}")
        if not candidate.exists():
            return candidate
        index += 1


def vanilla_save_backup_dir(save_dir: Path) -> Path:
    save_dir = save_dir.expanduser().resolve()
    return save_dir.parent / f"{save_dir.name}-{KH3_VANILLA_SAVE_BACKUP_SUFFIX}"


def _save_tree_files(save_dir: Path) -> list[Path]:
    return sorted((path for path in save_dir.rglob("*") if path.is_file()), reverse=True)


def _save_tree_dirs(save_dir: Path) -> tuple[Path, ...]:
    return tuple(sorted((path for path in save_dir.rglob("*") if path.is_dir()), reverse=True))


def delete_confirmed_save_files(save_dir: Path) -> dict[str, Any]:
    """Delete only save payloads in the confirmed directory, never linked subtrees."""
    root = save_dir.expanduser().resolve()
    if root == Path(root.anchor):
        raise ValueError("A drive root cannot be used as a save directory.")
    if not root.exists():
        return {"removed_files": 0, "errors": []}
    if not root.is_dir():
        raise ValueError(f"Not a save directory: {root}")
    candidates = []
    for directory, subdirs, files in os.walk(root, followlinks=False):
        parent = Path(directory)
        subdirs[:] = [name for name in subdirs if not (parent / name).is_symlink()
                      and not getattr(parent / name, "is_junction", lambda: False)()]
        for name in files:
            path = parent / name
            if path.suffix.lower() not in {".sav", ".bin"} or is_safe_kh3_save_file(path):
                continue
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f"Save file points outside the confirmed directory: {path}")
            candidates.append(path)
    removed = 0
    errors = []
    for path in candidates:
        try:
            # Recheck containment immediately before each unlink.
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(f"Save path changed: {path}")
            path.unlink()
            removed += 1
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    return {"removed_files": removed, "errors": errors}


def plan_delete_save_files(
    save_dir: Path,
    *,
    preserve_root: bool = True,
    archive_label: str | None = None,
    backup_current_save: bool = True,
    now: datetime | None = None,
) -> SaveCleanupPlan:
    """Calculate a save cleanup without modifying files; a removed root includes settings-style files."""

    save_dir = save_dir.expanduser().resolve()
    if not save_dir.exists():
        return SaveCleanupPlan("delete", "missing", save_dir)
    if not save_dir.is_dir():
        return SaveCleanupPlan("delete", "not_directory", save_dir, errors=(f"Not a directory: {save_dir}",))

    archive_dir = _unique_save_archive_dir(save_dir, archive_label or "Vanilla", now=now)
    moves: list[PlannedMove] = []
    deletes: list[Path] = []
    kept: list[Path] = []
    for path in _save_tree_files(save_dir):
        safe_file = is_safe_kh3_save_file(path)
        if safe_file and preserve_root:
            kept.append(path)
        elif backup_current_save and not safe_file:
            moves.append(PlannedMove(path, archive_dir / path.relative_to(save_dir)))
        else:
            deletes.append(path)
    return SaveCleanupPlan(
        operation="delete",
        status="ready",
        save_dir=save_dir,
        archive_dir=archive_dir if backup_current_save else None,
        moves=tuple(moves),
        deletes=tuple(deletes),
        kept_files=tuple(kept),
        dirs_to_remove=_save_tree_dirs(save_dir),
        remove_root=not preserve_root,
    )


def _base_delete_result(plan: SaveCleanupPlan, status: str) -> dict[str, Any]:
    return {
        "status": status,
        "save_dir": str(plan.save_dir),
        "removed_files": 0,
        "removed_dirs": 0,
        "archived_files": 0,
        "kept_files": 0,
        "archive_dir": None,
        "errors": list(plan.errors),
    }


def execute_save_cleanup_plan(plan: SaveCleanupPlan) -> dict[str, Any]:
    """Apply a previously calculated cleanup plan and report legacy results."""

    if plan.status != "ready":
        return _base_delete_result(plan, plan.status)
    errors: list[str] = []
    archived_files = 0
    removed_files = 0
    removed_dirs = 0
    for move in plan.moves:
        try:
            move.destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(move.source), str(move.destination))
            archived_files += 1
        except OSError as exc:
            errors.append(f"{move.source}: {exc}")
    for path in plan.deletes:
        try:
            path.unlink()
            removed_files += 1
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    for path in plan.dirs_to_remove:
        try:
            path.rmdir()
            removed_dirs += 1
        except OSError:
            pass
    if plan.remove_root and not any(plan.save_dir.iterdir()):
        try:
            plan.save_dir.rmdir()
            removed_dirs += 1
        except OSError as exc:
            errors.append(f"{plan.save_dir}: {exc}")
    return {
        "status": "ok" if not errors else "partial",
        "save_dir": str(plan.save_dir),
        "removed_files": removed_files,
        "archived_files": archived_files,
        "kept_files": len(plan.kept_files),
        "removed_dirs": removed_dirs,
        "archive_dir": str(plan.archive_dir) if archived_files and plan.archive_dir is not None else None,
        "errors": errors,
    }


def delete_save_files(
    save_dir: Path,
    *,
    preserve_root: bool = True,
    archive_label: str | None = None,
    backup_current_save: bool = True,
) -> dict[str, Any]:
    sync_result = sync_modloader_save_file(save_dir)
    sync_errors = sync_result.get("errors") if isinstance(sync_result.get("errors"), list) else []
    plan = plan_delete_save_files(
        save_dir,
        preserve_root=preserve_root or bool(sync_errors),
        archive_label=archive_label,
        backup_current_save=backup_current_save,
    )
    return _attach_modloader_sync_result(execute_save_cleanup_plan(plan), sync_result)


def plan_backup_vanilla_save_files(save_dir: Path) -> SaveCleanupPlan:
    """Calculate vanilla-save moves to the protected backup directory."""

    save_dir = save_dir.expanduser().resolve()
    backup_dir = vanilla_save_backup_dir(save_dir)
    if not save_dir.exists():
        return SaveCleanupPlan("backup", "missing", save_dir, archive_dir=backup_dir)
    if not save_dir.is_dir():
        return SaveCleanupPlan(
            "backup", "not_directory", save_dir, archive_dir=backup_dir, errors=(f"Not a directory: {save_dir}",)
        )
    if backup_dir.exists() and any(backup_dir.rglob("*")):
        return SaveCleanupPlan("backup", "exists", save_dir, archive_dir=backup_dir)

    moves: list[PlannedMove] = []
    kept: list[Path] = []
    for path in _save_tree_files(save_dir):
        if is_safe_kh3_save_file(path):
            kept.append(path)
        else:
            moves.append(PlannedMove(path, backup_dir / path.relative_to(save_dir)))
    return SaveCleanupPlan(
        operation="backup",
        status="ready",
        save_dir=save_dir,
        archive_dir=backup_dir,
        moves=tuple(moves),
        kept_files=tuple(kept),
        dirs_to_remove=_save_tree_dirs(save_dir),
    )


def execute_vanilla_save_backup_plan(plan: SaveCleanupPlan) -> dict[str, Any]:
    """Apply a vanilla backup plan while preserving the established report."""

    backup_dir = plan.archive_dir
    if plan.status != "ready":
        return {
            "status": plan.status,
            "save_dir": str(plan.save_dir),
            "backup_dir": str(backup_dir) if backup_dir is not None else None,
            "moved_files": 0,
            "kept_files": 0,
            "removed_dirs": 0,
            "errors": list(plan.errors),
        }
    errors: list[str] = []
    moved_files = 0
    removed_dirs = 0
    for move in plan.moves:
        try:
            move.destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(move.source), str(move.destination))
            moved_files += 1
        except OSError as exc:
            errors.append(f"{move.source}: {exc}")
    for path in plan.dirs_to_remove:
        try:
            path.rmdir()
            removed_dirs += 1
        except OSError:
            pass
    return {
        "status": "ok" if not errors else "partial",
        "save_dir": str(plan.save_dir),
        "backup_dir": str(backup_dir) if moved_files or (backup_dir is not None and backup_dir.exists()) else None,
        "moved_files": moved_files,
        "kept_files": len(plan.kept_files),
        "removed_dirs": removed_dirs,
        "errors": errors,
    }


def backup_vanilla_save_files(save_dir: Path) -> dict[str, Any]:
    sync_result = sync_modloader_save_file(save_dir)
    result = execute_vanilla_save_backup_plan(plan_backup_vanilla_save_files(save_dir))
    return _attach_modloader_sync_result(result, sync_result)


def plan_restore_vanilla_save_files(save_dir: Path, *, now: datetime | None = None) -> SaveRestorePlan:
    """Calculate current-save archival and vanilla restoration without writes."""

    save_dir = save_dir.expanduser().resolve()
    backup_dir = vanilla_save_backup_dir(save_dir)
    if not backup_dir.exists():
        return SaveRestorePlan("missing", save_dir, backup_dir)
    if not backup_dir.is_dir():
        return SaveRestorePlan("not_directory", save_dir, backup_dir, errors=(f"Not a directory: {backup_dir}",))
    backup_files = _save_tree_files(backup_dir)
    duplicate_modloader_files: list[Path] = []
    restorable_files: list[Path] = []
    for path in backup_files:
        destination = save_dir / path.relative_to(backup_dir)
        if is_modloader_save_file(path) and destination.is_file():
            duplicate_modloader_files.append(path)
        else:
            restorable_files.append(path)
    if not restorable_files:
        return SaveRestorePlan(
            "empty",
            save_dir,
            backup_dir,
            deletes=tuple(duplicate_modloader_files),
            dirs_to_remove=_save_tree_dirs(backup_dir),
            remove_backup_root=True,
        )
    current_cleanup = plan_delete_save_files(
        save_dir,
        archive_label="AP_Restore",
        backup_current_save=True,
        now=now,
    )
    restores = tuple(PlannedMove(path, save_dir / path.relative_to(backup_dir)) for path in restorable_files)
    return SaveRestorePlan(
        "ready",
        save_dir,
        backup_dir,
        current_cleanup=current_cleanup,
        restores=restores,
        deletes=tuple(duplicate_modloader_files),
        dirs_to_remove=_save_tree_dirs(backup_dir),
        remove_backup_root=True,
    )


def _empty_restore_result(plan: SaveRestorePlan) -> dict[str, Any]:
    errors = list(plan.errors)
    removed_files = 0
    removed_dirs = 0
    for path in plan.deletes:
        try:
            path.unlink()
            removed_files += 1
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    for path in plan.dirs_to_remove:
        try:
            path.rmdir()
            removed_dirs += 1
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if plan.remove_backup_root:
        try:
            plan.backup_dir.rmdir()
            removed_dirs += 1
        except OSError as exc:
            errors.append(f"{plan.backup_dir}: {exc}")
    return {
        "status": "empty" if not errors else "partial",
        "save_dir": str(plan.save_dir),
        "backup_dir": str(plan.backup_dir),
        "restored_files": 0,
        "removed_files": removed_files,
        "removed_dirs": removed_dirs,
        "archived_current_files": 0,
        "archive_dir": None,
        "errors": errors,
    }


def execute_vanilla_save_restore_plan(plan: SaveRestorePlan) -> dict[str, Any]:
    """Apply an explicit restore plan and retain legacy collision behavior."""

    if plan.status == "empty":
        return _empty_restore_result(plan)
    if plan.status != "ready" or plan.current_cleanup is None:
        return {
            "status": plan.status,
            "save_dir": str(plan.save_dir),
            "backup_dir": str(plan.backup_dir),
            "restored_files": 0,
            "removed_dirs": 0,
            "archived_current_files": 0,
            "archive_dir": None,
            "errors": list(plan.errors),
        }
    current_result = execute_save_cleanup_plan(plan.current_cleanup)
    plan.save_dir.mkdir(parents=True, exist_ok=True)
    errors = list(current_result.get("errors", []))
    restored_files = 0
    removed_files = 0
    removed_dirs = int(current_result.get("removed_dirs", 0))
    for move in plan.restores:
        try:
            if move.destination.exists():
                errors.append(f"{move.destination}: restore destination already exists")
                continue
            move.destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(move.source), str(move.destination))
            restored_files += 1
        except OSError as exc:
            errors.append(f"{move.source}: {exc}")
    for path in plan.deletes:
        try:
            path.unlink()
            removed_files += 1
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    for path in plan.dirs_to_remove:
        try:
            path.rmdir()
            removed_dirs += 1
        except OSError:
            pass
    try:
        plan.backup_dir.rmdir()
        removed_dirs += 1
    except OSError:
        pass
    return {
        "status": "ok" if not errors else "partial",
        "save_dir": str(plan.save_dir),
        "backup_dir": str(plan.backup_dir),
        "restored_files": restored_files,
        "removed_files": removed_files,
        "removed_dirs": removed_dirs,
        "archived_current_files": int(current_result.get("archived_files", 0)),
        "archive_dir": current_result.get("archive_dir"),
        "errors": errors,
    }


def restore_vanilla_save_files(save_dir: Path) -> dict[str, Any]:
    sync_result = sync_modloader_save_file(save_dir)
    result = execute_vanilla_save_restore_plan(plan_restore_vanilla_save_files(save_dir))
    return _attach_modloader_sync_result(result, sync_result)


def find_save_backup_dirs(save_dir: Path) -> list[Path]:
    save_dir = save_dir.expanduser().resolve()
    if not save_dir.parent.is_dir():
        return []
    prefix = f"{save_dir.name}-"
    return sorted(path for path in save_dir.parent.iterdir() if path.is_dir() and path.name.startswith(prefix))


def delete_save_files_and_backups(
    save_dir: Path,
    *,
    preserve_root: bool = True,
    archive_label: str | None = None,
    backup_current_save: bool = True,
) -> dict[str, Any]:
    active_result = delete_save_files(
        save_dir,
        preserve_root=preserve_root,
        archive_label=archive_label,
        backup_current_save=backup_current_save,
    )
    errors = list(active_result.get("errors", []))
    archive_dirs = [active_result["archive_dir"]] if isinstance(active_result.get("archive_dir"), str) else []
    return {
        "status": "ok" if not errors else "partial",
        "save_dir": str(save_dir.expanduser().resolve()),
        "removed_files": int(active_result.get("removed_files", 0)),
        "archived_files": int(active_result.get("archived_files", 0)),
        "kept_files": int(active_result.get("kept_files", 0)),
        "removed_dirs": int(active_result.get("removed_dirs", 0)),
        "removed_backup_dirs": 0,
        "archive_dirs": archive_dirs,
        "archive_dir": archive_dirs[0] if archive_dirs else None,
        "errors": errors,
        "targets": [active_result],
    }


def summarize_save_directory(save_dir: Path) -> dict[str, int]:
    save_dir = save_dir.expanduser().resolve()
    active_files = 0
    safe_files = 0
    if save_dir.is_dir():
        for path in save_dir.rglob("*"):
            if not path.is_file():
                continue
            if is_safe_kh3_save_file(path):
                safe_files += 1
            else:
                active_files += 1
    return {
        "active_files": active_files,
        "safe_files": safe_files,
        "backup_dirs": len(find_save_backup_dirs(save_dir)),
    }


__all__ = [
    "KH3_MODLOADER_SAVE_FILE_NAME",
    "KH3_SAFE_SAVE_FILE_NAMES",
    "KH3_SAFE_SAVE_FILE_SUFFIXES",
    "KH3_VANILLA_SAVE_BACKUP_SUFFIX",
    "PlannedMove",
    "SaveCleanupPlan",
    "SaveRestorePlan",
    "backup_vanilla_save_files",
    "delete_save_files",
    "delete_save_files_and_backups",
    "execute_save_cleanup_plan",
    "execute_vanilla_save_backup_plan",
    "execute_vanilla_save_restore_plan",
    "find_save_backup_dirs",
    "is_modloader_save_file",
    "is_safe_kh3_save_file",
    "modloader_shared_save_path",
    "plan_backup_vanilla_save_files",
    "plan_delete_save_files",
    "plan_restore_vanilla_save_files",
    "restore_vanilla_save_files",
    "safe_save_archive_label",
    "summarize_save_directory",
    "sync_modloader_save_file",
    "vanilla_save_backup_dir",
]

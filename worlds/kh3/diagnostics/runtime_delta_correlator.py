from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from ..Data import load_extracted_data, normalize_locations
from ..RuntimeReader import KH3RuntimeSavepointReader, extract_level_id
from .chest_diff_analyzer import (
    KNOWN_LARGE_CHEST_WINDOWS,
    KNOWN_SHARED_WINDOWS,
    KNOWN_SMALL_CHEST_WINDOWS,
    annotate_windows,
    classify_known_patterns,
    parse_inventory_type_enum,
)
from .save_diff import diff_snapshots

DEFAULT_TARGET_FILE = "kh3sv2/data/KHIII_slot1.bin"

WORLD_CODE_TO_WORLD_NAME = {
    "AA": "100 Acre Wood",
    "BX": "San Fransokyo",
    "CA": "The Caribbean",
    "DW": "Dark World",
    "EH": "Data Battles",
    "FZ": "Arendelle",
    "HE": "Olympus",
    "KG": "Keyblade Graveyard",
    "MI": "Monstropolis",
    "PO": "100 Acre Wood",
    "RG": "Kingdom of Corona",
    "TT": "Twilight Town",
    "TS": "Toy Box",
    "WO": "100 Acre Wood",
    "YO": "Unreality",
}

LEVEL_PREFIX_TO_WORLD_NAME = {
    "aa": "100 Acre Wood",
    "bx": "San Fransokyo",
    "ca": "The Caribbean",
    "dw": "Dark World",
    "eh": "Data Battles",
    "fz": "Arendelle",
    "he": "Olympus",
    "kg": "Keyblade Graveyard",
    "mi": "Monstropolis",
    "po": "100 Acre Wood",
    "rg": "Kingdom of Corona",
    "tt": "Twilight Town",
    "ts": "Toy Box",
    "wo": "100 Acre Wood",
    "yo": "Unreality",
}

SAVEPOINT_PROXIMITY_PHRASES = (
    "near save point",
    "close to save point",
    "before save point",
    "after save point",
    "platform near save point",
    "near moogle shop",
)


def make_bridge_key(location: dict[str, Any]) -> str:
    return f"{location['source_table']}:{location['source_id']}"


def overlaps(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return max(left[0], right[0]) < min(left[1], right[1])


def _default_inventory_type_path() -> Path | None:
    workspace_root = Path(__file__).resolve().parents[4]
    candidate = workspace_root / "KingdomSaveEditor" / "KHSave.Lib3" / "Types" / "InventoryType.cs"
    if candidate.exists():
        return candidate
    return None


def _default_chest_descriptions_path() -> Path:
    return Path(__file__).resolve().parent / "data" / "chest_location_descriptions.json"


def _resolve_runtime_context(
    runtime_state_path: Path | None,
    save_dir: str | None,
    process_name: str,
    pid: int | None,
) -> dict[str, Any]:
    if runtime_state_path:
        return json.loads(runtime_state_path.read_text(encoding="utf-8"))
    return KH3RuntimeSavepointReader(
        save_dir=save_dir,
        process_name=process_name,
        pid=pid,
    ).build_snapshot()


def _resolve_active_world_name(runtime_snapshot: dict[str, Any]) -> str | None:
    world_code = runtime_snapshot.get("world_code")
    if isinstance(world_code, str):
        mapped = WORLD_CODE_TO_WORLD_NAME.get(world_code.upper())
        if mapped:
            return mapped

    level_path = runtime_snapshot.get("active_level_path")
    if isinstance(level_path, str):
        parts = [part for part in level_path.split("/") if part]
        for index, part in enumerate(parts):
            if part.lower() == "levels" and index + 1 < len(parts):
                return LEVEL_PREFIX_TO_WORLD_NAME.get(parts[index + 1].lower())
    return None


def _resolve_active_level_id(runtime_snapshot: dict[str, Any]) -> str | None:
    active_level_id = runtime_snapshot.get("active_level_id")
    if isinstance(active_level_id, str) and active_level_id:
        return active_level_id
    level_path = runtime_snapshot.get("active_level_path")
    if isinstance(level_path, str):
        return extract_level_id(level_path)
    return None


def load_chest_location_descriptions(source_path: Path | None) -> dict[str, dict[str, str]]:
    if source_path is None or not source_path.exists():
        return {}

    catalog = json.loads(source_path.read_text(encoding="utf-8"))
    if (
        catalog.get("format") != "kh3_location_descriptions"
        or catalog.get("format_version") != 1
        or catalog.get("location_type") != "treasure"
    ):
        raise ValueError(f"Unsupported KH3 chest description catalog: {source_path}")
    results: dict[str, dict[str, str]] = {}
    for location in catalog["locations"]:
        description = location.get("location_description")
        if description:
            key = location["ap_location_name"].removeprefix(f"{location['world']} - ")
            results.setdefault(location["source_table"], {})[key] = description
    return results


def _load_changed_windows(diff_report: dict[str, Any], target_file: str) -> list[tuple[int, int]]:
    file_report = diff_report.get("changed_files", {}).get(target_file)
    if not file_report:
        return []
    return [
        (window["start"], window["end"])
        for window in file_report.get("merged_windows", [])
    ]


def _infer_chest_size(windows: list[tuple[int, int]]) -> str:
    has_small = any(any(overlaps(window, known) for known in KNOWN_SMALL_CHEST_WINDOWS) for window in windows)
    has_large = any(any(overlaps(window, known) for known in KNOWN_LARGE_CHEST_WINDOWS) for window in windows)
    if has_small and not has_large:
        return "small"
    if has_large and not has_small:
        return "large"
    if has_small and has_large:
        return "mixed"
    return "unknown"


def _inventory_item_names(semantic_windows: list[dict[str, Any]]) -> list[str]:
    results: list[str] = []
    for window in semantic_windows:
        for entry in window.get("inventory_entries", []):
            label = entry.get("label")
            if isinstance(label, str) and label not in results:
                results.append(label)
    return results


def _sections(semantic_windows: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for window in semantic_windows:
        for section in window.get("sections", []):
            name = section.get("name")
            if isinstance(name, str) and name not in seen:
                seen.append(name)
    return seen


def _candidate_chest_size(location: dict[str, Any]) -> str:
    source_id = location.get("source_id", "")
    if "_LBOX_" in source_id:
        return "large"
    if "_SBOX_" in source_id:
        return "small"
    return "unknown"


def _candidate_reasons(
    candidate: dict[str, Any],
    inferred_chest_size: str,
    observed_item_names: list[str],
    active_level_name: str | None,
    location_description: str | None,
    active_player_start: str | None,
    active_route_name: str | None,
) -> tuple[int, list[str]]:
    score = 50
    reasons = ["active world matches runtime context"]
    if active_level_name and location_description:
        if active_level_name.lower() in location_description.lower():
            score += 35
            reasons.append(f"location description matches active subarea {active_level_name}")
        else:
            score -= 30
            reasons.append(f"location description conflicts with active subarea {active_level_name}")

    if active_player_start and location_description:
        lowered = location_description.lower()
        if any(phrase in lowered for phrase in SAVEPOINT_PROXIMITY_PHRASES):
            score += 15
            reasons.append("location description suggests the chest is adjacent to the current savepoint route")

    if active_route_name and location_description:
        if active_route_name.lower() in location_description.lower():
            score += 20
            reasons.append(f"location description matches active route {active_route_name}")
        else:
            score -= 10
            reasons.append(f"location description conflicts with active route {active_route_name}")

    chest_size = _candidate_chest_size(candidate)
    if inferred_chest_size != "unknown":
        if chest_size == inferred_chest_size:
            score += 25
            reasons.append(f"chest size matches inferred {inferred_chest_size} signature")
        elif chest_size != "unknown":
            score -= 20
            reasons.append(f"chest size conflicts with inferred {inferred_chest_size} signature")

    vanilla_item_name = candidate.get("vanilla_item_name")
    if vanilla_item_name and vanilla_item_name in observed_item_names:
        score += 10
        reasons.append("vanilla reward name overlaps current inventory delta")

    return score, reasons


def _candidate_chest_key(location: dict[str, Any]) -> str:
    prefix = f"{location['world']} - "
    if location["name"].startswith(prefix):
        return location["name"][len(prefix):]
    return location["name"]


def _candidate_location_description(
    location: dict[str, Any],
    chest_descriptions: dict[str, dict[str, str]],
) -> str | None:
    table_entries = chest_descriptions.get(location["source_table"], {})
    return table_entries.get(_candidate_chest_key(location))


def correlate_diff(
    diff_report: dict[str, Any],
    runtime_snapshot: dict[str, Any],
    inventory_type_path: Path | None,
    chest_descriptions_path: Path | None,
    target_file: str,
    chest_size_override: str | None = None,
) -> dict[str, Any]:
    inventory_type_path = inventory_type_path or _default_inventory_type_path()
    chest_descriptions_path = chest_descriptions_path or _default_chest_descriptions_path()
    changed_windows = _load_changed_windows(diff_report, target_file)
    inventory_types = parse_inventory_type_enum(inventory_type_path)
    chest_descriptions = load_chest_location_descriptions(chest_descriptions_path)
    semantic_windows = annotate_windows(changed_windows, inventory_types)
    active_world_name = _resolve_active_world_name(runtime_snapshot)
    active_level_id = _resolve_active_level_id(runtime_snapshot)
    active_level_name = runtime_snapshot.get("active_level_name")
    active_player_start = runtime_snapshot.get("active_player_start")
    active_route_name = runtime_snapshot.get("active_route_name")
    inferred_chest_size = _infer_chest_size(changed_windows)
    effective_chest_size = chest_size_override or inferred_chest_size
    observed_item_names = _inventory_item_names(semantic_windows)
    changed_sections = _sections(semantic_windows)

    all_locations = normalize_locations(load_extracted_data())
    treasure_candidates = [
        location
        for location in all_locations
        if location["type"] == "treasure" and (active_world_name is None or location["world"] == active_world_name)
    ]

    ranked_candidates: list[dict[str, Any]] = []
    for location in treasure_candidates:
        location_description = _candidate_location_description(location, chest_descriptions)
        score, reasons = _candidate_reasons(
            location,
            effective_chest_size,
            observed_item_names,
            active_level_name if isinstance(active_level_name, str) else None,
            location_description,
            active_player_start if isinstance(active_player_start, str) else None,
            active_route_name if isinstance(active_route_name, str) else None,
        )
        ranked_candidates.append(
            {
                "name": location["name"],
                "world": location["world"],
                "bridge_key": make_bridge_key(location),
                "source_table": location["source_table"],
                "source_id": location["source_id"],
                "location_description": location_description,
                "chest_size": _candidate_chest_size(location),
                "vanilla_item_name": location.get("vanilla_item_name"),
                "score": score,
                "reasons": reasons,
            }
        )

    ranked_candidates.sort(
        key=lambda item: (
            -item["score"],
            item["chest_size"] != effective_chest_size if effective_chest_size != "unknown" else False,
            item["name"],
        )
    )

    analysis_identity = {
        "target_file": target_file,
        "active_world_name": active_world_name,
        "active_level_id": active_level_id,
        "active_level_name": active_level_name,
        "active_route_name": active_route_name,
        "active_player_start": active_player_start,
        "changed_windows": [{"start": start, "end": end} for start, end in changed_windows],
        "effective_chest_size": effective_chest_size,
    }
    analysis_key = hashlib.sha1(
        json.dumps(analysis_identity, sort_keys=True).encode("utf-8")
    ).hexdigest()

    top_candidate = ranked_candidates[0] if ranked_candidates else None
    runner_up = ranked_candidates[1] if len(ranked_candidates) > 1 else None
    top_score = top_candidate["score"] if top_candidate else None
    runner_up_score = runner_up["score"] if runner_up else None
    score_margin = (top_score - runner_up_score) if top_candidate and runner_up else None
    auto_confirm_safe = bool(
        top_candidate
        and top_score is not None
        and top_score >= 110
        and (score_margin is None or score_margin >= 30)
    )

    return {
        "analysis_key": analysis_key,
        "runtime_context": runtime_snapshot,
        "active_world_name": active_world_name,
        "active_level_id": active_level_id,
        "active_level_name": active_level_name,
        "active_route_name": active_route_name,
        "target_file": target_file,
        "changed_windows": [{"start": start, "end": end, "length": end - start} for start, end in changed_windows],
        "known_pattern_classification": classify_known_patterns(changed_windows),
        "semantic_windows": semantic_windows,
        "inferred_signals": {
            "inferred_chest_size": inferred_chest_size,
            "effective_chest_size": effective_chest_size,
            "used_manual_chest_size_override": chest_size_override is not None,
            "changed_sections": changed_sections,
            "inventory_item_names": observed_item_names,
            "noise_window_count": sum(
                1 for window in changed_windows if any(overlaps(window, known) for known in KNOWN_SHARED_WINDOWS)
            ),
        },
        "recommendation": {
            "top_bridge_key": top_candidate["bridge_key"] if top_candidate else None,
            "top_location_name": top_candidate["name"] if top_candidate else None,
            "top_score": top_score,
            "runner_up_score": runner_up_score,
            "score_margin": score_margin,
            "auto_confirm_safe": auto_confirm_safe,
        },
        "candidate_count": len(ranked_candidates),
        "candidate_treasure_checks": ranked_candidates,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Correlate a KH3 save diff with live runtime map state to rank candidate treasure checks."
    )
    parser.add_argument(
        "--diff-report",
        type=Path,
        help="Existing JSON diff report from diagnostics.save_diff.",
    )
    parser.add_argument(
        "--before-snapshot",
        type=Path,
        help="Before snapshot directory. Requires --after-snapshot when used.",
    )
    parser.add_argument(
        "--after-snapshot",
        type=Path,
        help="After snapshot directory. Requires --before-snapshot when used.",
    )
    parser.add_argument(
        "--merge-gap",
        type=int,
        default=32,
        help="Merge nearby diff windows separated by at most this many bytes when diffing snapshots directly.",
    )
    parser.add_argument(
        "--runtime-state",
        type=Path,
        help="Optional runtime_state.json snapshot. If omitted, read live state from the game process.",
    )
    parser.add_argument(
        "--save-dir",
        help="KH3 save directory for live runtime resolution.",
    )
    parser.add_argument(
        "--process-name",
        default="KINGDOM HEARTS III.exe",
        help="Target KH3 process name for live runtime resolution.",
    )
    parser.add_argument(
        "--pid",
        type=int,
        help="Target KH3 process id. Overrides --process-name when provided.",
    )
    parser.add_argument(
        "--target-file",
        default=DEFAULT_TARGET_FILE,
        help="Relative save file path to analyze within the snapshot diff.",
    )
    parser.add_argument(
        "--inventory-type-path",
        type=Path,
        default=_default_inventory_type_path(),
        help="Optional path to KingdomSaveEditor KH3 InventoryType.cs for semantic inventory naming.",
    )
    parser.add_argument(
        "--chest-descriptions-path",
        type=Path,
        default=_default_chest_descriptions_path(),
        help="Path to the KH3 treasure chest description JSON catalog.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=25,
        help="Maximum number of ranked candidate treasure checks to emit.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional path to write the full JSON correlation result.",
    )
    parser.add_argument(
        "--chest-size",
        choices=("small", "large"),
        help="Optional manual chest size override when the save diff cannot infer size reliably.",
    )
    return parser


def _load_diff_report(args: argparse.Namespace) -> dict[str, Any]:
    if args.diff_report:
        return json.loads(args.diff_report.read_text(encoding="utf-8"))
    if args.before_snapshot and args.after_snapshot:
        return diff_snapshots(args.before_snapshot.resolve(), args.after_snapshot.resolve(), args.merge_gap)
    raise ValueError("Provide either --diff-report or both --before-snapshot and --after-snapshot.")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    diff_report = _load_diff_report(args)
    runtime_snapshot = _resolve_runtime_context(args.runtime_state, args.save_dir, args.process_name, args.pid)
    payload = correlate_diff(
        diff_report=diff_report,
        runtime_snapshot=runtime_snapshot,
        inventory_type_path=args.inventory_type_path,
        chest_descriptions_path=args.chest_descriptions_path,
        target_file=args.target_file,
        chest_size_override=args.chest_size,
    )
    payload["candidate_treasure_checks"] = payload["candidate_treasure_checks"][: max(0, args.limit)]

    text = json.dumps(payload, indent=2)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote KH3 runtime/save correlation to {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

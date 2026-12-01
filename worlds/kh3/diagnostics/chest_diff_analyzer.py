from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from . import save_diff

DEFAULT_TARGET_FILE = "kh3sv2/data/KHIII_slot1.bin"

KNOWN_SHARED_WINDOWS = [
    (0, 112),
    (1456, 1472),
    (2016, 2032),
    (2096, 2144),
    (47488, 47504),
    (49936, 49952),
    (9762033, 9762049),
]

KNOWN_SMALL_CHEST_WINDOWS = [
    (2544, 2560),
    (2752, 2768),
    (6160, 6240),
    (8704, 8720),
    (11200, 11216),
    (13696, 13712),
]

KNOWN_LARGE_CHEST_WINDOWS = [
    (8688, 8704),
    (46896, 46912),
    (48976, 48992),
]

SAVE_SECTIONS = [
    ("header_and_slot_meta", 0x0000, 0x0068),
    ("record_attractions_use_count", 0x068E, 0x0698),
    ("record_shotlocks_use_count", 0x06C8, 0x0704),
    ("inventory", 0x086C, 0x106C),
    ("materials", 0x15D6, 0x169E),
    ("playable_character_block", 0x17F8, 0xB3F8),
    ("bonus_stats", 0xB414, 0xB428),
    ("storyflags", 0xB43C, 0xB53C),
    ("map_path", 0xBB18, 0xBC18),
    ("map_spawn", 0xBC18, 0xBC58),
    ("player_script", 0xBC58, 0xBD58),
    ("player_character", 0xBD58, 0xBE58),
    ("combat_loadout", 0xBE98, 0xBEF4),
]

INVENTORY_OFFSET = 0x086C
INVENTORY_ENTRY_SIZE = 2
INVENTORY_COUNT = 0x400


def _default_inventory_type_path() -> Path | None:
    workspace_root = Path(__file__).resolve().parents[4]
    candidate = workspace_root / "KingdomSaveEditor" / "KHSave.Lib3" / "Types" / "InventoryType.cs"
    if candidate.exists():
        return candidate
    return None


def windows_for_report(report: dict, target_file: str) -> list[tuple[int, int]]:
    file_report = report.get("changed_files", {}).get(target_file)
    if not file_report:
        return []
    return [
        (window["start"], window["end"])
        for window in file_report.get("merged_windows", [])
    ]


def overlaps(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return max(left[0], right[0]) < min(left[1], right[1])


def window_set_difference(primary: list[tuple[int, int]], other: list[tuple[int, int]]) -> list[tuple[int, int]]:
    return [window for window in primary if not any(overlaps(window, candidate) for candidate in other)]


def window_set_intersection(left: list[tuple[int, int]], right: list[tuple[int, int]]) -> list[tuple[int, int]]:
    results: list[tuple[int, int]] = []
    for left_window in left:
        for right_window in right:
            start = max(left_window[0], right_window[0])
            end = min(left_window[1], right_window[1])
            if start < end:
                results.append((start, end))
    return results


def classify_three_snapshot_diffs(
    baseline_report: dict,
    incremental_report: dict,
    combined_report: dict,
    target_file: str,
) -> dict[str, object]:
    base_to_a = windows_for_report(baseline_report, target_file)
    a_to_b = windows_for_report(incremental_report, target_file)
    base_to_b = windows_for_report(combined_report, target_file)

    shared = window_set_intersection(base_to_a, a_to_b)
    chest_a_only = window_set_difference(base_to_a, a_to_b)
    chest_b_only = window_set_difference(a_to_b, base_to_a)

    return {
        "target_file": target_file,
        "base_to_a_windows": [{"start": start, "end": end, "length": end - start} for start, end in base_to_a],
        "a_to_b_windows": [{"start": start, "end": end, "length": end - start} for start, end in a_to_b],
        "base_to_b_windows": [{"start": start, "end": end, "length": end - start} for start, end in base_to_b],
        "shared_windows": [{"start": start, "end": end, "length": end - start} for start, end in shared],
        "chest_a_only_windows": [{"start": start, "end": end, "length": end - start} for start, end in chest_a_only],
        "chest_b_only_windows": [{"start": start, "end": end, "length": end - start} for start, end in chest_b_only],
    }


def serialize_windows(windows: list[tuple[int, int]]) -> list[dict[str, int]]:
    return [{"start": start, "end": end, "length": end - start} for start, end in windows]


def parse_inventory_type_enum(path: Path | None) -> dict[int, dict[str, object]]:
    if path is None or not path.exists():
        return {}

    text = path.read_text(encoding="utf-8")
    match = re.search(r"public enum InventoryType\s*\{(?P<body>.*)\}", text, re.DOTALL)
    if not match:
        return {}

    body = match.group("body")
    current_value = -1
    pending_label: str | None = None
    results: dict[int, dict[str, object]] = {}

    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        label_match = re.search(r'\[\w+\("(?P<label>[^"]+)"\)\]', line)
        if label_match:
            pending_label = label_match.group("label")

        line = re.sub(r"\[[^\]]+\]\s*", "", line)
        line = line.split("//", 1)[0].strip().rstrip(",")
        if not line:
            continue

        explicit_match = re.match(r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?P<value>0x[0-9A-Fa-f]+|\d+)$", line)
        if explicit_match:
            current_value = int(explicit_match.group("value"), 0)
            name = explicit_match.group("name")
        else:
            implicit_match = re.match(r"(?P<name>[A-Za-z_][A-Za-z0-9_]*)$", line)
            if not implicit_match:
                continue
            current_value += 1
            name = implicit_match.group("name")

        results[current_value] = {
            "index": current_value,
            "symbol": name,
            "label": pending_label or name,
        }
        pending_label = None

    return results


def annotate_window(window: tuple[int, int], inventory_types: dict[int, dict[str, object]]) -> dict[str, object]:
    start, end = window
    annotation: dict[str, object] = {
        "start": start,
        "end": end,
        "length": end - start,
        "sections": [],
    }

    for name, section_start, section_end in SAVE_SECTIONS:
        if overlaps(window, (section_start, section_end)):
            annotation["sections"].append(
                {
                    "name": name,
                    "overlap_start": max(start, section_start),
                    "overlap_end": min(end, section_end),
                }
            )

    inventory_end = INVENTORY_OFFSET + INVENTORY_COUNT * INVENTORY_ENTRY_SIZE
    if overlaps(window, (INVENTORY_OFFSET, inventory_end)):
        overlap_start = max(start, INVENTORY_OFFSET)
        overlap_end = min(end, inventory_end)
        first_index = (overlap_start - INVENTORY_OFFSET) // INVENTORY_ENTRY_SIZE
        last_index = (overlap_end - 1 - INVENTORY_OFFSET) // INVENTORY_ENTRY_SIZE
        annotation["inventory_entries"] = [
            inventory_types.get(index, {"index": index, "symbol": f"Item{index}", "label": f"Item {index}"})
            for index in range(first_index, last_index + 1)
        ]

    return annotation


def annotate_windows(
    windows: list[tuple[int, int]],
    inventory_types: dict[int, dict[str, object]],
) -> list[dict[str, object]]:
    return [annotate_window(window, inventory_types) for window in windows]


def classify_known_patterns(windows: list[tuple[int, int]]) -> dict[str, list[dict[str, int]]]:
    known_shared = [window for window in windows if any(overlaps(window, known) for known in KNOWN_SHARED_WINDOWS)]
    known_small = [window for window in windows if any(overlaps(window, known) for known in KNOWN_SMALL_CHEST_WINDOWS)]
    known_large = [window for window in windows if any(overlaps(window, known) for known in KNOWN_LARGE_CHEST_WINDOWS)]
    unknown = [
        window
        for window in windows
        if not any(
            overlaps(window, known)
            for known in KNOWN_SHARED_WINDOWS + KNOWN_SMALL_CHEST_WINDOWS + KNOWN_LARGE_CHEST_WINDOWS
        )
    ]
    return {
        "known_shared_windows": serialize_windows(known_shared),
        "known_small_chest_windows": serialize_windows(known_small),
        "known_large_chest_windows": serialize_windows(known_large),
        "unknown_windows": serialize_windows(unknown),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze three KH3 save snapshots around two chest opens.")
    parser.add_argument("baseline_snapshot", type=Path, help="Snapshot before opening either chest.")
    parser.add_argument("after_a_snapshot", type=Path, help="Snapshot after opening chest A.")
    parser.add_argument("after_b_snapshot", type=Path, help="Snapshot after opening chest B.")
    parser.add_argument(
        "--target-file",
        default=DEFAULT_TARGET_FILE,
        help="Relative save file path to analyze within each snapshot.",
    )
    parser.add_argument(
        "--merge-gap",
        type=int,
        default=32,
        help="Merge nearby diff windows separated by at most this many bytes.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Optional path to write the full JSON analysis.",
    )
    parser.add_argument(
        "--inventory-type-path",
        type=Path,
        default=_default_inventory_type_path(),
        help="Optional path to KingdomSaveEditor KH3 InventoryType.cs for semantic inventory naming.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    baseline_snapshot = args.baseline_snapshot.resolve()
    after_a_snapshot = args.after_a_snapshot.resolve()
    after_b_snapshot = args.after_b_snapshot.resolve()
    inventory_types = parse_inventory_type_enum(args.inventory_type_path)

    reports = {
        "base_vs_a": save_diff.diff_snapshots(baseline_snapshot, after_a_snapshot, args.merge_gap),
        "a_vs_b": save_diff.diff_snapshots(after_a_snapshot, after_b_snapshot, args.merge_gap),
        "base_vs_b": save_diff.diff_snapshots(baseline_snapshot, after_b_snapshot, args.merge_gap),
    }
    analysis = classify_three_snapshot_diffs(
        reports["base_vs_a"],
        reports["a_vs_b"],
        reports["base_vs_b"],
        args.target_file,
    )
    analysis["known_patterns"] = {
        "shared": serialize_windows(KNOWN_SHARED_WINDOWS),
        "small_chest": serialize_windows(KNOWN_SMALL_CHEST_WINDOWS),
        "large_chest": serialize_windows(KNOWN_LARGE_CHEST_WINDOWS),
    }
    analysis["base_to_a_classification"] = classify_known_patterns(
        [(window["start"], window["end"]) for window in analysis["base_to_a_windows"]]
    )
    analysis["a_to_b_classification"] = classify_known_patterns(
        [(window["start"], window["end"]) for window in analysis["a_to_b_windows"]]
    )
    analysis["base_to_b_classification"] = classify_known_patterns(
        [(window["start"], window["end"]) for window in analysis["base_to_b_windows"]]
    )
    analysis["chest_a_only_classification"] = classify_known_patterns(
        [(window["start"], window["end"]) for window in analysis["chest_a_only_windows"]]
    )
    analysis["chest_b_only_classification"] = classify_known_patterns(
        [(window["start"], window["end"]) for window in analysis["chest_b_only_windows"]]
    )
    analysis["save_sections"] = [
        {"name": name, "start": start, "end": end, "length": end - start}
        for name, start, end in SAVE_SECTIONS
    ]
    analysis["base_to_a_semantics"] = annotate_windows(
        [(window["start"], window["end"]) for window in analysis["base_to_a_windows"]],
        inventory_types,
    )
    analysis["a_to_b_semantics"] = annotate_windows(
        [(window["start"], window["end"]) for window in analysis["a_to_b_windows"]],
        inventory_types,
    )
    analysis["base_to_b_semantics"] = annotate_windows(
        [(window["start"], window["end"]) for window in analysis["base_to_b_windows"]],
        inventory_types,
    )
    analysis["chest_a_only_semantics"] = annotate_windows(
        [(window["start"], window["end"]) for window in analysis["chest_a_only_windows"]],
        inventory_types,
    )
    analysis["chest_b_only_semantics"] = annotate_windows(
        [(window["start"], window["end"]) for window in analysis["chest_b_only_windows"]],
        inventory_types,
    )
    payload = {
        "snapshots": {
            "baseline": str(baseline_snapshot),
            "after_a": str(after_a_snapshot),
            "after_b": str(after_b_snapshot),
        },
        "merge_gap": args.merge_gap,
        "inventory_type_path": str(args.inventory_type_path) if args.inventory_type_path else None,
        "reports": reports,
        "analysis": analysis,
    }

    text = json.dumps(payload, indent=2)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote chest diff analysis to {args.output}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

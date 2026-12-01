from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DiffWindow:
    start: int
    end: int

    @property
    def length(self) -> int:
        return self.end - self.start


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def collect_files(root: Path) -> dict[str, Path]:
    return {
        path.relative_to(root).as_posix(): path
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def changed_windows(before: bytes, after: bytes) -> list[DiffWindow]:
    windows: list[DiffWindow] = []
    start: int | None = None
    max_len = max(len(before), len(after))
    for index in range(max_len):
        left = before[index] if index < len(before) else None
        right = after[index] if index < len(after) else None
        if left != right:
            if start is None:
                start = index
        elif start is not None:
            windows.append(DiffWindow(start, index))
            start = None
    if start is not None:
        windows.append(DiffWindow(start, max_len))
    return windows


def merge_windows(windows: list[DiffWindow], gap: int) -> list[DiffWindow]:
    if not windows:
        return []
    merged = [windows[0]]
    for window in windows[1:]:
        previous = merged[-1]
        if window.start - previous.end <= gap:
            merged[-1] = DiffWindow(previous.start, max(previous.end, window.end))
        else:
            merged.append(window)
    return merged


def diff_files(before_path: Path, after_path: Path, merge_gap: int) -> dict[str, object]:
    before = before_path.read_bytes()
    after = after_path.read_bytes()
    raw_windows = changed_windows(before, after)
    merged_windows = merge_windows(raw_windows, merge_gap)
    return {
        "before_size": len(before),
        "after_size": len(after),
        "before_sha1": sha1_bytes(before),
        "after_sha1": sha1_bytes(after),
        "raw_window_count": len(raw_windows),
        "merged_window_count": len(merged_windows),
        "merged_windows": [
            {"start": window.start, "end": window.end, "length": window.length}
            for window in merged_windows
        ],
    }


def diff_snapshots(before_snapshot: Path, after_snapshot: Path, merge_gap: int) -> dict[str, object]:
    before_root = before_snapshot / "SaveGames"
    after_root = after_snapshot / "SaveGames"
    before_files = collect_files(before_root)
    after_files = collect_files(after_root)

    result: dict[str, object] = {
        "before_snapshot": str(before_snapshot),
        "after_snapshot": str(after_snapshot),
        "merge_gap": merge_gap,
        "files_only_in_before": sorted(set(before_files) - set(after_files)),
        "files_only_in_after": sorted(set(after_files) - set(before_files)),
        "changed_files": {},
    }

    for relative_name in sorted(set(before_files) & set(after_files)):
        before_path = before_files[relative_name]
        after_path = after_files[relative_name]
        if sha1_bytes(before_path.read_bytes()) == sha1_bytes(after_path.read_bytes()):
            continue
        result["changed_files"][relative_name] = diff_files(before_path, after_path, merge_gap)

    return result


def write_diff_report(report: dict[str, object], output_path: Path | None) -> None:
    text = json.dumps(report, indent=2)
    if output_path:
        output_path.write_text(text, encoding="utf-8")
        print(f"Wrote diff report to {output_path}")
    else:
        print(text)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="KH3 save snapshot diff helper.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    diff_parser = subparsers.add_parser("diff", help="Compare two snapshots.")
    diff_parser.add_argument("before_snapshot", type=Path, help="Older snapshot directory.")
    diff_parser.add_argument("after_snapshot", type=Path, help="Newer snapshot directory.")
    diff_parser.add_argument(
        "--merge-gap",
        type=int,
        default=32,
        help="Merge nearby byte-diff windows separated by at most this many bytes.",
    )
    diff_parser.add_argument(
        "--output",
        type=Path,
        help="Optional path to write the JSON diff report.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "diff":
        report = diff_snapshots(args.before_snapshot.resolve(), args.after_snapshot.resolve(), args.merge_gap)
        write_diff_report(report, args.output.resolve() if args.output else None)
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

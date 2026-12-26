#!/usr/bin/env python3
"""Keep only the last N runs in the Allure report history.

Allure stores cross-run data inside ``<allure-report>/history``:

* ``history-trend.json``, ``duration-trend.json``, ``categories-trend.json``,
  ``retry-trend.json`` -- lists ordered newest-first by Allure's trend plugins.
* ``history.json`` -- mapping of test id -> ``{statistic, items}`` where
  ``items`` is also ordered newest-first.

Allure writes the current run into both ``<report>/history/`` (carry-over data
for the next generation) and ``<report>/widgets/`` (data rendered by the HTML
report's trend charts), so this script caps both locations.

To carry history into a new report, copy a previous ``history`` directory to
``<allure-results>/history`` *before* running ``allure generate``.  After
generation, run this script to cap every history file to the last N runs and
optionally persist the trimmed copy (for example, into an Actions cache dir).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

TREND_FILES = (
    "history-trend.json",
    "duration-trend.json",
    "categories-trend.json",
    "retry-trend.json",
)


def _write_json(path: Path, data: object) -> None:
    path.write_text(
        json.dumps(data, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )


def trim_trend_file(path: Path, keep: int) -> tuple[int, int]:
    """Trim a newest-first trend list to ``keep`` entries."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        return 0, 0
    before = len(data)
    trimmed = data[:keep]
    if len(trimmed) != before:
        _write_json(path, trimmed)
    return before, len(trimmed)


def trim_history_file(path: Path, keep: int) -> tuple[int, int]:
    """Cap the per-test ``items`` history to ``keep`` entries.

    Returns ``(test_count, max_items_after_trim)``.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return 0, 0

    changed = False
    max_items = 0
    for entry in data.values():
        if not isinstance(entry, dict):
            continue
        items = entry.get("items")
        if isinstance(items, list):
            if len(items) > keep:
                entry["items"] = items[:keep]
                changed = True
            max_items = max(max_items, len(entry["items"]))

    if changed:
        _write_json(path, data)
    return len(data), max_items


def trim_history(history_dir: Path, keep: int) -> dict[str, str]:
    """Trim Allure history files in place.

    Caps the carry-over files in ``history_dir`` and the report's rendered trend
    widgets in the sibling ``widgets`` directory (Allure writes the current run
    into both locations, newest first).
    """
    if not history_dir.is_dir():
        raise FileNotFoundError(f"Allure history directory not found: {history_dir}")
    if keep < 1:
        raise ValueError("--keep must be >= 1")

    summary: dict[str, str] = {}
    widgets_dir = history_dir.parent / "widgets"

    for name in TREND_FILES:
        for label, directory in (("history", history_dir), ("widgets", widgets_dir)):
            path = directory / name
            if not path.is_file():
                continue
            before, after = trim_trend_file(path, keep)
            summary[f"{label}/{name}"] = f"{before} -> {after} run(s)"

    history_file = history_dir / "history.json"
    if history_file.is_file():
        tests, max_items = trim_history_file(history_file, keep)
        summary["history.json"] = (
            f"{tests} test(s), max {max_items} item(s) per test"
        )

    if not summary:
        raise FileNotFoundError(
            f"No Allure history files found in {history_dir} "
            f"(expected one of: {', '.join(TREND_FILES)}, history.json)"
        )

    return summary


def save_history(history_dir: Path, destination: Path) -> None:
    """Mirror the trimmed history directory into ``destination``."""
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(history_dir, destination)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--history-dir",
        type=Path,
        required=True,
        help="Allure report history directory (e.g. public/allure/history)",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=7,
        help="Number of most recent runs to keep (default: 7)",
    )
    parser.add_argument(
        "--save-to",
        type=Path,
        default=None,
        help="Optional directory to copy the trimmed history into for the next run",
    )
    args = parser.parse_args(argv)

    try:
        summary = trim_history(args.history_dir, args.keep)
        print(f"Allure history trimmed to the last {args.keep} run(s):")
        for name, detail in summary.items():
            print(f"  - {name}: {detail}")
        if args.save_to is not None:
            save_history(args.history_dir, args.save_to)
            print(f"Saved trimmed history to {args.save_to}")
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

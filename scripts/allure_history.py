#!/usr/bin/env python3
"""Keep the last N runs of Allure history so Trends graphs persist across CI runs."""

from __future__ import annotations

import argparse
import json
import shutil
import urllib.error
import urllib.request
from pathlib import Path

HISTORY_FILES = (
    "history.json",
    "history-trend.json",
    "duration-trend.json",
    "retry-trend.json",
    "categories-trend.json",
)


def fetch_history(pages_url: str, target_dir: Path, keep_runs: int = 7) -> int:
    """Download Allure history JSON files from the previous GitHub Pages deploy."""
    if not pages_url:
        print("No PAGES_URL provided; starting with fresh Allure history.")
        return 0

    history_dir = target_dir / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    base = pages_url.rstrip("/") + "/allure/history"
    fetched = 0

    for filename in HISTORY_FILES:
        url = f"{base}/{filename}"
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, UnicodeDecodeError):
            continue

        # Trim list-based trend files so they never grow forever
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list) and len(parsed) > keep_runs:
                raw = json.dumps(parsed[-keep_runs:], indent=2)
        except json.JSONDecodeError:
            pass

        (history_dir / filename).write_text(raw, encoding="utf-8")
        fetched += 1

    print(f"Fetched {fetched}/{len(HISTORY_FILES)} Allure history file(s) from Pages.")
    return fetched


def trim_history(report_dir: Path, keep_runs: int = 7) -> None:
    """Keep only the newest N entries inside generated Allure widget trends."""
    candidates = [
        report_dir / "history" / "history-trend.json",
        report_dir / "history" / "duration-trend.json",
        report_dir / "history" / "retry-trend.json",
        report_dir / "history" / "categories-trend.json",
        report_dir / "widgets" / "history-trend.json",
        report_dir / "widgets" / "duration-trend.json",
        report_dir / "widgets" / "retry-trend.json",
        report_dir / "widgets" / "categories-trend.json",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, list) and len(data) > keep_runs:
            path.write_text(json.dumps(data[-keep_runs:], indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_fetch = sub.add_parser("fetch", help="Download previous history from GitHub Pages")
    p_fetch.add_argument("--pages-url", default="")
    p_fetch.add_argument("--results-dir", required=True, type=Path)
    p_fetch.add_argument("--keep", type=int, default=7)

    p_trim = sub.add_parser("trim", help="Trim generated Allure trend files to last N runs")
    p_trim.add_argument("--report-dir", required=True, type=Path)
    p_trim.add_argument("--keep", type=int, default=7)

    p_copy = sub.add_parser("copy", help="Copy history folder between directories")
    p_copy.add_argument("--src", required=True, type=Path)
    p_copy.add_argument("--dst", required=True, type=Path)

    args = parser.parse_args()
    if args.cmd == "fetch":
        fetch_history(args.pages_url, args.results_dir, keep_runs=args.keep)
    elif args.cmd == "trim":
        trim_history(args.report_dir, keep_runs=args.keep)
    elif args.cmd == "copy" and args.src.is_dir():
        args.dst.mkdir(parents=True, exist_ok=True)
        shutil.copytree(args.src, args.dst, dirs_exist_ok=True)


if __name__ == "__main__":
    main()

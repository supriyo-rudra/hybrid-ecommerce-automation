#!/usr/bin/env python3
"""Keep only the last N days of runs in the Allure report history.

Allure stores cross-run data inside ``<allure-report>/history``:

* ``history-trend.json``, ``duration-trend.json``, ``categories-trend.json``,
  ``retry-trend.json`` -- lists ordered newest-first by Allure's trend plugins.
* ``history.json`` -- mapping of test id -> ``{statistic, items}`` where
  ``items`` is also ordered newest-first.

Allure writes the current run into both ``<report>/history/`` (carry-over data
for the next generation) and ``<report>/widgets/`` (data rendered by the HTML
report's trend charts), so this script trims both locations.

Retention is time based: every record older than ``--retention-days`` (default
7, rolling 7 x 24h window) is deleted on every report build. Because Allure's
trend JSON entries do not carry timestamps, this script maintains a
``run-metadata.json`` file alongside the Allure history files. It maps each
``buildOrder`` / ``reportName`` to its run timestamp, build details and stats.

To carry history into a new report, copy a previous ``history`` directory to
``<allure-results>/history`` *before* running ``allure generate``. Allure's
generator drops unknown files from its output ``history`` directory, so pass
the previous metadata explicitly with ``--metadata-in`` (normally
``allure-results/history/run-metadata.json``). After generation, run this
script to prune old records and persist the trimmed history (including the
metadata file) for the next build.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

TREND_FILES = (
    "history-trend.json",
    "duration-trend.json",
    "categories-trend.json",
    "retry-trend.json",
)
DEFAULT_RETENTION_DAYS = 7
METADATA_FILENAME = "run-metadata.json"


def _write_json(path: Path, data: object, *, compact: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    else:
        text = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(text, encoding="utf-8")


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601 strings or epoch milliseconds/seconds into UTC."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds > 10_000_000_000:  # milliseconds
            seconds /= 1000.0
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        numeric = float(text)
    except ValueError:
        numeric = None
    if numeric is not None:
        return parse_timestamp(numeric)
    normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def display_days(value: float | int) -> float | int:
    """Return an int for whole-day values so output reads "7 days" not "7.0 days"."""
    number = float(value)
    return int(number) if number.is_integer() else number


def env_value(env: dict[str, str], custom: str, standard: str, default: str = "") -> str:
    return str(env.get(custom) or env.get(standard) or default)


def section(data: Any, key: str) -> dict[str, Any]:
    value = data.get(key) if isinstance(data, dict) else None
    return value if isinstance(value, dict) else {}


def run_number_from_summary(summary: dict[str, Any]) -> int | None:
    name = summary.get("reportName") if isinstance(summary, dict) else None
    if isinstance(name, str) and "#" in name:
        candidate = name.rsplit("#", 1)[-1].strip()
        if candidate.isdigit():
            return int(candidate)
    return None


def derive_status(stats: dict[str, Any], current_status: Any = None) -> str:
    if current_status and current_status not in ("unknown", "None"):
        return str(current_status)
    if (stats.get("failed") or 0) + (stats.get("broken") or 0) > 0:
        return "failed"
    if (stats.get("total") or 0) > 0:
        return "passed"
    return "unknown"


def pass_percentage(stats: dict[str, Any]) -> float | None:
    total = int(stats.get("total") or 0)
    if total <= 0:
        return None
    passed = int(stats.get("passed") or 0)
    return round(passed * 100.0 / total, 1)


def build_current_run_metadata(
    report_dir: Path,
    env: dict[str, str],
    now: datetime,
    run_started_at_override: datetime | None = None,
) -> tuple[str, dict[str, Any]]:
    """Create the metadata record for the run that was just generated."""
    summary_raw = _read_json(report_dir / "widgets" / "summary.json")
    summary_data = summary_raw if isinstance(summary_raw, dict) else {}
    stats = section(summary_data, "statistic")
    time_info = summary_data.get("time") if isinstance(summary_data.get("time"), dict) else {}
    executors = _read_json(report_dir / "widgets" / "executors.json")
    executor = executors[0] if isinstance(executors, list) and executors and isinstance(executors[0], dict) else {}

    raw_number = (
        env_value(env, "RUN_NUMBER", "GITHUB_RUN_NUMBER")
        or executor.get("buildOrder")
        or run_number_from_summary(summary_data)
        or "0"
    )
    try:
        run_number: int | str = int(str(raw_number))
    except ValueError:
        run_number = str(raw_number)
    key = str(run_number)

    started = run_started_at_override or parse_timestamp(env.get("RUN_STARTED_AT"))
    summary_start = parse_timestamp(time_info.get("start"))
    if started is None:
        started = summary_start or now
    run_id = env_value(env, "RUN_ID", "GITHUB_RUN_ID")
    server_url = env_value(env, "SERVER_URL", "GITHUB_SERVER_URL", "https://github.com")
    repo = env_value(env, "REPO", "GITHUB_REPOSITORY")
    run_url = env.get("RUN_URL", "")
    if not run_url and run_id and repo:
        run_url = f"{server_url}/{repo}/actions/runs/{run_id}"
    if not run_url:
        run_url = str(executor.get("buildUrl", ""))

    meta = {
        "run_number": run_number,
        "run_id": run_id,
        "run_attempt": env_value(env, "RUN_ATTEMPT", "GITHUB_RUN_ATTEMPT", "1"),
        "run_url": run_url,
        "run_started_at": iso_utc(started),
        "archived_at": iso_utc(now),
        "event": env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
        "branch": env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
        "sha": env_value(env, "SHA", "GITHUB_SHA")[:8],
        "actor": env_value(env, "ACTOR", "GITHUB_ACTOR"),
        "workflow": env_value(env, "WORKFLOW", "GITHUB_WORKFLOW"),
        "repository": repo,
        "status": derive_status(stats, summary_data.get("status")),
        "statistic": stats,
        "duration_ms": int(time_info.get("duration") or 0),
        "test_started_at": iso_utc(summary_start) if summary_start else "",
        "legacy": False,
    }
    meta["pass_percentage"] = pass_percentage(stats)
    meta["report_name"] = str(summary_data.get("reportName") or f"Run #{run_number}")
    return key, meta


def load_runs_metadata(path: Path | None) -> dict[str, dict[str, Any]]:
    if path is None or not path.is_file():
        return {}
    data = _read_json(path)
    if not isinstance(data, dict):
        return {}
    source = data.get("runs") if isinstance(data.get("runs"), dict) else data
    runs: dict[str, dict[str, Any]] = {}
    for key, entry in source.items():
        if isinstance(entry, dict):
            runs[str(key)] = dict(entry)
    return runs


def trend_entry_key(entry: dict[str, Any]) -> str:
    build_order = entry.get("buildOrder")
    if build_order is not None and str(build_order) != "":
        try:
            return str(int(str(build_order)))
        except ValueError:
            return str(build_order)
    name = entry.get("reportName")
    if isinstance(name, str):
        cleaned = name.strip()
        if "#" in cleaned:
            candidate = cleaned.rsplit("#", 1)[-1].strip()
            if candidate.isdigit():
                return str(int(candidate))
        if cleaned:
            return cleaned
    return ""


def timestamp_of(meta: dict[str, Any]) -> datetime | None:
    for field in (
        "run_started_at",
        "started_at",
        "test_started_at",
        "archived_at",
        "report_generated_at",
        "timestamp",
    ):
        parsed = parse_timestamp(meta.get(field))
        if parsed is not None:
            return parsed
    return None


def ensure_meta_for_entry(
    key: str,
    entry: dict[str, Any],
    runs_meta: dict[str, dict[str, Any]],
    fallback_time: datetime,
    fallback_iso: str,
) -> dict[str, Any]:
    """Return metadata for a trend point, tagging legacy points if needed."""
    meta = runs_meta.get(key)
    if meta is None:
        # Try matching a metadata record by run number / label in case the key format differs.
        wanted_number = None
        if key.isdigit():
            wanted_number = int(key)
        for candidate in runs_meta.values():
            if wanted_number is not None and candidate.get("run_number") == wanted_number:
                meta = candidate
                runs_meta[key] = meta
                break
    if meta is None:
        report_name = str(entry.get("reportName") or (f"Run #{key}" if key.isdigit() else key))
        data = entry.get("data") if isinstance(entry.get("data"), dict) else {}
        stats = {
            "passed": int(data.get("passed", 0) or 0),
            "failed": int(data.get("failed", 0) or 0),
            "broken": int(data.get("broken", 0) or 0),
            "skipped": int(data.get("skipped", 0) or 0),
            "unknown": int(data.get("unknown", 0) or 0),
            "total": int(data.get("total", 0) or 0),
        }
        meta = {
            "run_number": int(key) if key.isdigit() else key,
            "run_id": "",
            "run_attempt": "1",
            "run_url": "",
            "run_started_at": fallback_iso,
            "archived_at": fallback_iso,
            "event": "",
            "branch": "",
            "sha": "",
            "actor": "",
            "workflow": "",
            "repository": "",
            "status": derive_status(stats),
            "statistic": stats,
            "duration_ms": 0,
            "pass_percentage": pass_percentage(stats),
            "legacy": True,
            "legacy_migrated_at": iso_utc(fallback_time),
            "report_name": report_name,
        }
        runs_meta[key] = meta
    return meta


def within_retention(meta: dict[str, Any], cutoff: datetime, fallback_time: datetime) -> bool:
    moment = timestamp_of(meta)
    if moment is None:
        moment = fallback_time
    return moment >= cutoff


def trim_trend_file(
    path: Path,
    cutoff: datetime,
    runs_meta: dict[str, dict[str, Any]],
    fallback_time: datetime,
    fallback_iso: str,
) -> tuple[int, int, set[str]]:
    """Keep only trend entries newer than ``cutoff`` (newest-first list)."""
    data = _read_json(path)
    if not isinstance(data, list):
        return 0, 0, set()
    before = len(data)
    trimmed: list[Any] = []
    kept_keys: set[str] = set()
    for entry in data:
        if not isinstance(entry, dict):
            continue
        key = trend_entry_key(entry)
        if not key:
            # Unidentifiable legacy entry: retain it with fallback timestamp.
            meta = {"run_started_at": fallback_iso, "legacy": True}
            if within_retention(meta, cutoff, fallback_time):
                trimmed.append(entry)
            continue
        meta = ensure_meta_for_entry(key, entry, runs_meta, fallback_time, fallback_iso)
        if within_retention(meta, cutoff, fallback_time):
            trimmed.append(entry)
            kept_keys.add(key)
    if len(trimmed) != before:
        _write_json(path, trimmed)
    return before, len(trimmed), kept_keys


def trim_history_file(path: Path, cutoff: datetime) -> tuple[int, int]:
    """Drop per-test history items older than ``cutoff``.

    Returns ``(test_count, max_items_after_trim)``. Items carry
    ``time.start`` epoch milliseconds, so they can be filtered directly even
    for legacy history entries that pre-date ``run-metadata.json``.
    """
    data = _read_json(path)
    if not isinstance(data, dict):
        return 0, 0

    changed = False
    removed_tests = False
    max_items = 0
    for key in list(data.keys()):
        entry = data.get(key)
        if not isinstance(entry, dict):
            continue
        items = entry.get("items")
        if not isinstance(items, list):
            continue
        kept_items = []
        for item in items:
            if not isinstance(item, dict):
                continue
            start = item.get("time", {}).get("start") if isinstance(item.get("time"), dict) else None
            moment = parse_timestamp(start)
            # Items without a timestamp cannot be aged out safely; keep them.
            if moment is None or moment >= cutoff:
                kept_items.append(item)
        if len(kept_items) != len(items):
            changed = True
            entry["items"] = kept_items
        if not kept_items:
            removed_tests = True
            data.pop(key, None)
            continue
        max_items = max(max_items, len(kept_items))

    if changed or removed_tests:
        _write_json(path, data)
    return len(data), max_items


def trim_history(
    history_dir: Path,
    retention_days: float = DEFAULT_RETENTION_DAYS,
    *,
    now: datetime | None = None,
    run_started_at: datetime | None = None,
    metadata_in: Path | None = None,
    metadata_out: Path | None = None,
    env: dict[str, str] | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Trim Allure history files in place to the last ``retention_days`` days."""
    if not history_dir.is_dir():
        raise FileNotFoundError(f"Allure history directory not found: {history_dir}")
    if retention_days <= 0:
        raise ValueError("--retention-days must be > 0")

    env = env if env is not None else dict(os.environ)
    now_dt = now or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    cutoff = now_dt - timedelta(days=retention_days)
    report_dir = history_dir.parent

    # Previous metadata may live in the carry-over input directory (allure-results/history)
    # because Allure drops unknown files from the output history directory.
    metadata_paths = [metadata_in] if metadata_in is not None else []
    metadata_paths.append(history_dir / METADATA_FILENAME)
    runs_meta: dict[str, dict[str, Any]] = {}
    for candidate in metadata_paths:
        loaded = load_runs_metadata(candidate)
        if loaded:
            for key, value in loaded.items():
                runs_meta.setdefault(key, value)

    current_key, current_meta = build_current_run_metadata(
        report_dir, env, now_dt, run_started_at_override=run_started_at
    )
    runs_meta[current_key] = current_meta
    current_iso = current_meta["run_started_at"]

    summary: dict[str, str] = {}
    widgets_dir = report_dir / "widgets"
    kept_keys: set[str] = set()
    kept_current = False

    for name in TREND_FILES:
        for label, directory in (("history", history_dir), ("widgets", widgets_dir)):
            path = directory / name
            if not path.is_file():
                continue
            before, after, keys = trim_trend_file(
                path, cutoff, runs_meta, now_dt, current_iso
            )
            kept_keys.update(keys)
            if label == "history" and name == "history-trend.json":
                kept_current = current_key in keys
            summary[f"{label}/{name}"] = f"{before} -> {after} run(s)"

    history_file = history_dir / "history.json"
    if history_file.is_file():
        tests, max_items = trim_history_file(history_file, cutoff)
        summary["history.json"] = (
            f"{tests} test(s), max {max_items} item(s) per test"
        )

    if not summary:
        raise FileNotFoundError(
            f"No Allure history files found in {history_dir} "
            f"(expected one of: {', '.join(TREND_FILES)}, history.json)"
        )

    # Prune metadata to records that still exist in the trimmed history plus the current run.
    active_keys = set(kept_keys)
    active_keys.add(current_key)
    metrics_before = len(runs_meta)
    pruned_meta = {
        key: meta for key, meta in runs_meta.items() if key in active_keys
    }
    # If Allure did not write a current trend point (e.g. no test results), still keep current.
    if not kept_current and current_key not in pruned_meta:
        pruned_meta[current_key] = current_meta

    out_path = metadata_out or (history_dir / METADATA_FILENAME)
    metadata_doc = {
        "schema_version": 1,
        "updated_at": iso_utc(now_dt),
        "retention_days": display_days(retention_days),
        "cutoff_at": iso_utc(cutoff),
        "runs": pruned_meta,
        "runs_before_prune": metrics_before,
        "runs_after_prune": len(pruned_meta),
    }
    _write_json(out_path, metadata_doc, compact=False)
    summary["run-metadata.json"] = (
        f"{metrics_before} -> {len(pruned_meta)} run record(s); retention={retention_days:g} day(s); "
        f"cutoff={iso_utc(cutoff)}"
    )
    return summary, metadata_doc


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
        "--retention-days",
        type=float,
        default=DEFAULT_RETENTION_DAYS,
        help="Keep runs newer than this many days (default: 7)",
    )
    parser.add_argument(
        "--now",
        default=None,
        help="Override current time (ISO-8601, for testing)",
    )
    parser.add_argument(
        "--run-started-at",
        default=None,
        help="Override current run start timestamp (ISO-8601, for testing)",
    )
    parser.add_argument(
        "--metadata-in",
        type=Path,
        default=None,
        help="Previous run-metadata.json (e.g. allure-results/history/run-metadata.json)",
    )
    parser.add_argument(
        "--metadata-out",
        type=Path,
        default=None,
        help="Where to write the merged run-metadata.json (default: <history-dir>/run-metadata.json)",
    )
    parser.add_argument(
        "--save-to",
        type=Path,
        default=None,
        help="Optional directory to copy the trimmed history into for the next run",
    )
    args = parser.parse_args(argv)

    try:
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        run_started_at = (
            parse_timestamp(args.run_started_at) if args.run_started_at else None
        )
        summary, metadata = trim_history(
            args.history_dir,
            args.retention_days,
            now=now,
            run_started_at=run_started_at,
            metadata_in=args.metadata_in,
            metadata_out=args.metadata_out,
        )
        print(
            f"Allure history trimmed to the last {args.retention_days:g} day(s) "
            f"(cutoff {metadata['cutoff_at']}):"
        )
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

#!/usr/bin/env python3
"""Archive full Allure reports for the last 7 calendar days on GitHub Pages.

Runs in the ``build-report`` job after the current report has been generated,
trimmed, enriched and injected with the sidebar helper:

1. Copies the current report (minus the ``archive/`` folder) into the cache
   store (``allure-runs/<run_number>/``) and records rich metadata from
   ``public/allure/run-summary.json`` (date/time, runtime, pass/fail/error/
   skipped counts, pass %, previous pass %, build details, software versions,
   suites, failures and links).
2. Prunes the store to runs newer than ``--retention-days`` (default 7). Runs
   with timestamps older than the rolling cutoff are deleted from the store
   and from the published archive automatically.
3. Rebuilds ``public/allure/archive/<run_number>/`` (with the latest ``docs/``
   helper pages so the "Run Summary" and "Previous Runs" sidebar items work
   inside archived reports too) and writes ``public/allure/archive/runs.json``
   consumed by the report panels.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def parse_timestamp(value: Any) -> datetime | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        seconds = float(value)
        if seconds > 10_000_000_000:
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


def human_duration(milliseconds: Any) -> str:
    try:
        ms = float(milliseconds or 0)
    except (TypeError, ValueError):
        ms = 0.0
    if ms <= 0:
        return "0s"
    total_seconds = int(round(ms / 1000.0))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m {seconds}s"
    if minutes:
        return f"{minutes}m {seconds}s"
    return f"{seconds}s"


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def normalize_stats(raw: Any) -> dict[str, int]:
    data = as_dict(raw)
    stats = {
        "total": int(data.get("total", 0) or 0),
        "passed": int(data.get("passed", 0) or 0),
        "failed": int(data.get("failed", 0) or 0),
        "broken": int(data.get("broken", 0) or 0),
        "skipped": int(data.get("skipped", 0) or 0),
        "unknown": int(data.get("unknown", 0) or 0),
    }
    stats["errors"] = stats["broken"]
    return stats


def pass_percentage(stats: dict[str, Any]) -> float | None:
    total = int(stats.get("total", 0) or 0)
    if total <= 0:
        return None
    passed = int(stats.get("passed", 0) or 0)
    return round(passed * 100.0 / total, 1)


def derive_status(stats: dict[str, Any], current_status: Any = None) -> str:
    if current_status and current_status not in ("unknown", "None"):
        return str(current_status)
    if (stats.get("failed") or 0) + (stats.get("broken") or 0) > 0:
        return "failed"
    if (stats.get("total") or 0) > 0:
        return "passed"
    return "unknown"


def env_value(env: dict[str, str], custom: str, standard: str, default: str = "") -> str:
    return str(env.get(custom) or env.get(standard) or default)


def ignore_root_archive(root: Path):
    """Ignore only the top-level ``archive`` directory while copying a report."""
    root_resolved = root.resolve()

    def ignore(directory: str, names: list[str]) -> set[str]:
        try:
            same_root = Path(directory).resolve() == root_resolved
        except OSError:
            same_root = False
        if same_root and "archive" in names:
            return {"archive"}
        return set()

    return ignore


def fallback_executor(report_dir: Path) -> dict[str, Any]:
    executors = read_json(report_dir / "widgets" / "executors.json")
    if isinstance(executors, list) and executors and isinstance(executors[0], dict):
        return executors[0]
    return {}


def read_environment(report_dir: Path) -> dict[str, str]:
    raw = read_json(report_dir / "widgets" / "environment.json")
    result: dict[str, str] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            if not name:
                continue
            values = item.get("values")
            if isinstance(values, list):
                text = ", ".join(str(v) for v in values if v not in (None, ""))
            else:
                text = str(values if values is not None else "")
            if text:
                result[name] = text
    result.pop("Executable", None)
    return result


def _normalized_version_key(name: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "", str(name).lower())
    if key.endswith("version") and len(key) > len("version"):
        key = key[: -len("version")]
    return key


def strip_version_duplicates(
    environment: dict[str, str], software_versions: dict[str, str]
) -> dict[str, str]:
    """Drop environment entries that duplicate a Software Versions entry."""
    software_keys = {
        _normalized_version_key(k) for k in software_versions if str(k).strip()
    }
    software_values = {
        str(v).strip().lower() for v in software_versions.values() if str(v).strip()
    }
    filtered: dict[str, str] = {}
    for key, value in environment.items():
        if _normalized_version_key(key) in software_keys:
            continue
        if str(value).strip().lower() in software_values:
            continue
        filtered[key] = value
    return filtered


def read_suites(report_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(report_dir / "widgets" / "suites.json")
    items = raw.get("items") if isinstance(raw, dict) else None
    suites: list[dict[str, Any]] = []
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            stats = normalize_stats(item.get("statistic"))
            suites.append(
                {
                    "name": str(item.get("name") or "Suite"),
                    "statistic": stats,
                    "pass_percentage": pass_percentage(stats),
                    "status": derive_status(stats),
                }
            )
    return suites


def report_fallback_metadata(report_dir: Path) -> dict[str, Any]:
    """Extract essentials from a stored Allure report when metadata is missing."""
    summary = as_dict(read_json(report_dir / "widgets" / "summary.json"))
    stats = normalize_stats(summary.get("statistic"))
    time_info = as_dict(summary.get("time"))
    environment = read_environment(report_dir)
    started = parse_timestamp(time_info.get("start"))
    software: dict[str, str] = {}
    if environment.get("Python"):
        software["Python"] = environment["Python"]
    if environment.get("Pytest"):
        software["pytest"] = environment["Pytest"]
    if environment.get("OS"):
        software["OS"] = environment["OS"]
    for key in ("Selenium", "pytest-bdd", "allure-pytest", "requests", "jsonschema", "Faker", "python-dotenv"):
        if environment.get(key):
            software[key] = environment[key]
    duration_ms = int(time_info.get("duration") or 0)
    return {
        "statistic": stats,
        "status": derive_status(stats, summary.get("status")),
        "duration_ms": duration_ms,
        "runtime_ms": duration_ms,
        "runtime_human": human_duration(duration_ms),
        "pass_percentage": pass_percentage(stats),
        "run_started_at": iso_utc(started) if started else "",
        "test_started_at": iso_utc(started) if started else "",
        "suites": read_suites(report_dir),
        "environment": strip_version_duplicates(environment, software),
        "software_versions": software,
        "report_name": str(summary.get("reportName") or ""),
    }


def build_metadata(
    env: dict[str, str],
    report_dir: Path,
    retention_days: float,
    now_dt: datetime,
    summary_file: Path | None = None,
) -> dict[str, Any]:
    summary_doc = as_dict(read_json(summary_file)) if summary_file else {}
    current = as_dict(summary_doc.get("current_run"))
    if current:
        meta: dict[str, Any] = dict(current)
        meta.setdefault("repository", current.get("repository", ""))
        meta["duration_ms"] = int(current.get("runtime_ms") or current.get("duration_ms") or 0)
        meta["runtime_ms"] = meta["duration_ms"]
        meta["runtime_human"] = current.get("runtime_human") or human_duration(meta["duration_ms"])
        meta["pass_percentage"] = current.get("pass_percentage", pass_percentage(as_dict(current.get("statistic"))))
        meta["previous_pass_percentage"] = current.get("previous_pass_percentage")
        meta["pass_percentage_delta"] = current.get("pass_percentage_delta")
        meta["statistic"] = normalize_stats(current.get("statistic"))
        meta["status"] = derive_status(meta["statistic"], current.get("status"))
        meta["archived_at"] = iso_utc(now_dt)
        meta["retention_days"] = display_days(retention_days)
        meta["environment"] = strip_version_duplicates(
            as_dict(meta.get("environment")), as_dict(meta.get("software_versions"))
        )
        # Keep the most important fields first for readability.
        return meta

    # Fallback: build from the report + environment when run-summary.json is absent.
    summary = as_dict(read_json(report_dir / "widgets" / "summary.json"))
    executor = fallback_executor(report_dir)
    run_number = (
        env_value(env, "RUN_NUMBER", "GITHUB_RUN_NUMBER")
        or executor.get("buildOrder")
        or "0"
    )
    run_id = env_value(env, "RUN_ID", "GITHUB_RUN_ID")
    server_url = env_value(env, "SERVER_URL", "GITHUB_SERVER_URL", "https://github.com")
    repo = env_value(env, "REPO", "GITHUB_REPOSITORY")
    run_url = env.get("RUN_URL", "")
    if not run_url:
        if run_id and repo:
            run_url = f"{server_url}/{repo}/actions/runs/{run_id}"
        else:
            run_url = str(executor.get("buildUrl", ""))

    try:
        run_number_value: int | str = int(str(run_number))
    except ValueError:
        run_number_value = str(run_number)

    now_iso = iso_utc(now_dt)
    stats = normalize_stats(summary.get("statistic"))
    time_info = as_dict(summary.get("time"))
    started = (
        parse_timestamp(env.get("RUN_STARTED_AT"))
        or parse_timestamp(time_info.get("start"))
        or now_dt
    )
    duration_ms = int(time_info.get("duration") or 0)
    software: dict[str, str] = {}
    software_doc = read_json(report_dir / "software.json")
    if isinstance(software_doc, dict):
        software = {str(k): str(v) for k, v in software_doc.items() if v not in (None, "")}
    report_meta = report_fallback_metadata(report_dir)
    for key, value in as_dict(report_meta.get("software_versions")).items():
        software.setdefault(key, str(value))
    status = derive_status(stats, summary.get("status"))
    pass_pct = pass_percentage(stats)
    script_dir = Path(__file__).resolve().parent
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))
    from execution_profile import build_execution_profile  # noqa: E402
    fallback_execution = build_execution_profile(env)
    return {
        "run_number": run_number_value,
        "run_id": run_id,
        "run_attempt": env_value(env, "RUN_ATTEMPT", "GITHUB_RUN_ATTEMPT", "1"),
        "run_url": str(run_url),
        "workflow": env_value(env, "WORKFLOW", "GITHUB_WORKFLOW"),
        "event": env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
        "branch": env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
        "sha": env_value(env, "SHA", "GITHUB_SHA")[:8],
        "actor": env_value(env, "ACTOR", "GITHUB_ACTOR"),
        "repository": repo,
        "archive_path": f"archive/{run_number_value}/index.html",
        "run_started_at": iso_utc(started),
        "report_generated_at": now_iso,
        "archived_at": now_iso,
        "status": status,
        "statistic": stats,
        "duration_ms": duration_ms,
        "runtime_ms": duration_ms,
        "runtime_human": human_duration(duration_ms),
        "pass_percentage": pass_pct,
        "previous_pass_percentage": None,
        "pass_percentage_delta": None,
        "previous_run": None,
        "retries": 0,
        "suites": report_meta.get("suites", []),
        "failed_tests": [],
        "failed_tests_total": 0,
        "slowest_tests": [],
        "tag_breakdown": [],
        "script_breakdown": [],
        "execution": fallback_execution,
        "environment": strip_version_duplicates(
            as_dict(report_meta.get("environment")), software
        ),
        "software_versions": software,
        "retention_days": display_days(retention_days),
        "legacy": False,
    }


def metadata_timestamp(meta: dict[str, Any], report_dir: Path | None = None) -> datetime | None:
    for field in ("run_started_at", "test_started_at", "report_generated_at", "archived_at"):
        parsed = parse_timestamp(meta.get(field))
        if parsed is not None:
            return parsed
    if report_dir is not None:
        summary = as_dict(read_json(report_dir / "widgets" / "summary.json"))
        time_info = as_dict(summary.get("time"))
        parsed = parse_timestamp(time_info.get("start"))
        if parsed is not None:
            return parsed
        try:
            return datetime.fromtimestamp(report_dir.stat().st_mtime, tz=timezone.utc)
        except OSError:
            return None
    return None


def enrich_legacy_metadata(meta: dict[str, Any], run_dir: Path) -> dict[str, Any]:
    """Fill missing fields on legacy archive metadata from the stored report."""
    enriched = dict(meta)
    fallback = report_fallback_metadata(run_dir)
    stats = normalize_stats(enriched.get("statistic"))
    if not stats.get("total"):
        stats = normalize_stats(fallback.get("statistic"))
    enriched["statistic"] = stats
    if not enriched.get("status") or enriched.get("status") == "unknown":
        enriched["status"] = derive_status(stats, fallback.get("status"))
    duration_ms = int(enriched.get("duration_ms") or 0)
    if not duration_ms:
        duration_ms = int(fallback.get("duration_ms") or 0)
    enriched["duration_ms"] = duration_ms
    enriched["runtime_ms"] = int(enriched.get("runtime_ms") or duration_ms)
    enriched["runtime_human"] = enriched.get("runtime_human") or human_duration(duration_ms)
    enriched["pass_percentage"] = (
        enriched.get("pass_percentage")
        if enriched.get("pass_percentage") is not None
        else pass_percentage(stats)
    )
    if not enriched.get("run_started_at"):
        enriched["run_started_at"] = fallback.get("run_started_at") or enriched.get("archived_at", "")
    if not enriched.get("test_started_at") and fallback.get("test_started_at"):
        enriched["test_started_at"] = fallback["test_started_at"]
    if not enriched.get("suites"):
        enriched["suites"] = fallback.get("suites", [])
    if not enriched.get("environment"):
        enriched["environment"] = fallback.get("environment", {})
    software = as_dict(enriched.get("software_versions"))
    for key, value in as_dict(fallback.get("software_versions")).items():
        software.setdefault(key, value)
    enriched["software_versions"] = software
    # Clean up legacy records that stored version fields in both sections.
    enriched["environment"] = strip_version_duplicates(
        as_dict(enriched.get("environment")), as_dict(software)
    )
    enriched.setdefault("failed_tests", [])
    enriched.setdefault("failed_tests_total", 0)
    enriched.setdefault("slowest_tests", [])
    enriched.setdefault("tag_breakdown", [])
    enriched.setdefault("script_breakdown", [])
    enriched.setdefault("execution", {})
    enriched.setdefault("retries", 0)
    enriched.setdefault("previous_run", None)
    enriched.setdefault("legacy", True)
    enriched["archive_path"] = str(enriched.get("archive_path") or "")
    return enriched


def prune_store(
    store_dir: Path, retention_days: float, cutoff: datetime
) -> list[tuple[str, Path, dict[str, Any]]]:
    """Delete stored runs older than ``cutoff`` and return kept records."""
    records: list[tuple[str, Path, dict[str, Any], datetime | None]] = []
    kept: list[tuple[str, Path, dict[str, Any], datetime | None]] = []
    kept_names: set[str] = set()

    for run_dir in sorted(
        (p for p in store_dir.iterdir() if p.is_dir() and p.name.isdigit()),
        key=lambda p: int(p.name),
    ):
        name = run_dir.name
        meta_path = store_dir / f"{name}.json"
        meta = read_json(meta_path)
        if not isinstance(meta, dict):
            meta = {
                "run_number": int(name),
                "archived_at": "",
                "legacy": True,
            }
        meta = enrich_legacy_metadata(meta, run_dir)
        moment = metadata_timestamp(meta, run_dir)
        if moment is not None and moment < cutoff:
            shutil.rmtree(run_dir, ignore_errors=True)
            meta_path.unlink(missing_ok=True)
            continue
        # Persist enriched metadata so legacy records gain stats/suites/software.
        meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
        kept.append((name, run_dir, meta, moment))
        kept_names.add(name)

    # Remove orphan metadata files whose report directory no longer exists.
    for meta_file in store_dir.glob("*.json"):
        if meta_file.stem not in kept_names:
            meta_file.unlink(missing_ok=True)

    # Sort newest first by timestamp, falling back to run number.
    def sort_key(item: tuple[str, Path, dict[str, Any], datetime | None]):
        name, _path, _meta, moment = item
        return (moment or datetime.min.replace(tzinfo=timezone.utc), int(name))

    kept.sort(key=sort_key, reverse=True)
    return [(name, path, meta) for name, path, meta, _moment in kept]


def sync_docs(report_dir: Path, archived_report: Path) -> None:
    """Refresh ``docs/`` inside an archived report with the current helper files."""
    docs_src = report_dir / "docs"
    if not docs_src.is_dir():
        return
    docs_dest = archived_report / "docs"
    if docs_dest.exists():
        shutil.rmtree(docs_dest)
    shutil.copytree(docs_src, docs_dest)


def manifest_entry(meta: dict[str, Any], run_number_key: str) -> dict[str, Any]:
    stats = normalize_stats(meta.get("statistic"))
    runtime_ms = int(meta.get("runtime_ms") or meta.get("duration_ms") or 0)
    run_number = meta.get("run_number", int(run_number_key) if run_number_key.isdigit() else run_number_key)
    pass_pct = meta.get("pass_percentage")
    if pass_pct is None:
        pass_pct = pass_percentage(stats)
    status = derive_status(stats, meta.get("status"))
    return {
        "run_number": run_number,
        "run_id": str(meta.get("run_id") or ""),
        "run_attempt": str(meta.get("run_attempt") or "1"),
        "run_url": str(meta.get("run_url") or ""),
        "run_started_at": meta.get("run_started_at") or meta.get("test_started_at") or meta.get("archived_at", ""),
        "test_started_at": meta.get("test_started_at", ""),
        "test_finished_at": meta.get("test_finished_at", ""),
        "report_generated_at": meta.get("report_generated_at", ""),
        "archived_at": meta.get("archived_at", ""),
        "event": meta.get("event", ""),
        "branch": meta.get("branch", ""),
        "sha": meta.get("sha", ""),
        "actor": meta.get("actor", ""),
        "workflow": meta.get("workflow", ""),
        "repository": meta.get("repository", ""),
        "status": status,
        "statistic": stats,
        "duration_ms": runtime_ms,
        "runtime_ms": runtime_ms,
        "runtime_human": meta.get("runtime_human") or human_duration(runtime_ms),
        "pass_percentage": pass_pct,
        "previous_pass_percentage": meta.get("previous_pass_percentage"),
        "pass_percentage_delta": meta.get("pass_percentage_delta"),
        "previous_run": meta.get("previous_run"),
        "retries": int(meta.get("retries") or 0),
        "suites": meta.get("suites") or [],
        "failed_tests": meta.get("failed_tests") or [],
        "failed_tests_total": int(meta.get("failed_tests_total") or 0),
        "slowest_tests": meta.get("slowest_tests") or [],
        "tag_breakdown": meta.get("tag_breakdown") or [],
        "script_breakdown": meta.get("script_breakdown") or [],
        "execution": meta.get("execution") or {},
        "environment": meta.get("environment") or {},
        "software_versions": meta.get("software_versions") or {},
        "links": meta.get("links") or {},
        "archive_path": meta.get("archive_path") or f"archive/{run_number}/index.html",
    }


def archive_reports(
    report_dir: Path,
    store_dir: Path,
    retention_days: float,
    env: dict[str, str],
    *,
    summary_file: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if not report_dir.is_dir():
        raise FileNotFoundError(f"Allure report directory not found: {report_dir}")
    if retention_days <= 0:
        raise ValueError("--retention-days must be > 0")

    now_dt = now or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    now_dt = now_dt.astimezone(timezone.utc)
    cutoff = now_dt - timedelta(days=retention_days)

    store_dir.mkdir(parents=True, exist_ok=True)
    if summary_file is None:
        summary_file = report_dir / "run-summary.json"
    meta = build_metadata(env, report_dir, retention_days, now_dt, summary_file)
    run_key = str(meta.get("run_number", "0"))

    # 1. Store the current report (without any nested archive folder).
    dest_report = store_dir / run_key
    if dest_report.exists():
        shutil.rmtree(dest_report)
    shutil.copytree(report_dir, dest_report, ignore=ignore_root_archive(report_dir))
    meta_path = store_dir / f"{run_key}.json"
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Prune the store using the rolling time window.
    kept = prune_store(store_dir, retention_days, cutoff)

    # 3. Rebuild public/allure/archive/<run_number>/ and runs.json.
    archive_root = report_dir / "archive"
    if archive_root.exists():
        shutil.rmtree(archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for run_number, kept_dir, stored_meta in kept:
        archived_report = archive_root / run_number
        shutil.copytree(kept_dir, archived_report)
        sync_docs(report_dir, archived_report)
        entry = manifest_entry(stored_meta, run_number)
        entries.append(entry)

    # Ensure previous-run pass % is available even for legacy entries; then
    # write the calculated values back to the store metadata.
    for idx, entry in enumerate(entries):
        older = entries[idx + 1] if idx + 1 < len(entries) else None
        if entry.get("previous_pass_percentage") is None and older is not None:
            entry["previous_pass_percentage"] = older.get("pass_percentage")
        if entry.get("pass_percentage_delta") is None:
            current_pct = entry.get("pass_percentage")
            prev_pct = entry.get("previous_pass_percentage")
            if current_pct is not None and prev_pct is not None:
                entry["pass_percentage_delta"] = round(current_pct - prev_pct, 1)
        # Persist calculated fields back into the store metadata.
        stored_path = store_dir / f"{entry['run_number']}.json"
        stored_meta = read_json(stored_path)
        if isinstance(stored_meta, dict):
            stored_meta["previous_pass_percentage"] = entry.get("previous_pass_percentage")
            stored_meta["pass_percentage_delta"] = entry.get("pass_percentage_delta")
            stored_meta["pass_percentage"] = entry.get("pass_percentage")
            stored_meta["retention_days"] = display_days(retention_days)
            stored_meta.pop("keep", None)
            stored_path.write_text(json.dumps(stored_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    server_url = env_value(env, "SERVER_URL", "GITHUB_SERVER_URL", "https://github.com")
    repo = env_value(env, "REPO", "GITHUB_REPOSITORY") or str(meta.get("repository", ""))
    retention_value = display_days(retention_days)
    manifest = {
        "generated_at": iso_utc(now_dt),
        "current_run_number": meta.get("run_number"),
        "retention_days": retention_value,
        "retention_label": f"Last {retention_value:g} days",
        "cutoff_at": iso_utc(cutoff),
        "actions_url": f"{server_url}/{repo}/actions" if repo else "",
        "runs": entries,
    }
    (archive_root / "runs.json").write_text(
        json.dumps(manifest, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=Path("public/allure"))
    parser.add_argument("--store-dir", type=Path, default=Path("allure-runs"))
    parser.add_argument(
        "--retention-days",
        type=float,
        default=7,
        help="Keep archived reports newer than this many days (default: 7)",
    )
    parser.add_argument(
        "--summary-file",
        type=Path,
        default=None,
        help="run-summary.json used to enrich archived metadata (default: <report-dir>/run-summary.json)",
    )
    parser.add_argument("--now", default=None, help="Override current time (ISO-8601, for testing)")
    args = parser.parse_args(argv)

    env = dict(os.environ)
    try:
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        manifest = archive_reports(
            args.report_dir,
            args.store_dir,
            args.retention_days,
            env,
            summary_file=args.summary_file,
            now=now,
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Archived Allure reports: current run #{manifest['current_run_number']}; "
        f"keeping {len(manifest['runs'])} run(s) from the last {manifest['retention_days']:g} day(s) "
        f"(cutoff {manifest['cutoff_at']}):"
    )
    for entry in manifest["runs"]:
        stats = entry.get("statistic") or {}
        prev = entry.get("previous_pass_percentage")
        print(
            f"  - Run #{entry['run_number']} (Actions run ID {entry['run_id'] or 'n/a'}): "
            f"{stats.get('passed', 0)}/{stats.get('total', 0)} passed, "
            f"pass={entry.get('pass_percentage')}%, prev_pass={prev}%, "
            f"runtime={entry.get('runtime_human')}, started={entry.get('run_started_at')}, "
            f"status={entry.get('status')}"
        )
    print(f"Manifest written to {args.report_dir / 'archive' / 'runs.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

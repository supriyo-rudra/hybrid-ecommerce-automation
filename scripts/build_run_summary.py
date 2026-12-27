#!/usr/bin/env python3
"""Build a rich, canonical QA run summary for the Allure report, panels and email.

This runs in the ``build-report`` job right after Allure generation, history
trimming and software-version collection. It combines:

* Allure's summary/time/suites/environment/executors/trend widgets
* per-test ``*-result.json`` files (failures, slowest tests, tag breakdown)
* the trimmed ``history/run-metadata.json`` (run timestamps, Actions IDs)
* restored archive metadata (``allure-runs/*.json``) for the previous run
* merged software versions from all CI jobs (``software.json``)
* GitHub Actions environment variables (build details)

Output: ``public/allure/run-summary.json`` consumed by the embedded
**Run Summary** / **Previous Runs** report panels, the Reports Hub and the
post-run email script. Retention is the rolling last 7 days (configurable via
``--retention-days``); ``retention.cutoff_at`` records the pruning boundary.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from execution_profile import attach_actual_scripts, build_execution_profile  # noqa: E402


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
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


def iso_utc(moment: datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def display_days(value: float | int) -> float | int:
    """Return an int for whole-day values so output reads "7 days" not "7.0 days"."""
    number = float(value)
    return int(number) if number.is_integer() else number


def env_value(env: dict[str, str], custom: str, standard: str, default: str = "") -> str:
    return str(env.get(custom) or env.get(standard) or default)


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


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


def default_pages_base(repo: str) -> str:
    owner, _, name = repo.partition("/")
    if not owner or not name:
        return ""
    owner_l, name_l = owner.lower(), name.lower()
    if name_l == f"{owner_l}.github.io":
        return f"https://{owner_l}.github.io/"
    return f"https://{owner_l}.github.io/{name_l}/"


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
    # QA-friendly alias: Allure "broken" means test errors.
    stats["errors"] = stats["broken"]
    return stats


def pass_percentage(stats: dict[str, Any]) -> float | None:
    total = int(stats.get("total", 0) or 0)
    if total <= 0:
        return None
    passed = int(stats.get("passed", 0) or 0)
    return round(passed * 100.0 / total, 1)


def slim_execution(execution: Any) -> dict[str, Any]:
    """Compact execution fields stored on trend/archive rows."""
    data = as_dict(execution)
    if not data:
        return {}
    trigger = as_dict(data.get("trigger"))
    return {
        "profile_id": str(data.get("profile_id") or ""),
        "profile_label": str(data.get("profile_label") or ""),
        "batch": str(data.get("batch") or ""),
        "run_type": str(data.get("run_type") or ""),
        "is_full_run": bool(data.get("is_full_run")),
        "full_run_badge": str(data.get("full_run_badge") or ""),
        "trigger_label": str(trigger.get("label") or ""),
        "trigger_tags": list(data.get("trigger_tags") or trigger.get("tags") or []),
        "batch_tags": list(data.get("batch_tags") or []),
        "stage_count": int(data.get("stage_count") or 0),
    }


def derive_status(stats: dict[str, Any], raw_status: Any = None) -> str:
    if raw_status and raw_status not in ("unknown", "None"):
        return str(raw_status)
    if int(stats.get("failed", 0) or 0) + int(stats.get("broken", 0) or 0) > 0:
        return "failed"
    if int(stats.get("total", 0) or 0) > 0:
        return "passed"
    return "unknown"


def suite_status(stats: dict[str, Any]) -> str:
    if int(stats.get("failed", 0) or 0) + int(stats.get("broken", 0) or 0) > 0:
        return "failed"
    if int(stats.get("total", 0) or 0) > 0:
        return "passed"
    return "unknown"


def environment_dict(report_dir: Path) -> dict[str, str]:
    raw = read_json(report_dir / "widgets" / "environment.json")
    result: dict[str, str] = {}
    if isinstance(raw, list):
        for item in raw:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            values = item.get("values")
            if not name:
                continue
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
    """Keep test configuration in Environment and versions in Software Versions.

    Drops environment entries whose name matches a software version key
    (case/punctuation insensitive, optional "Version" suffix) or whose value
    exactly matches a software version.
    """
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


def store_metadata_by_run(store_dir: Path | None) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    if not store_dir or not store_dir.is_dir():
        return result
    for path in sorted(store_dir.glob("*.json")):
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        number = data.get("run_number", path.stem)
        result[str(number)] = data
    return result


REPO_ROOT = Path(__file__).resolve().parent.parent


def _source_file_from_result(full_name: str, labels: dict[str, str]) -> str:
    """Resolve the Python test script that produced an Allure result.

    allure-pytest writes ``package`` as a dotted module path and ``fullName``
    as ``tests.api.test_x.TestClass#test_name`` (or a ``path::test`` node id
    for some plugins), so handle both forms and path-style names.
    """
    package = str(labels.get("package") or "").strip()
    if package:
        if package.startswith("tests/") and package.endswith(".py"):
            return package
        candidate = package.replace(".", "/") + ".py"
        if candidate.startswith("tests/"):
            return candidate
    raw = str(full_name or "").strip()
    if not raw:
        return ""
    if "::" in raw:
        candidate = raw.split("::", 1)[0].strip()
        if candidate.startswith("tests/") and candidate.endswith(".py"):
            return candidate
    head = re.split(r"[#:]", raw, maxsplit=1)[0].strip()
    if head.startswith("tests."):
        parts = head.split(".")
        for end in range(len(parts), 1, -1):
            candidate = "/".join(parts[:end]) + ".py"
            if (REPO_ROOT / candidate).is_file():
                return candidate
        # Module file may not exist locally (e.g. renamed/deleted test); drop a
        # trailing Capitalized class segment and use the remaining module path.
        while parts and parts[-1][:1].isupper():
            parts.pop()
        if len(parts) >= 2:
            return "/".join(parts) + ".py"
    match = re.search(r"(tests/[\w./-]+\.py)", raw)
    return match.group(1) if match else ""


def collect_result_details(results_dir: Path | None) -> dict[str, Any]:
    """Aggregate per-test failure/slowest/tag details from Allure result files."""
    details: dict[str, Any] = {
        "failed_tests": [],
        "failed_tests_total": 0,
        "slowest_tests": [],
        "tag_breakdown": [],
        "script_breakdown": [],
        "result_file_count": 0,
    }
    if not results_dir or not results_dir.is_dir():
        return details

    # pytest-rerunfailures/allure-pytest can emit one result file per attempt;
    # keep only the latest attempt per test (same historyId/fullName) so retries
    # that eventually pass are not reported as failures.
    latest_by_test: dict[str, dict[str, Any]] = {}
    for path in sorted(results_dir.glob("*-result.json")):
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        details["result_file_count"] += 1
        labels = {}
        for label in data.get("labels") or []:
            if isinstance(label, dict) and label.get("name"):
                labels.setdefault(str(label["name"]), str(label.get("value") or ""))
        tags = sorted(
            {
                str(label.get("value"))
                for label in data.get("labels") or []
                if isinstance(label, dict)
                and label.get("name") == "tag"
                and label.get("value") not in (None, "")
            }
        )
        suite = labels.get("parentSuite") or labels.get("suite") or labels.get("package") or "Tests"
        status = str(data.get("status") or "unknown")
        start_ms = data.get("start")
        stop_ms = data.get("stop")
        duration_ms = 0
        if isinstance(start_ms, (int, float)) and isinstance(stop_ms, (int, float)):
            duration_ms = max(0, int(stop_ms - start_ms))
        name = str(data.get("name") or path.stem)
        full_name = str(data.get("fullName") or name)
        source_file = _source_file_from_result(full_name, labels)
        test_key = str(data.get("historyId") or full_name or name)
        message = ""
        status_details = data.get("statusDetails")
        if isinstance(status_details, dict):
            message = str(status_details.get("message") or "")
        record = {
            "key": test_key,
            "stop_ms": float(stop_ms) if isinstance(stop_ms, (int, float)) else 0.0,
            "name": name,
            "full_name": full_name,
            "suite": suite,
            "status": status,
            "duration_ms": duration_ms,
            "message": message,
            "tags": tags,
            "source_file": source_file,
        }
        existing = latest_by_test.get(test_key)
        if existing is None or (record["stop_ms"], path.name) >= (existing["stop_ms"], existing.get("file", "")):
            record["file"] = path.name
            latest_by_test[test_key] = record

    failed: list[dict[str, Any]] = []
    all_tests: list[dict[str, Any]] = []
    tag_stats: dict[str, dict[str, Any]] = {}
    script_stats: dict[str, dict[str, Any]] = {}
    for record in latest_by_test.values():
        status = record["status"]
        source_file = record.get("source_file") or ""
        if source_file:
            bucket = script_stats.setdefault(
                source_file,
                {"file": source_file, "total": 0, "passed": 0, "failed": 0, "broken": 0, "skipped": 0},
            )
            bucket["total"] += 1
            if status == "passed":
                bucket["passed"] += 1
            elif status == "failed":
                bucket["failed"] += 1
            elif status == "broken":
                bucket["broken"] += 1
            elif status == "skipped":
                bucket["skipped"] += 1
            else:
                bucket.setdefault("other", 0)
                bucket["other"] += 1
        test_entry = {
            "name": record["name"],
            "full_name": record["full_name"],
            "suite": record["suite"],
            "status": status,
            "duration_ms": record["duration_ms"],
        }
        all_tests.append(test_entry)
        if status in ("failed", "broken"):
            failed_entry = dict(test_entry)
            if record["message"]:
                failed_entry["message"] = record["message"][:300]
            failed.append(failed_entry)
        for tag in record["tags"]:
            bucket = tag_stats.setdefault(
                tag, {"tag": tag, "total": 0, "passed": 0, "failed": 0, "broken": 0, "skipped": 0}
            )
            bucket["total"] += 1
            if status == "passed":
                bucket["passed"] += 1
            elif status == "failed":
                bucket["failed"] += 1
            elif status == "broken":
                bucket["broken"] += 1
            elif status == "skipped":
                bucket["skipped"] += 1

    failed.sort(key=lambda t: (t["status"] != "failed", t["suite"], t["name"]))
    details["failed_tests_total"] = len(failed)
    details["failed_tests"] = failed[:15]

    slowest = sorted(all_tests, key=lambda t: t["duration_ms"], reverse=True)[:8]
    details["slowest_tests"] = slowest

    tags = []
    for bucket in tag_stats.values():
        bucket["pass_percentage"] = pass_percentage(bucket)
        bucket["errors"] = bucket["broken"]
        tags.append(bucket)
    tags.sort(key=lambda t: (-t["total"], t["tag"]))
    details["tag_breakdown"] = tags

    scripts = []
    for bucket in script_stats.values():
        bucket["pass_percentage"] = pass_percentage(bucket)
        bucket["errors"] = bucket["broken"]
        scripts.append(bucket)
    scripts.sort(key=lambda s: (-s["total"], s["file"]))
    details["script_breakdown"] = scripts
    return details


def collect_suites(report_dir: Path, results_dir: Path | None) -> list[dict[str, Any]]:
    raw = read_json(report_dir / "widgets" / "suites.json")
    suites: list[dict[str, Any]] = []
    items = raw.get("items") if isinstance(raw, dict) else None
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
                    "status": suite_status(stats),
                }
            )
    if not suites and results_dir and results_dir.is_dir():
        grouped: dict[str, dict[str, int]] = {}
        for path in results_dir.glob("*-result.json"):
            data = read_json(path)
            if not isinstance(data, dict):
                continue
            suite = "Tests"
            for label in data.get("labels") or []:
                if isinstance(label, dict) and label.get("name") == "parentSuite":
                    suite = str(label.get("value") or "Tests")
                    break
            bucket = grouped.setdefault(suite, {"total": 0, "passed": 0, "failed": 0, "broken": 0, "skipped": 0, "unknown": 0})
            bucket["total"] += 1
            status = str(data.get("status") or "unknown")
            if status in bucket:
                bucket[status] += 1
        for name, raw_stats in sorted(grouped.items()):
            stats = normalize_stats(raw_stats)
            suites.append(
                {
                    "name": name,
                    "statistic": stats,
                    "pass_percentage": pass_percentage(stats),
                    "status": suite_status(stats),
                }
            )
    return suites


def category_breakdown(report_dir: Path) -> list[dict[str, Any]]:
    raw = read_json(report_dir / "widgets" / "categories.json")
    items = raw.get("items") if isinstance(raw, dict) else None
    result: list[dict[str, Any]] = []
    if isinstance(items, list):
        for item in items:
            if not isinstance(item, dict):
                continue
            stats = normalize_stats(item.get("statistic"))
            if stats["total"] > 0:
                result.append({"name": str(item.get("name") or "Category"), "total": stats["total"], "statistic": stats})
    return result


# --------------------------------------------------------------------------- #
# Main summary builder
# --------------------------------------------------------------------------- #
def build_summary(
    report_dir: Path,
    results_dir: Path | None,
    store_dir: Path | None,
    software_file: Path | None,
    retention_days: float,
    env: dict[str, str],
    *,
    now: datetime | None = None,
    run_started_at_override: datetime | None = None,
) -> dict[str, Any]:
    if not report_dir.is_dir():
        raise FileNotFoundError(f"Allure report directory not found: {report_dir}")

    now_dt = now or datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    now_dt = now_dt.astimezone(timezone.utc)
    cutoff = now_dt - timedelta(days=retention_days)

    summary = as_dict(read_json(report_dir / "widgets" / "summary.json"))
    stats = normalize_stats(summary.get("statistic"))
    time_info = as_dict(summary.get("time"))
    duration_ms = int(time_info.get("duration") or 0)
    summary_start = parse_timestamp(time_info.get("start"))
    summary_stop = parse_timestamp(time_info.get("stop"))

    executors = read_json(report_dir / "widgets" / "executors.json")
    executor = executors[0] if isinstance(executors, list) and executors and isinstance(executors[0], dict) else {}

    raw_number = (
        env_value(env, "RUN_NUMBER", "GITHUB_RUN_NUMBER")
        or executor.get("buildOrder")
        or ""
    )
    if not str(raw_number).strip():
        name = str(summary.get("reportName") or "")
        raw_number = name.rsplit("#", 1)[-1] if "#" in name else "0"
    try:
        run_number: int | str = int(str(raw_number))
    except ValueError:
        run_number = str(raw_number)

    run_id = env_value(env, "RUN_ID", "GITHUB_RUN_ID")
    server_url = env_value(env, "SERVER_URL", "GITHUB_SERVER_URL", "https://github.com")
    repo = env_value(env, "REPO", "GITHUB_REPOSITORY")
    run_url = env.get("RUN_URL", "") or str(executor.get("buildUrl") or "")
    if not run_url and run_id and repo:
        run_url = f"{server_url}/{repo}/actions/runs/{run_id}"

    started_dt = (
        run_started_at_override
        or parse_timestamp(env.get("RUN_STARTED_AT"))
        or summary_start
        or now_dt
    )
    run_started_at = iso_utc(started_dt)
    report_generated_at = iso_utc(now_dt)
    runtime_human = human_duration(duration_ms)
    pipeline_elapsed_ms = max(0, int((now_dt - started_dt).total_seconds() * 1000))
    status = derive_status(stats, summary.get("status"))
    current_pass = pass_percentage(stats)
    retries = 0
    retry_trend = read_json(report_dir / "widgets" / "retry-trend.json")
    if isinstance(retry_trend, list) and retry_trend:
        first = retry_trend[0] if isinstance(retry_trend[0], dict) else {}
        data = as_dict(first.get("data"))
        retries = int(data.get("retry") or 0)

    # Software versions: collected versions file merged in CI, with environment fallback.
    raw_environment = environment_dict(report_dir)
    software_versions: dict[str, str] = {}
    if software_file and software_file.is_file():
        loaded = read_json(software_file)
        if isinstance(loaded, dict):
            for key, value in loaded.items():
                if value not in (None, ""):
                    software_versions[str(key)] = str(value)
    fallback_versions = {
        "Python": raw_environment.get("Python", ""),
        "pytest": raw_environment.get("Pytest", ""),
        "OS": raw_environment.get("OS", ""),
    }
    for key, value in fallback_versions.items():
        if value:
            software_versions.setdefault(key, value)
    # Environment/Test Configuration holds only configuration details; version
    # entries live under Software Versions so they are not shown twice.
    environment = strip_version_duplicates(raw_environment, software_versions)

    # History metadata / archive store metadata keyed by run number.
    history_meta_doc = as_dict(read_json(report_dir / "history" / "run-metadata.json"))
    history_meta = as_dict(history_meta_doc.get("runs"))
    store_meta = store_metadata_by_run(store_dir)

    def merged_run_meta(key: str) -> dict[str, Any]:
        rich = as_dict(store_meta.get(key))
        hist = as_dict(history_meta.get(key))
        combined: dict[str, Any] = dict(hist)
        # Archived-run metadata is richer (build details, software, tests), so
        # let its populated fields win over the slim history record.
        for k, v in rich.items():
            if v not in (None, "", {}, []):
                combined[k] = v
        return combined

    # Trend entries come from the trimmed Allure history (last 7 days), then
    # enriched with metadata and fallbacks from the archive store.
    history_trend_raw = read_json(report_dir / "history" / "history-trend.json")
    history_trend = [e for e in history_trend_raw if isinstance(e, dict)] if isinstance(history_trend_raw, list) else []
    duration_trend_raw = read_json(report_dir / "history" / "duration-trend.json")
    duration_by_key: dict[str, int] = {}
    if isinstance(duration_trend_raw, list):
        for entry in duration_trend_raw:
            if not isinstance(entry, dict):
                continue
            key = str(entry.get("buildOrder", entry.get("reportName", "")))
            data = as_dict(entry.get("data"))
            try:
                duration_by_key[key] = int(data.get("duration") or 0)
            except (TypeError, ValueError):
                duration_by_key[key] = 0

    def key_for_entry(entry: dict[str, Any]) -> str:
        bo = entry.get("buildOrder")
        if bo is not None and str(bo) != "":
            return str(bo)
        name = str(entry.get("reportName") or "")
        if "#" in name and name.rsplit("#", 1)[-1].strip().isdigit():
            return name.rsplit("#", 1)[-1].strip()
        return name.strip()

    trend: list[dict[str, Any]] = []
    seen_numbers: set[str] = set()
    for idx, entry in enumerate(history_trend):
        key = key_for_entry(entry)
        data = as_dict(entry.get("data"))
        entry_stats = normalize_stats(data)
        meta = merged_run_meta(key)
        entry_number = meta.get("run_number", key)
        try:
            entry_number_int: int | str = int(str(entry_number))
        except ValueError:
            entry_number_int = str(entry_number)
        is_current = (key == str(run_number)) or (idx == 0 and not history_trend[0].get("buildOrder"))
        if is_current:
            entry_stats = stats
            meta = {**meta}
            meta.update(
                {
                    "run_id": meta.get("run_id") or run_id,
                    "run_url": meta.get("run_url") or run_url,
                    "run_started_at": meta.get("run_started_at") or run_started_at,
                    "event": meta.get("event") or env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
                    "branch": meta.get("branch") or env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
                    "sha": meta.get("sha") or env_value(env, "SHA", "GITHUB_SHA")[:8],
                    "actor": meta.get("actor") or env_value(env, "ACTOR", "GITHUB_ACTOR"),
                    "workflow": meta.get("workflow") or env_value(env, "WORKFLOW", "GITHUB_WORKFLOW"),
                    "duration_ms": duration_ms,
                },
            )
        started = str(
            meta.get("run_started_at")
            or meta.get("started_at")
            or meta.get("archived_at")
            or ""
        )
        runtime_ms = int(meta.get("duration_ms") or duration_by_key.get(key, 0) or 0)
        entry_status = derive_status(entry_stats, meta.get("status"))
        trend_entry = {
            "run_number": entry_number_int,
            "run_id": str(meta.get("run_id") or ""),
            "run_url": str(meta.get("run_url") or ""),
            "label": str(entry.get("reportName") or meta.get("report_name") or f"Run #{entry_number_int}"),
            "run_started_at": started,
            "runtime_ms": runtime_ms,
            "runtime_human": human_duration(runtime_ms),
            "status": entry_status,
            "statistic": entry_stats,
            "pass_percentage": pass_percentage(entry_stats),
            "is_current": is_current,
            "event": str(meta.get("event") or ""),
            "branch": str(meta.get("branch") or ""),
            "sha": str(meta.get("sha") or ""),
            "actor": str(meta.get("actor") or ""),
            "execution": slim_execution(meta.get("execution")),
            "legacy": bool(meta.get("legacy", False)),
        }
        trend.append(trend_entry)
        if str(entry_number_int) == str(run_number) or is_current:
            seen_numbers.add(str(run_number))
        else:
            seen_numbers.add(str(entry_number_int))

    # If no history existed, seed trend with the current run and recent store runs.
    if not trend:
        trend.append(
            {
                "run_number": run_number,
                "run_id": run_id,
                "run_url": run_url,
                "label": f"Run #{run_number}",
                "run_started_at": run_started_at,
                "runtime_ms": duration_ms,
                "runtime_human": runtime_human,
                "status": status,
                "statistic": stats,
                "pass_percentage": current_pass,
                "is_current": True,
                "event": env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
                "branch": env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
                "sha": env_value(env, "SHA", "GITHUB_SHA")[:8],
                "actor": env_value(env, "ACTOR", "GITHUB_ACTOR"),
                "legacy": False,
            }
        )
        seen_numbers.add(str(run_number))
        store_entries = []
        for key, meta in store_meta.items():
            moment = parse_timestamp(meta.get("run_started_at") or meta.get("archived_at"))
            if moment is None or moment < cutoff:
                continue
            if str(meta.get("run_number", key)) == str(run_number):
                continue
            entry_stats = normalize_stats(meta.get("statistic"))
            runtime_ms = int(meta.get("duration_ms") or 0)
            store_entries.append(
                {
                    "run_number": meta.get("run_number", key),
                    "run_id": str(meta.get("run_id") or ""),
                    "run_url": str(meta.get("run_url") or ""),
                    "label": f"Run #{meta.get('run_number', key)}",
                    "run_started_at": iso_utc(moment),
                    "runtime_ms": runtime_ms,
                    "runtime_human": human_duration(runtime_ms),
                    "status": derive_status(entry_stats, meta.get("status")),
                    "statistic": entry_stats,
                    "pass_percentage": pass_percentage(entry_stats),
                    "is_current": False,
                    "event": str(meta.get("event") or ""),
                    "branch": str(meta.get("branch") or ""),
                    "sha": str(meta.get("sha") or ""),
                    "actor": str(meta.get("actor") or ""),
                    "execution": slim_execution(meta.get("execution")),
                    "legacy": bool(meta.get("legacy", False)),
                }
            )
        store_entries.sort(key=lambda e: e.get("run_started_at") or "", reverse=True)
        trend.extend(store_entries)

    # Ensure the current run's trend row has the freshest build info.
    for entry in trend:
        if entry.get("is_current"):
            entry["run_number"] = run_number
            entry["run_id"] = run_id or entry.get("run_id", "")
            entry["run_url"] = run_url or entry.get("run_url", "")
            entry["run_started_at"] = run_started_at
            entry["runtime_ms"] = duration_ms
            entry["runtime_human"] = runtime_human
            entry["status"] = status
            entry["statistic"] = stats
            entry["pass_percentage"] = current_pass
            entry["event"] = env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME")
            entry["branch"] = env_value(env, "REF_NAME", "GITHUB_REF_NAME")
            entry["sha"] = env_value(env, "SHA", "GITHUB_SHA")[:8]
            entry["actor"] = env_value(env, "ACTOR", "GITHUB_ACTOR")

    # Previous run = nearest older trend entry after the current one.
    current_index = next((i for i, e in enumerate(trend) if e.get("is_current")), 0)
    previous_entry: dict[str, Any] | None = None
    if len(trend) > current_index + 1:
        previous_entry = trend[current_index + 1]
    elif len(trend) > 1:
        previous_entry = trend[1] if trend[0].get("is_current") else trend[0]

    for i, entry in enumerate(trend):
        older = trend[i + 1] if i + 1 < len(trend) else None
        entry["previous_pass_percentage"] = older.get("pass_percentage") if older else None
        entry["pass_percentage_delta"] = (
            round(entry["pass_percentage"] - older["pass_percentage"], 1)
            if older and entry.get("pass_percentage") is not None and older.get("pass_percentage") is not None
            else None
        )

    previous_run: dict[str, Any] | None = None
    previous_pass: float | None = None
    if previous_entry:
        prev_key = str(previous_entry.get("run_number"))
        prev_meta = merged_run_meta(prev_key)
        previous_pass = previous_entry.get("pass_percentage")
        previous_run = {
            "run_number": previous_entry.get("run_number"),
            "run_id": previous_entry.get("run_id", ""),
            "run_url": previous_entry.get("run_url", ""),
            "run_started_at": previous_entry.get("run_started_at", ""),
            "runtime_ms": previous_entry.get("runtime_ms", 0),
            "runtime_human": previous_entry.get("runtime_human", "0s"),
            "status": previous_entry.get("status", "unknown"),
            "statistic": previous_entry.get("statistic", normalize_stats({})),
            "pass_percentage": previous_pass,
            "software_versions": as_dict(prev_meta.get("software_versions")),
        }
    delta = (
        round(current_pass - previous_pass, 1)
        if current_pass is not None and previous_pass is not None
        else None
    )

    suites = collect_suites(report_dir, results_dir)
    result_details = collect_result_details(results_dir)
    categories = category_breakdown(report_dir)
    execution = attach_actual_scripts(
        build_execution_profile(env),
        result_details["script_breakdown"],
    )
    execution_slim = slim_execution(execution)
    for entry in trend:
        if entry.get("is_current"):
            entry["execution"] = execution_slim

    pages_base = (env.get("PAGES_BASE_URL") or default_pages_base(repo)).rstrip("/")
    pages_base = f"{pages_base}/" if pages_base else ""
    links = {
        "allure_report": f"{pages_base}allure/" if pages_base else "",
        "previous_runs": f"{pages_base}allure/#previous-runs" if pages_base else "",
        "run_summary": f"{pages_base}allure/#run-summary" if pages_base else "",
        "reports_hub": pages_base,
        "actions_run": run_url,
        "workflow_artifacts": f"{run_url}#artifacts" if run_url else "",
    }

    retention_value = display_days(retention_days)
    build_details = {
        "run_number": run_number,
        "run_id": run_id,
        "run_attempt": env_value(env, "RUN_ATTEMPT", "GITHUB_RUN_ATTEMPT", "1"),
        "run_url": run_url,
        "workflow": env_value(env, "WORKFLOW", "GITHUB_WORKFLOW"),
        "event": env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
        "branch": env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
        "sha": env_value(env, "SHA", "GITHUB_SHA")[:8],
        "actor": env_value(env, "ACTOR", "GITHUB_ACTOR"),
        "repository": repo,
        "runner_os": raw_environment.get("OS") or software_versions.get("OS", ""),
        "run_started_at": run_started_at,
        "test_started_at": iso_utc(summary_start),
        "test_finished_at": iso_utc(summary_stop),
        "report_generated_at": report_generated_at,
        "test_runtime_ms": duration_ms,
        "test_runtime_human": runtime_human,
        "pipeline_elapsed_ms": pipeline_elapsed_ms,
        "pipeline_elapsed_human": human_duration(pipeline_elapsed_ms),
        "retention_days": retention_value,
        "cutoff_at": iso_utc(cutoff),
    }

    current_run = {
        "run_number": run_number,
        "run_id": run_id,
        "run_attempt": build_details["run_attempt"],
        "run_url": run_url,
        "workflow": build_details["workflow"],
        "event": build_details["event"],
        "branch": build_details["branch"],
        "sha": build_details["sha"],
        "actor": build_details["actor"],
        "repository": repo,
        "run_started_at": run_started_at,
        "test_started_at": build_details["test_started_at"],
        "test_finished_at": build_details["test_finished_at"],
        "report_generated_at": report_generated_at,
        "runtime_ms": duration_ms,
        "runtime_human": runtime_human,
        "pipeline_elapsed_ms": pipeline_elapsed_ms,
        "pipeline_elapsed_human": build_details["pipeline_elapsed_human"],
        "status": status,
        "statistic": stats,
        "pass_percentage": current_pass,
        "previous_pass_percentage": previous_pass,
        "pass_percentage_delta": delta,
        "previous_run": previous_run,
        "retries": retries,
        "suites": suites,
        "failed_tests": result_details["failed_tests"],
        "failed_tests_total": result_details["failed_tests_total"],
        "slowest_tests": result_details["slowest_tests"],
        "tag_breakdown": result_details["tag_breakdown"],
        "script_breakdown": result_details["script_breakdown"],
        "execution": execution,
        "categories": categories,
        "environment": environment,
        "software_versions": software_versions,
        "links": links,
        "retention": {
            "days": retention_value,
            "cutoff_at": iso_utc(cutoff),
            "policy": f"Rolling last {retention_value:g} days - records older than {iso_utc(cutoff)} are deleted automatically on every build.",
        },
        "archive_path": f"archive/{run_number}/index.html",
        "report_generated": bool(summary),
        "result_file_count": result_details["result_file_count"],
    }

    return {
        "schema_version": 1,
        "generated_at": report_generated_at,
        "retention_days": retention_value,
        "cutoff_at": iso_utc(cutoff),
        "current_run": current_run,
        "execution": execution,
        "previous_run": previous_run,
        "trend": trend,
        "software_versions": software_versions,
        "build_details": build_details,
        "links": links,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=Path("public/allure"))
    parser.add_argument("--results-dir", type=Path, default=Path("allure-results"))
    parser.add_argument("--store-dir", type=Path, default=Path("allure-runs"))
    parser.add_argument("--software-file", type=Path, default=Path("public/allure/software.json"))
    parser.add_argument("--retention-days", type=float, default=7)
    parser.add_argument("--output", type=Path, default=Path("public/allure/run-summary.json"))
    parser.add_argument("--now", default=None, help="Override current time (ISO-8601, for testing)")
    parser.add_argument("--run-started-at", default=None, help="Override run start timestamp (ISO-8601)")
    args = parser.parse_args(argv)

    env = dict(os.environ)
    try:
        now = parse_timestamp(args.now) if args.now else datetime.now(timezone.utc)
        started = parse_timestamp(args.run_started_at) if args.run_started_at else None
        data = build_summary(
            args.report_dir,
            args.results_dir if args.results_dir.exists() else None,
            args.store_dir if args.store_dir.exists() else None,
            args.software_file,
            args.retention_days,
            env,
            now=now,
            run_started_at_override=started,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        cur = data["current_run"]
        stats = cur["statistic"]
        print(
            f"Run summary written to {args.output}: Run #{cur['run_number']} "
            f"status={cur['status']} passed={stats['passed']}/{stats['total']} "
            f"failed={stats['failed']} errors={stats['errors']} skipped={stats['skipped']} "
            f"pass={cur['pass_percentage']}% previous_pass={cur['previous_pass_percentage']}%"
        )
        print(
            f"  started={cur['run_started_at']} runtime={cur['runtime_human']} "
            f"trend_entries={len(data['trend'])} software_keys={len(data['software_versions'])}"
        )
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

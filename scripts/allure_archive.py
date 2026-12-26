#!/usr/bin/env python3
"""Archive full Allure reports for the last N pipeline runs on GitHub Pages.

Runs in the ``build-report`` job after the current report has been generated,
trimmed and injected with the sidebar helper:

1. Copies the current report (minus the ``archive/`` folder) into the cache
   store (``allure-runs/<run_number>/``) and records its metadata.
2. Prunes the store to the newest ``--keep`` runs (default: 7).
3. Rebuilds ``public/allure/archive/<run_number>/`` (with the latest ``docs/``
   helper pages so the "Previous Runs" sidebar item works inside archived
   reports too) and writes ``public/allure/archive/runs.json`` (run numbers,
   Actions run IDs, stats, links) consumed by the "Previous Runs" sidebar
   panel in every report.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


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


def env_value(env: dict[str, str], custom: str, standard: str, default: str = "") -> str:
    return str(env.get(custom) or env.get(standard) or default)


def build_metadata(env: dict[str, str], report_dir: Path, keep: int) -> dict[str, Any]:
    summary = read_json(report_dir / "widgets" / "summary.json") or {}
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
        if run_id:
            run_url = f"{server_url}/{repo}/actions/runs/{run_id}"
        else:
            run_url = executor.get("buildUrl", "")

    try:
        run_number_value: int | str = int(str(run_number))
    except ValueError:
        run_number_value = str(run_number)

    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    stats = summary.get("statistic") if isinstance(summary, dict) else {}
    time_info = summary.get("time") if isinstance(summary, dict) else {}
    if not isinstance(stats, dict):
        stats = {}
    status = summary.get("status") if isinstance(summary, dict) else None
    if not status or status == "unknown":
        if (stats.get("failed") or 0) + (stats.get("broken") or 0) > 0:
            status = "failed"
        elif (stats.get("total") or 0) > 0:
            status = "passed"
        else:
            status = "unknown"
    return {
        "run_number": run_number_value,
        "run_id": run_id,
        "run_attempt": env_value(env, "RUN_ATTEMPT", "GITHUB_RUN_ATTEMPT", "1"),
        "run_url": str(run_url),
        "run_started_at": env.get("RUN_STARTED_AT", "") or now,
        "event": env_value(env, "EVENT_NAME", "GITHUB_EVENT_NAME"),
        "branch": env_value(env, "REF_NAME", "GITHUB_REF_NAME"),
        "sha": env_value(env, "SHA", "GITHUB_SHA")[:8],
        "actor": env_value(env, "ACTOR", "GITHUB_ACTOR"),
        "workflow": env_value(env, "WORKFLOW", "GITHUB_WORKFLOW"),
        "repository": repo,
        "archived_at": now,
        "keep": keep,
        "statistic": stats,
        "status": status,
        "duration_ms": time_info.get("duration", 0) if isinstance(time_info, dict) else 0,
    }


def prune_store(store_dir: Path, keep: int) -> list[Path]:
    run_dirs = sorted(
        (p for p in store_dir.iterdir() if p.is_dir() and p.name.isdigit()),
        key=lambda p: int(p.name),
        reverse=True,
    )
    kept = run_dirs[:keep]
    kept_names = {p.name for p in kept}
    for path in run_dirs:
        if path.name not in kept_names:
            shutil.rmtree(path, ignore_errors=True)
    for meta_file in store_dir.glob("*.json"):
        if meta_file.stem not in kept_names:
            meta_file.unlink(missing_ok=True)
    return kept


def sync_docs(report_dir: Path, archived_report: Path) -> None:
    """Refresh ``docs/`` inside an archived report with the current helper files."""
    docs_src = report_dir / "docs"
    if not docs_src.is_dir():
        return
    docs_dest = archived_report / "docs"
    if docs_dest.exists():
        shutil.rmtree(docs_dest)
    shutil.copytree(docs_src, docs_dest)


def archive_reports(report_dir: Path, store_dir: Path, keep: int, env: dict[str, str]) -> dict[str, Any]:
    if not report_dir.is_dir():
        raise FileNotFoundError(f"Allure report directory not found: {report_dir}")
    if keep < 1:
        raise ValueError("--keep must be >= 1")

    store_dir.mkdir(parents=True, exist_ok=True)
    meta = build_metadata(env, report_dir, keep)
    run_key = str(meta["run_number"])

    # 1. Store the current report (without any nested archive folder).
    dest_report = store_dir / run_key
    if dest_report.exists():
        shutil.rmtree(dest_report)
    shutil.copytree(report_dir, dest_report, ignore=ignore_root_archive(report_dir))
    (store_dir / f"{run_key}.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # 2. Keep only the newest N runs in the persistent store.
    kept_dirs = prune_store(store_dir, keep)

    # 3. Rebuild public/allure/archive/<run_number>/ and runs.json.
    archive_root = report_dir / "archive"
    if archive_root.exists():
        shutil.rmtree(archive_root)
    archive_root.mkdir(parents=True, exist_ok=True)

    entries: list[dict[str, Any]] = []
    for kept_dir in kept_dirs:
        run_number = kept_dir.name
        stored_meta = read_json(store_dir / f"{run_number}.json")
        if not isinstance(stored_meta, dict):
            stored_meta = build_metadata({**env, "RUN_NUMBER": run_number}, kept_dir, keep)
        archived_report = archive_root / run_number
        shutil.copytree(kept_dir, archived_report)
        sync_docs(report_dir, archived_report)

        summary = read_json(kept_dir / "widgets" / "summary.json") or {}
        stats = summary.get("statistic") if isinstance(summary, dict) else {}
        time_info = summary.get("time") if isinstance(summary, dict) else {}
        if not isinstance(stats, dict):
            stats = {}
        entry_status = stored_meta.get("status") or "unknown"
        if entry_status == "unknown":
            if (stats.get("failed") or 0) + (stats.get("broken") or 0) > 0:
                entry_status = "failed"
            elif (stats.get("total") or 0) > 0:
                entry_status = "passed"
        entry = {
            "run_number": stored_meta.get("run_number", int(run_number) if run_number.isdigit() else run_number),
            "run_id": stored_meta.get("run_id", ""),
            "run_attempt": stored_meta.get("run_attempt", "1"),
            "run_url": stored_meta.get("run_url", ""),
            "run_started_at": stored_meta.get("run_started_at", "") or stored_meta.get("archived_at", ""),
            "event": stored_meta.get("event", ""),
            "branch": stored_meta.get("branch", ""),
            "sha": stored_meta.get("sha", ""),
            "actor": stored_meta.get("actor", ""),
            "workflow": stored_meta.get("workflow", ""),
            "archived_at": stored_meta.get("archived_at", ""),
            "status": entry_status,
            "statistic": stats if stats else (stored_meta.get("statistic") or {}),
            "duration_ms": time_info.get("duration", 0) if isinstance(time_info, dict) else stored_meta.get("duration_ms", 0),
            "archive_path": f"archive/{run_number}/index.html",
        }
        entries.append(entry)

    server_url = env_value(env, "SERVER_URL", "GITHUB_SERVER_URL", "https://github.com")
    repo = env_value(env, "REPO", "GITHUB_REPOSITORY") or meta.get("repository", "")
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "current_run_number": meta["run_number"],
        "keep": keep,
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
    parser.add_argument("--keep", type=int, default=7)
    args = parser.parse_args(argv)

    env = dict(os.environ)
    try:
        manifest = archive_reports(args.report_dir, args.store_dir, args.keep, env)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Archived Allure reports: current run #{manifest['current_run_number']}; "
        f"kept {len(manifest['runs'])} of last {manifest['keep']} run(s):"
    )
    for entry in manifest["runs"]:
        stats = entry.get("statistic") or {}
        print(
            f"  - Run #{entry['run_number']} (Actions run ID {entry['run_id'] or 'n/a'}): "
            f"{stats.get('passed', 0)}/{stats.get('total', 0)} passed, status={entry.get('status')}"
        )
    print(f"Manifest written to {args.report_dir / 'archive' / 'runs.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

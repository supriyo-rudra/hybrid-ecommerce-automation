#!/usr/bin/env python3
"""Deduplicate scheduled workflow runs when a primary + fallback cron both fire.

GitHub Actions ``schedule`` triggers are best-effort: a cron slot can be delayed
or dropped under load. The scheduled workflows therefore declare a primary slot
and a 15-minute fallback slot. This gate runs first and allows only the earliest
same-day scheduled run of the *same* workflow file to execute, so the fallback is
skipped when the primary started and the fallback runs if the primary was
dropped. Non-scheduled events (push, pull_request, workflow_dispatch) always
pass through.

Only the Python standard library is used so it is available on a bare runner.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def decide_should_run(
    runs: list[dict[str, Any]],
    run_id: int,
    today: str,
) -> tuple[bool, list[int]]:
    """Return (should_run, same_day_scheduled_run_ids) for the current UTC day."""
    same_day = sorted(
        int(r["id"])
        for r in runs
        if str(r.get("event") or "") == "schedule"
        and str(r.get("created_at") or "").startswith(today)
    )
    earliest = same_day[0] if same_day else run_id
    return run_id <= earliest, same_day


def fetch_scheduled_runs(
    repo: str,
    workflow_file: str,
    token: str,
) -> list[dict[str, Any]]:
    url = (
        f"https://api.github.com/repos/{repo}/actions/workflows/"
        f"{workflow_file}/runs?event=schedule&per_page=50"
    )
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "qa-schedule-gate",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    runs = data.get("workflow_runs", []) if isinstance(data, dict) else []
    return [r for r in runs if isinstance(r, dict)]


def write_output(value: bool) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    line = f"run={'true' if value else 'false'}\n"
    if output_path:
        with open(output_path, "a", encoding="utf-8") as fh:
            fh.write(line)
    else:
        sys.stdout.write(line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--workflow-file",
        required=True,
        help="Workflow file name under .github/workflows (e.g. daily-quality.yml)",
    )
    args = parser.parse_args()
    workflow_file = Path(args.workflow_file).name

    event_name = os.environ.get("EVENT_NAME") or os.environ.get(
        "GITHUB_EVENT_NAME", ""
    )
    if event_name != "schedule":
        print(f"Non-schedule event ({event_name or 'unknown'}) — running.")
        write_output(True)
        return 0

    repo = os.environ["REPO"]
    run_id = int(os.environ["RUN_ID"])
    token = os.environ["GH_TOKEN"]
    today = datetime.now(timezone.utc).date().isoformat()

    try:
        runs = fetch_scheduled_runs(repo, workflow_file, token)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError) as exc:
        # Fail open: a missed nightly regression is worse than a rare duplicate.
        print(
            f"::warning title=Schedule gate API lookup failed::"
            f"Could not list same-day schedule runs for {workflow_file} ({exc}); "
            "allowing this run to proceed."
        )
        write_output(True)
        return 0

    should_run, same_day = decide_should_run(runs, run_id, today)
    print(
        f"Workflow: {workflow_file} | Scheduled runs today (UTC {today}): "
        f"{same_day} | this run: {run_id} | run={should_run}"
    )
    write_output(should_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""No-network checks for execution profiles, run summary and email reporting.

Covers every workflow/trigger scenario used by CI:

* PR validation: push, pull_request, workflow_dispatch
* Daily quality: schedule primary/fallback, workflow_dispatch
* Nightly regression: schedule primary/fallback, workflow_dispatch
* Weekly extended full run: schedule primary/fallback, workflow_dispatch

The tests assert that trigger tags, batch tags, full-run status, scripts and
stage marker selections are present in both the report JSON and the email
(HTML + plain-text attachment).
"""

from __future__ import annotations

import html as html_lib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from config.settings import PROJECT_ROOT
from scripts import allure_archive, build_run_summary, send_report_email
from scripts.execution_profile import (
    HELPER_SCRIPTS,
    WORKFLOW_PROFILES,
    build_execution_profile,
    find_profile,
)

SCRIPT_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

REPORTING_SCENARIOS = [
    ("pr-validation", "push", "", ["push", "commit", "main"], False),
    ("pr-validation", "pull_request", "", ["pull_request", "pr-gate"], False),
    ("pr-validation", "workflow_dispatch", "", ["workflow_dispatch", "manual"], False),
    ("daily-quality", "schedule", "30 2 * * *", ["schedule", "cron", "primary-slot"], False),
    ("daily-quality", "schedule", "45 2 * * *", ["schedule", "cron", "fallback-slot"], False),
    ("daily-quality", "workflow_dispatch", "", ["workflow_dispatch", "manual"], False),
    ("nightly-regression", "schedule", "30 2 * * *", ["schedule", "cron", "primary-slot"], False),
    ("nightly-regression", "schedule", "45 2 * * *", ["schedule", "cron", "fallback-slot"], False),
    ("nightly-regression", "workflow_dispatch", "", ["workflow_dispatch", "manual"], False),
    ("weekly-extended", "schedule", "30 21 * * 6", ["schedule", "cron", "primary-slot"], True),
    ("weekly-extended", "schedule", "45 21 * * 6", ["schedule", "cron", "fallback-slot"], True),
    ("weekly-extended", "workflow_dispatch", "", ["workflow_dispatch", "manual"], True),
]


def _env_for(profile_id: str, event: str, schedule: str = "") -> dict[str, str]:
    profile = WORKFLOW_PROFILES[profile_id]
    env = {
        "GITHUB_WORKFLOW": profile["workflow_names"][0],
        "GITHUB_EVENT_NAME": event,
        "GITHUB_RUN_NUMBER": "123",
        "GITHUB_RUN_ID": "999001",
        "GITHUB_RUN_ATTEMPT": "1",
        "GITHUB_REPOSITORY": "supriyo-rudra/hybrid-ecommerce-automation",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REF_NAME": "main",
        "GITHUB_SHA": "abcdef1234567890",
        "GITHUB_ACTOR": "tester",
        "RUN_STARTED_AT": "2026-12-27T02:30:00Z",
    }
    if schedule:
        env["GITHUB_EVENT_SCHEDULE"] = schedule
    return env


def _write_fake_report(public_dir: Path, profile_id: str, event: str, schedule: str = "") -> dict[str, Any]:
    report_dir = public_dir / "allure"
    results_dir = public_dir / "allure-results"
    widgets = report_dir / "widgets"
    widgets.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    (widgets / "summary.json").write_text(
        json.dumps(
            {
                "status": "passed",
                "statistic": {"total": 3, "passed": 3, "failed": 0, "broken": 0, "skipped": 0},
                "time": {
                    "start": 1798338600000,
                    "stop": 1798338615000,
                    "duration": 15000,
                },
                "reportName": "Run #123",
            }
        ),
        encoding="utf-8",
    )
    (report_dir / "environment.json").write_text("{}", encoding="utf-8")
    # Use the same dotted fullName/package label format that allure-pytest
    # emits in real CI runs (not just path-style pytest node ids).
    for idx, (full_name, package, name, labels) in enumerate(
        [
            (
                "tests.api.test_catalog_api.TestCatalogAPI#test_get_all_products_matches_schema",
                "tests.api.test_catalog_api",
                "test_get_all_products_matches_schema",
                ["api", "smoke", "schema"],
            ),
            (
                "tests.api.test_negative_boundary_api.TestNegativeAndBoundaryAPI#test_get_verify_login_returns_405",
                "tests.api.test_negative_boundary_api",
                "test_get_verify_login_returns_405",
                ["api", "negative", "method"],
            ),
            (
                "tests.ui.test_checkout_e2e.TestCheckoutE2E#test_place_order_end_to_end",
                "tests.ui.test_checkout_e2e",
                "test_place_order_end_to_end",
                ["ui", "e2e", "regression"],
            ),
        ]
    ):
        (results_dir / f"{idx + 1}-result.json").write_text(
            json.dumps(
                {
                    "name": name,
                    "fullName": full_name,
                    "historyId": f"history-{idx}",
                    "status": "passed",
                    "start": 1798338600000 + idx * 2000,
                    "stop": 1798338601500 + idx * 2000,
                    "labels": [
                        {"name": "parentSuite", "value": "API Tests (Pytest)"},
                        {"name": "package", "value": package},
                    ]
                    + [{"name": "tag", "value": tag} for tag in labels],
                }
            ),
            encoding="utf-8",
        )
    env = _env_for(profile_id, event, schedule)
    summary = build_run_summary.build_summary(
        report_dir,
        results_dir,
        None,
        None,
        7,
        env,
        now=build_run_summary.parse_timestamp("2026-12-27T02:35:00Z"),
    )
    (report_dir / "run-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


@pytest.mark.stability
class TestExecutionReporting:
    def test_all_workflows_and_trigger_scenarios_are_covered(self) -> None:
        assert set(WORKFLOW_PROFILES) == {
            "pr-validation",
            "daily-quality",
            "nightly-regression",
            "weekly-extended",
        }
        for profile_id, profile in WORKFLOW_PROFILES.items():
            # Resolve by file, name and id aliases.
            assert find_profile(profile_id=profile_id) is profile
            assert find_profile(workflow=profile["workflow_names"][0]) is profile
            assert find_profile(workflow_file=profile["workflow_file"]) is profile
            assert profile["stages"], f"{profile_id} must declare executed stages"
            for stage in profile["stages"]:
                assert stage.get("job") and stage.get("command") and stage.get("markers")
                assert stage.get("scripts"), f"{profile_id}/{stage['job']} must list scripts"
                for script in stage["scripts"]:
                    assert (PROJECT_ROOT / script).is_file(), f"Missing script referenced by profile: {script}"
            for helper_id in profile["support_scripts"]:
                helper = HELPER_SCRIPTS[helper_id]
                assert (PROJECT_ROOT / helper["path"]).is_file(), f"Missing helper script: {helper['path']}"

        for profile_id, event, schedule, expected_tags, expected_full in REPORTING_SCENARIOS:
            execution = build_execution_profile(_env_for(profile_id, event, schedule))
            assert execution["profile_id"] == profile_id
            assert execution["trigger"]["event"] == event
            assert execution["is_full_run"] is expected_full
            assert bool(execution["full_run_label"]) is expected_full
            for tag in expected_tags:
                assert tag in execution["trigger_tags"], (profile_id, event, schedule, tag)
            assert execution["batch_tags"], f"{profile_id} must expose batch tags"
            assert execution["batch"]
            assert execution["stages"]
            if event == "schedule":
                expected_slot = "primary" if schedule in ("30 2 * * *", "30 21 * * 6") else "fallback"
                assert execution["trigger"]["schedule"]["slot"] == expected_slot
                assert execution["trigger"]["schedule"]["cron"] == schedule
            else:
                assert execution["trigger"]["schedule"] is None

        assert "smoke" in build_execution_profile(_env_for("pr-validation", "push"))["batch_tags"]
        assert "regression" in build_execution_profile(_env_for("nightly-regression", "workflow_dispatch"))["batch_tags"]
        assert "extended" in build_execution_profile(_env_for("weekly-extended", "workflow_dispatch"))["batch_tags"]

    def test_profile_markers_and_helpers_match_workflow_yaml(self) -> None:
        reporting_text = (
            PROJECT_ROOT / ".github" / "workflows" / "_reporting.yml"
        ).read_text(encoding="utf-8")
        for profile_id, profile in WORKFLOW_PROFILES.items():
            text = (PROJECT_ROOT / ".github" / "workflows" / profile["workflow_file"]).read_text(encoding="utf-8")
            combined_text = text + "\n" + reporting_text
            assert profile["workflow_names"][0] in text
            for event in profile["events"]:
                assert f"{event}:" in text, (profile_id, event)
            for stage in profile["stages"]:
                assert (stage["job"] + ":") in text, (profile_id, stage["job"])
                if stage["kind"] in ("pytest", "pytest-bdd"):
                    assert stage["markers"] in text, (profile_id, stage["job"], stage["markers"])
            for helper_id in profile["support_scripts"]:
                helper = HELPER_SCRIPTS[helper_id]
                helper_path = helper["path"]
                if helper_path.startswith(".github/actions/"):
                    helper_path = helper_path.rsplit("/", 1)[0]
                assert helper_path.split("/")[-1] in combined_text or helper_path in combined_text, (profile_id, helper["path"])

    def test_run_summary_contains_execution_profile_for_every_scenario(self, tmp_path: Path) -> None:
        for idx, (profile_id, event, schedule, expected_tags, expected_full) in enumerate(REPORTING_SCENARIOS):
            public_dir = tmp_path / f"execution-summary-{idx}"
            summary = _write_fake_report(public_dir, profile_id, event, schedule)
            execution = summary["current_run"]["execution"]
            assert summary["execution"]["profile_id"] == profile_id
            assert execution["profile_id"] == profile_id
            assert execution["batch"] == WORKFLOW_PROFILES[profile_id]["batch"]
            assert execution["is_full_run"] is expected_full
            assert execution["trigger"]["event"] == event
            for tag in expected_tags:
                assert tag in execution["trigger_tags"]
            assert execution["batch_tags"] == WORKFLOW_PROFILES[profile_id]["batch_tags"]
            assert len(execution["stages"]) == len(WORKFLOW_PROFILES[profile_id]["stages"])
            assert execution["actual_scripts"], "actual executed test scripts must be captured from Allure"
            actual_files = {s["file"] for s in execution["actual_scripts"]}
            assert {
                "tests/api/test_catalog_api.py",
                "tests/api/test_negative_boundary_api.py",
                "tests/ui/test_checkout_e2e.py",
            } <= actual_files
            assert summary["current_run"]["script_breakdown"]
            assert {s["file"] for s in summary["current_run"]["script_breakdown"]} == actual_files

    def test_email_contains_trigger_batch_full_run_and_scripts(self, tmp_path: Path) -> None:
        for idx, (profile_id, event, schedule, expected_tags, expected_full) in enumerate(REPORTING_SCENARIOS):
            public_dir = tmp_path / f"execution-email-{idx}"
            _write_fake_report(public_dir, profile_id, event, schedule)
            env = _env_for(profile_id, event, schedule)
            env["NEEDS_JSON"] = json.dumps({"api-pytest": {"result": "success"}})
            ctx = send_report_email.build_context(public_dir, env)
            execution = ctx["execution"]
            assert execution["profile_id"] == profile_id
            subject = send_report_email.build_subject(ctx, "[QA]")
            html = send_report_email.build_html(ctx, None)
            text = send_report_email.build_text(ctx, None)

            batch = WORKFLOW_PROFILES[profile_id]["batch"]
            assert html_lib.escape(batch) in html
            assert batch in text
            assert batch in subject
            assert "FULL RUN" in subject if expected_full else "FULL RUN" not in subject
            if expected_full:
                assert "🏁 FULL RUN" in html
                assert "FULL RUN: YES" in text
            else:
                assert "FULL RUN: NO" in text
                assert "Full run" in html

            for tag in expected_tags:
                assert tag in html
                assert tag in text
            for batch_tag in WORKFLOW_PROFILES[profile_id]["batch_tags"]:
                assert batch_tag in html
                assert batch_tag in text
            for stage in WORKFLOW_PROFILES[profile_id]["stages"]:
                assert html_lib.escape(stage["name"]) in html
                assert stage["name"] in text
                assert html_lib.escape(stage["command"]) in html
                assert stage["command"] in text
            for helper in execution["support_scripts"]:
                assert helper["path"] in html
                assert helper["path"] in text
            assert html_lib.escape("tests/api/test_catalog_api.py") in html
            assert "tests/api/test_catalog_api.py" in text

    def test_report_panels_and_archive_manifest_carry_execution_fields(self) -> None:
        run_summary_html = (PROJECT_ROOT / "docs" / "run-summary.html").read_text(encoding="utf-8")
        previous_runs_html = (PROJECT_ROOT / "docs" / "previous-runs.html").read_text(encoding="utf-8")
        reporting_yml = (
            PROJECT_ROOT / ".github" / "workflows" / "_reporting.yml"
        ).read_text(encoding="utf-8")

        for token in (
            "Execution Profile",
            "trigger_tags",
            "batch_tags",
            "is_full_run",
            "full_run_label",
            "actual_scripts",
            "support_scripts",
            "FULL RUN",
        ):
            assert token in run_summary_html, f"run-summary.html must render {token}"
        for token in ("entry.execution", "execMeta.batch", "FULL RUN"):
            assert token in previous_runs_html, f"previous-runs.html must render {token}"
        for token in ("GITHUB_EVENT_SCHEDULE", "run.execution", "trigger tags", "batch tags", "FULL RUN"):
            assert token in reporting_yml, f"_reporting.yml must pass/render {token}"

        execution = build_execution_profile(_env_for("weekly-extended", "schedule", "30 21 * * 6"))
        meta = {
            "run_number": 42,
            "execution": execution,
            "script_breakdown": [{"file": "tests/api/test_catalog_api.py", "total": 1, "passed": 1}],
        }
        entry = allure_archive.manifest_entry(meta, "42")
        assert entry["execution"]["profile_id"] == "weekly-extended"
        assert entry["execution"]["is_full_run"] is True
        assert entry["execution"]["trigger_tags"]
        assert entry["execution"]["batch_tags"]
        assert entry["script_breakdown"]

    def test_unknown_trigger_and_workflow_fall_back_safely(self) -> None:
        execution = build_execution_profile(
            {
                "GITHUB_WORKFLOW": "Unregistered Workflow",
                "GITHUB_EVENT_NAME": "repository_dispatch",
            }
        )
        assert execution["profile_id"] == "unknown"
        assert execution["batch"] == "Unregistered Workflow"
        assert execution["is_full_run"] is False
        assert execution["trigger"]["event"] == "repository_dispatch"
        assert "repository_dispatch" in execution["trigger_tags"]
        assert execution["stages"] == []
        assert execution["support_scripts"] == []

        overridden = build_execution_profile(
            {
                "GITHUB_WORKFLOW": WORKFLOW_PROFILES["nightly-regression"]["workflow_names"][0],
                "GITHUB_EVENT_NAME": "workflow_dispatch",
                "FULL_RUN": "true",
            }
        )
        assert overridden["is_full_run"] is True
        assert overridden["full_run_label"]
        assert overridden["full_run_badge"] == "FULL RUN"

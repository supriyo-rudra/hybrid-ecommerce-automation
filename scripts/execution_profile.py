#!/usr/bin/env python3
"""Canonical execution profiles for the four CI/CD workflows.

The reports and email must explain *how* a run was triggered and *what* ran,
not only the pass/fail counts. This module is the single source of truth for:

* the batch/run type of every workflow (smoke, daily quality, regression,
  weekly extended full run),
* trigger labels and trigger tags (push, pull_request, schedule, manual),
* primary/fallback cron slots and their IST/UTC labels,
* the marker expressions, commands, test scripts and helper scripts executed
  by each workflow stage,
* whether the run is a **FULL RUN** (Weekly Extended pipeline).

Only the Python standard library is used so the script can be imported by
report builders, tests and local dry-runs without extra dependencies.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

EVENT_META: dict[str, dict[str, Any]] = {
    "push": {
        "label": "Push to main (commit)",
        "tags": ["push", "commit", "main", "post-merge"],
    },
    "pull_request": {
        "label": "Pull request targeting main",
        "tags": ["pull_request", "pr-gate", "pre-merge"],
    },
    "schedule": {
        "label": "Scheduled run (cron)",
        "tags": ["schedule", "cron", "automated"],
    },
    "workflow_dispatch": {
        "label": "Manual dispatch (workflow_dispatch)",
        "tags": ["workflow_dispatch", "manual", "on-demand"],
    },
}

HELPER_SCRIPTS: dict[str, dict[str, str]] = {
    "schedule_gate": {
        "path": "scripts/schedule_gate.py",
        "purpose": "Same-day cron dedupe: only the earliest primary/fallback scheduled run executes",
        "when": "Scheduled workflows (daily, nightly, weekly)",
    },
    "target_preflight": {
        "path": ".github/actions/target-preflight/action.yml",
        "purpose": "Probe target availability and skip cleanly on HTTP 403/HTML interstitial",
        "when": "Every test job",
    },
    "collect_versions": {
        "path": "scripts/collect_versions.py",
        "purpose": "Collect Python/browser/Node/Newman versions per job for the merged Software Versions table",
        "when": "Every test job",
    },
    "build_run_summary": {
        "path": "scripts/build_run_summary.py",
        "purpose": "Build run-summary.json (counts, trigger/batch/scripts, trends, suites, tags)",
        "when": "Reporting job",
    },
    "allure_history": {
        "path": "scripts/allure_history.py",
        "purpose": "Trim and persist Allure history to the rolling last 7 days",
        "when": "Reporting job",
    },
    "allure_archive": {
        "path": "scripts/allure_archive.py",
        "purpose": "Archive reports for the last 7 days and rebuild previous-runs manifest",
        "when": "Reporting job",
    },
    "send_report_email": {
        "path": "scripts/send_report_email.py",
        "purpose": "Render and send the HTML email + plain-text summary attachment",
        "when": "Email job (main/scheduled/manual runs)",
    },
}

API_TEST_FILES = [
    "tests/api/test_catalog_api.py",
    "tests/api/test_data_driven_api.py",
    "tests/api/test_negative_boundary_api.py",
    "tests/api/test_performance_sla_api.py",
    "tests/api/test_user_lifecycle_api.py",
]
UI_TEST_FILES = [
    "tests/ui/test_auth_ui.py",
    "tests/ui/test_checkout_e2e.py",
    "tests/ui/test_product_cart_ui.py",
]
BDD_FEATURES = [
    "tests/bdd/features/auth.feature",
    "tests/bdd/features/cart.feature",
    "tests/bdd/features/checkout.feature",
]
BDD_TEST_FILES = [
    "tests/bdd/step_defs/test_auth_steps.py",
    "tests/bdd/step_defs/test_cart_steps.py",
    "tests/bdd/step_defs/test_checkout_steps.py",
]
NEWMAN_FILES = [
    "postman/run_newman.sh",
    "postman/collections/automation_exercise_api.postman_collection.json",
    "postman/environments/prod.postman_environment.json",
    "postman/data/search_terms.csv",
]
NEWMAN_NOTES = (
    "Collection run with CRUD/negative requests + CSV data-driven catalog search; "
    "Products, Brands and Search requests assert response time < 5000 ms"
)

DEFAULT_SUPPORT = [
    "target_preflight",
    "collect_versions",
    "build_run_summary",
    "allure_history",
    "allure_archive",
    "send_report_email",
]
SCHEDULED_SUPPORT = ["schedule_gate", *DEFAULT_SUPPORT]

WORKFLOW_PROFILES: dict[str, dict[str, Any]] = {
    "pr-validation": {
        "id": "pr-validation",
        "workflow_file": "pr-validation.yml",
        "workflow_names": ["PR Validation Pipeline"],
        "label": "PR Validation",
        "batch": "PR & Push Smoke Validation",
        "run_type": "smoke",
        "is_full_run": False,
        "full_run_label": "",
        "description": (
            "Fast PR/push gate: API smoke, JSON Schema and CRUD lifecycle; UI smoke on Chrome; "
            "BDD/Gherkin smoke scenarios on Chrome."
        ),
        "events": ["push", "pull_request", "workflow_dispatch"],
        "batch_tags": ["smoke", "pr-validation", "api", "schema", "crud", "ui", "bdd", "fast-feedback"],
        "schedules": {},
        "support_scripts": list(DEFAULT_SUPPORT),
        "stages": [
            {
                "job": "api-pytest",
                "name": "API Smoke, Schema & CRUD (Pytest)",
                "kind": "pytest",
                "runner": "pytest-xdist",
                "markers": "api and (smoke or crud or schema)",
                "command": 'pytest -n auto -m "api and (smoke or crud or schema)" --reruns 1',
                "browsers": [],
                "scripts": [
                    "tests/api/test_catalog_api.py",
                    "tests/api/test_negative_boundary_api.py",
                    "tests/api/test_user_lifecycle_api.py",
                ],
                "notes": "JSON Schema contracts, smoke catalog checks and account CRUD lifecycle.",
            },
            {
                "job": "ui-pytest",
                "name": "UI Functional Smoke (Chrome)",
                "kind": "pytest",
                "runner": "pytest-xdist (-n 2)",
                "markers": "ui and smoke",
                "command": 'pytest -n 2 -m "ui and smoke" --browser=chrome --headless=true --reruns 1',
                "browsers": ["chrome"],
                "scripts": ["tests/ui/test_auth_ui.py", "tests/ui/test_product_cart_ui.py"],
                "notes": "Critical-path login and cart smoke journeys on Chrome.",
            },
            {
                "job": "bdd-pytest",
                "name": "BDD Smoke Scenarios (Chrome)",
                "kind": "pytest-bdd",
                "runner": "pytest-xdist (-n 2)",
                "markers": "bdd and smoke",
                "command": 'pytest -n 2 -m "bdd and smoke" --browser=chrome --headless=true --reruns 1',
                "browsers": ["chrome"],
                "scripts": ["tests/bdd/features/auth.feature", "tests/bdd/features/cart.feature", "tests/bdd/step_defs/test_auth_steps.py", "tests/bdd/step_defs/test_cart_steps.py"],
                "notes": "Gherkin smoke scenarios for login/logout and add/remove cart.",
            },
        ],
    },
    "daily-quality": {
        "id": "daily-quality",
        "workflow_file": "daily-quality.yml",
        "workflow_names": ["Daily Quality Pipeline"],
        "label": "Daily Quality",
        "batch": "Daily Quality & Cross-Browser E2E",
        "run_type": "quality",
        "is_full_run": False,
        "full_run_label": "",
        "description": (
            "Daily quality batch: negative, boundary value, HTTP 405 method validation, CSV data-driven "
            "API tests, Postman/Newman regression + SLA (<5000 ms), and hybrid UI+API E2E/negative UI "
            "on Chrome and Firefox."
        ),
        "events": ["schedule", "workflow_dispatch"],
        "batch_tags": [
            "daily",
            "quality",
            "negative",
            "boundary",
            "method",
            "data_driven",
            "e2e",
            "cross-browser",
            "newman",
            "sla",
        ],
        "schedules": {
            "primary": {"cron": "30 2 * * *", "label": "Primary slot 08:00 IST (02:30 UTC)"},
            "fallback": {"cron": "45 2 * * *", "label": "Fallback slot 08:15 IST (02:45 UTC)"},
        },
        "support_scripts": list(SCHEDULED_SUPPORT),
        "stages": [
            {
                "job": "api-pytest",
                "name": "Negative, Boundary, 405 & CSV Data-Driven API",
                "kind": "pytest",
                "runner": "pytest-xdist",
                "markers": "api and (negative or boundary or method or data_driven) and not extended",
                "command": 'pytest -n auto -m "api and (negative or boundary or method or data_driven) and not extended" --reruns 1',
                "browsers": [],
                "scripts": [
                    "tests/api/test_catalog_api.py",
                    "tests/api/test_data_driven_api.py",
                    "tests/api/test_negative_boundary_api.py",
                    "tests/api/test_user_lifecycle_api.py",
                    "data/csv/search_products.csv",
                ],
                "notes": "Duplicate/missing fields, unknown email, empty/whitespace/oversized/special search, GET verifyLogin 405, daily CSV search rows.",
            },
            {
                "job": "newman-api",
                "name": "Postman / Newman Regression & SLA (<5000ms)",
                "kind": "newman",
                "runner": "bash + newman",
                "markers": "postman collection (no pytest markers)",
                "command": "bash postman/run_newman.sh",
                "browsers": [],
                "scripts": list(NEWMAN_FILES),
                "notes": NEWMAN_NOTES,
            },
            {
                "job": "ui-pytest",
                "name": "Cross-Browser E2E & Negative UI (Chrome + Firefox)",
                "kind": "pytest",
                "runner": "pytest-xdist (-n 2) matrix",
                "markers": "ui and (e2e or negative)",
                "command": 'pytest -n 2 -m "ui and (e2e or negative)" --browser=chrome|firefox --headless=true --reruns 1',
                "browsers": ["chrome", "firefox"],
                "scripts": [
                    "tests/ui/test_auth_ui.py",
                    "tests/ui/test_checkout_e2e.py",
                    "tests/ui/test_product_cart_ui.py",
                ],
                "notes": "Hybrid API-setup/UI-journey/API-teardown checkout E2E plus invalid-login negative UI on both browsers.",
            },
        ],
    },
    "nightly-regression": {
        "id": "nightly-regression",
        "workflow_file": "nightly-regression.yml",
        "workflow_names": ["Nightly Regression Pipeline"],
        "label": "Nightly Regression",
        "batch": "Nightly Regression",
        "run_type": "regression",
        "is_full_run": False,
        "full_run_label": "",
        "description": (
            "Complete nightly regression batch: API regression/CRUD/negative/boundary with pytest-xdist, "
            "UI regression on Chrome + Firefox and BDD regression scenarios on Chrome. "
            "Extended CSV rows and Newman SLA/DDT are not part of this batch (they run in Daily/Weekly)."
        ),
        "events": ["schedule", "workflow_dispatch"],
        "batch_tags": [
            "nightly",
            "regression",
            "smoke",
            "api",
            "ui",
            "bdd",
            "e2e",
            "crud",
            "negative",
            "boundary",
            "method",
            "data_driven",
            "cross-browser",
        ],
        "schedules": {
            "primary": {"cron": "30 2 * * *", "label": "Primary slot 08:00 IST (02:30 UTC)"},
            "fallback": {"cron": "45 2 * * *", "label": "Fallback slot 08:15 IST (02:45 UTC)"},
        },
        "support_scripts": list(SCHEDULED_SUPPORT),
        "stages": [
            {
                "job": "api-pytest",
                "name": "API Regression, CRUD, Negative & Boundary (pytest-xdist)",
                "kind": "pytest",
                "runner": "pytest-xdist",
                "markers": "api and regression and not extended",
                "command": 'pytest -n auto -m "api and regression and not extended" --reruns 1',
                "browsers": [],
                "scripts": [
                    "tests/api/test_catalog_api.py",
                    "tests/api/test_data_driven_api.py",
                    "tests/api/test_negative_boundary_api.py",
                    "tests/api/test_user_lifecycle_api.py",
                    "data/csv/search_products.csv",
                ],
                "notes": "All API regression tests excluding weekly extended CSV rows and standalone SLA baseline.",
            },
            {
                "job": "ui-pytest",
                "name": "UI Regression (Chrome + Firefox)",
                "kind": "pytest",
                "runner": "pytest-xdist (-n 2) matrix",
                "markers": "ui and regression",
                "command": 'pytest -n 2 -m "ui and regression" --browser=chrome|firefox --headless=true --reruns 1',
                "browsers": ["chrome", "firefox"],
                "scripts": list(UI_TEST_FILES),
                "notes": "Full UI/negative/hybrid checkout regression on both browsers.",
            },
            {
                "job": "bdd-pytest",
                "name": "BDD Regression Scenarios (Chrome)",
                "kind": "pytest-bdd",
                "runner": "pytest-xdist (-n 2)",
                "markers": "bdd and regression",
                "command": 'pytest -n 2 -m "bdd and regression" --browser=chrome --headless=true --reruns 1',
                "browsers": ["chrome"],
                "scripts": [*BDD_FEATURES, *BDD_TEST_FILES],
                "notes": "All Gherkin regression scenarios: auth, cart/search and hybrid checkout.",
            },
        ],
    },
    "weekly-extended": {
        "id": "weekly-extended",
        "workflow_file": "weekly-extended.yml",
        "workflow_names": ["Weekly Extended Testing Pipeline"],
        "label": "Weekly Extended Full Run",
        "batch": "Weekly Extended — FULL RUN",
        "run_type": "full",
        "is_full_run": True,
        "full_run_label": "all API, UI, BDD, Newman, extended and stability suites",
        "description": (
            "Full regression + extended coverage run: complete API suite including extended CSV rows "
            "and SLA baseline, full UI suite on Chrome + Firefox, complete BDD suite, full Newman "
            "collection + DDT + SLA, and framework stability checks."
        ),
        "events": ["schedule", "workflow_dispatch"],
        "batch_tags": [
            "weekly",
            "full",
            "extended",
            "regression",
            "smoke",
            "api",
            "ui",
            "bdd",
            "e2e",
            "crud",
            "negative",
            "boundary",
            "method",
            "data_driven",
            "cross-browser",
            "newman",
            "sla",
            "performance",
            "stability",
        ],
        "schedules": {
            "primary": {"cron": "30 21 * * 6", "label": "Primary slot Sunday 03:00 IST (Saturday 21:30 UTC)"},
            "fallback": {"cron": "45 21 * * 6", "label": "Fallback slot Sunday 03:15 IST (Saturday 21:45 UTC)"},
        },
        "support_scripts": list(SCHEDULED_SUPPORT),
        "stages": [
            {
                "job": "api-pytest",
                "name": "Full & Extended API Validation + SLA Baseline",
                "kind": "pytest",
                "runner": "pytest-xdist",
                "markers": "api",
                "command": 'pytest -n auto -m "api" --reruns 1',
                "browsers": [],
                "scripts": [*API_TEST_FILES, "data/csv/search_products.csv"],
                "notes": "All API tests including extended CSV rows (tier=extended) and SLA latency baseline (SLA_MAX_MS, default 5000 ms).",
            },
            {
                "job": "ui-pytest",
                "name": "Cross-Browser Compatibility Regression (Chrome + Firefox)",
                "kind": "pytest",
                "runner": "pytest-xdist (-n 2) matrix",
                "markers": "ui",
                "command": 'pytest -n 2 -m "ui" --browser=chrome|firefox --headless=true --reruns 1',
                "browsers": ["chrome", "firefox"],
                "scripts": list(UI_TEST_FILES),
                "notes": "Complete UI, negative UI and hybrid E2E suite on both browsers.",
            },
            {
                "job": "bdd-pytest",
                "name": "Complete BDD End-to-End Scenarios (Chrome)",
                "kind": "pytest-bdd",
                "runner": "pytest-xdist (-n 2)",
                "markers": "bdd",
                "command": 'pytest -n 2 -m "bdd" --browser=chrome --headless=true --reruns 1',
                "browsers": ["chrome"],
                "scripts": [*BDD_FEATURES, *BDD_TEST_FILES],
                "notes": "Complete Gherkin suite including all scenario outlines and checkout E2E.",
            },
            {
                "job": "newman-api",
                "name": "Postman / Newman Full Regression & SLA",
                "kind": "newman",
                "runner": "bash + newman",
                "markers": "postman collection (no pytest markers)",
                "command": "bash postman/run_newman.sh",
                "browsers": [],
                "scripts": list(NEWMAN_FILES),
                "notes": NEWMAN_NOTES,
            },
            {
                "job": "framework-stability",
                "name": "Framework Stability & Health Checks",
                "kind": "stability",
                "runner": "python compileall + pytest",
                "markers": "stability",
                "command": "python3 -m compileall -q src tests scripts config conftest.py && pytest --collect-only -q && pytest -m stability",
                "browsers": [],
                "scripts": [
                    "tests/test_framework_stability.py",
                    "tests/test_execution_reporting.py",
                ],
                "notes": "Byte-compilation, clean pytest collection, marker/schema/data/POM/workflow/reporting integrity checks (no live network).",
            },
        ],
    },
}


def _normalize(value: Any) -> str:
    return str(value or "").strip().lower().replace("_", "-")


def find_profile(
    workflow: str = "",
    workflow_file: str = "",
    profile_id: str = "",
) -> dict[str, Any] | None:
    """Locate a workflow profile by id, filename or GitHub workflow name."""
    wanted = {_normalize(value) for value in (workflow, workflow_file, profile_id) if _normalize(value)}
    for key, profile in WORKFLOW_PROFILES.items():
        candidates = {
            _normalize(key),
            _normalize(profile.get("id")),
            _normalize(profile.get("workflow_file")),
            _normalize(str(profile.get("workflow_file", "")).removesuffix(".yml")),
            *(_normalize(name) for name in profile.get("workflow_names", [])),
        }
        if wanted & candidates:
            return profile
    return None


def _schedule_details(profile: dict[str, Any], cron: str) -> dict[str, str] | None:
    schedules = profile.get("schedules") or {}
    if not schedules:
        return None
    cron = str(cron or "").strip()
    for slot in ("primary", "fallback"):
        entry = schedules.get(slot) or {}
        if cron and cron == str(entry.get("cron") or "").strip():
            return {"slot": slot, "cron": cron, "label": str(entry.get("label") or f"{slot} slot")}
    if cron:
        return {"slot": "custom", "cron": cron, "label": f"Custom cron slot ({cron})"}
    primary = schedules.get("primary") or {}
    fallback = schedules.get("fallback") or {}
    return {
        "slot": "scheduled",
        "cron": str(primary.get("cron") or ""),
        "label": f"{primary.get('label', '')} / {fallback.get('label', '')}".strip(" /"),
    }


def _full_run_override(env: dict[str, str]) -> bool | None:
    raw = str(env.get("FULL_RUN") or env.get("IS_FULL_RUN") or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return None


def build_execution_profile(env: dict[str, str]) -> dict[str, Any]:
    """Resolve trigger, batch, full-run status and executed scripts for a run."""
    workflow = str(env.get("WORKFLOW") or env.get("GITHUB_WORKFLOW") or "").strip()
    event_raw = str(env.get("EVENT_NAME") or env.get("GITHUB_EVENT_NAME") or "").strip()
    event = event_raw.lower() or "unknown"
    event_key = "pull_request" if event == "pull_request_target" else event
    schedule = str(env.get("EVENT_SCHEDULE") or env.get("GITHUB_EVENT_SCHEDULE") or "").strip()
    profile = find_profile(
        workflow=workflow,
        workflow_file=str(env.get("WORKFLOW_FILE") or ""),
        profile_id=str(env.get("EXECUTION_PROFILE") or ""),
    )

    event_info = EVENT_META.get(event_key, {"label": event_raw or "Unknown trigger", "tags": [event]})
    trigger_tags = list(event_info["tags"])
    trigger_label = str(event_info["label"])
    schedule_info = None
    if event_key == "schedule" and profile:
        schedule_info = _schedule_details(profile, schedule)
        if schedule_info:
            trigger_label = f"{trigger_label} — {schedule_info['label']}"
            slot = schedule_info.get("slot")
            if slot in ("primary", "fallback"):
                trigger_tags.append(f"{slot}-slot")

    if profile:
        is_full_run = bool(profile.get("is_full_run"))
        full_run_label = str(profile.get("full_run_label") or "")
        batch = str(profile.get("batch") or profile.get("label") or "")
        batch_tags = list(profile.get("batch_tags") or [])
        stages = deepcopy(profile.get("stages") or [])
        support_paths = [HELPER_SCRIPTS[key] for key in profile.get("support_scripts", []) if key in HELPER_SCRIPTS]
        profile_id = str(profile.get("id") or "")
        profile_label = str(profile.get("label") or "")
        workflow_file = str(profile.get("workflow_file") or "")
        description = str(profile.get("description") or "")
        run_type = str(profile.get("run_type") or "")
        supported_events = list(profile.get("events") or [])
    else:
        is_full_run = False
        full_run_label = ""
        batch = workflow or "Unknown batch"
        batch_tags = []
        stages = []
        support_paths = []
        profile_id = "unknown"
        profile_label = workflow or "Unknown workflow"
        workflow_file = ""
        description = "Workflow is not present in the execution-profile catalog."
        run_type = "unknown"
        supported_events = []

    override = _full_run_override(env)
    if override is not None:
        is_full_run = override
        if is_full_run and not full_run_label:
            full_run_label = "all configured suites"

    return {
        "profile_id": profile_id,
        "profile_label": profile_label,
        "workflow": workflow or profile_label,
        "workflow_file": workflow_file,
        "batch": batch,
        "run_type": run_type,
        "description": description,
        "is_full_run": is_full_run,
        "full_run": is_full_run,
        "full_run_label": full_run_label if is_full_run else "",
        "full_run_badge": "FULL RUN" if is_full_run else "",
        "trigger": {
            "event": event_raw or "unknown",
            "label": trigger_label,
            "tags": trigger_tags,
            "schedule": schedule_info,
        },
        "trigger_tags": trigger_tags,
        "batch_tags": batch_tags,
        "supported_events": supported_events,
        "stages": stages,
        "stage_count": len(stages),
        "support_scripts": support_paths,
        "scripts": sorted(
            {
                script
                for stage in stages
                for script in (stage.get("scripts") or [])
            }
        ),
    }


def attach_actual_scripts(
    execution: dict[str, Any],
    actual_scripts: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """Attach per-file results observed in Allure to the execution section."""
    updated = dict(execution)
    updated["actual_scripts"] = actual_scripts or []
    return updated

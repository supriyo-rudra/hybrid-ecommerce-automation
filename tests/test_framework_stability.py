"""Framework integrity and stability checks (no external network required)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from config.settings import PROJECT_ROOT
from src.api.schemas import (
    BRANDS_LIST_SCHEMA,
    MESSAGE_RESPONSE_SCHEMA,
    PRODUCTS_ANY_SCHEMA,
    PRODUCTS_LIST_SCHEMA,
    USER_DETAIL_SCHEMA,
)
from src.pages.base_page import BasePage
from src.pages.cart_page import CartPage
from src.pages.checkout_page import CheckoutPage
from src.pages.home_page import HomePage
from src.pages.login_page import LoginPage
from src.pages.products_page import ProductsPage
from src.utils.data_factory import make_user

REQUIRED_MARKERS = {
    "smoke",
    "regression",
    "api",
    "ui",
    "e2e",
    "bdd",
    "negative",
    "boundary",
    "method",
    "data_driven",
    "crud",
    "schema",
    "performance",
    "stability",
    "extended",
}
CSV_PATH = PROJECT_ROOT / "data" / "csv" / "search_products.csv"
WORKFLOW_DIR = PROJECT_ROOT / ".github" / "workflows"
REQUIRED_WORKFLOWS = (
    "pr-validation.yml",
    "daily-quality.yml",
    "nightly-regression.yml",
    "weekly-extended.yml",
    "_reporting.yml",
)
SLEEP_PATTERN = re.compile(r"\btime\.sleep\s*\(")


@pytest.mark.stability
class TestFrameworkStability:
    def test_required_pytest_markers_are_registered(self, pytestconfig: pytest.Config) -> None:
        configured = {
            line.split(":", 1)[0].strip()
            for line in pytestconfig.getini("markers")
            if isinstance(line, str) and line.strip()
        }
        missing = sorted(REQUIRED_MARKERS - configured)
        assert not missing, f"Markers missing from pytest.ini: {missing}"

    def test_no_time_sleep_in_framework_code(self) -> None:
        offenders: list[str] = []
        for folder in (PROJECT_ROOT / "src", PROJECT_ROOT / "tests"):
            for path in folder.rglob("*.py"):
                if "__pycache__" in path.parts or path.name == "test_framework_stability.py":
                    continue
                text = path.read_text(encoding="utf-8")
                if SLEEP_PATTERN.search(text):
                    offenders.append(path.relative_to(PROJECT_ROOT).as_posix())
        assert not offenders, (
            f"Found blocking time.sleep() usage; use explicit waits instead: {offenders}"
        )

    def test_csv_search_data_is_valid(self) -> None:
        assert CSV_PATH.is_file(), f"Missing CSV test data: {CSV_PATH}"
        with CSV_PATH.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            rows = list(reader)
            fieldnames = set(reader.fieldnames or [])
        assert {"query", "expected_min_results", "expected_product_contains", "tier"} <= fieldnames
        assert rows, "CSV search data must contain at least one row"
        tiers = {(row.get("tier") or "").strip().lower() for row in rows}
        assert tiers <= {"daily", "extended"}
        assert "daily" in tiers and "extended" in tiers
        for row in rows:
            assert row["query"].strip(), f"Blank CSV query: {row}"
            assert int(row["expected_min_results"]) >= 1

    def test_data_factory_generates_parallel_safe_users(self) -> None:
        users = [make_user() for _ in range(5)]
        emails = {u["email"] for u in users}
        passwords = {u["password"] for u in users}
        assert len(emails) == 5, "Generated user emails must be unique for xdist workers"
        assert len(passwords) == 5, "Generated passwords must be unique for xdist workers"

    @pytest.mark.parametrize(
        "schema",
        [
            MESSAGE_RESPONSE_SCHEMA,
            PRODUCTS_LIST_SCHEMA,
            PRODUCTS_ANY_SCHEMA,
            BRANDS_LIST_SCHEMA,
            USER_DETAIL_SCHEMA,
        ],
    )
    def test_json_schema_constants_are_valid(self, schema: dict) -> None:
        Draft7Validator.check_schema(schema)

    @pytest.mark.parametrize(
        "page_class",
        [HomePage, LoginPage, ProductsPage, CartPage, CheckoutPage],
    )
    def test_page_objects_follow_pom(self, page_class: type[BasePage]) -> None:
        assert issubclass(page_class, BasePage)
        assert page_class.__dict__, f"{page_class.__name__} must define page behaviour"
        public_methods = [
            name
            for name, value in page_class.__dict__.items()
            if callable(value) and not name.startswith("_")
        ]
        assert public_methods, f"{page_class.__name__} has no public methods"

    def test_ci_workflows_exist_with_expected_triggers(self) -> None:
        texts: dict[str, str] = {}
        for name in REQUIRED_WORKFLOWS:
            path = WORKFLOW_DIR / name
            assert path.is_file(), f"Missing workflow: .github/workflows/{name}"
            texts[name] = path.read_text(encoding="utf-8")

        assert "pull_request:" in texts["pr-validation.yml"]
        assert "push:" in texts["pr-validation.yml"]
        for scheduled in ("daily-quality.yml", "nightly-regression.yml"):
            assert '"30 2 * * *"' in texts[scheduled], f"{scheduled} must schedule 02:30 UTC"
            assert '"45 2 * * *"' in texts[scheduled], f"{scheduled} must include fallback slot"
            assert "workflow_dispatch:" in texts[scheduled]
        weekly = texts["weekly-extended.yml"]
        assert '"30 21 * * 6"' in weekly, "Weekly pipeline must schedule Saturday 21:30 UTC"
        assert '"45 21 * * 6"' in weekly, "Weekly pipeline must include fallback slot"
        assert "workflow_dispatch:" in weekly
        assert "workflow_call:" in texts["_reporting.yml"]

        action = PROJECT_ROOT / ".github" / "actions" / "target-preflight" / "action.yml"
        assert action.is_file(), "Missing target-preflight composite action"

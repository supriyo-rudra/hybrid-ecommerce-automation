"""CSV-driven data-driven API tests for product search."""

from __future__ import annotations

import csv
from typing import Any

import allure
import pytest

from config.settings import PROJECT_ROOT
from src.api.catalog_api import CatalogAPI
from src.api.client import APIClient
from src.api.schemas import PRODUCTS_LIST_SCHEMA, assert_api_response

CSV_PATH = PROJECT_ROOT / "data" / "csv" / "search_products.csv"
DAILY_TIER = "daily"
EXTENDED_TIER = "extended"


def _load_search_cases() -> list[pytest.param]:
    """Load search rows from CSV and attach the extended marker per row."""
    with CSV_PATH.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise RuntimeError(f"No data-driven search rows found in {CSV_PATH}")

    cases: list[pytest.param] = []
    for row in rows:
        tier = (row.get("tier") or DAILY_TIER).strip().lower()
        row["tier"] = tier
        row["expected_min_results"] = int(row["expected_min_results"])
        marks = [pytest.mark.extended] if tier == EXTENDED_TIER else []
        case_id = f"{tier}-{row['query'].strip().replace(' ', '_')}"
        cases.append(pytest.param(row, id=case_id, marks=marks))
    return cases


SEARCH_CASES = _load_search_cases()


@allure.parent_suite("API Tests (Pytest)")
@allure.feature("Data-Driven Catalog Search (CSV)")
@pytest.mark.api
@pytest.mark.data_driven
@pytest.mark.regression
class TestDataDrivenProductSearch:
    @allure.story("CSV-Driven Product Search")
    @pytest.mark.parametrize("case", SEARCH_CASES)
    def test_search_products_from_csv(
        self,
        api_client: APIClient,
        catalog_api: CatalogAPI,
        case: dict[str, Any],
    ) -> None:
        query = str(case["query"])
        minimum = int(case["expected_min_results"])
        expected_fragment = str(case["expected_product_contains"]).lower()
        tier = str(case["tier"])

        allure.dynamic.parameter("query", query)
        allure.dynamic.parameter("tier", tier)
        allure.dynamic.title(f"CSV search '{query}' ({tier}) returns matching products")

        with allure.step(f"POST /searchProduct with CSV query '{query}' ({tier})"):
            resp = catalog_api.search_product(query=query)
            payload = api_client.parse_json(resp)

        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=PRODUCTS_LIST_SCHEMA,
            min_list_items=("products", minimum),
        )

        names = [str(item.get("name", "")) for item in payload.get("products", [])]
        assert len(names) >= minimum, (
            f"Expected >= {minimum} products for '{query}', got {len(names)}"
        )
        assert any(expected_fragment in name.lower() for name in names), (
            f"Expected a product containing '{case['expected_product_contains']}' "
            f"for query '{query}', got {names[:5]}"
        )

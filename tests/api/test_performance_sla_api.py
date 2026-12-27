"""SLA latency and performance baseline checks for public catalog APIs."""

from __future__ import annotations

import json
from typing import Callable

import allure
import pytest
import requests

from config.settings import settings
from src.api.catalog_api import CatalogAPI

SAMPLES = 3


def _sample_latency_ms(request_call: Callable[[], requests.Response]) -> list[float]:
    samples: list[float] = []
    for _ in range(SAMPLES):
        response = request_call()
        assert response.status_code == 200, f"Expected HTTP 200, got {response.status_code}"
        samples.append(round(response.elapsed.total_seconds() * 1000, 1))
    return samples


def _assert_sla(endpoint: str, samples: list[float]) -> None:
    threshold = settings.sla_max_ms
    average = round(sum(samples) / len(samples), 1)
    maximum = max(samples)
    metrics = {
        "endpoint": endpoint,
        "sla_threshold_ms": threshold,
        "samples_ms": samples,
        "average_ms": average,
        "max_ms": maximum,
    }
    allure.attach(
        json.dumps(metrics, indent=2),
        name=f"SLA Baseline - {endpoint}",
        attachment_type=allure.attachment_type.JSON,
    )
    assert maximum <= threshold, (
        f"{endpoint} exceeded SLA ceiling of {threshold} ms "
        f"(samples={samples}, avg={average} ms, max={maximum} ms)"
    )


@allure.parent_suite("API Tests (Pytest)")
@allure.feature("SLA & Performance Baseline")
@pytest.mark.api
@pytest.mark.performance
class TestPerformanceSLA:
    @allure.story("Catalog SLA")
    @pytest.mark.parametrize(
        ("endpoint", "call_attr"),
        [
            ("GET /productsList", "get_all_products"),
            ("GET /brandsList", "get_all_brands"),
        ],
        ids=["products", "brands"],
    )
    def test_catalog_endpoints_meet_sla(
        self,
        catalog_api: CatalogAPI,
        endpoint: str,
        call_attr: str,
    ) -> None:
        call = getattr(catalog_api, call_attr)
        samples = _sample_latency_ms(call)
        _assert_sla(endpoint, samples)

    @allure.story("Search SLA")
    def test_search_product_meets_sla(self, catalog_api: CatalogAPI) -> None:
        samples = _sample_latency_ms(lambda: catalog_api.search_product(query="top"))
        _assert_sla("POST /searchProduct?search_product=top", samples)

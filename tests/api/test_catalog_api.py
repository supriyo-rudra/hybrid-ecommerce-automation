"""Tests for products, brands, and search API endpoints."""

from __future__ import annotations

import allure
import pytest

from src.api.catalog_api import CatalogAPI
from src.api.client import APIClient
from src.api.schemas import (
    BRANDS_LIST_SCHEMA,
    MESSAGE_RESPONSE_SCHEMA,
    PRODUCTS_LIST_SCHEMA,
    check_schema,
)


@allure.feature("Catalog API")
@pytest.mark.api
class TestCatalogAPI:
    @allure.story("Products List")
    @pytest.mark.smoke
    def test_get_all_products_matches_schema(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.get_all_products()
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, PRODUCTS_LIST_SCHEMA)
        assert len(payload["products"]) > 0

    @allure.story("Brands List")
    @pytest.mark.smoke
    def test_get_all_brands_matches_schema(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.get_all_brands()
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, BRANDS_LIST_SCHEMA)
        assert len(payload["brands"]) > 0

    @allure.story("Product Search")
    @pytest.mark.regression
    @pytest.mark.parametrize("query", ["top", "tshirt", "jean"])
    def test_search_product_returns_matching_items(
        self, api_client: APIClient, catalog_api: CatalogAPI, query: str
    ) -> None:
        resp = catalog_api.search_product(query)
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, PRODUCTS_LIST_SCHEMA)
        assert len(payload["products"]) >= 1

    @allure.story("Negative & Validation")
    @pytest.mark.regression
    def test_search_product_missing_parameter_returns_400(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.search_product(query=None)
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, MESSAGE_RESPONSE_SCHEMA)
        assert payload["responseCode"] == 400
        assert "search_product parameter is missing" in payload["message"]

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    def test_post_products_list_returns_405(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.post_products()
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, MESSAGE_RESPONSE_SCHEMA)
        assert payload["responseCode"] == 405
        assert "not supported" in payload["message"].lower()

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    def test_put_brands_list_returns_405(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.put_brands()
        payload = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(payload, MESSAGE_RESPONSE_SCHEMA)
        assert payload["responseCode"] == 405
        assert "not supported" in payload["message"].lower()

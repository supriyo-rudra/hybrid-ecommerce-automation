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
    assert_api_response,
)


@allure.parent_suite("API Tests (Pytest)")
@allure.feature("Catalog API")
@pytest.mark.api
class TestCatalogAPI:
    @allure.story("Products List")
    @pytest.mark.smoke
    @pytest.mark.regression
    @pytest.mark.schema
    def test_get_all_products_matches_schema(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.get_all_products()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=PRODUCTS_LIST_SCHEMA,
            min_list_items=("products", 1),
        )

    @allure.story("Brands List")
    @pytest.mark.smoke
    @pytest.mark.regression
    @pytest.mark.schema
    def test_get_all_brands_matches_schema(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.get_all_brands()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=BRANDS_LIST_SCHEMA,
            min_list_items=("brands", 1),
        )

    @allure.story("Product Search")
    @pytest.mark.regression
    @pytest.mark.parametrize("query", ["top", "tshirt", "jean"])
    def test_search_product_returns_matching_items(
        self, api_client: APIClient, catalog_api: CatalogAPI, query: str
    ) -> None:
        allure.dynamic.parameter("search_query", query)
        resp = catalog_api.search_product(query)
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=PRODUCTS_LIST_SCHEMA,
            min_list_items=("products", 1),
        )

    @allure.story("Negative & Validation")
    @pytest.mark.regression
    @pytest.mark.negative
    def test_search_product_missing_parameter_returns_400(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.search_product(query=None)
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            message_contains="search_product parameter is missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    @pytest.mark.negative
    @pytest.mark.method
    def test_post_products_list_returns_405(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.post_products()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=405,
            message_contains="not supported",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    @pytest.mark.negative
    @pytest.mark.method
    def test_put_brands_list_returns_405(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        resp = catalog_api.put_brands()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=405,
            message_contains="not supported",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

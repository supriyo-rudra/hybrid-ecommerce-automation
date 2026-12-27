"""Negative, missing-parameter, boundary value and 405 method API checks."""

from __future__ import annotations

import uuid

import allure
import pytest

from src.api.catalog_api import CatalogAPI
from src.api.client import APIClient
from src.api.schemas import (
    MESSAGE_RESPONSE_SCHEMA,
    PRODUCTS_ANY_SCHEMA,
    PRODUCTS_LIST_SCHEMA,
    assert_api_response,
)
from src.api.user_api import UserAPI


@allure.parent_suite("API Tests (Pytest)")
@allure.feature("Negative, Boundary & Method Validation")
@pytest.mark.api
@pytest.mark.regression
class TestNegativeAndBoundaryAPI:
    @allure.story("Account Negative")
    @pytest.mark.negative
    @pytest.mark.crud
    def test_create_account_with_duplicate_email_returns_400(
        self,
        api_client: APIClient,
        user_api: UserAPI,
        test_user: dict,
    ) -> None:
        """Creating the same account twice must be rejected cleanly."""
        resp = user_api.create_account(test_user)
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            expected_message="Email already exists!",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Account Negative")
    @pytest.mark.negative
    def test_get_user_detail_missing_email_returns_400(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.get_user_by_email()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            message_contains="email parameter is missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Account Negative")
    @pytest.mark.negative
    def test_get_user_detail_unknown_email_returns_404(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        unknown_email = f"nonexistent.qa.{uuid.uuid4().hex[:10]}@example.com"
        resp = user_api.get_user_by_email(unknown_email)
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=404,
            message_contains="not found",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Account Negative")
    @pytest.mark.negative
    def test_create_account_missing_required_fields_returns_400(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        email = f"missing.fields.{uuid.uuid4().hex[:8]}@example.com"
        resp = user_api.create_account({"email": email})
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            message_contains="name parameter is missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Account Negative")
    @pytest.mark.negative
    def test_update_account_missing_email_returns_400(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.update_account({"name": "Only Name Provided"})
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            message_contains="email parameter is missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Account Negative")
    @pytest.mark.negative
    def test_delete_account_missing_email_returns_400(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.delete_account()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=400,
            message_contains="email parameter is missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Boundary Values")
    @pytest.mark.boundary
    def test_search_product_empty_string_returns_catalog(
        self, api_client: APIClient, catalog_api: CatalogAPI
    ) -> None:
        """Empty search value is treated as no filter and returns the catalog."""
        resp = catalog_api.search_product(query="")
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=PRODUCTS_LIST_SCHEMA,
            min_list_items=("products", 1),
        )

    @allure.story("Boundary Values")
    @pytest.mark.boundary
    @pytest.mark.parametrize(
        "query",
        ["   ", "a" * 300, "@@@###"],
        ids=["whitespace_only", "oversized_300_chars", "special_characters"],
    )
    def test_search_product_unmatched_boundary_inputs_return_empty_list(
        self, api_client: APIClient, catalog_api: CatalogAPI, query: str
    ) -> None:
        resp = catalog_api.search_product(query=query)
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=200,
            schema=PRODUCTS_ANY_SCHEMA,
        )
        assert payload["products"] == [], (
            f"Expected no products for boundary query {query!r}, got {payload['products']}"
        )

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.method
    @pytest.mark.negative
    def test_get_verify_login_returns_405(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.get_login()
        payload = api_client.parse_json(resp)
        assert_api_response(
            resp,
            payload,
            expected_http=200,
            expected_code=405,
            message_contains="not supported",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

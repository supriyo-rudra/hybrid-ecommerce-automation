"""Tests for user create/get/login/update/delete endpoints and bad-input cases."""

from __future__ import annotations

import allure
import pytest

from src.api.client import APIClient
from src.api.schemas import (
    MESSAGE_RESPONSE_SCHEMA,
    USER_DETAIL_SCHEMA,
    check_schema,
)
from src.api.user_api import UserAPI
from src.utils.data_factory import make_user


@allure.feature("User Lifecycle API")
@pytest.mark.api
class TestUserLifecycleAPI:
    @allure.story("CRUD Lifecycle")
    @pytest.mark.smoke
    @pytest.mark.regression
    def test_create_get_verify_update_delete_user(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        user = make_user(email_prefix="qa.lifecycle")

        # 1. Create
        create_resp = user_api.create_account(user)
        create_body = api_client.parse_json(create_resp)
        assert create_resp.status_code == 200
        check_schema(create_body, MESSAGE_RESPONSE_SCHEMA)
        assert create_body["responseCode"] == 201
        assert create_body["message"] == "User created!"

        try:
            # 2. Read / Get detail by email
            get_resp = user_api.get_user_by_email(user["email"])
            get_body = api_client.parse_json(get_resp)
            assert get_resp.status_code == 200
            check_schema(get_body, USER_DETAIL_SCHEMA)
            assert get_body["user"]["email"] == user["email"]
            assert get_body["user"]["first_name"] == user["firstname"]

            # 3. Verify login succeeds
            login_resp = user_api.verify_login(user["email"], user["password"])
            login_body = api_client.parse_json(login_resp)
            assert login_resp.status_code == 200
            assert login_body["responseCode"] == 200
            assert login_body["message"] == "User exists!"

            # 4. Update account
            updated_user = dict(user, city="Hyderabad", state="Telangana")
            update_resp = user_api.update_account(updated_user)
            update_body = api_client.parse_json(update_resp)
            assert update_resp.status_code == 200
            assert update_body["responseCode"] == 200
            assert update_body["message"] == "User updated!"

            # Confirm update persisted
            verify_get = api_client.parse_json(user_api.get_user_by_email(user["email"]))
            assert verify_get["user"]["city"] == "Hyderabad"
            assert verify_get["user"]["state"] == "Telangana"
        finally:
            # Always clean up the test account even if an assert fails above
            del_resp = user_api.delete_account(user["email"], user["password"])
            del_body = api_client.parse_json(del_resp)
            assert del_resp.status_code == 200
            assert del_body["responseCode"] == 200
            assert del_body["message"] == "Account deleted!"

    @allure.story("Authentication Negative")
    @pytest.mark.regression
    def test_verify_login_invalid_credentials_returns_404(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.verify_login("nonexistent.qa.user@example.com", "WrongPass123!")
        body = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(body, MESSAGE_RESPONSE_SCHEMA)
        assert body["responseCode"] == 404
        assert body["message"] == "User not found!"

    @allure.story("Authentication Negative")
    @pytest.mark.regression
    @pytest.mark.parametrize(
        ("email", "password"),
        [
            ("only.email@example.com", None),
            (None, "OnlyPassword123!"),
            (None, None),
        ],
    )
    def test_verify_login_missing_params_returns_400(
        self,
        api_client: APIClient,
        user_api: UserAPI,
        email: str | None,
        password: str | None,
    ) -> None:
        resp = user_api.verify_login(email=email, password=password)
        body = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(body, MESSAGE_RESPONSE_SCHEMA)
        assert body["responseCode"] == 400
        assert "missing" in body["message"].lower()

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    def test_delete_verify_login_returns_405(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.delete_login()
        body = api_client.parse_json(resp)

        assert resp.status_code == 200
        check_schema(body, MESSAGE_RESPONSE_SCHEMA)
        assert body["responseCode"] == 405

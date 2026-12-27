"""Tests for user create/get/login/update/delete endpoints and bad-input cases."""

from __future__ import annotations

import allure
import pytest

from src.api.client import APIClient
from src.api.schemas import (
    MESSAGE_RESPONSE_SCHEMA,
    USER_DETAIL_SCHEMA,
    assert_api_response,
)
from src.api.user_api import UserAPI
from src.utils.data_factory import make_user


@allure.parent_suite("API Tests (Pytest)")
@allure.feature("User Lifecycle API")
@pytest.mark.api
class TestUserLifecycleAPI:
    @allure.story("CRUD Lifecycle")
    @pytest.mark.smoke
    @pytest.mark.regression
    @pytest.mark.crud
    def test_create_get_verify_update_delete_user(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        user = make_user(email_prefix="qa.lifecycle")

        with allure.step(f"1. Create account ({user['email']})"):
            create_resp = user_api.create_account(user)
            create_body = api_client.parse_json(create_resp)
            assert_api_response(
                create_resp,
                create_body,
                expected_http=200,
                expected_code=201,
                expected_message="User created!",
                schema=MESSAGE_RESPONSE_SCHEMA,
            )

        try:
            with allure.step("2. Read user detail by email"):
                get_resp = user_api.get_user_by_email(user["email"])
                get_body = api_client.parse_json(get_resp)
                assert_api_response(
                    get_resp,
                    get_body,
                    expected_http=200,
                    expected_code=200,
                    schema=USER_DETAIL_SCHEMA,
                )
                assert get_body["user"]["email"] == user["email"]
                assert get_body["user"]["first_name"] == user["firstname"]

            with allure.step("3. Verify login with valid credentials"):
                login_resp = user_api.verify_login(user["email"], user["password"])
                login_body = api_client.parse_json(login_resp)
                assert_api_response(
                    login_resp,
                    login_body,
                    expected_http=200,
                    expected_code=200,
                    expected_message="User exists!",
                    schema=MESSAGE_RESPONSE_SCHEMA,
                )

            with allure.step("4. Update account city & state"):
                updated_user = dict(user, city="Hyderabad", state="Telangana")
                update_resp = user_api.update_account(updated_user)
                update_body = api_client.parse_json(update_resp)
                assert_api_response(
                    update_resp,
                    update_body,
                    expected_http=200,
                    expected_code=200,
                    expected_message="User updated!",
                    schema=MESSAGE_RESPONSE_SCHEMA,
                )

            with allure.step("5. Confirm updated fields persisted"):
                verify_resp = user_api.get_user_by_email(user["email"])
                verify_get = api_client.parse_json(verify_resp)
                assert_api_response(
                    verify_resp,
                    verify_get,
                    expected_http=200,
                    expected_code=200,
                    schema=USER_DETAIL_SCHEMA,
                )
                assert verify_get["user"]["city"] == "Hyderabad"
                assert verify_get["user"]["state"] == "Telangana"
        finally:
            with allure.step("6. Delete account (cleanup)"):
                del_resp = user_api.delete_account(user["email"], user["password"])
                del_body = api_client.parse_json(del_resp)
                assert_api_response(
                    del_resp,
                    del_body,
                    expected_http=200,
                    expected_code=200,
                    expected_message="Account deleted!",
                    schema=MESSAGE_RESPONSE_SCHEMA,
                )

    @allure.story("Authentication Negative")
    @pytest.mark.regression
    @pytest.mark.negative
    def test_verify_login_invalid_credentials_returns_404(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.verify_login("nonexistent.qa.user@example.com", "WrongPass123!")
        body = api_client.parse_json(resp)
        assert_api_response(
            resp,
            body,
            expected_http=200,
            expected_code=404,
            expected_message="User not found!",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Authentication Negative")
    @pytest.mark.regression
    @pytest.mark.negative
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
        assert_api_response(
            resp,
            body,
            expected_http=200,
            expected_code=400,
            message_contains="missing",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

    @allure.story("Unsupported HTTP Methods")
    @pytest.mark.regression
    @pytest.mark.negative
    @pytest.mark.method
    def test_delete_verify_login_returns_405(
        self, api_client: APIClient, user_api: UserAPI
    ) -> None:
        resp = user_api.delete_login()
        body = api_client.parse_json(resp)
        assert_api_response(
            resp,
            body,
            expected_http=200,
            expected_code=405,
            schema=MESSAGE_RESPONSE_SCHEMA,
        )

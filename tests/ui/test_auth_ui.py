"""UI login tests. Valid user comes from the test_user API fixture."""

from __future__ import annotations

from typing import Any

import allure
import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.home_page import HomePage
from src.pages.login_page import LoginPage


@allure.feature("Authentication UI")
@pytest.mark.ui
class TestAuthUI:
    @allure.story("Valid Login")
    @pytest.mark.smoke
    @pytest.mark.regression
    @pytest.mark.e2e
    def test_login_with_api_provisioned_user(
        self, driver: WebDriver, test_user: dict[str, Any]
    ) -> None:
        login_page = LoginPage(driver)
        home_page = HomePage(driver)

        with allure.step("Open login page and authenticate with API-created credentials"):
            login_page.open_login().login(test_user["email"], test_user["password"])

        with allure.step("Verify logged-in banner shows user's name"):
            assert home_page.is_logged_in(), "Expected user to be logged in"
            assert test_user["name"] in home_page.logged_in_text()

        with allure.step("Logout cleanly"):
            home_page.logout()
            assert "/login" in driver.current_url

    @allure.story("Invalid Login")
    @pytest.mark.regression
    @pytest.mark.negative
    @pytest.mark.parametrize(
        ("email", "password"),
        [
            ("invalid.qa.user@example.com", "WrongPass!1"),
            ("another.missing@example.com", "BadPassword!2"),
        ],
    )
    def test_login_with_invalid_credentials_shows_error(
        self, driver: WebDriver, email: str, password: str
    ) -> None:
        login_page = LoginPage(driver)
        login_page.open_login().login(email, password)

        assert "incorrect" in login_page.get_error_message().lower()

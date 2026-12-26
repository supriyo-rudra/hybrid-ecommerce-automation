"""Step definitions for customer authentication BDD scenarios."""

from __future__ import annotations

from typing import Any

from pytest_bdd import parsers, scenarios, then, when
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.home_page import HomePage
from src.pages.login_page import LoginPage

scenarios("../features/auth.feature")


@then("the logged-in banner should display the customer's name")
def then_logged_in_banner(
    driver: WebDriver, bdd_context: dict[str, Any]
) -> None:
    home_page = HomePage(driver)
    assert home_page.is_logged_in(), "Expected user to be logged in"
    assert bdd_context["user"]["name"] in home_page.logged_in_text()


@when("the customer logs out")
def when_customer_logs_out(driver: WebDriver) -> None:
    HomePage(driver).logout()


@then("the customer should be redirected to the login page")
def then_redirected_to_login(driver: WebDriver) -> None:
    assert "/login" in driver.current_url


@when(parsers.parse('the customer attempts to log in with email "{email}" and password "{password}"'))
def when_attempt_invalid_login(
    driver: WebDriver, email: str, password: str
) -> None:
    LoginPage(driver).open_login().login(email, password)


@then(parsers.parse('an authentication error mentioning "{expected_text}" should be displayed'))
def then_auth_error_displayed(driver: WebDriver, expected_text: str) -> None:
    error_message = LoginPage(driver).get_error_message()
    assert expected_text.lower() in error_message.lower()

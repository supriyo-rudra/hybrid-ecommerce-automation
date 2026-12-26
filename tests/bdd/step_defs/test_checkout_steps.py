"""Step definitions for the hybrid API + UI checkout BDD scenario."""

from __future__ import annotations

from typing import Any

from pytest_bdd import parsers, scenarios, then, when
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.cart_page import CartPage
from src.pages.checkout_page import CheckoutPage
from src.pages.home_page import HomePage
from src.utils.data_factory import fake_card

scenarios("../features/checkout.feature")


@when("the shopper navigates to the products page")
def when_navigate_to_products(driver: WebDriver) -> None:
    HomePage(driver).go_to_products()


@when("the customer proceeds to checkout")
def when_proceed_to_checkout(driver: WebDriver) -> None:
    CartPage(driver).proceed_to_checkout()


@then("the delivery address should include the customer's city and country")
def then_verify_delivery_address(
    driver: WebDriver, bdd_context: dict[str, Any]
) -> None:
    user = bdd_context["user"]
    address_text = CheckoutPage(driver).get_delivery_address_text()
    assert user["city"] in address_text
    assert user["country"] in address_text


@when("the customer places the order and submits a valid test card")
def when_place_order_and_pay(driver: WebDriver) -> None:
    checkout_page = CheckoutPage(driver)
    checkout_page.place_order("BDD hybrid API+UI automated order check")
    checkout_page.submit_payment(fake_card())


@then(parsers.parse('the order confirmation screen should display "{expected_text}"'))
def then_order_confirmation_displayed(
    driver: WebDriver, expected_text: str
) -> None:
    checkout_page = CheckoutPage(driver)
    assert checkout_page.is_order_placed(), "Order confirmation screen missing"
    assert expected_text.upper() in checkout_page.get_order_placed_heading().upper()

"""Shared fixtures and reusable step definitions for pytest-bdd scenarios."""

from __future__ import annotations

from typing import Any

import pytest
from pytest_bdd import given, parsers, then, when
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.cart_page import CartPage
from src.pages.login_page import LoginPage
from src.pages.products_page import ProductsPage


@pytest.fixture
def bdd_context() -> dict[str, Any]:
    """Per-scenario state container keeping parallel xdist workers isolated."""
    return {}


@given("a registered customer exists")
def given_registered_customer(
    test_user: dict[str, Any], bdd_context: dict[str, Any]
) -> None:
    bdd_context["user"] = test_user


@when("the customer logs in with the provisioned credentials")
def when_customer_logs_in(
    driver: WebDriver, bdd_context: dict[str, Any]
) -> None:
    user = bdd_context["user"]
    LoginPage(driver).open_login().login(user["email"], user["password"])


@when(parsers.parse('the shopper searches for "{query}" and adds the first product to the cart'))
def when_search_and_add_to_cart(
    driver: WebDriver, bdd_context: dict[str, Any], query: str
) -> None:
    products_page = ProductsPage(driver)
    products_page.search_product(query)
    bdd_context["added_product"] = products_page.add_first_product_to_cart(
        go_to_cart=True
    )


@then("the added product should appear in the shopping cart")
def then_added_product_in_cart(
    driver: WebDriver, bdd_context: dict[str, Any]
) -> None:
    expected = bdd_context["added_product"]
    cart_items = CartPage(driver).get_item_names()
    assert expected in cart_items, f"Expected '{expected}' in cart, found {cart_items}"

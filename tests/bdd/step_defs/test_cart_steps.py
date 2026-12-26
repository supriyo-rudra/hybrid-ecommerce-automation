"""Step definitions for product search and shopping cart BDD scenarios."""

from __future__ import annotations

from pytest_bdd import given, parsers, scenarios, then, when
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.cart_page import CartPage
from src.pages.products_page import ProductsPage

scenarios("../features/cart.feature")


@given("the shopper is on the products page")
def given_on_products_page(driver: WebDriver) -> None:
    ProductsPage(driver).open_products()


@when(parsers.parse('the shopper searches for "{search_term}"'))
def when_shopper_searches(driver: WebDriver, search_term: str) -> None:
    ProductsPage(driver).search_product(search_term)


@then("the searched products heading should be visible")
def then_searched_heading_visible(driver: WebDriver) -> None:
    assert "SEARCHED PRODUCTS" in ProductsPage(driver).get_heading().upper()


@then("at least one matching product should be listed")
def then_matching_products_listed(driver: WebDriver) -> None:
    names = ProductsPage(driver).get_product_names()
    assert len(names) >= 1, "Expected at least one matching product"


@when("the shopper removes the first item from the cart")
def when_remove_first_item(driver: WebDriver) -> None:
    CartPage(driver).remove_first_item()


@then("the shopping cart should be empty")
def then_cart_is_empty(driver: WebDriver) -> None:
    assert CartPage(driver).is_cart_empty(), "Expected cart to be empty after removal"

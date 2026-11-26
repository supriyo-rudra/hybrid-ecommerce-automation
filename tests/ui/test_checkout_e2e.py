"""Full checkout test: create user via API, place order in UI, delete user via API."""

from __future__ import annotations

from typing import Any

import allure
import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.cart_page import CartPage
from src.pages.checkout_page import CheckoutPage
from src.pages.home_page import HomePage
from src.pages.login_page import LoginPage
from src.pages.products_page import ProductsPage
from src.utils.data_factory import fake_card


@allure.feature("End-to-End Checkout")
@pytest.mark.ui
@pytest.mark.e2e
@pytest.mark.regression
class TestCheckoutE2E:
    @allure.story("Hybrid API + UI Purchase Journey")
    def test_place_order_end_to_end(
        self, driver: WebDriver, test_user: dict[str, Any]
    ) -> None:
        login_page = LoginPage(driver)
        home_page = HomePage(driver)
        products_page = ProductsPage(driver)
        cart_page = CartPage(driver)
        checkout_page = CheckoutPage(driver)
        card = fake_card()

        with allure.step("Login using API-created account"):
            login_page.open_login().login(test_user["email"], test_user["password"])
            assert home_page.is_logged_in()

        with allure.step("Search for product and add to cart"):
            home_page.go_to_products()
            products_page.search_product("Blue Top")
            product_name = products_page.add_first_product_to_cart(go_to_cart=True)
            assert product_name in cart_page.get_item_names()

        with allure.step("Verify delivery address on checkout page"):
            cart_page.proceed_to_checkout()
            address_text = checkout_page.get_delivery_address_text()
            assert test_user["city"] in address_text
            assert test_user["country"] in address_text

        with allure.step("Submit payment and verify order confirmation"):
            checkout_page.place_order("Hybrid API+UI E2E automated order check")
            checkout_page.submit_payment(card)
            assert checkout_page.is_order_placed(), "Order confirmation screen missing"
            assert "ORDER PLACED" in checkout_page.get_order_placed_heading().upper()

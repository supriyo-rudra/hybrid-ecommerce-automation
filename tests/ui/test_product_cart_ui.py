"""UI tests for searching products and adding/removing cart items."""

from __future__ import annotations

import allure
import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from src.pages.cart_page import CartPage
from src.pages.products_page import ProductsPage


@allure.feature("Catalog & Cart UI")
@pytest.mark.ui
class TestProductCartUI:
    @allure.story("Product Search")
    @pytest.mark.regression
    @pytest.mark.parametrize("search_term", ["Top", "Dress"])
    def test_search_product_displays_results(
        self, driver: WebDriver, search_term: str
    ) -> None:
        products_page = ProductsPage(driver).open_products()
        products_page.search_product(search_term)

        assert "SEARCHED PRODUCTS" in products_page.get_heading().upper()
        names = products_page.get_product_names()
        assert len(names) >= 1, f"Expected results for '{search_term}'"

    @allure.story("Cart CRUD")
    @pytest.mark.smoke
    @pytest.mark.regression
    def test_add_and_remove_product_from_cart(self, driver: WebDriver) -> None:
        products_page = ProductsPage(driver).open_products()
        cart_page = CartPage(driver)

        with allure.step("Search and add first product to cart"):
            products_page.search_product("Blue Top")
            added_name = products_page.add_first_product_to_cart(go_to_cart=True)

        with allure.step("Verify item appears in cart"):
            cart_items = cart_page.get_item_names()
            assert added_name in cart_items, (
                f"Expected '{added_name}' in cart, found {cart_items}"
            )

        with allure.step("Remove item and verify cart is empty"):
            cart_page.remove_first_item()
            assert cart_page.is_cart_empty(), "Expected cart to be empty after removal"

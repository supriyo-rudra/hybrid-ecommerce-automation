"""Cart page helpers for checking items, removing them, and going to checkout."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from src.pages.base_page import BasePage


class CartPage(BasePage):
    CART_ROWS = (By.CSS_SELECTOR, "#cart_info_table tbody tr")
    ITEM_NAMES = (By.CSS_SELECTOR, "#cart_info_table tbody td.cart_description h4 a")
    DELETE_BUTTONS = (By.CSS_SELECTOR, "#cart_info_table tbody a.cart_quantity_delete")
    EMPTY_CART_MESSAGE = (By.ID, "empty_cart")
    CHECKOUT_BUTTON = (By.CSS_SELECTOR, "a.btn.check_out")

    def open_cart(self) -> CartPage:
        self.open("/view_cart")
        return self

    def get_item_names(self) -> list[str]:
        if not self.is_visible(self.ITEM_NAMES, timeout=5):
            return []
        return [el.text.strip() for el in self.find_all_visible(self.ITEM_NAMES)]

    def get_item_count(self) -> int:
        return len(self.get_item_names())

    def remove_first_item(self) -> None:
        initial_count = self.get_item_count()
        self.click(self.DELETE_BUTTONS)
        self.wait.until(
            lambda d: len(d.find_elements(*self.CART_ROWS)) < initial_count
        )

    def is_cart_empty(self) -> bool:
        return self.is_visible(self.EMPTY_CART_MESSAGE, timeout=6) or self.get_item_count() == 0

    def proceed_to_checkout(self) -> None:
        self.click(self.CHECKOUT_BUTTON)
        self.wait_for_url_contains("/checkout")
        self.dismiss_ad_overlays()

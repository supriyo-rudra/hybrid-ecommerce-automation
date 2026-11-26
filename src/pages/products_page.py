"""Products listing, search bar, and add-to-cart popup."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from src.pages.base_page import BasePage


class ProductsPage(BasePage):
    SEARCH_INPUT = (By.ID, "search_product")
    SEARCH_BUTTON = (By.ID, "submit_search")
    SEARCHED_HEADING = (By.CSS_SELECTOR, ".features_items h2.title")
    PRODUCT_CARDS = (By.CSS_SELECTOR, ".features_items .product-image-wrapper")
    PRODUCT_NAMES = (By.CSS_SELECTOR, ".features_items .productinfo p")
    ADD_TO_CART_BUTTONS = (
        By.CSS_SELECTOR,
        ".features_items .productinfo a.add-to-cart",
    )
    CART_MODAL = (By.ID, "cartModal")
    CONTINUE_SHOPPING_BTN = (By.CSS_SELECTOR, "#cartModal button.close-modal")
    VIEW_CART_MODAL_LINK = (By.CSS_SELECTOR, "#cartModal a[href='/view_cart']")

    def open_products(self) -> ProductsPage:
        self.open("/products")
        return self

    def search_product(self, query: str) -> None:
        self.dismiss_ad_overlays()
        self.type(self.SEARCH_INPUT, query)
        self.click(self.SEARCH_BUTTON)
        self.dismiss_ad_overlays()
        self.find_visible(self.SEARCHED_HEADING)

    def get_heading(self) -> str:
        return self.get_text(self.SEARCHED_HEADING)

    def get_product_names(self) -> list[str]:
        elements = self.find_all_visible(self.PRODUCT_NAMES)
        return [el.text.strip() for el in elements if el.text.strip()]

    def add_first_product_to_cart(self, *, go_to_cart: bool = False) -> str:
        names = self.get_product_names()
        assert names, "Expected at least one product on the products page"
        first_name = names[0]
        self.click(self.ADD_TO_CART_BUTTONS)
        self.find_visible(self.CART_MODAL)
        if go_to_cart:
            self.click(self.VIEW_CART_MODAL_LINK)
            self.wait_for_url_contains("/view_cart")
        else:
            self.click(self.CONTINUE_SHOPPING_BTN)
        return first_name

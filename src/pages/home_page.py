"""Home page navigation helpers."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from src.pages.base_page import BasePage


class HomePage(BasePage):
    LOGIN_LINK = (By.CSS_SELECTOR, "a[href='/login']")
    LOGOUT_LINK = (By.CSS_SELECTOR, "a[href='/logout']")
    PRODUCTS_LINK = (By.CSS_SELECTOR, "a[href='/products']")
    CART_LINK = (By.CSS_SELECTOR, "a[href='/view_cart']")
    DELETE_ACCOUNT_LINK = (By.CSS_SELECTOR, "a[href='/delete_account']")
    LOGGED_IN_BANNER = (By.XPATH, "//a[contains(., 'Logged in as')]")

    def open_home(self) -> HomePage:
        self.open("/")
        return self

    def go_to_login(self) -> None:
        self.click(self.LOGIN_LINK)
        self.wait_for_url_contains("/login")

    def go_to_products(self) -> None:
        self.click(self.PRODUCTS_LINK)
        self.wait_for_url_contains("/products")
        self.dismiss_ad_overlays()

    def go_to_cart(self) -> None:
        self.click(self.CART_LINK)
        self.wait_for_url_contains("/view_cart")

    def logout(self) -> None:
        self.click(self.LOGOUT_LINK)
        self.wait_for_url_contains("/login")

    def logged_in_text(self) -> str:
        return self.get_text(self.LOGGED_IN_BANNER)

    def is_logged_in(self) -> bool:
        return self.is_visible(self.LOGGED_IN_BANNER, timeout=8)

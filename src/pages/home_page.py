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
        self.click_and_wait_for_url(self.LOGIN_LINK, "/login")

    def go_to_products(self) -> None:
        self.click_and_wait_for_url(self.PRODUCTS_LINK, "/products")

    def go_to_cart(self) -> None:
        self.click_and_wait_for_url(self.CART_LINK, "/view_cart")

    def logout(self) -> None:
        self.click_and_wait_for_url(self.LOGOUT_LINK, "/login")

    def logged_in_text(self) -> str:
        return self.get_text(self.LOGGED_IN_BANNER)

    def is_logged_in(self) -> bool:
        return self.is_visible(self.LOGGED_IN_BANNER, timeout=8)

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
        self.capture_step_screenshot("Home Page Opened", scroll_top=True)
        return self

    def go_to_login(self) -> None:
        self.click_and_wait_for_url(self.LOGIN_LINK, "/login")
        self.capture_step_screenshot("Login Page Opened", scroll_top=True)

    def go_to_products(self) -> None:
        self.click_and_wait_for_url(self.PRODUCTS_LINK, "/products")
        self.capture_step_screenshot("Products Page Opened", scroll_top=True)

    def go_to_cart(self) -> None:
        self.click_and_wait_for_url(self.CART_LINK, "/view_cart")
        self.capture_step_screenshot("Cart Page Opened", scroll_top=True)

    def logout(self) -> None:
        self.click_and_wait_for_url(self.LOGOUT_LINK, "/login")
        self.capture_step_screenshot("Logged Out (Login Page)", scroll_top=True)

    def logged_in_text(self) -> str:
        return self.get_text(self.LOGGED_IN_BANNER)

    def is_logged_in(self) -> bool:
        visible = self.is_visible(self.LOGGED_IN_BANNER, timeout=8)
        if visible:
            banner = self.get_text(self.LOGGED_IN_BANNER)
            self.capture_step_screenshot(
                f"Logged In Successfully ({banner})", scroll_top=True
            )
        return visible

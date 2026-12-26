"""Login page locators and actions (using data-qa attributes)."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from src.pages.base_page import BasePage


class LoginPage(BasePage):
    EMAIL_INPUT = (By.CSS_SELECTOR, "input[data-qa='login-email']")
    PASSWORD_INPUT = (By.CSS_SELECTOR, "input[data-qa='login-password']")
    LOGIN_BUTTON = (By.CSS_SELECTOR, "button[data-qa='login-button']")
    ERROR_MESSAGE = (
        By.XPATH,
        "//form[@action='/login']//p[contains(text(), 'incorrect')]",
    )

    def open_login(self) -> LoginPage:
        self.open("/login")
        self.capture_step_screenshot("Login Page Opened", scroll_top=True)
        return self

    def login(self, email: str, password: str) -> None:
        self.type(self.EMAIL_INPUT, email)
        self.type(self.PASSWORD_INPUT, password)
        self.click(self.LOGIN_BUTTON)

    def get_error_message(self) -> str:
        element = self.find_visible(self.ERROR_MESSAGE)
        self.scroll_into_view(element)
        self.capture_step_screenshot("Login Error Displayed")
        return element.text.strip()

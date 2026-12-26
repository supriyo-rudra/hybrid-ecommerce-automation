"""Checkout summary, payment form, and order confirmation page."""

from __future__ import annotations

from selenium.webdriver.common.by import By

from src.pages.base_page import BasePage


class CheckoutPage(BasePage):
    DELIVERY_ADDRESS = (By.ID, "address_delivery")
    ORDER_COMMENT = (By.CSS_SELECTOR, "textarea[name='message']")
    PLACE_ORDER_BUTTON = (By.CSS_SELECTOR, "a[href='/payment']")

    # Payment form selectors
    NAME_ON_CARD = (By.CSS_SELECTOR, "input[data-qa='name-on-card']")
    CARD_NUMBER = (By.CSS_SELECTOR, "input[data-qa='card-number']")
    CVC = (By.CSS_SELECTOR, "input[data-qa='cvc']")
    EXPIRY_MONTH = (By.CSS_SELECTOR, "input[data-qa='expiry-month']")
    EXPIRY_YEAR = (By.CSS_SELECTOR, "input[data-qa='expiry-year']")
    PAY_BUTTON = (By.CSS_SELECTOR, "button[data-qa='pay-button']")

    # Order confirmation selectors
    ORDER_PLACED_TITLE = (By.CSS_SELECTOR, "[data-qa='order-placed']")
    ORDER_CONFIRMED_TEXT = (
        By.XPATH,
        "//p[contains(text(), 'Your order has been confirmed')]",
    )
    CONTINUE_BUTTON = (By.CSS_SELECTOR, "a[data-qa='continue-button']")

    def get_delivery_address_text(self) -> str:
        element = self.find_visible(self.DELIVERY_ADDRESS)
        self.scroll_into_view(element)
        self.capture_step_screenshot("Delivery Address Verified")
        return element.text.strip()

    def place_order(self, comment: str = "Automated E2E verification order") -> None:
        self.type(self.ORDER_COMMENT, comment)
        self.click_and_wait_for_url(self.PLACE_ORDER_BUTTON, "/payment")
        self.capture_step_screenshot("Payment Page Opened", scroll_top=True)

    def submit_payment(self, card: dict[str, str]) -> None:
        self.type(self.NAME_ON_CARD, card["name_on_card"])
        self.type(self.CARD_NUMBER, card["card_number"])
        self.type(self.CVC, card["cvc"])
        self.type(self.EXPIRY_MONTH, card["expiry_month"])
        self.type(self.EXPIRY_YEAR, card["expiry_year"])
        self.click(self.PAY_BUTTON)

    def is_order_placed(self) -> bool:
        visible = self.is_visible(self.ORDER_PLACED_TITLE, timeout=12)
        if visible:
            self.capture_step_screenshot("Order Placed Confirmation", scroll_top=True)
        return visible

    def get_order_placed_heading(self) -> str:
        return self.get_text(self.ORDER_PLACED_TITLE)

    def continue_after_order(self) -> None:
        self.click(self.CONTINUE_BUTTON)

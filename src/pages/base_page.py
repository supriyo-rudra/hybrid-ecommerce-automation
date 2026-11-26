"""Common Selenium helpers used by all page objects."""

from __future__ import annotations

import logging
from typing import Tuple

from selenium.common.exceptions import (
    ElementClickInterceptedException,
    TimeoutException,
)
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from config.settings import settings

Locator = Tuple[str, str]
logger = logging.getLogger(__name__)


class BasePage:
    """Shared browser actions using explicit WebDriverWait instead of sleep."""

    def __init__(self, driver: WebDriver, timeout: int = settings.explicit_wait) -> None:
        self.driver = driver
        self.timeout = timeout
        self.wait = WebDriverWait(driver, timeout)

    def open(self, path: str = "/") -> None:
        url = path if path.startswith("http") else f"{settings.base_url}{path}"
        logger.info("Navigating to %s", url)
        self.driver.get(url)
        self._wait_for_document_ready()
        self.dismiss_ad_overlays()

    def _wait_for_document_ready(self) -> None:
        self.wait.until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    def dismiss_ad_overlays(self) -> None:
        """Remove Google ad iframes that sometimes cover buttons on this site."""
        self.driver.execute_script(
            """
            const selectors = [
                'iframe[id^="aswift_"]',
                'iframe[id^="google_ads_iframe"]',
                'ins.adsbygoogle',
                '#ad_position_box',
                '.grippy-host'
            ];
            selectors.forEach(sel => {
                document.querySelectorAll(sel).forEach(el => el.remove());
            });
            """
        )

    def find_visible(self, locator: Locator) -> WebElement:
        return self.wait.until(EC.visibility_of_element_located(locator))

    def find_all_visible(self, locator: Locator) -> list[WebElement]:
        return self.wait.until(EC.visibility_of_all_elements_located(locator))

    def find_present(self, locator: Locator) -> WebElement:
        return self.wait.until(EC.presence_of_element_located(locator))

    def scroll_into_view(self, element: WebElement) -> None:
        self.driver.execute_script(
            "arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});",
            element,
        )

    def click(self, locator: Locator) -> None:
        element = self.wait.until(EC.element_to_be_clickable(locator))
        self.scroll_into_view(element)
        try:
            element.click()
        except ElementClickInterceptedException:
            # Occasionally an ad pops up right before the click; clear it and click via JS
            logger.warning("Click intercepted on %s; removing ads and retrying via JS", locator)
            self.dismiss_ad_overlays()
            self.driver.execute_script("arguments[0].click();", element)

    def type(self, locator: Locator, text: str, *, clear: bool = True) -> None:
        element = self.find_visible(locator)
        self.scroll_into_view(element)
        if clear:
            element.clear()
        element.send_keys(text)

    def get_text(self, locator: Locator) -> str:
        return self.find_visible(locator).text.strip()

    def is_visible(self, locator: Locator, timeout: int = 5) -> bool:
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.visibility_of_element_located(locator)
            )
            return True
        except TimeoutException:
            return False

    def wait_for_url_contains(self, fragment: str) -> None:
        self.wait.until(EC.url_contains(fragment))

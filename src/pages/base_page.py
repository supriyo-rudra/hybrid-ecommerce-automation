"""Common Selenium helpers used by all page objects."""

from __future__ import annotations

import logging
from typing import Tuple

import allure
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    TimeoutException,
)
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from config.settings import settings
from src.utils.allure_helpers import attach_step_screenshot, is_sensitive_locator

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
        with allure.step(f"Open page: {url}"):
            self.driver.get(url)
            self._wait_for_document_ready()
            body_len = self.driver.execute_script(
                "return document.body ? document.body.innerText.trim().length : 0;"
            )
            if body_len == 0:
                logger.warning(
                    "Loaded blank page for %s (title=%r) — target may have returned HTTP 403 or empty body",
                    self.driver.current_url,
                    self.driver.title,
                )
            self.dismiss_ad_overlays()

    def _wait_for_document_ready(self) -> None:
        self.wait.until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )

    def dismiss_ad_overlays(self) -> None:
        """Remove Google ad iframes and floating auto-ads that can intercept clicks."""
        self.driver.execute_script(
            """
            const selectors = [
                'iframe[id^="aswift_"]',
                'iframe[id^="google_ads_iframe"]',
                'iframe[title="Advertisement"]',
                'div[id^="google_ads_iframe"]',
                'div.google-auto-placed',
                'ins.adsbygoogle',
                '#ad_position_box',
                '.grippy-host',
                '.adsbygoogle-noablate'
            ];
            selectors.forEach(sel => {
                document.querySelectorAll(sel).forEach(el => el.remove());
            });
            // Also restore scrolling if a vignette/anchor ad locked it
            if (document.body) {
                document.body.style.overflow = 'auto';
            }
            if (document.documentElement) {
                document.documentElement.style.overflow = 'auto';
            }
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
        with allure.step(f"Click {locator[0]}='{locator[1]}'"):
            self.dismiss_ad_overlays()
            element = self.wait.until(EC.element_to_be_clickable(locator))
            self.scroll_into_view(element)
            try:
                element.click()
            except ElementClickInterceptedException:
                # Occasionally an ad pops up right before the click; clear it and click via JS
                logger.warning("Click intercepted on %s; removing ads and retrying via JS", locator)
                self.dismiss_ad_overlays()
                self.driver.execute_script("arguments[0].click();", element)

    def click_and_wait_for_url(self, locator: Locator, fragment: str) -> None:
        """Click an element and recover once if a Google ad/vignette swallows navigation."""
        with allure.step(f"Click {locator[0]}='{locator[1]}' & wait for URL '{fragment}'"):
            self.click(locator)
            try:
                WebDriverWait(self.driver, min(5, self.timeout)).until(
                    EC.url_contains(fragment)
                )
                return
            except TimeoutException:
                logger.warning(
                    "Navigation to '%s' did not happen after clicking %s (current URL: %s); clearing ads and retrying",
                    fragment,
                    locator,
                    self.driver.current_url,
                )

            self.dismiss_ad_overlays()
            if "#google_vignette" in self.driver.current_url:
                target_url = f"{settings.base_url}{fragment}" if fragment.startswith("/") else fragment
                logger.info("Bypassing #google_vignette by navigating directly to %s", target_url)
                self.driver.get(target_url)
                self._wait_for_document_ready()
            else:
                element = self.wait.until(EC.presence_of_element_located(locator))
                self.scroll_into_view(element)
                self.driver.execute_script("arguments[0].click();", element)

            self.wait_for_url_contains(fragment)
            self.dismiss_ad_overlays()

    def type(self, locator: Locator, text: str, *, clear: bool = True) -> None:
        display_val = "***REDACTED***" if is_sensitive_locator(locator) else text
        with allure.step(f"Type '{display_val}' into {locator[0]}='{locator[1]}'"):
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

    def capture_step_screenshot(self, label: str, *, scroll_top: bool = False) -> None:
        """Wait for page readiness, clear ad overlays, and attach a step screenshot to Allure."""
        try:
            self._wait_for_document_ready()
        except TimeoutException:
            pass
        try:
            self.dismiss_ad_overlays()
        except Exception:
            pass
        attach_step_screenshot(self.driver, label, scroll_top=scroll_top)

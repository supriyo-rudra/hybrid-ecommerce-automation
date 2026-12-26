"""Pytest fixtures and hooks shared across API and UI tests."""

from __future__ import annotations

import base64
import logging
import re
from datetime import datetime
from typing import Any, Generator

import allure
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.remote.webdriver import WebDriver

from config.settings import settings
from src.api.catalog_api import CatalogAPI
from src.api.client import APIClient
from src.api.user_api import UserAPI
from src.utils.data_factory import make_user

logger = logging.getLogger(__name__)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--browser",
        action="store",
        default=settings.browser,
        choices=("chrome", "firefox"),
        help="Target browser for UI tests: chrome or firefox",
    )
    parser.addoption(
        "--headless",
        action="store",
        default=str(settings.headless).lower(),
        choices=("true", "false"),
        help="Run browser in headless mode (true/false)",
    )


def _create_driver(browser_name: str, headless: bool) -> WebDriver:
    if browser_name == "firefox":
        options = FirefoxOptions()
        if headless:
            options.add_argument("-headless")
        options.add_argument("--width=1920")
        options.add_argument("--height=1080")
        driver = webdriver.Firefox(options=options)
    else:
        options = ChromeOptions()
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-notifications")
        driver = webdriver.Chrome(options=options)

    driver.set_page_load_timeout(settings.page_load_timeout)
    if not headless:
        driver.maximize_window()
    return driver


@pytest.fixture(scope="session")
def api_client() -> Generator[APIClient, None, None]:
    client = APIClient()
    yield client
    client.close()


@pytest.fixture(scope="session")
def catalog_api(api_client: APIClient) -> CatalogAPI:
    return CatalogAPI(api_client)


@pytest.fixture(scope="session")
def user_api(api_client: APIClient) -> UserAPI:
    return UserAPI(api_client)


@pytest.fixture
def test_user(
    api_client: APIClient, user_api: UserAPI
) -> Generator[dict[str, Any], None, None]:
    """Create a fresh user via API before the test, then delete it after."""
    user = make_user()
    create_resp = user_api.create_account(user)
    body = api_client.parse_json(create_resp)
    assert create_resp.status_code == 200
    assert body.get("responseCode") == 201, f"User setup failed: {body}"
    logger.info("Created test user via API: %s", user["email"])

    try:
        yield user
    finally:
        try:
            del_resp = user_api.delete_account(user["email"], user["password"])
            logger.info(
                "Deleted test user %s -> HTTP %s",
                user["email"],
                del_resp.status_code,
            )
        except Exception as exc:  # pragma: no cover - best-effort cleanup
            logger.warning("Failed to delete test user %s: %s", user["email"], exc)


@pytest.fixture
def driver(request: pytest.FixtureRequest) -> Generator[WebDriver, None, None]:
    browser_name = request.config.getoption("--browser")
    headless = request.config.getoption("--headless").lower() == "true"
    browser = _create_driver(browser_name=browser_name, headless=headless)
    yield browser
    browser.quit()


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    """Take a screenshot automatically whenever a UI test fails."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)

    if report.when != "call" or not report.failed:
        return

    browser: WebDriver | None = item.funcargs.get("driver")
    if browser is None:
        return

    settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
    file_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", item.nodeid)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshot_path = settings.screenshot_dir / f"{file_slug}_{timestamp}.png"

    try:
        png_bytes = browser.get_screenshot_as_png()
        screenshot_path.write_bytes(png_bytes)
        logger.info("Saved failure screenshot: %s", screenshot_path)

        # Save screenshot into Allure report as well
        allure.attach(
            png_bytes,
            name=f"Failure Screenshot - {item.name}",
            attachment_type=allure.attachment_type.PNG,
        )

        # Embed screenshot inline as base64 in pytest-html if the html plugin is enabled
        pytest_html = item.config.pluginmanager.getplugin("html")
        if pytest_html is not None:
            extras = getattr(report, "extras", [])
            encoded_png = base64.b64encode(png_bytes).decode("ascii")
            extras.append(pytest_html.extras.image(encoded_png, mime_type="image/png"))
            report.extras = extras
    except Exception as exc:  # pragma: no cover
        logger.warning("Could not capture failure screenshot: %s", exc)

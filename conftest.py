"""Pytest fixtures and hooks shared across API and UI tests."""

from __future__ import annotations

import logging
from typing import Any, Generator

import allure
import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.remote.webdriver import WebDriver

from config.settings import settings
from src.api.catalog_api import CatalogAPI
from src.api.client import APIClient
from src.api.schemas import MESSAGE_RESPONSE_SCHEMA, assert_api_response
from src.api.user_api import UserAPI
from src.utils.allure_helpers import (
    attach_execution_summary,
    attach_failure_diagnostics,
    capture_screenshot,
    write_allure_environment,
)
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
        if settings.firefox_binary:
            options.binary_location = settings.firefox_binary
        if headless:
            options.add_argument("-headless")
        options.add_argument("--width=1920")
        options.add_argument("--height=1080")
        service = (
            FirefoxService(executable_path=settings.geckodriver_path)
            if settings.geckodriver_path
            else None
        )
        if service is not None:
            driver = webdriver.Firefox(options=options, service=service)
        else:
            driver = webdriver.Firefox(options=options)
    else:
        options = ChromeOptions()
        if settings.chrome_binary:
            options.binary_location = settings.chrome_binary
        if headless:
            options.add_argument("--headless=new")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-notifications")
        options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
        service = (
            ChromeService(executable_path=settings.chromedriver_path)
            if settings.chromedriver_path
            else None
        )
        if service is not None:
            driver = webdriver.Chrome(options=options, service=service)
        else:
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
    with allure.step(f"Setup: Create test user via API ({user['email']})"):
        create_resp = user_api.create_account(user)
        body = api_client.parse_json(create_resp)
        assert_api_response(
            create_resp,
            body,
            expected_http=200,
            expected_code=201,
            expected_message="User created!",
            schema=MESSAGE_RESPONSE_SCHEMA,
        )
        logger.info("Created test user via API: %s", user["email"])

    try:
        yield user
    finally:
        with allure.step(f"Teardown: Delete test user via API ({user['email']})"):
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

    # Keep Chrome and Firefox runs separate in Allure history & Suites tree.
    allure.dynamic.parameter("browser", browser_name)
    is_bdd = "bdd" in [m.name for m in request.node.iter_markers()]
    suite_prefix = "BDD Scenarios" if is_bdd else "UI & E2E"
    allure.dynamic.parent_suite(f"{suite_prefix} ({browser_name})")

    browser = _create_driver(browser_name=browser_name, headless=headless)
    try:
        yield browser
    finally:
        try:
            browser.quit()
        except Exception as exc:  # pragma: no cover - best-effort cleanup
            logger.warning("Failed to quit %s driver cleanly: %s", browser_name, exc)


def pytest_configure(config: pytest.Config) -> None:
    """Apply configured log level and quiet noisy third-party libraries."""
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.getLogger().setLevel(level)
    for noisy in ("urllib3", "selenium", "WDM", "faker", "charset_normalizer"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Populate Allure's Environment widget once per controller session."""
    write_allure_environment(session.config)


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    """Attach optimized diagnostics and PASS/FAIL screenshots to Allure and pytest-html."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)

    browser: WebDriver | None = item.funcargs.get("driver")

    if report.failed:
        attach_failure_diagnostics(item, report, call, driver=browser)
        if browser is not None:
            capture_screenshot(
                browser,
                item,
                report,
                status="fail",
                embed_in_html=True,
            )
    elif report.when == "call" and report.passed:
        attach_execution_summary(item, report, driver=browser)
        if browser is not None and settings.screenshot_on_pass:
            capture_screenshot(
                browser,
                item,
                report,
                status="pass",
                embed_in_html=False,
            )

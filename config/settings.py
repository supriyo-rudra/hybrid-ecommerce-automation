"""Loads test settings from .env and environment variables into one read-only object."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _to_bool(value: str | None, default: bool = True) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


@dataclass(frozen=True)
class Settings:
    base_url: str = os.getenv("BASE_URL", "https://automationexercise.com").rstrip("/")
    api_base_url: str = os.getenv(
        "API_BASE_URL", "https://automationexercise.com/api"
    ).rstrip("/")
    browser: str = os.getenv("BROWSER", "chrome").strip().lower()
    headless: bool = _to_bool(os.getenv("HEADLESS"), default=True)
    explicit_wait: int = int(os.getenv("EXPLICIT_WAIT", "15"))
    page_load_timeout: int = int(os.getenv("PAGE_LOAD_TIMEOUT", "30"))
    api_timeout: int = int(os.getenv("API_TIMEOUT", "15"))
    api_retries: int = int(os.getenv("API_RETRIES", "2"))
    sla_max_ms: int = int(os.getenv("SLA_MAX_MS", "5000"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO").strip().upper()
    chrome_binary: str | None = os.getenv("CHROME_BINARY") or None
    chromedriver_path: str | None = os.getenv("CHROMEDRIVER_PATH") or None
    firefox_binary: str | None = os.getenv("FIREFOX_BINARY") or None
    geckodriver_path: str | None = os.getenv("GECKODRIVER_PATH") or None
    screenshot_dir: Path = PROJECT_ROOT / os.getenv(
        "SCREENSHOT_DIR", "reports/screenshots"
    )
    screenshot_on_pass: bool = _to_bool(os.getenv("SCREENSHOT_ON_PASS"), default=True)


settings = Settings()

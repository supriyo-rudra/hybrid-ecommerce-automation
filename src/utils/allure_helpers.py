"""Helpers for Allure logs, redacted API payloads, screenshots, and failure info."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

import allure
import pytest
from selenium.webdriver.remote.webdriver import WebDriver

from config.settings import PROJECT_ROOT, settings

logger = logging.getLogger(__name__)
# Remember each driver's last attached PNG hash so the same screen isn't attached twice.
_LAST_PNG_HASH: WeakKeyDictionary[WebDriver, str] = WeakKeyDictionary()

_SENSITIVE_KEYS = frozenset(
    {
        "password",
        "passwd",
        "pwd",
        "card_number",
        "cvc",
        "cvv",
        "expiry_month",
        "expiry_year",
        "token",
        "authorization",
        "secret",
        "api_key",
    }
)

_MAX_TEXT_CHARS = 2500
_MAX_LIST_SAMPLE = 2


def redact_sensitive(value: Any) -> Any:
    """Recursively mask credentials and payment fields before logging/attaching."""
    if isinstance(value, dict):
        return {
            k: ("***REDACTED***" if str(k).lower() in _SENSITIVE_KEYS else redact_sensitive(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_sensitive(item) for item in value]
    return value


def is_sensitive_locator(locator: tuple[str, str]) -> bool:
    """Return True if a Selenium locator likely targets a password or payment input."""
    target = " ".join(locator).lower()
    return any(key in target for key in ("password", "card", "cvc", "cvv", "expiry"))


def compact_payload(payload: Any, *, max_chars: int = _MAX_TEXT_CHARS) -> Any:
    """Shrink oversized JSON payloads (e.g. full product catalogs) to keep Allure snappy."""
    if isinstance(payload, dict):
        out: dict[str, Any] = {}
        for k, v in payload.items():
            if isinstance(v, list) and len(v) > _MAX_LIST_SAMPLE:
                out[k] = {
                    "_summary": f"{len(v)} items (showing first {_MAX_LIST_SAMPLE})",
                    "sample": [redact_sensitive(item) for item in v[:_MAX_LIST_SAMPLE]],
                }
            else:
                out[k] = compact_payload(redact_sensitive(v), max_chars=max_chars)
        return out
    if isinstance(payload, list) and len(payload) > _MAX_LIST_SAMPLE:
        return {
            "_summary": f"{len(payload)} items (showing first {_MAX_LIST_SAMPLE})",
            "sample": [redact_sensitive(item) for item in payload[:_MAX_LIST_SAMPLE]],
        }
    if isinstance(payload, str) and len(payload) > max_chars:
        return f"{payload[:max_chars]}... [truncated {len(payload) - max_chars} chars]"
    return payload


def _rel_path(path_obj: Path | str) -> str:
    try:
        return Path(path_obj).resolve().relative_to(PROJECT_ROOT).as_posix()
    except Exception:
        return str(path_obj)


def _format_failure_location(
    item: pytest.Item,
    call: pytest.CallInfo[Any],
) -> tuple[str | None, int | None, str | None, int | None]:
    """Return (test_file, test_line, root_file, root_line) from the exception traceback."""
    excinfo = call.excinfo
    if excinfo is None:
        fs_path, lineno, _ = item.location
        return _rel_path(fs_path), (lineno + 1 if lineno is not None else None), None, None

    project_frames: list[tuple[str, int]] = []
    for entry in excinfo.traceback:
        try:
            resolved = Path(str(entry.path)).resolve()
            resolved.relative_to(PROJECT_ROOT)
        except Exception:
            continue
        rel = resolved.relative_to(PROJECT_ROOT).as_posix()
        # Exclude this helper module itself if ever present
        if rel.endswith("src/utils/allure_helpers.py"):
            continue
        project_frames.append((rel, int(entry.lineno) + 1))

    if not project_frames:
        last = excinfo.traceback[-1]
        return _rel_path(str(last.path)), int(last.lineno) + 1, None, None

    root_file, root_line = project_frames[-1]
    test_frames = [f for f in project_frames if f[0].startswith("tests/")]
    if test_frames:
        test_file, test_line = test_frames[-1]
    else:
        test_file, test_line = project_frames[0]

    return test_file, test_line, root_file, root_line


def _extract_browser_logs(driver: WebDriver | None, *, max_entries: int = 25) -> list[str]:
    """Return recent browser console logs where the driver supports them (Chrome)."""
    if driver is None:
        return []
    try:
        entries = driver.get_log("browser")
    except Exception:
        # Firefox/remote drivers may not implement browser log retrieval.
        return []
    logs: list[str] = []
    for entry in entries[-max_entries:]:
        if not isinstance(entry, dict):
            continue
        level = str(entry.get("level") or "INFO").upper()
        message = str(entry.get("message") or "").strip()
        if message:
            logs.append(f"[{level}] {message}")
    return logs


def _extract_browser_context(driver: WebDriver | None, item: pytest.Item) -> dict[str, Any]:
    if driver is None:
        return {}
    context: dict[str, Any] = {
        "browser": item.config.getoption("--browser", default=settings.browser),
        "headless": item.config.getoption("--headless", default=str(settings.headless).lower()),
    }
    try:
        context["current_url"] = driver.current_url
    except Exception:
        context["current_url"] = "<unavailable>"
    try:
        context["page_title"] = driver.title
    except Exception:
        context["page_title"] = "<unavailable>"
    try:
        size = driver.get_window_size()
        context["viewport"] = f"{size.get('width')}x{size.get('height')}"
    except Exception:
        pass
    return context


def _clean_reason(excinfo: pytest.ExceptionInfo[BaseException] | None, report: pytest.TestReport) -> tuple[str, str]:
    """Return (exception_type, concise_single_line_reason)."""
    if excinfo is not None:
        exc_type = excinfo.typename
        raw = str(excinfo.value).strip()
        first_line = raw.splitlines()[0].strip() if raw else exc_type
        return exc_type, (first_line[:400] if len(first_line) > 400 else first_line)

    longrepr_text = str(report.longrepr).strip()
    lines = [ln.strip() for ln in longrepr_text.splitlines() if ln.strip()]
    error_lines = [ln for ln in lines if ln.startswith("E ")]
    reason = error_lines[0][2:].strip() if error_lines else (lines[-1] if lines else "Unknown failure")
    return "TestError", (reason[:400] if len(reason) > 400 else reason)


def attach_api_exchange(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    status_code: int,
    elapsed_ms: int,
    content_type: str,
    body_text: str,
    parsed_json: Any = None,
) -> None:
    """Attach a compact, redacted HTTP request/response summary to the current Allure step."""
    response_body: Any
    if parsed_json is not None:
        response_body = compact_payload(parsed_json)
    else:
        response_body = compact_payload(body_text.strip() or "<empty body>")

    exchange = {
        "request": {
            "method": method.upper(),
            "url": url,
            "params": redact_sensitive(params) if params else None,
            "data": redact_sensitive(data) if data else None,
        },
        "response": {
            "status_code": status_code,
            "elapsed_ms": elapsed_ms,
            "content_type": content_type,
            "body": response_body,
        },
    }
    try:
        allure.attach(
            json.dumps(exchange, indent=2, ensure_ascii=False),
            name=f"{method.upper()} {url.rsplit('/', 1)[-1] or '/'} [{status_code} · {elapsed_ms} ms]",
            attachment_type=allure.attachment_type.JSON,
        )
    except Exception:  # pragma: no cover - safe outside Allure runtime
        pass


def attach_failure_diagnostics(
    item: pytest.Item,
    report: pytest.TestReport,
    call: pytest.CallInfo[Any],
    driver: WebDriver | None = None,
) -> None:
    """Attach detailed script path, line number, failure reason, and context to Allure."""
    test_file, test_line, root_file, root_line = _format_failure_location(item, call)
    exc_type, reason = _clean_reason(call.excinfo, report)
    browser_ctx = _extract_browser_context(driver, item)
    browser_logs = _extract_browser_logs(driver)

    test_loc = f"{test_file}:{test_line}" if test_file and test_line else str(item.nodeid)
    root_loc = f"{root_file}:{root_line}" if root_file and root_line else test_loc
    category = "Assertion Failure" if exc_type == "AssertionError" else f"Runtime / {exc_type}"

    summary_lines = [
        f"Outcome          : FAILED ({report.when})",
        f"Category         : {category}",
        f"Test Node ID     : {item.nodeid}",
        f"Failing Script   : {test_loc}",
    ]
    if root_loc != test_loc:
        summary_lines.append(f"Root Error Line  : {root_loc}")
    summary_lines.extend(
        [
            f"Exception Type   : {exc_type}",
            f"Reason           : {reason}",
            f"Duration         : {report.duration:.2f}s",
            f"Timestamp (UTC)  : {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        ]
    )
    if browser_ctx:
        summary_lines.append(
            f"Browser          : {browser_ctx.get('browser')} (headless={browser_ctx.get('headless')}, viewport={browser_ctx.get('viewport', 'n/a')})"
        )
        summary_lines.append(f"Current URL      : {browser_ctx.get('current_url')}")
        summary_lines.append(f"Page Title       : {browser_ctx.get('page_title')}")
    if browser_logs:
        summary_lines.append(f"Browser Logs     : {len(browser_logs)} recent console message(s)")

    text_report = "\n".join(summary_lines)
    logger.error("FAILURE DIAGNOSTICS\n%s", text_report)

    structured = {
        "outcome": "failed",
        "phase": report.when,
        "category": category,
        "nodeid": item.nodeid,
        "failing_script": test_file,
        "failing_line": test_line,
        "root_error_file": root_file,
        "root_error_line": root_line,
        "exception_type": exc_type,
        "reason": reason,
        "duration_seconds": round(report.duration, 3),
        "browser": browser_ctx or None,
        "browser_logs": browser_logs,
    }

    try:
        allure.attach(
            text_report,
            name="Failure Diagnostics (Script · Line · Reason)",
            attachment_type=allure.attachment_type.TEXT,
        )
        allure.attach(
            json.dumps(structured, indent=2, ensure_ascii=False),
            name="failure_diagnostics.json",
            attachment_type=allure.attachment_type.JSON,
        )
        if browser_logs:
            allure.attach(
                "\n".join(browser_logs),
                name=f"Browser Console Logs (last {len(browser_logs)})",
                attachment_type=allure.attachment_type.TEXT,
            )
        if report.longrepr:
            allure.attach(
                str(report.longrepr),
                name="Full Traceback",
                attachment_type=allure.attachment_type.TEXT,
            )
    except Exception:  # pragma: no cover
        pass


def attach_execution_summary(
    item: pytest.Item,
    report: pytest.TestReport,
    driver: WebDriver | None = None,
) -> None:
    """Attach a lightweight execution summary for passing tests."""
    fs_path, lineno, _ = item.location
    rel_file = _rel_path(fs_path)
    line_num = (lineno + 1) if lineno is not None else None
    browser_ctx = _extract_browser_context(driver, item)

    lines = [
        f"Outcome          : PASSED ({report.when})",
        f"Test Node ID     : {item.nodeid}",
        f"Script Location  : {rel_file}:{line_num}",
        f"Duration         : {report.duration:.2f}s",
        f"Timestamp (UTC)  : {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
    ]
    if browser_ctx:
        lines.append(
            f"Browser          : {browser_ctx.get('browser')} (headless={browser_ctx.get('headless')}, viewport={browser_ctx.get('viewport', 'n/a')})"
        )
        lines.append(f"Final URL        : {browser_ctx.get('current_url')}")
        lines.append(f"Page Title       : {browser_ctx.get('page_title')}")

    try:
        allure.attach(
            "\n".join(lines),
            name="Execution Summary (PASSED)",
            attachment_type=allure.attachment_type.TEXT,
        )
    except Exception:  # pragma: no cover
        pass


def _capture_unique_png(
    driver: WebDriver,
    *,
    skip_if_duplicate: bool = True,
) -> bytes | None:
    """Take a PNG screenshot and skip it if it matches the last one for this browser."""
    png_bytes = driver.get_screenshot_as_png()
    digest = hashlib.sha256(png_bytes).hexdigest()
    if skip_if_duplicate and _LAST_PNG_HASH.get(driver) == digest:
        return None
    _LAST_PNG_HASH[driver] = digest
    return png_bytes


def capture_screenshot(
    driver: WebDriver,
    item: pytest.Item,
    report: pytest.TestReport,
    *,
    status: str,
    embed_in_html: bool = False,
) -> Path | None:
    """Save a PASS or FAIL screenshot, attach it to Allure, and optionally embed in pytest-html."""
    label = "FAIL" if status.lower() == "fail" else "PASS"
    settings.screenshot_dir.mkdir(parents=True, exist_ok=True)
    file_slug = re.sub(r"[^a-zA-Z0-9_-]", "_", item.nodeid)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    screenshot_path = settings.screenshot_dir / f"{label}_{file_slug}_{timestamp}.png"

    try:
        png_bytes = _capture_unique_png(driver, skip_if_duplicate=(label == "PASS"))
        if png_bytes is None:
            logger.debug("Skipping duplicate PASS screenshot (already attached as latest step)")
            return None

        screenshot_path.write_bytes(png_bytes)
        logger.info("Saved %s screenshot: %s (%d KB)", label, screenshot_path, len(png_bytes) // 1024)

        allure.attach(
            png_bytes,
            name=f"{label} Screenshot - {item.name}",
            attachment_type=allure.attachment_type.PNG,
        )

        if embed_in_html:
            pytest_html = item.config.pluginmanager.getplugin("html")
            if pytest_html is not None:
                extras = getattr(report, "extras", [])
                encoded_png = base64.b64encode(png_bytes).decode("ascii")
                extras.append(pytest_html.extras.image(encoded_png, mime_type="image/png"))
                report.extras = extras
        return screenshot_path
    except Exception as exc:  # pragma: no cover
        logger.warning("Could not capture %s screenshot: %s", label, exc)
        return None


def attach_step_screenshot(
    driver: WebDriver,
    name: str,
    *,
    scroll_top: bool = False,
) -> None:
    """Attach a step screenshot to Allure if it changed since the previous capture."""
    if not settings.screenshot_on_pass:
        return
    try:
        if scroll_top:
            driver.execute_script("window.scrollTo(0, 0);")
        png_bytes = _capture_unique_png(driver, skip_if_duplicate=True)
        if png_bytes is None:
            logger.debug("Skipping duplicate step screenshot '%s'", name)
            return
        allure.attach(
            png_bytes,
            name=name,
            attachment_type=allure.attachment_type.PNG,
        )
        logger.info("Attached step screenshot: %s (%d KB)", name, len(png_bytes) // 1024)
    except Exception as exc:  # pragma: no cover - never break test flow for a screenshot
        logger.warning("Could not attach step screenshot '%s': %s", name, exc)


def _installed_version(distribution: str) -> str | None:
    try:
        from importlib import metadata

        return metadata.version(distribution)
    except Exception:  # noqa: BLE001 - optional metadata
        return None


def write_allure_environment(config: pytest.Config) -> None:
    """Write environment.properties into --alluredir once per controller session."""
    if hasattr(config, "workerinput"):
        return
    allure_dir = config.getoption("--alluredir", default=None)
    if not allure_dir:
        return

    out_dir = Path(allure_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    env_file = out_dir / "environment.properties"
    lines = [
        f"Base.URL={settings.base_url}",
        f"API.URL={settings.api_base_url}",
        f"Browser={config.getoption('--browser', default=settings.browser)}",
        f"Headless={config.getoption('--headless', default=str(settings.headless).lower())}",
        f"Explicit.Wait.Seconds={settings.explicit_wait}",
        f"API.Timeout.Seconds={settings.api_timeout}",
        f"API.Retries={settings.api_retries}",
        f"Screenshots.On.Pass={settings.screenshot_on_pass}",
        f"Python={platform.python_version()}",
        f"Pytest={pytest.__version__}",
        f"OS={platform.system()} {platform.release()}",
        f"Executable={sys.executable}",
    ]
    for label, distribution in (
        ("Selenium", "selenium"),
        ("pytest-bdd", "pytest-bdd"),
        ("allure-pytest", "allure-pytest"),
        ("pytest-xdist", "pytest-xdist"),
        ("pytest-html", "pytest-html"),
        ("pytest-rerunfailures", "pytest-rerunfailures"),
        ("requests", "requests"),
        ("jsonschema", "jsonschema"),
        ("python-dotenv", "python-dotenv"),
        ("Faker", "Faker"),
    ):
        version = _installed_version(distribution)
        if version:
            lines.append(f"{label}={version}")
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    logger.info("Wrote Allure environment properties: %s", env_file)

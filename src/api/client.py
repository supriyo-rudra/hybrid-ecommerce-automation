"""Simple requests.Session wrapper with retries and timeouts."""

from __future__ import annotations

import logging
from typing import Any

import allure
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config.settings import settings
from src.utils.allure_helpers import attach_api_exchange

logger = logging.getLogger(__name__)


class APIClient:
    """Handles API calls to Automation Exercise with basic retry logic."""

    def __init__(
        self,
        base_url: str = settings.api_base_url,
        timeout: int = settings.api_timeout,
        retries: int = settings.api_retries,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()

        # Retry transient 5xx errors a couple of times before failing the test
        retry_cfg = Retry(
            total=retries,
            backoff_factor=0.5,
            status_forcelist=(500, 502, 503, 504),
            allowed_methods=frozenset({"GET", "POST", "PUT", "DELETE"}),
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry_cfg)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def _url(self, endpoint: str) -> str:
        return f"{self.base_url}/{endpoint.lstrip('/')}"

    def request(
        self,
        method: str,
        endpoint: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> requests.Response:
        url = self._url(endpoint)
        method_upper = method.upper()
        logger.info("API %s %s", method_upper, url)
        with allure.step(f"API {method_upper} /{endpoint.lstrip('/')}"):
            response = self.session.request(
                method=method_upper,
                url=url,
                params=params,
                data=data,
                timeout=self.timeout,
            )
            elapsed_ms = int(response.elapsed.total_seconds() * 1000)
            logger.info("API Response HTTP %s (%d ms)", response.status_code, elapsed_ms)
            try:
                parsed = response.json()
            except ValueError:
                parsed = None
            attach_api_exchange(
                method_upper,
                url,
                params=params,
                data=data,
                status_code=response.status_code,
                elapsed_ms=elapsed_ms,
                content_type=response.headers.get("Content-Type", "unknown"),
                body_text=response.text,
                parsed_json=parsed,
            )
            return response

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> requests.Response:
        return self.request("GET", endpoint, params=params)

    def post(self, endpoint: str, data: dict[str, Any] | None = None) -> requests.Response:
        return self.request("POST", endpoint, data=data)

    def put(self, endpoint: str, data: dict[str, Any] | None = None) -> requests.Response:
        return self.request("PUT", endpoint, data=data)

    def delete(self, endpoint: str, data: dict[str, Any] | None = None) -> requests.Response:
        return self.request("DELETE", endpoint, data=data)

    @staticmethod
    def parse_json(response: requests.Response) -> dict[str, Any]:
        """Parse response JSON and show a clear diagnostic if it isn't valid JSON."""
        try:
            payload = response.json()
        except ValueError as exc:
            body_preview = response.text[:300].strip() or "<empty body>"
            content_type = response.headers.get("Content-Type", "unknown")
            hint = (
                " (likely external WAF/IP block against this runner)"
                if response.status_code == 403
                else (
                    " (target returned HTML interstitial/error page instead of JSON)"
                    if body_preview.lstrip().startswith("<")
                    else ""
                )
            )
            message = (
                f"Expected JSON response, got HTTP {response.status_code}{hint} "
                f"[Content-Type: {content_type}]: {body_preview}"
            )
            allure.attach(
                message,
                name=f"Invalid JSON Response (HTTP {response.status_code})",
                attachment_type=allure.attachment_type.TEXT,
            )
            raise AssertionError(message) from exc
        if not isinstance(payload, dict):
            msg = f"Expected JSON object, got {type(payload).__name__}"
            allure.attach(msg, name="Invalid JSON Type", attachment_type=allure.attachment_type.TEXT)
            raise AssertionError(msg)
        return payload

    def close(self) -> None:
        self.session.close()

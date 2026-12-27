"""JSON schemas used to check API response structure."""

from __future__ import annotations

import json
from typing import Any

import allure
import requests
from jsonschema import ValidationError, validate

MESSAGE_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["responseCode", "message"],
    "properties": {
        "responseCode": {"type": "integer"},
        "message": {"type": "string", "minLength": 1},
    },
}

PRODUCTS_LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["responseCode", "products"],
    "properties": {
        "responseCode": {"const": 200},
        "products": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["id", "name", "price", "brand", "category"],
                "properties": {
                    "id": {"type": "integer"},
                    "name": {"type": "string", "minLength": 1},
                    "price": {"type": "string", "minLength": 1},
                    "brand": {"type": "string"},
                    "category": {
                        "type": "object",
                        "required": ["usertype", "category"],
                        "properties": {
                            "usertype": {
                                "type": "object",
                                "required": ["usertype"],
                                "properties": {"usertype": {"type": "string"}},
                            },
                            "category": {"type": "string"},
                        },
                    },
                },
            },
        },
    },
}

PRODUCTS_ANY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["responseCode", "products"],
    "properties": {
        "responseCode": {"const": 200},
        "products": {
            "type": "array",
            "items": {"type": "object"},
        },
    },
}

BRANDS_LIST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["responseCode", "brands"],
    "properties": {
        "responseCode": {"const": 200},
        "brands": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["id", "brand"],
                "properties": {
                    "id": {"type": "integer"},
                    "brand": {"type": "string", "minLength": 1},
                },
            },
        },
    },
}

USER_DETAIL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["responseCode", "user"],
    "properties": {
        "responseCode": {"const": 200},
        "user": {
            "type": "object",
            "required": ["id", "name", "email", "first_name", "last_name"],
            "properties": {
                "id": {"type": "integer"},
                "name": {"type": "string"},
                "email": {"type": "string"},
                "first_name": {"type": "string"},
                "last_name": {"type": "string"},
                "country": {"type": "string"},
                "city": {"type": "string"},
            },
        },
    },
}

_SCHEMA_NAMES: dict[int, str] = {
    id(MESSAGE_RESPONSE_SCHEMA): "MESSAGE_RESPONSE_SCHEMA",
    id(PRODUCTS_LIST_SCHEMA): "PRODUCTS_LIST_SCHEMA",
    id(PRODUCTS_ANY_SCHEMA): "PRODUCTS_ANY_SCHEMA",
    id(BRANDS_LIST_SCHEMA): "BRANDS_LIST_SCHEMA",
    id(USER_DETAIL_SCHEMA): "USER_DETAIL_SCHEMA",
}


def check_schema(
    payload: dict[str, Any],
    schema: dict[str, Any],
    *,
    schema_name: str | None = None,
) -> None:
    """Validate response payload against a JSON schema and log result into Allure."""
    label = schema_name or _SCHEMA_NAMES.get(id(schema), "JSON_SCHEMA")
    required_keys = schema.get("required", [])
    with allure.step(f"Validate JSON Schema: {label}"):
        try:
            validate(instance=payload, schema=schema)
        except ValidationError as exc:
            error_detail = {
                "schema": label,
                "status": "FAIL",
                "required_keys": required_keys,
                "error_path": ".".join(str(p) for p in exc.absolute_path) or "<root>",
                "reason": exc.message,
            }
            allure.attach(
                json.dumps(error_detail, indent=2),
                name=f"Schema Validation FAILED ({label})",
                attachment_type=allure.attachment_type.JSON,
            )
            raise

        summary: dict[str, Any] = {
            "schema": label,
            "status": "PASS",
            "required_keys_present": required_keys,
            "responseCode": payload.get("responseCode"),
        }
        for collection_key in ("products", "brands"):
            if isinstance(payload.get(collection_key), list):
                summary[f"{collection_key}_count"] = len(payload[collection_key])
        if "message" in payload:
            summary["message"] = payload["message"]

        allure.attach(
            json.dumps(summary, indent=2, ensure_ascii=False),
            name=f"Schema Validation PASS ({label})",
            attachment_type=allure.attachment_type.JSON,
        )


def assert_api_response(
    response: requests.Response,
    payload: dict[str, Any],
    *,
    expected_http: int = 200,
    expected_code: int | None = None,
    expected_message: str | None = None,
    message_contains: str | None = None,
    schema: dict[str, Any] | None = None,
    schema_name: str | None = None,
    min_list_items: tuple[str, int] | None = None,
) -> None:
    """Run all API contract assertions inside an Allure step with Expected vs Actual details."""
    checks: list[dict[str, Any]] = []
    step_parts = [f"HTTP {expected_http}"]
    if expected_code is not None:
        step_parts.append(f"responseCode={expected_code}")
    if schema is not None:
        step_parts.append(schema_name or _SCHEMA_NAMES.get(id(schema), "schema"))

    with allure.step(f"Validate API Response ({', '.join(step_parts)})"):
        try:
            ok_http = response.status_code == expected_http
            checks.append(
                {
                    "check": "http_status",
                    "expected": expected_http,
                    "actual": response.status_code,
                    "passed": ok_http,
                }
            )
            assert ok_http, f"Expected HTTP {expected_http}, got {response.status_code}"

            if schema is not None:
                check_schema(payload, schema, schema_name=schema_name)

            if expected_code is not None:
                actual_code = payload.get("responseCode")
                ok_code = actual_code == expected_code
                checks.append(
                    {
                        "check": "responseCode",
                        "expected": expected_code,
                        "actual": actual_code,
                        "passed": ok_code,
                    }
                )
                assert ok_code, f"Expected responseCode {expected_code}, got {actual_code} (body={payload})"

            if expected_message is not None:
                actual_msg = payload.get("message")
                ok_msg = actual_msg == expected_message
                checks.append(
                    {
                        "check": "message_equals",
                        "expected": expected_message,
                        "actual": actual_msg,
                        "passed": ok_msg,
                    }
                )
                assert ok_msg, f"Expected message '{expected_message}', got '{actual_msg}'"

            if message_contains is not None:
                actual_msg = str(payload.get("message", ""))
                ok_contains = message_contains.lower() in actual_msg.lower()
                checks.append(
                    {
                        "check": "message_contains",
                        "expected": message_contains,
                        "actual": actual_msg,
                        "passed": ok_contains,
                    }
                )
                assert ok_contains, (
                    f"Expected message containing '{message_contains}', got '{actual_msg}'"
                )

            if min_list_items is not None:
                key, minimum = min_list_items
                items = payload.get(key)
                actual_len = len(items) if isinstance(items, list) else -1
                ok_len = actual_len >= minimum
                checks.append(
                    {
                        "check": f"{key}_min_items",
                        "expected": f">= {minimum}",
                        "actual": actual_len,
                        "passed": ok_len,
                    }
                )
                assert ok_len, f"Expected at least {minimum} item(s) in '{key}', got {actual_len}"
        finally:
            status_label = "PASS" if all(c["passed"] for c in checks) and checks else "FAIL"
            allure.attach(
                json.dumps(
                    {
                        "url": response.url,
                        "status": status_label,
                        "checks": checks,
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                name=f"API Validation ({status_label})",
                attachment_type=allure.attachment_type.JSON,
            )

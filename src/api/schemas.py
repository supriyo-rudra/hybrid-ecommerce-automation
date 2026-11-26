"""JSON schemas used to check API response structure."""

from __future__ import annotations

from typing import Any

from jsonschema import validate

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


def check_schema(payload: dict[str, Any], schema: dict[str, Any]) -> None:
    """Check that the response payload matches the given JSON schema."""
    validate(instance=payload, schema=schema)

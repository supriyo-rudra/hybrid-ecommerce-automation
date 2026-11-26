"""Helpers for generating fresh test users and fake card data."""

from __future__ import annotations

import uuid
from typing import Any

from faker import Faker

_faker = Faker()


def make_user(
    *,
    email_prefix: str = "qa.auto",
    password: str | None = None,
) -> dict[str, Any]:
    """Build a unique user dict so parallel xdist workers don't clash on emails."""
    uid = uuid.uuid4().hex[:10]
    first = _faker.first_name()
    last = _faker.last_name()
    return {
        "name": f"{first} {last}",
        "email": f"{email_prefix}.{uid}@example.com",
        "password": password or f"QaPass!{uid[:6]}",
        "title": "Mr",
        "birth_date": "15",
        "birth_month": "6",
        "birth_year": "1996",
        "firstname": first,
        "lastname": last,
        "company": "QA Portfolio Labs",
        "address1": _faker.street_address(),
        "address2": f"Suite {_faker.building_number()}",
        "country": "India",
        "zipcode": "560001",
        "state": "Karnataka",
        "city": "Bengaluru",
        "mobile_number": "9876543210",
    }


def fake_card() -> dict[str, str]:
    """Fake card details for the Automation Exercise practice checkout form."""
    return {
        "name_on_card": f"{_faker.first_name()} {_faker.last_name()}",
        "card_number": "4111111111111111",
        "cvc": "311",
        "expiry_month": "12",
        "expiry_year": "2030",
    }

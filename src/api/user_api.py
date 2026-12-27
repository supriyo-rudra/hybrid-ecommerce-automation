"""Endpoints for user account CRUD and login checks.
Also used by conftest.py to create and clean up users for UI tests.
"""

from __future__ import annotations

from typing import Any

import requests

from src.api.client import APIClient


class UserAPI:
    def __init__(self, client: APIClient) -> None:
        self.client = client

    def create_account(self, user_payload: dict[str, Any]) -> requests.Response:
        return self.client.post("/createAccount", data=user_payload)

    def get_user_by_email(self, email: str | None = None) -> requests.Response:
        params = {"email": email} if email is not None else None
        return self.client.get("/getUserDetailByEmail", params=params)

    def update_account(self, user_payload: dict[str, Any]) -> requests.Response:
        return self.client.put("/updateAccount", data=user_payload)

    def verify_login(
        self,
        email: str | None = None,
        password: str | None = None,
    ) -> requests.Response:
        data: dict[str, str] = {}
        if email is not None:
            data["email"] = email
        if password is not None:
            data["password"] = password
        return self.client.post("/verifyLogin", data=data or None)

    def delete_login(self) -> requests.Response:
        return self.client.delete("/verifyLogin")

    def get_login(self) -> requests.Response:
        return self.client.get("/verifyLogin")

    def delete_account(
        self,
        email: str | None = None,
        password: str | None = None,
    ) -> requests.Response:
        data: dict[str, str] = {}
        if email is not None:
            data["email"] = email
        if password is not None:
            data["password"] = password
        return self.client.delete("/deleteAccount", data=data or None)

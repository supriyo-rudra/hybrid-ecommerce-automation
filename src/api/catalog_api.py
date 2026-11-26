"""Endpoints for products, brands, and product search."""

from __future__ import annotations

import requests

from src.api.client import APIClient


class CatalogAPI:
    def __init__(self, client: APIClient) -> None:
        self.client = client

    def get_all_products(self) -> requests.Response:
        return self.client.get("/productsList")

    def post_products(self) -> requests.Response:
        return self.client.post("/productsList")

    def get_all_brands(self) -> requests.Response:
        return self.client.get("/brandsList")

    def put_brands(self) -> requests.Response:
        return self.client.put("/brandsList")

    def search_product(self, query: str | None = None) -> requests.Response:
        data = {"search_product": query} if query is not None else None
        return self.client.post("/searchProduct", data=data)

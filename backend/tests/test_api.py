import asyncio
import os
import sys
from pathlib import Path

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_PATH = BACKEND_DIR / "tests" / "test_inventory.db"
if TEST_DB_PATH.exists():
    TEST_DB_PATH.unlink()

os.environ["DB_MODE"] = "sqlite"
os.environ["SQLITE_PATH"] = str(TEST_DB_PATH)

from app.database import engine, init_db_and_seed  # noqa: E402
from app.main import app  # noqa: E402


class SyncASGIClient:
    """Thin sync wrapper around httpx.AsyncClient + ASGITransport."""

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _call():
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_call())

    def get(self, url: str, **kwargs) -> httpx.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        return self.request("DELETE", url, **kwargs)


@pytest.fixture(scope="module")
def client():
    init_db_and_seed()
    yield SyncASGIClient()
    engine.dispose()
    if TEST_DB_PATH.exists():
        TEST_DB_PATH.unlink()


def get_auth_headers(client: SyncASGIClient) -> dict[str, str]:
    res = client.post(
        "/api/auth/login",
        json={"email": "admin@inventory.com", "password": "Admin@123"},
    )
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_module1_login_validation_and_auth(client: SyncASGIClient):
    unauth = client.get("/api/stock/available")
    assert unauth.status_code == 401

    bad_email = client.post("/api/auth/login", json={"email": "not-an-email", "password": "Admin@123"})
    assert bad_email.status_code == 422

    bad_pw = client.post("/api/auth/login", json={"email": "admin@inventory.com", "password": "WrongPassword"})
    assert bad_pw.status_code == 401

    ok = client.post("/api/auth/login", json={"email": "admin@inventory.com", "password": "Admin@123"})
    assert ok.status_code == 200
    data = ok.json()
    assert data["user"]["email"] == "admin@inventory.com"
    assert data["access_token"]


def test_module2_available_stock_ordered_with_qty_and_price(client: SyncASGIClient):
    headers = get_auth_headers(client)
    res = client.get("/api/stock/available", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["threshold"] == 15
    assert body["total_items"] >= 10
    orders = [p["display_order"] for p in body["products"]]
    assert orders == sorted(orders)
    for item in body["products"]:
        assert "quantity" in item
        assert "price" in item
        assert "stock_value" in item


def test_module3_low_stock_uses_dynamic_threshold(client: SyncASGIClient):
    headers = get_auth_headers(client)
    res = client.get("/api/stock/low", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["threshold"] == 15
    quantities = [p["quantity"] for p in body["products"]]
    assert all(q <= 15 for q in quantities)
    assert quantities == sorted(quantities)


def test_module4_selling_statistics_descending_and_record_sale(client: SyncASGIClient):
    headers = get_auth_headers(client)
    res = client.get("/api/statistics/selling", headers=headers)
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 10
    sold_counts = [i["quantity_sold"] for i in items]
    assert sold_counts == sorted(sold_counts, reverse=True)

    target = next(i for i in items if i["current_stock"] >= 3)
    sale_res = client.post(
        "/api/statistics/sales",
        headers=headers,
        json={"product_id": target["product_id"], "quantity_sold": 3, "note": "Pytest sale"},
    )
    assert sale_res.status_code == 201
    sale_data = sale_res.json()
    assert sale_data["remaining_stock"] == target["current_stock"] - 3


def test_module5_dashboard_overview(client: SyncASGIClient):
    headers = get_auth_headers(client)
    res = client.get("/api/dashboard/overview", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["total_products"] >= 10
    assert body["total_inventory_value"] > 0
    assert body["total_units_sold"] > 0
    assert len(body["top_sellers"]) > 0
    assert len(body["low_stock_alerts"]) > 0


def test_module6_update_panel_crud_price_qty_and_threshold(client: SyncASGIClient):
    headers = get_auth_headers(client)

    create_res = client.post(
        "/api/update/products",
        headers=headers,
        json={
            "name": "Blush Matcha Whisk",
            "category": "Home & Kitchen",
            "price": 19.50,
            "quantity": 18,
            "description": "Hand-carved bamboo whisk",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    pid = created["id"]
    assert created["price"] == 19.50
    assert created["quantity"] == 18

    price_res = client.patch(
        f"/api/update/products/{pid}/price",
        headers=headers,
        json={"price": 22.75},
    )
    assert price_res.status_code == 200
    assert price_res.json()["price"] == 22.75

    delta_res = client.patch(
        f"/api/update/products/{pid}/quantity",
        headers=headers,
        json={"mode": "delta", "value": -2},
    )
    assert delta_res.status_code == 200
    assert delta_res.json()["quantity"] == 16

    thresh_res = client.put(
        "/api/update/threshold",
        headers=headers,
        json={"low_stock_threshold": 20},
    )
    assert thresh_res.status_code == 200
    assert thresh_res.json()["low_stock_threshold"] == 20

    low_res = client.get("/api/stock/low", headers=headers)
    low_ids = [p["id"] for p in low_res.json()["products"]]
    assert pid in low_ids

    client.put("/api/update/threshold", headers=headers, json={"low_stock_threshold": 15})

    del_res = client.delete(f"/api/update/products/{pid}", headers=headers)
    assert del_res.status_code == 204

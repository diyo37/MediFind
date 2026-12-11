"""End-to-end pharmacy inventory update reflection tests (Phase 10)."""

from __future__ import annotations

from app import create_app


def test_rbac_blocks_unauthorized_inventory_access():
    """Verify unauthenticated and customer users cannot access pharmacy inventory APIs."""
    app = create_app()
    client = app.test_client()

    assert client.get("/api/inventory").status_code == 401
    assert client.post("/api/inventory/save", json={"medicine_id": 1, "stock_qty": 10, "price": 500}).status_code == 401

    client.post("/login", data={"email": "customer@medifind.local", "password": "customer123"})
    assert client.post("/api/inventory/save", json={"medicine_id": 1, "stock_qty": 10, "price": 500}).status_code == 403


def test_pharmacy_stock_update_reflects_in_customer_results():
    """Verify pharmacy stock & price updates immediately appear in customer availability."""
    app = create_app()
    client = app.test_client()

    login_res = client.post(
        "/login",
        data={"email": "pharmacy1@medifind.local", "password": "pharmacy123"},
    )
    assert login_res.status_code == 302

    inv = client.get("/api/inventory").get_json()["inventory"]
    target = next(r for r in inv if r["medicine_id"] == 1)
    orig_qty = target["stock_qty"]
    orig_price = target["price"]

    try:
        # Update stock to 42 and price to 2150.00
        upd = client.post(
            "/api/inventory/save",
            json={"medicine_id": 1, "stock_qty": 42, "price": 2150.00},
        )
        assert upd.status_code == 200
        assert upd.get_json()["item"]["stock_qty"] == 42

        # Verify customer availability endpoint reflects the change immediately
        avail = client.get("/api/medicine/1/availability").get_json()
        shop1 = next(s for s in avail["exact_matches"] if s["pharmacy_id"] == 1)
        assert shop1["stock_qty"] == 42
        assert shop1["price"] == 2150.00
        assert shop1["is_available"] is True
    finally:
        # Restore original seeded values
        client.post(
            "/api/inventory/save",
            json={"medicine_id": 1, "stock_qty": orig_qty, "price": orig_price},
        )

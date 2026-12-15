"""Protected pharmacy dashboard and inventory update API routes (Phase 8)."""

from __future__ import annotations

import csv
from pathlib import Path

import mysql.connector
from flask import Blueprint, jsonify, render_template, request, session

from database.db import db_cursor
from routes.auth_routes import pharmacy_required

pharmacy_bp = Blueprint("pharmacy", __name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _fetch_pharmacy_inventory_csv(pharmacy_id: int) -> list[dict]:
    """CSV fallback for reading pharmacy inventory when MySQL is unavailable."""
    with (DATA_DIR / "medicines_catalogue.csv").open(encoding="utf-8") as f:
        meds = {int(m["medicine_id"]): m for m in csv.DictReader(f)}
    with (DATA_DIR / "simulated_inventory.csv").open(encoding="utf-8") as f:
        inv = list(csv.DictReader(f))

    rows = []
    for idx, r in enumerate(inv, start=1):
        if int(r["pharmacy_id"]) != pharmacy_id:
            continue
        mid = int(r["medicine_id"])
        m = meds.get(mid)
        if not m:
            continue
        qty = int(r["stock_qty"])
        rows.append(
            {
                "inventory_id": idx,
                "medicine_id": mid,
                "stock_qty": qty,
                "price": float(r["price"]),
                "is_available": qty > 0,
                "last_updated": r["last_updated"],
                "brand_name": m["brand_name"],
                "generic_name": m["generic_name"],
                "active_ingredient": m["active_ingredient"],
                "strength": m["strength"],
                "dosage_form": m["dosage_form"],
                "route": m["route"],
                "release_type": m["release_type"],
            }
        )
    rows.sort(key=lambda x: x["brand_name"])
    return rows


def _fetch_pharmacy_inventory(pharmacy_id: int) -> list[dict]:
    """Return all inventory rows for a given pharmacy joined with medicine details."""
    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                """
                SELECT pi.inventory_id, pi.medicine_id, pi.stock_qty, pi.price,
                       pi.is_available, pi.last_updated,
                       m.brand_name, m.generic_name, m.active_ingredient,
                       m.strength, m.dosage_form, m.route, m.release_type
                FROM pharmacy_inventory pi
                JOIN medicines m ON m.medicine_id = pi.medicine_id
                WHERE pi.pharmacy_id = %s
                ORDER BY m.brand_name ASC
                """,
                (pharmacy_id,),
            )
            rows = cur.fetchall()
            for row in rows:
                row["price"] = float(row["price"])
                row["is_available"] = bool(row["is_available"])
                if row["last_updated"] is not None:
                    row["last_updated"] = row["last_updated"].strftime("%Y-%m-%d %H:%M:%S")
        return rows
    except (mysql.connector.Error, OSError):
        return _fetch_pharmacy_inventory_csv(pharmacy_id)


@pharmacy_bp.route("/pharmacy/dashboard")
@pharmacy_required
def dashboard():
    """Render the authorized pharmacy inventory management dashboard."""
    pharmacy_id = int(session["pharmacy_id"])
    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                "SELECT pharmacy_id, shop_name, license_no, address, city, phone FROM pharmacies WHERE pharmacy_id = %s",
                (pharmacy_id,),
            )
            pharmacy = cur.fetchone()

            cur.execute(
                """
                SELECT medicine_id, brand_name, generic_name, strength, dosage_form
                FROM medicines
                ORDER BY brand_name ASC
                """
            )
            catalogue = cur.fetchall()
    except (mysql.connector.Error, OSError):
        with (DATA_DIR / "pharmacies.csv").open(encoding="utf-8") as f:
            pharms = {int(p["pharmacy_id"]): p for p in csv.DictReader(f)}
        pharmacy = pharms.get(pharmacy_id, {"pharmacy_id": pharmacy_id, "shop_name": session.get("shop_name", "Pharmacy"), "license_no": "-", "address": "-", "city": "-", "phone": "-"})
        with (DATA_DIR / "medicines_catalogue.csv").open(encoding="utf-8") as f:
            catalogue = sorted(csv.DictReader(f), key=lambda m: m["brand_name"])

    inventory = _fetch_pharmacy_inventory(pharmacy_id)
    return render_template(
        "pharmacy_dashboard.html",
        pharmacy=pharmacy,
        inventory=inventory,
        catalogue=catalogue,
    )


@pharmacy_bp.route("/api/inventory", methods=["GET"])
@pharmacy_required
def api_get_inventory():
    """Return current pharmacy inventory as JSON."""
    pharmacy_id = int(session["pharmacy_id"])
    return jsonify({"inventory": _fetch_pharmacy_inventory(pharmacy_id)}), 200


@pharmacy_bp.route("/api/inventory/save", methods=["POST"])
@pharmacy_required
def api_save_inventory():
    """Add or update a catalogue medicine's stock quantity and price for this pharmacy."""
    pharmacy_id = int(session["pharmacy_id"])
    payload = request.get_json(silent=True) or request.form

    try:
        medicine_id = int(payload.get("medicine_id", 0))
        stock_qty = int(payload.get("stock_qty", -1))
        price = float(payload.get("price", -1))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid medicine_id, stock_qty, or price."}), 400

    if medicine_id <= 0 or stock_qty < 0 or price < 0:
        return jsonify({"error": "stock_qty and price must be non-negative."}), 400

    is_available = 1 if stock_qty > 0 else 0

    try:
        with db_cursor(dictionary=True, commit=True) as cur:
            cur.execute("SELECT medicine_id, brand_name FROM medicines WHERE medicine_id = %s", (medicine_id,))
            med = cur.fetchone()
            if not med:
                return jsonify({"error": "Medicine not found in catalogue."}), 404

            cur.execute(
                """
                INSERT INTO pharmacy_inventory (pharmacy_id, medicine_id, stock_qty, price, is_available, last_updated)
                VALUES (%s, %s, %s, %s, %s, NOW())
                ON DUPLICATE KEY UPDATE
                    stock_qty = VALUES(stock_qty),
                    price = VALUES(price),
                    is_available = VALUES(is_available),
                    last_updated = NOW()
                """,
                (pharmacy_id, medicine_id, stock_qty, round(price, 2), is_available),
            )

            cur.execute(
                """
                SELECT pi.inventory_id, pi.pharmacy_id, pi.medicine_id, pi.stock_qty,
                       pi.price, pi.is_available, pi.last_updated, m.brand_name
                FROM pharmacy_inventory pi
                JOIN medicines m ON m.medicine_id = pi.medicine_id
                WHERE pi.pharmacy_id = %s AND pi.medicine_id = %s
                """,
                (pharmacy_id, medicine_id),
            )
            updated = cur.fetchone()
    except (mysql.connector.Error, OSError):
        return jsonify({"error": "Database unavailable in read-only preview mode."}), 503

    updated["price"] = float(updated["price"])
    updated["is_available"] = bool(updated["is_available"])
    if updated["last_updated"] is not None:
        updated["last_updated"] = updated["last_updated"].strftime("%Y-%m-%d %H:%M:%S")

    return jsonify({"message": "Inventory updated.", "item": updated}), 200

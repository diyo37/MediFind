"""Customer search, candidate confirmation, and availability API routes (Phase 7)."""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request

from database.db import db_cursor
from nlp.matcher import find_medicine_availability, search_catalogue

customer_bp = Blueprint("customer", __name__)


def _get_frontpage_stats() -> dict:
    """Fetch live summary metrics and dosage-form breakdown from medifind_db."""
    with db_cursor(dictionary=True) as cur:
        cur.execute("SELECT COUNT(*) AS cnt FROM medicines")
        total_medicines = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) AS cnt FROM pharmacies")
        total_pharmacies = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) AS cnt FROM pharmacy_inventory WHERE is_available = 1")
        in_stock_records = cur.fetchone()["cnt"]

        cur.execute("SELECT COUNT(*) AS cnt FROM medicine_aliases")
        total_aliases = cur.fetchone()["cnt"]

        cur.execute(
            """
            SELECT dosage_form, COUNT(*) AS cnt
            FROM medicines
            GROUP BY dosage_form
            ORDER BY cnt DESC
            """
        )
        form_breakdown = cur.fetchall()

    return {
        "total_medicines": total_medicines,
        "total_pharmacies": total_pharmacies,
        "in_stock_records": in_stock_records,
        "total_aliases": total_aliases,
        "form_breakdown": form_breakdown,
    }


@customer_bp.route("/")
def index():
    """Render the pharmaceutical landing page."""
    stats = _get_frontpage_stats()
    return render_template("landing.html", stats=stats)


@customer_bp.route("/search")
def search_page():
    """Render the customer medicine search and availability dashboard."""
    stats = _get_frontpage_stats()
    return render_template("index.html", stats=stats)


@customer_bp.route("/api/search", methods=["POST"])
def api_search():
    """Normalize query, extract attributes, and return ranked catalogue candidates."""
    payload = request.get_json(silent=True) or {}
    raw_query = (payload.get("query") or request.form.get("query") or "").strip()

    if not raw_query:
        return jsonify({"error": "Please enter a medicine name or query."}), 400

    result = search_catalogue(raw_query)
    return jsonify(result), 200


@customer_bp.route("/api/medicine/<int:medicine_id>/availability", methods=["GET"])
def api_medicine_availability(medicine_id: int):
    """Return exact pharmacy stock and 5-attribute potential matches for a medicine."""
    include_potential = request.args.get("include_potential", "0") == "1"
    result = find_medicine_availability(
        medicine_id,
        always_include_potential=include_potential,
    )
    if result is None:
        return jsonify({"error": "Medicine not found in catalogue."}), 404

    return jsonify(result), 200

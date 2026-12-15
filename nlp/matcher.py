"""RapidFuzz catalogue matching and 5-attribute potential-match engine (Phase 5)."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path
from typing import Any

import mysql.connector
from rapidfuzz import fuzz

from config import Config
from database.db import db_cursor
from nlp.extractor import ExtractedQuery, extract_attributes
from nlp.normalizer import normalize_text

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

VERIFICATION_NOTICE = (
    "Potential matches share active ingredient, strength, dosage form, route, and "
    "release type, but are NOT automatic substitution advice. Confirm with a "
    "qualified pharmacist or prescriber before dispensing."
)


def _load_csv_rows(filename: str) -> list[dict[str, str]]:
    with (DATA_DIR / filename).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_catalogue_from_db() -> tuple[list[dict[str, Any]], dict[int, list[str]]]:
    """Load medicines and their aliases from MySQL, falling back to CSVs if DB is unreachable."""
    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                """
                SELECT medicine_id, brand_name, generic_name, active_ingredient,
                       strength, dosage_form, route, release_type, manufacturer
                FROM medicines
                ORDER BY medicine_id
                """
            )
            medicines = cur.fetchall()

            cur.execute("SELECT medicine_id, alias_text FROM medicine_aliases")
            alias_map: dict[int, list[str]] = defaultdict(list)
            for row in cur.fetchall():
                alias_map[int(row["medicine_id"])].append(row["alias_text"])

        return medicines, dict(alias_map)
    except (mysql.connector.Error, OSError):
        medicines = _load_csv_rows("medicines_catalogue.csv")
        for m in medicines:
            m["medicine_id"] = int(m["medicine_id"])
        alias_map = defaultdict(list)
        for row in _load_csv_rows("medicine_aliases.csv"):
            alias_map[int(row["medicine_id"])].append(row["alias_text"])
        return medicines, dict(alias_map)


def _score_candidate(
    extracted: ExtractedQuery,
    med: dict[str, Any],
    aliases: list[str],
) -> float:
    """Compute a combined RapidFuzz + attribute-alignment score (0-100)."""
    brand_norm = normalize_text(med["brand_name"])
    generic_norm = normalize_text(med["generic_name"])
    ingredient_norm = normalize_text(med["active_ingredient"])

    targets = [brand_norm, generic_norm, ingredient_norm]
    targets.extend(normalize_text(a) for a in aliases)
    targets = [t for t in targets if t]

    best_base = 0.0
    for target in targets:
        s_full = fuzz.WRatio(extracted.normalized_query, target)
        s_name = fuzz.WRatio(extracted.name_query, target)
        s_partial = fuzz.partial_ratio(extracted.name_query, target) * 0.92
        best_base = max(best_base, s_full, s_name, s_partial)

    # Exact prefix bonus for partial queries (e.g., "alofar" -> "alofar 100mg")
    if brand_norm.startswith(extracted.name_query) or generic_norm.startswith(extracted.name_query):
        best_base = max(best_base, 92.0)

    score = best_base

    # Strength alignment bonus / mismatch penalty
    med_strength = str(med["strength"]).lower().strip()
    if extracted.strength:
        if extracted.strength == med_strength:
            score += 8.0
        else:
            score -= 18.0

    # Dosage form alignment bonus / mismatch penalty
    med_form = str(med["dosage_form"]).lower().strip()
    if extracted.dosage_form:
        if extracted.dosage_form.lower() == med_form:
            score += 5.0
        else:
            score -= 10.0

    # Release type alignment bonus / mismatch penalty
    med_release = str(med["release_type"]).lower().strip()
    if extracted.release_type:
        if extracted.release_type.lower() == med_release:
            score += 5.0
        else:
            score -= 15.0

    return round(max(0.0, min(100.0, score)), 2)


def search_catalogue(
    raw_query: str,
    medicines: list[dict[str, Any]] | None = None,
    alias_map: dict[int, list[str]] | None = None,
    score_cutoff: float = Config.FUZZY_SCORE_CUTOFF,
    limit: int = Config.MAX_CANDIDATE_RESULTS,
) -> dict[str, Any]:
    """Normalize query, extract attributes, and return ranked catalogue candidates."""
    extracted = extract_attributes(raw_query)
    if not extracted.normalized_query:
        return {
            "query": raw_query,
            "normalized_query": "",
            "extracted": {
                "strength": None,
                "dosage_form": None,
                "release_type": None,
            },
            "candidates": [],
        }

    if medicines is None or alias_map is None:
        medicines, alias_map = load_catalogue_from_db()

    scored: list[dict[str, Any]] = []
    for med in medicines:
        mid = int(med["medicine_id"])
        score = _score_candidate(extracted, med, alias_map.get(mid, []))
        if score >= score_cutoff:
            item = dict(med)
            item["match_score"] = score
            scored.append(item)

    scored.sort(key=lambda m: (-m["match_score"], int(m["medicine_id"])))

    return {
        "query": raw_query,
        "normalized_query": extracted.normalized_query,
        "extracted": {
            "strength": extracted.strength,
            "dosage_form": extracted.dosage_form,
            "release_type": extracted.release_type,
        },
        "candidates": scored[:limit],
    }


def _find_availability_from_csv(
    medicine_id: int,
    always_include_potential: bool = False,
) -> dict[str, Any] | None:
    """CSV fallback for availability lookup when MySQL is unavailable (e.g. serverless preview)."""
    medicines = {int(m["medicine_id"]): m for m in _load_csv_rows("medicines_catalogue.csv")}
    selected = medicines.get(medicine_id)
    if not selected:
        return None
    selected = dict(selected)
    selected["medicine_id"] = int(selected["medicine_id"])

    pharmacies = {int(p["pharmacy_id"]): p for p in _load_csv_rows("pharmacies.csv")}
    inventory = _load_csv_rows("simulated_inventory.csv")

    exact_matches: list[dict[str, Any]] = []
    for row in inventory:
        if int(row["medicine_id"]) != medicine_id:
            continue
        pid = int(row["pharmacy_id"])
        ph = pharmacies.get(pid, {})
        qty = int(row["stock_qty"])
        exact_matches.append(
            {
                "pharmacy_id": pid,
                "shop_name": ph.get("shop_name", ""),
                "address": ph.get("address", ""),
                "city": ph.get("city", ""),
                "phone": ph.get("phone", ""),
                "stock_qty": qty,
                "price": float(row["price"]),
                "is_available": qty > 0,
                "last_updated": row["last_updated"],
            }
        )
    exact_matches.sort(key=lambda r: (not r["is_available"], -r["stock_qty"], r["price"]))
    has_exact_stock = any(r["stock_qty"] > 0 for r in exact_matches)

    potential_matches: list[dict[str, Any]] = []
    if not has_exact_stock or always_include_potential:
        matching_ids = {
            mid for mid, m in medicines.items()
            if mid != medicine_id
            and m["active_ingredient"] == selected["active_ingredient"]
            and m["strength"] == selected["strength"]
            and m["dosage_form"] == selected["dosage_form"]
            and m["route"] == selected["route"]
            and m["release_type"] == selected["release_type"]
        }
        for row in inventory:
            mid = int(row["medicine_id"])
            qty = int(row["stock_qty"])
            if mid in matching_ids and qty > 0:
                m = medicines[mid]
                pid = int(row["pharmacy_id"])
                ph = pharmacies.get(pid, {})
                potential_matches.append(
                    {
                        "medicine_id": mid,
                        "brand_name": m["brand_name"],
                        "generic_name": m["generic_name"],
                        "active_ingredient": m["active_ingredient"],
                        "strength": m["strength"],
                        "dosage_form": m["dosage_form"],
                        "route": m["route"],
                        "release_type": m["release_type"],
                        "manufacturer": m["manufacturer"],
                        "pharmacy_id": pid,
                        "shop_name": ph.get("shop_name", ""),
                        "address": ph.get("address", ""),
                        "city": ph.get("city", ""),
                        "phone": ph.get("phone", ""),
                        "stock_qty": qty,
                        "price": float(row["price"]),
                        "last_updated": row["last_updated"],
                    }
                )
        potential_matches.sort(key=lambda r: (-r["stock_qty"], r["price"]))

    return {
        "medicine": selected,
        "has_exact_stock": has_exact_stock,
        "exact_matches": exact_matches,
        "potential_matches": potential_matches,
        "verification_notice": VERIFICATION_NOTICE,
    }


def find_medicine_availability(
    medicine_id: int,
    always_include_potential: bool = False,
) -> dict[str, Any] | None:
    """Fetch exact brand stock across pharmacies and 5-attribute potential matches."""
    try:
        with db_cursor(dictionary=True) as cur:
            cur.execute(
                """
                SELECT medicine_id, brand_name, generic_name, active_ingredient,
                       strength, dosage_form, route, release_type, manufacturer
                FROM medicines
                WHERE medicine_id = %s
                """,
                (medicine_id,),
            )
            selected = cur.fetchone()
            if not selected:
                return None

            cur.execute(
                """
                SELECT p.pharmacy_id, p.shop_name, p.address, p.city, p.phone,
                       pi.stock_qty, pi.price, pi.is_available, pi.last_updated
                FROM pharmacy_inventory pi
                JOIN pharmacies p ON p.pharmacy_id = pi.pharmacy_id
                WHERE pi.medicine_id = %s
                ORDER BY pi.is_available DESC, pi.stock_qty DESC, pi.price ASC
                """,
                (medicine_id,),
            )
            exact_matches = cur.fetchall()
            for row in exact_matches:
                row["price"] = float(row["price"])
                row["is_available"] = bool(row["is_available"])
                if row["last_updated"] is not None:
                    row["last_updated"] = row["last_updated"].strftime("%Y-%m-%d %H:%M:%S")

            has_exact_stock = any(r["stock_qty"] > 0 for r in exact_matches)

            potential_matches: list[dict[str, Any]] = []
            if not has_exact_stock or always_include_potential:
                cur.execute(
                    """
                    SELECT m.medicine_id, m.brand_name, m.generic_name, m.active_ingredient,
                           m.strength, m.dosage_form, m.route, m.release_type, m.manufacturer,
                           p.pharmacy_id, p.shop_name, p.address, p.city, p.phone,
                           pi.stock_qty, pi.price, pi.last_updated
                    FROM medicines m
                    JOIN pharmacy_inventory pi ON pi.medicine_id = m.medicine_id
                    JOIN pharmacies p ON p.pharmacy_id = pi.pharmacy_id
                    WHERE m.medicine_id <> %s
                      AND m.active_ingredient = %s
                      AND m.strength = %s
                      AND m.dosage_form = %s
                      AND m.route = %s
                      AND m.release_type = %s
                      AND pi.stock_qty > 0
                    ORDER BY pi.stock_qty DESC, pi.price ASC
                    """,
                    (
                        medicine_id,
                        selected["active_ingredient"],
                        selected["strength"],
                        selected["dosage_form"],
                        selected["route"],
                        selected["release_type"],
                    ),
                )
                potential_matches = cur.fetchall()
                for row in potential_matches:
                    row["price"] = float(row["price"])
                    if row["last_updated"] is not None:
                        row["last_updated"] = row["last_updated"].strftime("%Y-%m-%d %H:%M:%S")

        return {
            "medicine": selected,
            "has_exact_stock": has_exact_stock,
            "exact_matches": exact_matches,
            "potential_matches": potential_matches,
            "verification_notice": VERIFICATION_NOTICE,
        }
    except (mysql.connector.Error, OSError):
        return _find_availability_from_csv(
            medicine_id,
            always_include_potential=always_include_potential,
        )

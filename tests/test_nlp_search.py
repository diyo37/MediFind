"""NLP search accuracy and 5-attribute safety boundary tests (Phase 10)."""

from __future__ import annotations

import csv
import time
from pathlib import Path

from nlp.extractor import extract_attributes
from nlp.matcher import (
    find_medicine_availability,
    load_catalogue_from_db,
    search_catalogue,
)

QUERY_TEST_SET = Path(__file__).resolve().parent.parent / "data" / "query_test_set.csv"


def test_normalization_and_attribute_extraction():
    """Verify comma decimals, unit spacing, and bilingual alias expansion."""
    q1 = extract_attributes("Dexa 0,5 Harsen")
    assert q1.normalized_query == "dexa 0.5 harsen"

    q2 = extract_attributes("pcm 500 mg tab")
    assert q2.normalized_query == "paracetamol 500mg tablet"
    assert q2.strength == "500mg"
    assert q2.dosage_form == "Tablet"

    q3 = extract_attributes("Hydrocortison 2,5 %")
    assert q3.strength == "2.5%"


def test_prepared_query_set_accuracy():
    """Verify Top-1 >= 90% and Top-3 == 100% on data/query_test_set.csv."""
    medicines, alias_map = load_catalogue_from_db()
    with QUERY_TEST_SET.open(encoding="utf-8") as f:
        queries = list(csv.DictReader(f))

    assert len(queries) >= 20
    top1_hits = 0
    top3_hits = 0
    latencies_ms: list[float] = []

    for row in queries:
        t0 = time.perf_counter()
        res = search_catalogue(row["query_text"], medicines=medicines, alias_map=alias_map)
        latencies_ms.append((time.perf_counter() - t0) * 1000)

        cand_ids = [int(c["medicine_id"]) for c in res["candidates"]]
        expected = int(row["expected_medicine_id"])
        if cand_ids[:1] == [expected]:
            top1_hits += 1
        if expected in cand_ids[:3]:
            top3_hits += 1

    assert top1_hits / len(queries) >= 0.90
    assert top3_hits == len(queries)
    assert (sum(latencies_ms) / len(latencies_ms)) < 100.0


def test_five_attribute_potential_match_safety():
    """Ensure potential matches strictly share all 5 pharmaceutical attributes."""
    medicines, _ = load_catalogue_from_db()
    by_name = {m["brand_name"].lower(): m for m in medicines}

    # 1. Out-of-stock brand must return 5-attribute matches with verification notice
    buf = by_name["bufamoxy 500"]
    avail = find_medicine_availability(int(buf["medicine_id"]))
    assert avail is not None
    assert avail["has_exact_stock"] is False
    assert len(avail["potential_matches"]) > 0
    assert "not automatic substitution advice" in avail["verification_notice"].lower()

    for pm in avail["potential_matches"]:
        assert pm["active_ingredient"] == buf["active_ingredient"]
        assert pm["strength"] == buf["strength"]
        assert pm["dosage_form"] == buf["dosage_form"]
        assert pm["route"] == buf["route"]
        assert pm["release_type"] == buf["release_type"]

    # 2. Paracetamol 500mg Tablet must never match 650mg Capsule or Syrup
    pcm500 = next(
        m for m in medicines
        if m["active_ingredient"] == "Paracetamol"
        and m["strength"] == "500mg"
        and m["dosage_form"] == "Tablet"
    )
    pcm_avail = find_medicine_availability(int(pcm500["medicine_id"]), always_include_potential=True)
    assert pcm_avail is not None
    for pm in pcm_avail["potential_matches"]:
        assert pm["strength"] == "500mg"
        assert pm["dosage_form"] == "Tablet"
        assert "bufadol 650" not in pm["brand_name"].lower()

    # 3. Diclofenac Sodium 50mg must never match Diclofenac Potassium 50mg
    diclo_na = by_name["voltadex 50mg"]
    diclo_avail = find_medicine_availability(int(diclo_na["medicine_id"]))
    assert diclo_avail is not None
    for pm in diclo_avail["potential_matches"]:
        assert pm["active_ingredient"] == "Diclofenac Sodium"
        assert "cataflam" not in pm["brand_name"].lower()

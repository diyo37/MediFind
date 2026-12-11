"""Clean the IRPD Indonesian Retail Pharmacy dataset and generate Phase 2 CSVs.

Reads `sales_processed.csv` and `stock_processed.csv` from the extracted IRPD
archive, filters out non-pharmaceutical items, normalizes names/units/decimal
commas, clamps negative stock to 0, enriches medicines with the 5 MediFind
attributes (active_ingredient, strength, dosage_form, route, release_type),
and writes clean curated CSVs into `data/`.
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import re
from collections import Counter
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# Excluded non-pharmaceutical categories and noisy product names
EXCLUDED_CATEGORIES = {"Jasa", "Kosmetik", "Susu"}
NOISE_KEYWORDS = ("lolipop", "permen", "telon", "fever", "koolfever", "bye bye")

# Curated mapping from IRPD DrugName prefix/keyword -> (active_ingredient, default_strength, default_form, route, release_type)
# Grounded in the top Generik & Patent items observed in IRPD sales_processed.csv
CURATED_DRUG_RULES: list[tuple[str, str, str, str, str, str]] = [
    # Paracetamol
    (r"\bparacetamol\b", "Paracetamol", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bfasidol\s+forte\s+syr", "Paracetamol", "250mg/5ml", "Syrup", "Oral", "Immediate Release"),
    (r"\bfasidol\s+tab\b", "Paracetamol", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bsanmol\s+syr\b", "Paracetamol", "120mg/5ml", "Syrup", "Oral", "Immediate Release"),
    (r"\bsanmol\s+tablet", "Paracetamol", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bbufadol\s+650\b", "Paracetamol", "650mg", "Capsule", "Oral", "Immediate Release"),
    # Amoxicillin
    (r"\bamoxicillin\b", "Amoxicillin", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bbufamoxy\b", "Amoxicillin", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\byusimox\b", "Amoxicillin", "500mg", "Tablet", "Oral", "Immediate Release"),
    # Allopurinol
    (r"\ballopurinol\b", "Allopurinol", "100mg", "Tablet", "Oral", "Immediate Release"),
    (r"\balofar\b", "Allopurinol", "100mg", "Tablet", "Oral", "Immediate Release"),
    # Metformin
    (r"\bmetformin\b", "Metformin", "500mg", "Tablet", "Oral", "Immediate Release"),
    # Mefenamic Acid
    (r"\basam\s+mefenamat\b", "Mefenamic Acid", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bteamic\s+500", "Mefenamic Acid", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\banastan\s+f\b", "Mefenamic Acid", "500mg", "Tablet", "Oral", "Immediate Release"),
    # Simvastatin
    (r"\bsimvastatin\b", "Simvastatin", "10mg", "Tablet", "Oral", "Immediate Release"),
    # Amlodipine
    (r"\bamlodipine\b", "Amlodipine", "5mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bbufacardo\b", "Amlodipine", "5mg", "Tablet", "Oral", "Immediate Release"),
    # Omeprazole
    (r"\bomeprazole\b", "Omeprazole", "20mg", "Capsule", "Oral", "Delayed Release"),
    # Cetirizine
    (r"\bcetirizine\b", "Cetirizine", "10mg", "Tablet", "Oral", "Immediate Release"),
    (r"\blerzin\b", "Cetirizine", "10mg", "Tablet", "Oral", "Immediate Release"),
    # Piroxicam
    (r"\bpiroxicam\b|\bpirocam\b", "Piroxicam", "20mg", "Tablet", "Oral", "Immediate Release"),
    # Diclofenac Sodium
    (r"\bdiclofenac\s+sodium\b", "Diclofenac Sodium", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bvoltadex\b", "Diclofenac Sodium", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\brenadinac\b", "Diclofenac Sodium", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bmiracloven\b", "Diclofenac Sodium", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bflazen\b", "Diclofenac Sodium", "50mg", "Tablet", "Oral", "Immediate Release"),
    # Diclofenac Potassium
    (r"\bdiclofenac\s+potassium", "Diclofenac Potassium", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bcataflam\b", "Diclofenac Potassium", "50mg", "Tablet", "Oral", "Immediate Release"),
    # Ketoconazole
    (r"\bketoconazole\b", "Ketoconazole", "200mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bmycoral\b", "Ketoconazole", "200mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bzoralin\b", "Ketoconazole", "200mg", "Tablet", "Oral", "Immediate Release"),
    # Glibenclamide & Glimepiride
    (r"\bglibenclamide\b", "Glibenclamide", "5mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bglimepiride\b", "Glimepiride", "2mg", "Tablet", "Oral", "Immediate Release"),
    # Ibuprofen
    (r"\bibuprofen\b", "Ibuprofen", "400mg", "Tablet", "Oral", "Immediate Release"),
    # Methylprednisolone
    (r"\bmethylprednisolone\b", "Methylprednisolone", "4mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bcarmeson\b", "Methylprednisolone", "4mg", "Tablet", "Oral", "Immediate Release"),
    # Dexamethasone
    (r"\bdexa\s+0[,.]5\b|\blicodexon\b|\bkalmethasone\b", "Dexamethasone", "0.5mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bdexa\s+0[,.]75\b", "Dexamethasone", "0.75mg", "Tablet", "Oral", "Immediate Release"),
    # Ranitidine
    (r"\branitidin\b", "Ranitidine", "150mg", "Tablet", "Oral", "Immediate Release"),
    # Captopril & Candesartan
    (r"\bcaptopril\b", "Captopril", "25mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bcandesartan\b", "Candesartan", "8mg", "Tablet", "Oral", "Immediate Release"),
    # Ambroxol & Salbutamol
    (r"\bambroxol\b", "Ambroxol", "30mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bsalbutamol\b", "Salbutamol", "2mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bventolin\s+inhaler\b", "Salbutamol", "100mcg", "Inhaler", "Inhalation", "Immediate Release"),
    # Ciprofloxacin, Cefadroxil, Cefixime, Acyclovir
    (r"\bciprofloxacin\b", "Ciprofloxacin", "500mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bcefadroxil\b", "Cefadroxil", "500mg", "Capsule", "Oral", "Immediate Release"),
    (r"\bcefixime\b", "Cefixime", "100mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bacyclovir\s+cream\b", "Acyclovir", "5%", "Cream", "Topical", "Immediate Release"),
    (r"\bacyclovir\b", "Acyclovir", "400mg", "Tablet", "Oral", "Immediate Release"),
    # Topical / Other common
    (r"\bmiconazole\s+cream\b", "Miconazole", "2%", "Cream", "Topical", "Immediate Release"),
    (r"\bhydrocortison\b", "Hydrocortisone", "2.5%", "Cream", "Topical", "Immediate Release"),
    (r"\blopamid\b", "Loperamide", "2mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bdulcolax\b", "Bisacodyl", "5mg", "Tablet", "Oral", "Delayed Release"),
    (r"\bdramamine\b", "Dimenhydrinate", "50mg", "Tablet", "Oral", "Immediate Release"),
    (r"\batorvastatin\b", "Atorvastatin", "20mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bguaifenesin\b", "Guaifenesin", "100mg", "Tablet", "Oral", "Immediate Release"),
    (r"\bspironolactone\b", "Spironolactone", "25mg", "Tablet", "Oral", "Immediate Release"),
    (r"\balleron\b", "Chlorpheniramine Maleate", "4mg", "Tablet", "Oral", "Immediate Release"),
]


def extract_strength(name: str, default_strength: str) -> str:
    """Extract normalized strength (e.g. 500mg, 0.5mg, 2.5%) from DrugName."""
    normalized = name.replace(",", ".")
    match = re.search(r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|g|gr|ml|%)\b", normalized, re.IGNORECASE)
    if match:
        val, unit = match.group(1), match.group(2).lower()
        if unit == "gr":
            unit = "g"
        return f"{val}{unit}"
    # Handle trailing bare numbers like "Pirocam 20", "Flazen 50", "Bufamoxy 500"
    bare = re.search(r"\b(0\.\d+|5|10|20|25|50|100|150|200|300|400|500|650)\b", normalized)
    if bare and default_strength.endswith("mg"):
        return f"{bare.group(1)}mg"
    return default_strength


def normalize_dosage_form(name: str, unit: str, default_form: str) -> str:
    """Normalize Indonesian/English dosage forms."""
    low_name = name.lower()
    low_unit = unit.lower()
    if "inhaler" in low_name:
        return "Inhaler"
    if "cream" in low_name or "salep" in low_name or low_unit == "tube":
        return "Cream"
    if "syr" in low_name or low_unit == "fls":
        return "Syrup"
    if "kapsul" in low_name or "kaps" in low_name or "cap" in low_name or low_unit == "kapsul":
        return "Capsule"
    if "tab" in low_name or "kapl" in low_name or low_unit in ("tab", "kaplet"):
        return "Tablet"
    return default_form


def clean_brand_name(raw_name: str) -> str:
    """Clean whitespace and standardize casing for brand display."""
    cleaned = re.sub(r"\s+", " ", raw_name.strip())
    return cleaned


def match_drug_rule(raw_name: str) -> tuple[str, str, str, str, str] | None:
    """Match a DrugName against curated pharmaceutical rules."""
    low = raw_name.lower()
    for kw in NOISE_KEYWORDS:
        if kw in low:
            return None
    for pattern, ingredient, def_strength, def_form, route, release in CURATED_DRUG_RULES:
        if re.search(pattern, low):
            return ingredient, def_strength, def_form, route, release
    return None


def main(irpd_dir: Path) -> None:
    sales_csv = irpd_dir / "processed_dataset" / "sales_processed.csv"
    stock_csv = irpd_dir / "processed_dataset" / "stock_processed.csv"

    if not sales_csv.exists() or not stock_csv.exists():
        raise FileNotFoundError(f"Expected processed_dataset CSVs in {irpd_dir}")

    print("1. Reading sales_processed.csv for prices, manufacturers & frequencies...")
    sales_counts: Counter[str] = Counter()
    latest_sales: dict[str, dict[str, str]] = {}
    with sales_csv.open(encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            cat = row["Category"].strip()
            if cat in EXCLUDED_CATEGORIES:
                continue
            code = row["DrugCode"].strip()
            name = row["DrugName"].strip()
            if len(name) < 3:
                continue
            sales_counts[code] += 1
            latest_sales[code] = {
                "DrugName": name,
                "Category": cat,
                "Manufacturer": row["Manufacturer"].strip(),
                "Unit": row["Unit"].strip(),
                "UnitPrice": row["UnitPrice"].strip(),
                "Date": row["Date"].strip(),
                "Time": row["Time"].strip(),
            }

    print("2. Reading stock_processed.csv for latest RemainingStock...")
    latest_stock: dict[str, tuple[int, str]] = {}
    with stock_csv.open(encoding="utf-8", errors="replace") as f:
        for row in csv.DictReader(f):
            code = row["DrugCode"].strip()
            if code not in latest_sales:
                continue
            try:
                qty = max(0, int(float(row["RemainingStock"])))
            except ValueError:
                qty = 0
            ts = f"{row['Date'].strip()} {row['Time'].strip()}"
            latest_stock[code] = (qty, ts)

    print("3. Filtering and enriching matched pharmaceutical products...")
    medicines: list[dict[str, str | int]] = []
    seen_brand_keys: set[tuple[str, str, str]] = set()
    med_id = 1

    for code, _ in sales_counts.most_common():
        info = latest_sales[code]
        rule = match_drug_rule(info["DrugName"])
        if not rule:
            continue
        ingredient, def_strength, def_form, route, release = rule
        brand_name = clean_brand_name(info["DrugName"])
        strength = extract_strength(brand_name, def_strength)
        dosage_form = normalize_dosage_form(brand_name, info["Unit"], def_form)

        dedup_key = (brand_name.lower(), strength.lower(), dosage_form.lower())
        if dedup_key in seen_brand_keys:
            continue
        seen_brand_keys.add(dedup_key)

        manufacturer = info["Manufacturer"]
        if not manufacturer or manufacturer == "-":
            manufacturer = "Generic / Unspecified"

        stock_qty, last_updated = latest_stock.get(code, (0, f"{info['Date']} {info['Time']}"))
        try:
            price = round(float(info["UnitPrice"]), 2)
        except ValueError:
            price = 500.0

        medicines.append(
            {
                "medicine_id": med_id,
                "drug_code": code,
                "brand_name": brand_name,
                "generic_name": f"{ingredient} {strength} {dosage_form}",
                "active_ingredient": ingredient,
                "strength": strength,
                "dosage_form": dosage_form,
                "route": route,
                "release_type": release,
                "manufacturer": manufacturer,
                "category": info["Category"],
                "base_stock": stock_qty,
                "base_price": price,
                "last_updated": last_updated,
            }
        )
        med_id += 1
        if len(medicines) >= 120:
            break

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Write medicines_catalogue.csv
    cat_fields = [
        "medicine_id",
        "brand_name",
        "generic_name",
        "active_ingredient",
        "strength",
        "dosage_form",
        "route",
        "release_type",
        "manufacturer",
    ]
    with (DATA_DIR / "medicines_catalogue.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cat_fields)
        w.writeheader()
        for m in medicines:
            w.writerow({k: m[k] for k in cat_fields})

    # Write medicine_aliases.csv (generic aliases, Indonesian/English terms & common typos)
    aliases: list[dict[str, str | int]] = []
    for m in medicines:
        mid = m["medicine_id"]
        brand_low = str(m["brand_name"]).lower()
        ing_low = str(m["active_ingredient"]).lower()
        aliases.append({"medicine_id": mid, "alias_text": ing_low, "alias_type": "ingredient"})
        if "paracetamol" in ing_low:
            aliases.append({"medicine_id": mid, "alias_text": "pcm", "alias_type": "abbreviation"})
        if "amoxicillin" in ing_low:
            aliases.append({"medicine_id": mid, "alias_text": "amox", "alias_type": "abbreviation"})
        if "mefenamic acid" in ing_low:
            aliases.append({"medicine_id": mid, "alias_text": "asam mefenamat", "alias_type": "synonym"})
        if "tablet" in str(m["dosage_form"]).lower() and "tab" not in brand_low:
            aliases.append({"medicine_id": mid, "alias_text": f"{brand_low} tab", "alias_type": "form_variant"})

    with (DATA_DIR / "medicine_aliases.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["medicine_id", "alias_text", "alias_type"])
        w.writeheader()
        w.writerows(aliases)

    # Write pharmacies.csv (5 simulated participating pharmacies)
    pharmacies = [
        {
            "pharmacy_id": 1,
            "shop_name": "MediCare Central Pharmacy",
            "license_no": "PH-2026-001",
            "address": "12 MG Road, Shivamogga",
            "city": "Shivamogga",
            "phone": "+91-98450-11223",
        },
        {
            "pharmacy_id": 2,
            "shop_name": "JNNCE Campus Medicals",
            "license_no": "PH-2026-002",
            "address": "45 Navule Main Road, Shivamogga",
            "city": "Shivamogga",
            "phone": "+91-98450-22334",
        },
        {
            "pharmacy_id": 3,
            "shop_name": "Arogya Plus Chemist",
            "license_no": "PH-2026-003",
            "address": "88 Nehru Road, Shivamogga",
            "city": "Shivamogga",
            "phone": "+91-98450-33445",
        },
        {
            "pharmacy_id": 4,
            "shop_name": "City Health Pharmacy",
            "license_no": "PH-2026-004",
            "address": "19 Gandhi Bazaar, Shivamogga",
            "city": "Shivamogga",
            "phone": "+91-98450-44556",
        },
        {
            "pharmacy_id": 5,
            "shop_name": "Wellness Care Druggist",
            "license_no": "PH-2026-005",
            "address": "104 Vinoba Nagar, Shivamogga",
            "city": "Shivamogga",
            "phone": "+91-98450-55667",
        },
    ]
    with (DATA_DIR / "pharmacies.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["pharmacy_id", "shop_name", "license_no", "address", "city", "phone"])
        w.writeheader()
        w.writerows(pharmacies)

    # Write simulated_inventory.csv
    # Keep first few Patent brands out-of-stock across all shops so potential-match flow is demonstrable,
    # while ensuring their Generik 5-attribute equivalents are stocked!
    rng = random.Random(42)
    out_of_stock_brands = {"bufamoxy 500", "alofar 100mg", "voltadex 50mg"}
    inventory_rows: list[dict[str, str | int | float]] = []
    for m in medicines:
        mid = int(m["medicine_id"])
        brand_low = str(m["brand_name"]).lower()
        base_qty = int(m["base_stock"])
        base_price = float(m["base_price"])
        last_upd = str(m["last_updated"])

        for ph in pharmacies:
            pid = ph["pharmacy_id"]
            if brand_low in out_of_stock_brands:
                qty = 0
            elif pid == 1:
                qty = min(base_qty, 250)
            else:
                qty = 0 if rng.random() < 0.25 else rng.randint(10, 120)

            price = round(base_price * rng.uniform(0.95, 1.08), 2)
            inventory_rows.append(
                {
                    "pharmacy_id": pid,
                    "medicine_id": mid,
                    "stock_qty": qty,
                    "price": price,
                    "is_available": 1 if qty > 0 else 0,
                    "last_updated": last_upd,
                }
            )

    with (DATA_DIR / "simulated_inventory.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["pharmacy_id", "medicine_id", "stock_qty", "price", "is_available", "last_updated"],
        )
        w.writeheader()
        w.writerows(inventory_rows)

    # Write query_test_set.csv for Phase 10 evaluation
    test_queries: list[dict[str, str | int]] = []
    qid = 1
    by_brand = {str(m["brand_name"]).lower(): m for m in medicines}
    sample_cases = [
        ("Amoxicillin 500mg HJ", "exact_brand"),
        ("amoxicilin 500mg", "typo"),
        ("Bufamoxy 500", "exact_brand"),
        ("Alofar 100mg", "exact_brand"),
        ("alofar", "partial"),
        ("paracetmol 500", "typo"),
        ("Cataflam 50mg", "exact_brand"),
        ("cataflm 50", "typo"),
        ("Metformin 500mg HJ", "exact_brand"),
        ("metformn 500", "typo"),
        ("Simvastatin 10mg Dm", "exact_brand"),
        ("simvastin 10mg", "typo"),
        ("Omeprazole 20mg Novell", "exact_brand"),
        ("omeprazol 20", "typo"),
        ("Cetirizine 10mg Novel", "exact_brand"),
        ("cetirizin", "typo"),
        ("Ibuprofen 400mg Nova", "exact_brand"),
        ("ibuprofn 400", "typo"),
        ("Voltadex 50mg", "exact_brand"),
        ("Ventolin Inhaler", "exact_brand"),
    ]
    for qtext, qcat in sample_cases:
        # Find best matching expected_medicine_id
        expected_id = None
        qlow = qtext.lower()
        for bkey, med in by_brand.items():
            if qlow in bkey or bkey.split()[0][:5] in qlow:
                expected_id = med["medicine_id"]
                break
        if expected_id is not None:
            test_queries.append(
                {
                    "query_id": qid,
                    "query_text": qtext,
                    "query_category": qcat,
                    "expected_medicine_id": expected_id,
                }
            )
            qid += 1

    with (DATA_DIR / "query_test_set.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["query_id", "query_text", "query_category", "expected_medicine_id"])
        w.writeheader()
        w.writerows(test_queries)

    print(f"Done! Wrote {len(medicines)} medicines, {len(aliases)} aliases, {len(pharmacies)} pharmacies, {len(inventory_rows)} inventory rows, and {len(test_queries)} test queries to {DATA_DIR}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean IRPD dataset for MediFind Phase 2")
    parser.add_argument(
        "--irpd-dir",
        type=Path,
        default=Path(r"C:\Users\Admin\.gemini\antigravity\brain\913d7692-35d7-4217-97c0-152ae9d2b41a\scratch\irpd_raw"),
        help="Path to extracted IRPD dataset directory",
    )
    args = parser.parse_args()
    main(args.irpd_dir)

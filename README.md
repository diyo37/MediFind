# MEDIFIND: Smart Medicine Finder and Alternative Suggestion System

Web-based medicine availability and controlled potential-match discovery platform built with **Python 3.10+**, **Flask**, **RapidFuzz**, **Regular Expressions / optional spaCy**, **MySQL Community Server**, and **HTML / CSS / Bootstrap 5 / JavaScript**.

> **Information-Support Disclaimer:** MediFind is an information-support prototype, not a diagnostic, prescribing, or dispensing decision system. Automatic substitution is not supported; potential matches require verification by a qualified pharmacist or prescriber.

---

## Setup & Running Locally

1. **Activate the virtual environment**:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. **Configure MySQL credentials** in `.env` (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`).
3. **Seed the database** (creates `medifind_db` and populates 120 cleaned IRPD medicines, 229 aliases, 5 pharmacies, and 600 inventory rows):
   ```powershell
   python -m database.seed_data
   ```
4. **Run the Flask application**:
   ```powershell
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

---

## Demo Accounts (Seeded)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Customer** | `customer@medifind.local` | `customer123` |
| **Pharmacy 1** (`MediCare Central Pharmacy`) | `pharmacy1@medifind.local` | `pharmacy123` |
| **Pharmacies 2–5** | `pharmacy2@medifind.local` .. `pharmacy5@medifind.local` | `pharmacy123` |

---

## Evaluation & Automated Tests (Phase 10)

Run the full `pytest` suite:
```powershell
.\venv\Scripts\pytest.exe -v
```

- **Automated Test Suite**: `5 passed in 3.03s` (`tests/test_nlp_search.py`, `tests/test_inventory_flow.py`)
- **Prepared Query Test Set (`data/query_test_set.csv`, 20 queries)**:
  - **Top-1 Accuracy**: `19/20` (`95.0%`)
  - **Top-3 Recall**: `20/20` (`100.0%`)
  - **Average Query Latency**: `16.71 ms`
- **Safety Boundary Verification**: Confirmed that differing strengths (e.g., `500mg` vs `650mg`) and active ingredients (e.g., `Diclofenac Sodium` vs `Diclofenac Potassium`) are excluded from 5-attribute potential matches.
- **Inventory Reflection Verification**: Confirmed pharmacy stock/price updates via `/api/inventory/save` immediately reflect in `/api/medicine/<id>/availability`.

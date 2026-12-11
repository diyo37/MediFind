"""Idempotent database seeding script for MediFind (Phase 3)."""

from __future__ import annotations

import csv
from pathlib import Path

from werkzeug.security import generate_password_hash

from database.db import db_cursor, init_schema

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load_csv(filename: str) -> list[dict[str, str]]:
    with (DATA_DIR / filename).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def seed_all() -> None:
    """Create schema and populate users, pharmacies, medicines, aliases, and inventory."""
    print("1. Initializing MySQL schema (medifind_db)...")
    init_schema()

    pharmacies = _load_csv("pharmacies.csv")
    medicines = _load_csv("medicines_catalogue.csv")
    aliases = _load_csv("medicine_aliases.csv")
    inventory = _load_csv("simulated_inventory.csv")

    with db_cursor(dictionary=True, commit=True) as cur:
        print("2. Seeding demo customer & pharmacy user accounts...")
        cur.execute(
            """
            INSERT INTO users (full_name, email, password_hash, role)
            VALUES (%s, %s, %s, 'customer')
            ON DUPLICATE KEY UPDATE full_name = VALUES(full_name)
            """,
            ("Demo Customer", "customer@medifind.local", generate_password_hash("customer123")),
        )

        for ph in pharmacies:
            pid = int(ph["pharmacy_id"])
            email = f"pharmacy{pid}@medifind.local"
            cur.execute(
                """
                INSERT INTO users (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'pharmacy')
                ON DUPLICATE KEY UPDATE full_name = VALUES(full_name)
                """,
                (ph["shop_name"], email, generate_password_hash("pharmacy123")),
            )
            cur.execute("SELECT user_id FROM users WHERE email = %s", (email,))
            uid = cur.fetchone()["user_id"]

            cur.execute(
                """
                INSERT INTO pharmacies (pharmacy_id, user_id, shop_name, license_no, address, city, phone)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                    shop_name = VALUES(shop_name),
                    address = VALUES(address),
                    city = VALUES(city),
                    phone = VALUES(phone)
                """,
                (
                    pid,
                    uid,
                    ph["shop_name"],
                    ph["license_no"],
                    ph["address"],
                    ph["city"],
                    ph["phone"],
                ),
            )

        print(f"3. Seeding {len(medicines)} curated medicines...")
        cur.executemany(
            """
            INSERT INTO medicines (
                medicine_id, brand_name, generic_name, active_ingredient,
                strength, dosage_form, route, release_type, manufacturer
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                brand_name = VALUES(brand_name),
                generic_name = VALUES(generic_name),
                active_ingredient = VALUES(active_ingredient),
                strength = VALUES(strength),
                dosage_form = VALUES(dosage_form),
                route = VALUES(route),
                release_type = VALUES(release_type),
                manufacturer = VALUES(manufacturer)
            """,
            [
                (
                    int(m["medicine_id"]),
                    m["brand_name"],
                    m["generic_name"],
                    m["active_ingredient"],
                    m["strength"],
                    m["dosage_form"],
                    m["route"],
                    m["release_type"],
                    m["manufacturer"],
                )
                for m in medicines
            ],
        )

        print(f"4. Seeding {len(aliases)} medicine aliases...")
        cur.executemany(
            """
            INSERT IGNORE INTO medicine_aliases (medicine_id, alias_text, alias_type)
            VALUES (%s, %s, %s)
            """,
            [
                (int(a["medicine_id"]), a["alias_text"], a["alias_type"])
                for a in aliases
            ],
        )

        print(f"5. Seeding {len(inventory)} simulated pharmacy inventory rows...")
        cur.executemany(
            """
            INSERT INTO pharmacy_inventory (
                pharmacy_id, medicine_id, stock_qty, price, is_available, last_updated
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                stock_qty = VALUES(stock_qty),
                price = VALUES(price),
                is_available = VALUES(is_available),
                last_updated = VALUES(last_updated)
            """,
            [
                (
                    int(r["pharmacy_id"]),
                    int(r["medicine_id"]),
                    int(r["stock_qty"]),
                    float(r["price"]),
                    int(r["is_available"]),
                    r["last_updated"],
                )
                for r in inventory
            ],
        )

    print("Database seeding completed successfully!")


if __name__ == "__main__":
    seed_all()

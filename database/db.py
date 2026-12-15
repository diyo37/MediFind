"""MySQL connection and schema initialization helpers for MediFind."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import mysql.connector
from mysql.connector.connection import MySQLConnection

from config import Config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection(use_database: bool = True) -> MySQLConnection:
    """Create a MySQL connection using settings from Config."""
    params = {
        "host": Config.DB_HOST,
        "port": Config.DB_PORT,
        "user": Config.DB_USER,
        "password": Config.DB_PASSWORD,
        "charset": "utf8mb4",
        "connection_timeout": 3,
    }
    if use_database:
        params["database"] = Config.DB_NAME
    return mysql.connector.connect(**params)


@contextmanager
def db_cursor(
    dictionary: bool = True,
    commit: bool = False,
    use_database: bool = True,
) -> Iterator[mysql.connector.cursor.MySQLCursor]:
    """Context manager yielding a MySQL cursor and closing connection cleanly."""
    conn = get_connection(use_database=use_database)
    cursor = conn.cursor(dictionary=dictionary)
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def init_schema() -> None:
    """Execute database/schema.sql to create medifind_db and all tables."""
    sql_text = SCHEMA_PATH.read_text(encoding="utf-8")
    # Strip single-line SQL comments and split statements safely
    lines = [
        line for line in sql_text.splitlines()
        if not line.strip().startswith("--")
    ]
    statements = [
        stmt.strip()
        for stmt in "\n".join(lines).split(";")
        if stmt.strip()
    ]

    with db_cursor(dictionary=False, commit=True, use_database=False) as cur:
        for stmt in statements:
            cur.execute(stmt)

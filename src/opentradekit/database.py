"""Local SQLite persistence for desktop calculations and supplier quotes."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .suppliers import DecimalSupplierQuote


class LocalStore:
    """Small local-only database; no account or cloud service is required."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS calculations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    inputs_json TEXT NOT NULL,
                    total TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS supplier_quotes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    supplier TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    goods_cost TEXT NOT NULL,
                    freight TEXT NOT NULL,
                    insurance TEXT NOT NULL,
                    duty_rate TEXT NOT NULL,
                    other_fees TEXT NOT NULL
                )
            """)
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_supplier_quotes_name ON supplier_quotes(supplier)"
            )

    def save_calculation(self, *, currency: str, inputs: dict[str, str], total: str) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO calculations (created_at, currency, inputs_json, total)
                   VALUES (?, ?, ?, ?)""",
                (created_at, currency.upper(), json.dumps(inputs, sort_keys=True), total),
            )
            return int(cursor.lastrowid)

    def list_calculations(self, limit: int = 100) -> list[dict[str, str | int]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, created_at, currency, inputs_json, total "
                "FROM calculations ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_supplier_quotes(self, quotes: Iterable[DecimalSupplierQuote]) -> int:
        records = list(quotes)
        if not records:
            raise ValueError("at least one supplier quote is required")
        created_at = datetime.now(timezone.utc).isoformat()
        values = []
        for quote in records:
            values.append((
                created_at,
                quote.supplier.strip(),
                quote.currency.strip().upper(),
                str(quote.goods_cost),
                str(quote.freight),
                str(quote.insurance),
                str(quote.duty_rate),
                str(quote.other_fees),
            ))
        with self._connect() as connection:
            connection.executemany(
                """INSERT INTO supplier_quotes
                   (created_at, supplier, currency, goods_cost, freight,
                    insurance, duty_rate, other_fees)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
        return len(values)

    def list_supplier_quotes(self, limit: int = 500) -> list[dict[str, str | int]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT id, created_at, supplier, currency, goods_cost, freight,
                          insurance, duty_rate, other_fees
                   FROM supplier_quotes ORDER BY id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

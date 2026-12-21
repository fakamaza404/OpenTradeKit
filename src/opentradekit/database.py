"""Local SQLite persistence for desktop projects, calculations and supplier quotes."""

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
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS calculations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    inputs_json TEXT NOT NULL,
                    total TEXT NOT NULL,
                    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL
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
                    other_fees TEXT NOT NULL,
                    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL
                )
            """)
            # Upgrade databases created by earlier desktop alpha versions.
            for table in ("calculations", "supplier_quotes"):
                columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
                if "project_id" not in columns:
                    connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL"
                    )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_supplier_quotes_name ON supplier_quotes(supplier)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_calculations_project ON calculations(project_id)")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_supplier_quotes_project ON supplier_quotes(project_id)")

    def create_project(self, name: str, description: str = "") -> int:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("project name must be a non-empty string")
        if not isinstance(description, str):
            raise ValueError("project description must be a string")
        now = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    "INSERT INTO projects (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (name.strip(), description.strip(), now, now),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValueError("a project with this name already exists") from exc

    def list_projects(self) -> list[dict[str, str | int]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, name, description, created_at, updated_at FROM projects ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [dict(row) for row in rows]

    def rename_project(self, project_id: int, name: str, description: str = "") -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("project name must be a non-empty string")
        if not isinstance(description, str):
            raise ValueError("project description must be a string")
        now = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    "UPDATE projects SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                    (name.strip(), description.strip(), now, project_id),
                )
                if cursor.rowcount == 0:
                    raise ValueError("project was not found")
        except sqlite3.IntegrityError as exc:
            raise ValueError("a project with this name already exists") from exc

    def delete_project(self, project_id: int) -> None:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            if cursor.rowcount == 0:
                raise ValueError("project was not found")

    def _validate_project(self, connection: sqlite3.Connection, project_id: int | None) -> None:
        if project_id is not None and connection.execute(
            "SELECT 1 FROM projects WHERE id = ?", (project_id,)
        ).fetchone() is None:
            raise ValueError("project was not found")

    def save_calculation(
        self, *, currency: str, inputs: dict[str, str], total: str,
        project_id: int | None = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            self._validate_project(connection, project_id)
            cursor = connection.execute(
                """INSERT INTO calculations (created_at, currency, inputs_json, total, project_id)
                   VALUES (?, ?, ?, ?, ?)""",
                (created_at, currency.upper(), json.dumps(inputs, sort_keys=True), total, project_id),
            )
            return int(cursor.lastrowid)

    def list_calculations(
        self, limit: int = 100, *, project_id: int | None = None,
    ) -> list[dict[str, str | int | None]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._connect() as connection:
            if project_id is None:
                rows = connection.execute(
                    "SELECT id, created_at, currency, inputs_json, total, project_id FROM calculations ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT id, created_at, currency, inputs_json, total, project_id FROM calculations WHERE project_id = ? ORDER BY id DESC LIMIT ?",
                    (project_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def save_supplier_quotes(
        self, quotes: Iterable[DecimalSupplierQuote], *, project_id: int | None = None,
    ) -> int:
        records = list(quotes)
        if not records:
            raise ValueError("at least one supplier quote is required")
        created_at = datetime.now(timezone.utc).isoformat()
        values = []
        for quote in records:
            values.append((
                created_at, quote.supplier.strip(), quote.currency.strip().upper(),
                str(quote.goods_cost), str(quote.freight), str(quote.insurance),
                str(quote.duty_rate), str(quote.other_fees), project_id,
            ))
        with self._connect() as connection:
            self._validate_project(connection, project_id)
            connection.executemany(
                """INSERT INTO supplier_quotes
                   (created_at, supplier, currency, goods_cost, freight, insurance,
                    duty_rate, other_fees, project_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                values,
            )
        return len(values)

    def list_supplier_quotes(
        self, limit: int = 500, *, project_id: int | None = None,
    ) -> list[dict[str, str | int | None]]:
        if limit < 1:
            raise ValueError("limit must be positive")
        with self._connect() as connection:
            if project_id is None:
                rows = connection.execute(
                    """SELECT id, created_at, supplier, currency, goods_cost, freight,
                              insurance, duty_rate, other_fees, project_id
                       FROM supplier_quotes ORDER BY id DESC LIMIT ?""", (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """SELECT id, created_at, supplier, currency, goods_cost, freight,
                              insurance, duty_rate, other_fees, project_id
                       FROM supplier_quotes WHERE project_id = ? ORDER BY id DESC LIMIT ?""",
                    (project_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]

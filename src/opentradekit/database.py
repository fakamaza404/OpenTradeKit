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

    def update_calculation(
        self, calculation_id: int, *, currency: str, inputs: dict[str, str],
        total: str, project_id: int | None = None,
    ) -> None:
        """Update an existing calculation without changing its original date."""
        if not isinstance(currency, str) or len(currency.strip()) != 3 or not currency.strip().isascii() or not currency.strip().isalpha():
            raise ValueError("currency must be a three-letter code")
        if not isinstance(inputs, dict) or any(not isinstance(key, str) or not isinstance(value, str) for key, value in inputs.items()):
            raise ValueError("calculation inputs must be a string dictionary")
        if not isinstance(total, str) or not total.strip():
            raise ValueError("calculation total must be a non-empty string")
        with self._connect() as connection:
            self._validate_project(connection, project_id)
            cursor = connection.execute(
                """UPDATE calculations
                   SET currency = ?, inputs_json = ?, total = ?, project_id = ?
                   WHERE id = ?""",
                (currency.strip().upper(), json.dumps(inputs, sort_keys=True), total, project_id, calculation_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("calculation was not found")

    def delete_calculation(self, calculation_id: int) -> None:
        """Delete one saved calculation by its database ID."""
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM calculations WHERE id = ?", (calculation_id,)
            )
            if cursor.rowcount == 0:
                raise ValueError("calculation was not found")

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

    def update_supplier_quote(
        self, quote_id: int, *, supplier: str, currency: str, goods_cost: str,
        freight: str, insurance: str, duty_rate: str, other_fees: str,
    ) -> None:
        """Update one saved supplier offer while preserving its original date and project."""
        if not isinstance(supplier, str) or not supplier.strip():
            raise ValueError("supplier name is required")
        if not isinstance(currency, str) or len(currency.strip()) != 3 or not currency.strip().isascii() or not currency.strip().isalpha():
            raise ValueError("currency must be a three-letter code")
        values = (goods_cost, freight, insurance, duty_rate, other_fees)
        try:
            from decimal import Decimal, InvalidOperation
            parsed = [Decimal(str(value)) for value in values]
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("quote amounts must be valid numbers") from exc
        if any(not value.is_finite() or value < 0 for value in parsed):
            raise ValueError("quote amounts must be finite and non-negative")
        with self._connect() as connection:
            cursor = connection.execute(
                """UPDATE supplier_quotes
                   SET supplier = ?, currency = ?, goods_cost = ?, freight = ?,
                       insurance = ?, duty_rate = ?, other_fees = ?
                   WHERE id = ?""",
                (supplier.strip(), currency.strip().upper(), *(str(value) for value in parsed), quote_id),
            )
            if cursor.rowcount == 0:
                raise ValueError("supplier quote was not found")

    def delete_supplier_quote(self, quote_id: int) -> None:
        """Delete one saved supplier offer by its database ID."""
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM supplier_quotes WHERE id = ?", (quote_id,)
            )
            if cursor.rowcount == 0:
                raise ValueError("supplier quote was not found")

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


    @staticmethod
    def _validate_database(path: Path) -> None:
        """Reject files that are not intact OpenTradeKit databases."""
        try:
            with sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True) as connection:
                integrity = connection.execute("PRAGMA integrity_check").fetchone()
                if integrity is None or integrity[0] != "ok":
                    raise ValueError("database integrity check failed")
                foreign_key_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
                if foreign_key_errors:
                    raise ValueError("database contains broken project references")
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                required = {"projects", "calculations", "supplier_quotes"}
                if not required.issubset(tables):
                    raise ValueError("file is missing required OpenTradeKit tables")
                expected = {
                    "projects": {"id", "name", "description", "created_at", "updated_at"},
                    "calculations": {"id", "created_at", "currency", "inputs_json", "total", "project_id"},
                    "supplier_quotes": {"id", "created_at", "supplier", "currency", "goods_cost",
                                        "freight", "insurance", "duty_rate", "other_fees", "project_id"},
                }
                for table, columns in expected.items():
                    actual = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
                    if not columns.issubset(actual):
                        raise ValueError(f"table {table} has an unsupported schema")
        except sqlite3.DatabaseError as exc:
            raise ValueError("file is not a valid SQLite database") from exc

    def backup_to(self, destination: str | Path) -> Path:
        """Create a consistent SQLite backup at destination."""
        target = Path(destination).expanduser().resolve()
        source = self.database_path.resolve()
        if target == source:
            raise ValueError("backup destination cannot be the active database")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(f"backup file already exists: {target}")
        try:
            with self._connect() as source_connection:
                with sqlite3.connect(target) as target_connection:
                    source_connection.backup(target_connection)
            self._validate_database(target)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target

    def restore_from(self, backup: str | Path) -> None:
        """Replace the active database only after validating a backup copy."""
        source = Path(backup).expanduser().resolve()
        target = self.database_path.resolve()
        if source == target:
            raise ValueError("select a backup file, not the active database")
        if not source.is_file():
            raise FileNotFoundError(source)
        self._validate_database(source)
        temporary = target.with_name(target.name + ".restore.tmp")
        temporary.unlink(missing_ok=True)
        try:
            with sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True) as source_connection:
                with sqlite3.connect(temporary) as temporary_connection:
                    source_connection.backup(temporary_connection)
            self._validate_database(temporary)
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)

    def export_project(self, project_id: int, destination: str | Path) -> Path:
        """Export one project and its related records as portable JSON."""
        target = Path(destination).expanduser().resolve()
        with self._connect() as connection:
            project = connection.execute(
                "SELECT name, description, created_at, updated_at FROM projects WHERE id = ?",
                (project_id,),
            ).fetchone()
            if project is None:
                raise ValueError("project was not found")
            calculations = connection.execute(
                """SELECT created_at, currency, inputs_json, total
                   FROM calculations WHERE project_id = ? ORDER BY id""",
                (project_id,),
            ).fetchall()
            quotes = connection.execute(
                """SELECT created_at, supplier, currency, goods_cost, freight, insurance,
                          duty_rate, other_fees
                   FROM supplier_quotes WHERE project_id = ? ORDER BY id""",
                (project_id,),
            ).fetchall()
        payload = {
            "format": "opentradekit-project",
            "format_version": 1,
            "project": dict(project),
            "calculations": [dict(row) for row in calculations],
            "supplier_quotes": [dict(row) for row in quotes],
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise FileExistsError(f"export file already exists: {target}")
        temporary = target.with_name(target.name + ".tmp")
        try:
            temporary.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        return target

    def import_project(self, source: str | Path) -> int:
        """Import a portable project JSON file in one database transaction."""
        path = Path(source).expanduser().resolve()
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("file is not a readable OpenTradeKit project export") from exc
        if not isinstance(payload, dict) or payload.get("format") != "opentradekit-project" or payload.get("format_version") != 1:
            raise ValueError("unsupported project export format or version")
        project = payload.get("project")
        calculations = payload.get("calculations")
        quotes = payload.get("supplier_quotes")
        if not isinstance(project, dict) or not isinstance(calculations, list) or not isinstance(quotes, list):
            raise ValueError("project export is missing required data")
        project_fields = ("name", "description", "created_at", "updated_at")
        if any(not isinstance(project.get(key), str) for key in project_fields) or not project["name"].strip():
            raise ValueError("project details are invalid")
        calculation_fields = ("created_at", "currency", "inputs_json", "total")
        quote_fields = ("created_at", "supplier", "currency", "goods_cost", "freight",
                        "insurance", "duty_rate", "other_fees")
        for row in calculations:
            if not isinstance(row, dict) or any(not isinstance(row.get(key), str) for key in calculation_fields):
                raise ValueError("a calculation record is invalid")
            try:
                parsed_inputs = json.loads(row["inputs_json"])
            except json.JSONDecodeError as exc:
                raise ValueError("a calculation contains invalid input data") from exc
            if not isinstance(parsed_inputs, dict):
                raise ValueError("calculation inputs must be a JSON object")
        for row in quotes:
            if not isinstance(row, dict) or any(not isinstance(row.get(key), str) for key in quote_fields):
                raise ValueError("a supplier quote record is invalid")

        try:
            with self._connect() as connection:
                cursor = connection.execute(
                    """INSERT INTO projects (name, description, created_at, updated_at)
                       VALUES (?, ?, ?, ?)""",
                    tuple(project[key] for key in project_fields),
                )
                new_project_id = int(cursor.lastrowid)
                connection.executemany(
                    """INSERT INTO calculations (created_at, currency, inputs_json, total, project_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    [tuple(row[key] for key in calculation_fields) + (new_project_id,) for row in calculations],
                )
                connection.executemany(
                    """INSERT INTO supplier_quotes
                       (created_at, supplier, currency, goods_cost, freight, insurance,
                        duty_rate, other_fees, project_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    [tuple(row[key] for key in quote_fields) + (new_project_id,) for row in quotes],
                )
                return new_project_id
        except sqlite3.IntegrityError as exc:
            raise ValueError("a project with this name already exists, or the export contains invalid records") from exc


from __future__ import annotations

import pytest

from opentradekit.database import LocalStore
from opentradekit.suppliers import DecimalSupplierQuote
from opentradekit.suppliers import DecimalSupplierQuote


def test_backup_and_restore_round_trip(tmp_path):
    database = tmp_path / "opentradekit.sqlite3"
    store = LocalStore(database)
    project_id = store.create_project("Shipment A", "Initial project")
    store.save_calculation(
        currency="USD",
        inputs={"goods_cost": "1000"},
        total="1050",
        project_id=project_id,
    )
    store.save_supplier_quotes(
        [DecimalSupplierQuote("Supplier A", "USD", "1000", freight="50")],
        project_id=project_id,
    )

    backup = store.backup_to(tmp_path / "backup.sqlite3")
    store.create_project("Temporary project")
    assert len(store.list_projects()) == 2

    store.restore_from(backup)

    projects = store.list_projects()
    assert [project["name"] for project in projects] == ["Shipment A"]
    calculations = store.list_calculations()
    assert len(calculations) == 1
    assert calculations[0]["total"] == "1050"
    assert calculations[0]["project_id"] == project_id
    quotes = store.list_supplier_quotes()
    assert len(quotes) == 1
    assert quotes[0]["supplier"] == "Supplier A"
    assert quotes[0]["project_id"] == project_id


def test_restore_rejects_invalid_file_without_changing_database(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    store.create_project("Keep me")
    invalid_backup = tmp_path / "invalid.sqlite3"
    invalid_backup.write_text("not a database", encoding="utf-8")

    with pytest.raises(ValueError):
        store.restore_from(invalid_backup)

    assert [project["name"] for project in store.list_projects()] == ["Keep me"]


def test_backup_does_not_overwrite_existing_file(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    destination = tmp_path / "existing.sqlite3"
    destination.write_text("keep", encoding="utf-8")

    with pytest.raises(FileExistsError):
        store.backup_to(destination)

    assert destination.read_text(encoding="utf-8") == "keep"

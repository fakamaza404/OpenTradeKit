from __future__ import annotations

import pytest

from opentradekit.database import LocalStore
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



def test_project_json_export_import_round_trip(tmp_path):
    original = LocalStore(tmp_path / "original.sqlite3")
    project_id = original.create_project("Export me", "Portable project")
    original.save_calculation(
        currency="EUR", inputs={"goods_cost": "500"}, total="525", project_id=project_id
    )
    original.save_supplier_quotes(
        [DecimalSupplierQuote("Supplier B", "EUR", "500", freight="25")],
        project_id=project_id,
    )
    export_file = original.export_project(project_id, tmp_path / "project.json")

    destination = LocalStore(tmp_path / "destination.sqlite3")
    imported_id = destination.import_project(export_file)

    imported_project = destination.list_projects()[0]
    assert imported_project["id"] == imported_id
    assert imported_project["name"] == "Export me"
    assert imported_project["description"] == "Portable project"
    assert destination.list_calculations(project_id=imported_id)[0]["total"] == "525"
    assert destination.list_supplier_quotes(project_id=imported_id)[0]["supplier"] == "Supplier B"


def test_project_import_is_atomic_when_name_already_exists(tmp_path):
    source = LocalStore(tmp_path / "source.sqlite3")
    project_id = source.create_project("Duplicate")
    export_file = source.export_project(project_id, tmp_path / "duplicate.json")

    destination = LocalStore(tmp_path / "destination.sqlite3")
    destination.create_project("Duplicate")

    with pytest.raises(ValueError, match="already exists"):
        destination.import_project(export_file)

    assert [project["name"] for project in destination.list_projects()] == ["Duplicate"]
    assert destination.list_calculations() == []
    assert destination.list_supplier_quotes() == []


def test_project_import_rejects_unsupported_format(tmp_path):
    store = LocalStore(tmp_path / "database.sqlite3")
    bad_file = tmp_path / "bad.json"
    bad_file.write_text('{"format":"other","format_version":1}', encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported"):
        store.import_project(bad_file)

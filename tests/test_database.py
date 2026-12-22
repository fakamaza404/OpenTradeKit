from decimal import Decimal

import pytest

from opentradekit.database import LocalStore
from opentradekit.suppliers import DecimalSupplierQuote


def test_calculation_history_round_trip(tmp_path):
    store = LocalStore(tmp_path / "data" / "opentradekit.sqlite3")
    record_id = store.save_calculation(
        currency="usd",
        inputs={"goods_cost": "100.25", "duty_rate": "0.05"},
        total="105.2625",
    )
    records = store.list_calculations()
    assert records[0]["id"] == record_id
    assert records[0]["currency"] == "USD"
    assert records[0]["total"] == "105.2625"


def test_supplier_quotes_round_trip(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    quote = DecimalSupplierQuote(
        "Supplier A", "usd", Decimal("100.10"), freight="12.25",
        duty_rate="0.05",
    )
    assert store.save_supplier_quotes([quote]) == 1
    rows = store.list_supplier_quotes()
    assert rows[0]["supplier"] == "Supplier A"
    assert rows[0]["currency"] == "USD"
    assert rows[0]["goods_cost"] == "100.10"


def test_empty_supplier_batch_is_rejected(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    try:
        store.save_supplier_quotes([])
    except ValueError as exc:
        assert "at least one" in str(exc)
    else:
        raise AssertionError("empty quote batches must be rejected")


def test_project_crud_and_linked_calculation(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    project_id = store.create_project("Import from China", "Machinery shipment")
    assert store.list_projects()[0]["name"] == "Import from China"
    calculation_id = store.save_calculation(
        currency="USD", inputs={"goods_cost": "100"}, total="100",
        project_id=project_id,
    )
    assert store.list_calculations(project_id=project_id)[0]["id"] == calculation_id
    store.rename_project(project_id, "China machinery", "Updated description")
    assert store.list_projects()[0]["name"] == "China machinery"
    store.delete_project(project_id)
    assert store.list_calculations()[0]["project_id"] is None


def test_project_linked_supplier_quotes_and_invalid_project(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    project_id = store.create_project("Textile import")
    quote = DecimalSupplierQuote("Supplier B", "USD", Decimal("250"))
    assert store.save_supplier_quotes([quote], project_id=project_id) == 1
    assert store.list_supplier_quotes(project_id=project_id)[0]["supplier"] == "Supplier B"
    try:
        store.save_calculation(currency="USD", inputs={}, total="0", project_id=999)
    except ValueError as exc:
        assert "not found" in str(exc)
    else:
        raise AssertionError("unknown project IDs must be rejected")


def test_duplicate_project_names_are_rejected_case_insensitively(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    store.create_project("Import A")
    try:
        store.create_project("import a")
    except ValueError as exc:
        assert "already exists" in str(exc)
    else:
        raise AssertionError("duplicate project names must be rejected")


def test_update_calculation_changes_values_and_keeps_original_date(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    original_project = store.create_project("Original")
    replacement_project = store.create_project("Replacement")
    calculation_id = store.save_calculation(
        currency="USD", inputs={"goods_cost": "100"}, total="110",
        project_id=original_project,
    )
    original = store.list_calculations()[0]

    store.update_calculation(
        calculation_id, currency="eur",
        inputs={"goods_cost": "200", "freight": "15"}, total="215",
        project_id=replacement_project,
    )

    updated = store.list_calculations()[0]
    assert updated["id"] == calculation_id
    assert updated["created_at"] == original["created_at"]
    assert updated["currency"] == "EUR"
    assert updated["total"] == "215"
    assert updated["project_id"] == replacement_project
    assert updated["inputs_json"] == '{"freight": "15", "goods_cost": "200"}'
    assert len(store.list_calculations()) == 1


def test_update_calculation_rejects_missing_record_and_invalid_project(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    calculation_id = store.save_calculation(
        currency="USD", inputs={"goods_cost": "100"}, total="100"
    )
    with pytest.raises(ValueError, match="project was not found"):
        store.update_calculation(
            calculation_id, currency="USD", inputs={}, total="0", project_id=999
        )
    with pytest.raises(ValueError, match="calculation was not found"):
        store.update_calculation(999, currency="USD", inputs={}, total="0")
    assert store.list_calculations()[0]["total"] == "100"


def test_delete_calculation_removes_only_selected_record(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")
    first_id = store.save_calculation(
        currency="USD", inputs={"goods_cost": "100"}, total="100"
    )
    second_id = store.save_calculation(
        currency="EUR", inputs={"goods_cost": "200"}, total="200"
    )
    store.save_supplier_quotes([
        DecimalSupplierQuote("Supplier A", "USD", "100")
    ])

    store.delete_calculation(first_id)

    records = store.list_calculations()
    assert [record["id"] for record in records] == [second_id]
    assert len(store.list_supplier_quotes()) == 1


def test_delete_calculation_rejects_missing_record(tmp_path):
    store = LocalStore(tmp_path / "opentradekit.sqlite3")

    with pytest.raises(ValueError, match="calculation was not found"):
        store.delete_calculation(999)

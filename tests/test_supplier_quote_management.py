from decimal import Decimal

import pytest

from opentradekit import DecimalSupplierQuote
from opentradekit.database import LocalStore


def test_update_supplier_quote_preserves_date_and_project(tmp_path):
    store = LocalStore(tmp_path / "store.sqlite3")
    project_id = store.create_project("Steel import")
    store.save_supplier_quotes([
        DecimalSupplierQuote("Supplier A", "USD", "100", "20", "5", "0.1", "3")
    ], project_id=project_id)
    original = store.list_supplier_quotes()[0]

    store.update_supplier_quote(
        original["id"], supplier="Supplier B", currency="eur",
        goods_cost="200", freight="30", insurance="6",
        duty_rate="0.05", other_fees="4",
    )

    updated = store.list_supplier_quotes()[0]
    assert updated["supplier"] == "Supplier B"
    assert updated["currency"] == "EUR"
    assert updated["goods_cost"] == "200"
    assert updated["freight"] == "30"
    assert updated["insurance"] == "6"
    assert updated["duty_rate"] == "0.05"
    assert updated["other_fees"] == "4"
    assert updated["created_at"] == original["created_at"]
    assert updated["project_id"] == project_id
    assert len(store.list_supplier_quotes()) == 1


def test_update_supplier_quote_rejects_invalid_values_without_mutation(tmp_path):
    store = LocalStore(tmp_path / "store.sqlite3")
    store.save_supplier_quotes([DecimalSupplierQuote("Supplier A", "USD", "100")])
    original = store.list_supplier_quotes()[0]

    with pytest.raises(ValueError, match="non-negative"):
        store.update_supplier_quote(
            original["id"], supplier="Supplier B", currency="USD",
            goods_cost="-1", freight="0", insurance="0",
            duty_rate="0", other_fees="0",
        )
    with pytest.raises(ValueError, match="three-letter"):
        store.update_supplier_quote(
            original["id"], supplier="Supplier B", currency="US",
            goods_cost="1", freight="0", insurance="0",
            duty_rate="0", other_fees="0",
        )
    assert store.list_supplier_quotes()[0]["supplier"] == "Supplier A"


def test_delete_supplier_quote_only_removes_selected_offer(tmp_path):
    store = LocalStore(tmp_path / "store.sqlite3")
    store.save_supplier_quotes([
        DecimalSupplierQuote("Supplier A", "USD", Decimal("100")),
        DecimalSupplierQuote("Supplier B", "EUR", Decimal("200")),
    ])
    ids = [row["id"] for row in store.list_supplier_quotes()]
    store.delete_supplier_quote(ids[0])
    assert [row["id"] for row in store.list_supplier_quotes()] == [ids[1]]


def test_delete_supplier_quote_rejects_missing_id(tmp_path):
    store = LocalStore(tmp_path / "store.sqlite3")
    with pytest.raises(ValueError, match="supplier quote was not found"):
        store.delete_supplier_quote(999)


import pytest

from opentradekit import SupplierQuote, compare_suppliers


def test_suppliers_are_sorted_by_landed_cost():
    quotes = [
        SupplierQuote("Supplier A", "USD", 1000, freight=200),
        SupplierQuote("Supplier B", "USD", 900, freight=50),
        SupplierQuote("Supplier C", "USD", 1100),
    ]

    result = compare_suppliers(quotes)

    assert [item.supplier for item in result] == [
        "Supplier B",
        "Supplier C",
        "Supplier A",
    ]


def test_different_currencies_are_rejected():
    quotes = [
        SupplierQuote("Supplier A", "USD", 1000),
        SupplierQuote("Supplier B", "EUR", 900),
    ]

    with pytest.raises(ValueError):
        compare_suppliers(quotes)


def test_duplicate_supplier_names_are_rejected():
    quotes = [
        SupplierQuote("Supplier A", "USD", 1000),
        SupplierQuote("supplier a", "USD", 900),
    ]

    with pytest.raises(ValueError):
        compare_suppliers(quotes)


def test_empty_quote_list_is_rejected():
    with pytest.raises(ValueError):
        compare_suppliers([])


def test_invalid_item_is_rejected():
    with pytest.raises(ValueError):
        compare_suppliers(["not a supplier quote"])


def test_empty_supplier_name_is_rejected():
    quotes = [
        SupplierQuote(" ", "USD", 1000),
    ]

    with pytest.raises(ValueError):
        compare_suppliers(quotes)


def test_empty_currency_is_rejected():
    quotes = [
        SupplierQuote("Supplier A", " ", 1000),
    ]

    with pytest.raises(ValueError):
        compare_suppliers(quotes)


def test_negative_goods_cost_is_rejected():
    quotes = [
        SupplierQuote("Supplier A", "USD", -100),
    ]

    with pytest.raises(ValueError):
        compare_suppliers(quotes)

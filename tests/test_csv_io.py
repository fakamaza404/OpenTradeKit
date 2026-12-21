import csv

import pytest

from opentradekit import (
    SupplierQuote,
    compare_suppliers,
    load_supplier_quotes_csv,
    save_supplier_comparisons_csv,
)


def test_load_supplier_quotes_csv(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost,freight,insurance,duty_rate,other_fees\n"
        "Supplier A,USD,1000,100,20,0.05,30\n",
        encoding="utf-8",
    )

    quotes = load_supplier_quotes_csv(file_path)

    assert len(quotes) == 1
    assert quotes[0] == SupplierQuote(
        "Supplier A", "USD", 1000, 100, 20, 0.05, 30
    )


def test_optional_columns_use_defaults(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,USD,1000\n",
        encoding="utf-8",
    )

    quotes = load_supplier_quotes_csv(file_path)

    assert quotes[0].freight == 0
    assert quotes[0].insurance == 0
    assert quotes[0].duty_rate == 0
    assert quotes[0].other_fees == 0


def test_missing_required_column_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency\nSupplier A,USD\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Missing required"):
        load_supplier_quotes_csv(file_path)


def test_invalid_numeric_value_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,USD,not-a-number\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)


def test_empty_csv_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text("", encoding="utf-8")

    with pytest.raises(ValueError):
        load_supplier_quotes_csv(file_path)


def test_save_supplier_comparisons_csv(tmp_path):
    file_path = tmp_path / "results.csv"

    quotes = [
        SupplierQuote("Supplier A", "USD", 1000, freight=100),
        SupplierQuote("Supplier B", "USD", 900, freight=50),
    ]

    results = compare_suppliers(quotes)
    save_supplier_comparisons_csv(results, file_path)

    with file_path.open(encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    assert len(rows) == 2
    assert rows[0]["supplier"] == "Supplier B"
    assert float(rows[0]["landed_cost"]) == 950


def test_blank_supplier_name_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        ",USD,1000\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)


def test_blank_currency_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,,1000\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)


def test_blank_goods_cost_is_rejected(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,USD,\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)


def test_headers_with_surrounding_whitespace_are_accepted(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        " supplier , currency , goods_cost \n"
        "Supplier A,USD,1000\n",
        encoding="utf-8",
    )

    quotes = load_supplier_quotes_csv(file_path)

    assert quotes[0].supplier == "Supplier A"
    assert quotes[0].goods_cost == 1000


def test_row_with_extra_values_is_rejected_with_row_number(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,USD,1000,unexpected\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)


def test_row_with_missing_values_is_rejected_with_row_number(tmp_path):
    file_path = tmp_path / "suppliers.csv"
    file_path.write_text(
        "supplier,currency,goods_cost\n"
        "Supplier A,USD\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(file_path)

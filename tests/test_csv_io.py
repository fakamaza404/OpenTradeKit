import csv

import pytest

from opentradekit import (
    SupplierQuote,
    compare_suppliers,
    load_supplier_quotes_csv,
    load_quote_conversions_csv,
    save_supplier_comparisons_csv,
    ExchangeRate,
    convert_supplier_quote_with_rate,
    save_quote_conversions_csv,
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



def test_save_quote_conversions_csv_preserves_rate_provenance(tmp_path):
    from datetime import date, datetime, timezone

    quote = SupplierQuote(
        "Supplier A", "USD", 1000, freight=100, insurance=10,
        duty_rate=0.05, other_fees=20,
    )
    rate = ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
        source="Frankfurter",
    )
    record = convert_supplier_quote_with_rate(quote, exchange_rate=rate)
    file_path = tmp_path / "conversions.csv"

    save_quote_conversions_csv([record], file_path)

    with file_path.open(encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))

    assert len(rows) == 1
    row = rows[0]
    assert row["supplier"] == "Supplier A"
    assert row["source_currency"] == "USD"
    assert row["target_currency"] == "CNY"
    assert float(row["original_goods_cost"]) == 1000
    assert float(row["converted_goods_cost"]) == 7100
    assert float(row["exchange_rate"]) == 7.1
    assert row["rate_date"] == "2026-12-18"
    assert row["rate_fetched_at"] == "2026-12-21T08:30:00+00:00"
    assert row["rate_source"] == "Frankfurter"


def test_save_quote_conversions_csv_rejects_invalid_items(tmp_path):
    file_path = tmp_path / "conversions.csv"

    with pytest.raises(ValueError, match="SupplierQuoteConversion"):
        save_quote_conversions_csv([object()], file_path)



def test_load_quote_conversions_csv_round_trip(tmp_path):
    from datetime import date, datetime, timezone

    quote = SupplierQuote(
        "Supplier A", "USD", 1000, freight=100, insurance=10,
        duty_rate=0.05, other_fees=20,
    )
    rate = ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
        source="Frankfurter",
    )
    original_record = convert_supplier_quote_with_rate(
        quote, exchange_rate=rate
    )
    file_path = tmp_path / "conversions.csv"

    save_quote_conversions_csv([original_record], file_path)
    loaded = load_quote_conversions_csv(file_path)

    assert len(loaded) == 1
    assert loaded[0].original_quote == quote
    assert loaded[0].converted_quote == original_record.converted_quote
    assert loaded[0].exchange_rate == rate


def test_load_quote_conversions_csv_rejects_tampered_amount(tmp_path):
    from datetime import date, datetime, timezone

    quote = SupplierQuote("Supplier A", "USD", 1000)
    rate = ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        source="Frankfurter",
    )
    record = convert_supplier_quote_with_rate(quote, exchange_rate=rate)
    file_path = tmp_path / "conversions.csv"
    save_quote_conversions_csv([record], file_path)

    content = file_path.read_text(encoding="utf-8")
    file_path.write_text(
        content.replace("7100.0", "7101.0"), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="converted_goods_cost"):
        load_quote_conversions_csv(file_path)


def test_load_quote_conversions_csv_rejects_timezone_naive_timestamp(tmp_path):
    from datetime import date, datetime, timezone

    quote = SupplierQuote("Supplier A", "USD", 1000)
    rate = ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        source="Frankfurter",
    )
    file_path = tmp_path / "conversions.csv"
    save_quote_conversions_csv(
        [convert_supplier_quote_with_rate(quote, exchange_rate=rate)],
        file_path,
    )
    content = file_path.read_text(encoding="utf-8")
    file_path.write_text(
        content.replace("2026-12-21T00:00:00+00:00", "2026-12-21T00:00:00"),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="timezone"):
        load_quote_conversions_csv(file_path)



@pytest.mark.parametrize("amount", ["nan", "inf", "-1"])
def test_load_supplier_quotes_csv_rejects_non_finite_or_negative_amounts(tmp_path, amount):
    path = tmp_path / "invalid_amount.csv"
    path.write_text(
        "supplier,currency,goods_cost\\n"
        f"Supplier A,USD,{amount}\\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="row 2"):
        load_supplier_quotes_csv(path)


def test_save_quote_conversions_csv_rejects_tampered_conversion(tmp_path):
    from dataclasses import replace
    from datetime import date, datetime, timezone

    quote = SupplierQuote("Supplier A", "USD", 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.1, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "Test provider",
    )
    record = convert_supplier_quote_with_rate(quote, exchange_rate=rate)
    tampered_quote = replace(record.converted_quote, goods_cost=999)
    tampered_record = replace(record, converted_quote=tampered_quote)

    with pytest.raises(ValueError, match="does not match"):
        save_quote_conversions_csv([tampered_record], tmp_path / "tampered.csv")

from decimal import Decimal
import json

import pytest

from opentradekit import (
    DecimalSupplierQuote,
    SupplierQuote,
    compare_suppliers_decimal,
    export_supplier_quotes_json,
    load_supplier_quotes_json,
)


def test_float_supplier_quotes_json_round_trip(tmp_path):
    quotes = [
        SupplierQuote("Supplier A", "usd", 1000.25, freight=20.5, duty_rate=0.05),
        SupplierQuote("Поставщик Б", "EUR", 900, insurance=12.75),
    ]
    path = tmp_path / "quotes.json"

    export_supplier_quotes_json(quotes, path)
    restored = load_supplier_quotes_json(path)

    assert restored == [
        SupplierQuote("Supplier A", "USD", 1000.25, 20.5, 0, 0.05, 0),
        SupplierQuote("Поставщик Б", "EUR", 900, 0, 12.75, 0, 0),
    ]


def test_decimal_supplier_quotes_json_preserves_decimal_precision(tmp_path):
    quotes = [
        DecimalSupplierQuote(
            "Supplier A", "USD", "1000.0000000000000001",
            freight="0.0000000000000002", duty_rate="0.075",
        ),
        DecimalSupplierQuote("Supplier B", "USD", "999.99"),
    ]
    path = tmp_path / "decimal-quotes.json"

    export_supplier_quotes_json(quotes, path)
    restored = load_supplier_quotes_json(path)

    assert len(restored) == len(quotes)
    assert [item.supplier for item in restored] == [item.supplier for item in quotes]
    assert isinstance(restored[0], DecimalSupplierQuote)
    assert restored[0].goods_cost == Decimal("1000.0000000000000001")
    assert restored[0].freight == Decimal("0.0000000000000002")
    assert restored[0].insurance == Decimal("0")
    assert restored[0].duty_rate == Decimal("0.075")
    assert restored[1].goods_cost == Decimal("999.99")
    assert [item.supplier for item in compare_suppliers_decimal(restored)] == [
        "Supplier B", "Supplier A"
    ]


def test_supplier_quotes_json_rejects_mixed_quote_types(tmp_path):
    with pytest.raises(ValueError, match="same supplier quote type"):
        export_supplier_quotes_json(
            [SupplierQuote("A", "USD", 10), DecimalSupplierQuote("B", "USD", "9")],
            tmp_path / "mixed.json",
        )


@pytest.mark.parametrize(
    "payload, message",
    [
        ('{"schema_version": 2, "quote_type": "float", "quotes": []}', "schema_version"),
        ('{"schema_version": 1, "quote_type": "unknown", "quotes": [{}]}', "quote_type"),
        ('{"schema_version": 1, "quote_type": "float", "quotes": []}', "non-empty"),
        ('{"schema_version": 1, "quote_type": "float", "quotes": [{"supplier":"A"}]}', "missing or unknown"),
        ('{"schema_version": 1, "quote_type": "float", "quotes": [], "extra": 1}', "schema_version"),
    ],
)
def test_supplier_quotes_json_rejects_invalid_schema(tmp_path, payload, message):
    path = tmp_path / "invalid.json"
    path.write_text(payload, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        load_supplier_quotes_json(path)


def test_supplier_quotes_json_rejects_duplicate_keys(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text(
        '{"schema_version":1,"schema_version":1,"quote_type":"float","quotes":[]}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate JSON object key"):
        load_supplier_quotes_json(path)


def test_supplier_quotes_json_rejects_invalid_numeric_value(tmp_path):
    path = tmp_path / "invalid-number.json"
    payload = {
        "schema_version": 1,
        "quote_type": "decimal",
        "quotes": [{
            "supplier": "A", "currency": "USD", "goods_cost": "NaN",
            "freight": "0", "insurance": "0", "duty_rate": "0", "other_fees": "0",
        }],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="finite"):
        load_supplier_quotes_json(path)


def test_supplier_quotes_json_rejects_malformed_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"schema_version": ', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid supplier quote JSON"):
        load_supplier_quotes_json(path)

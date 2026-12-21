from datetime import date, datetime, timezone
import json

import pytest

from opentradekit import (
    ExchangeRate,
    SupplierQuote,
    convert_supplier_quote_with_rate,
    load_quote_conversions_json,
    save_quote_conversions_json,
)


def make_conversion():
    quote = SupplierQuote(
        "Экспортёр А", "USD", 1250.75, freight=85.25,
        insurance=12.5, duty_rate=0.075, other_fees=9.99,
    )
    rate = ExchangeRate(
        "USD", "CNY", 7.1234, date(2026, 12, 18),
        datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
        "Frankfurter test fixture",
    )
    return convert_supplier_quote_with_rate(quote, exchange_rate=rate)


def test_quote_conversion_json_round_trip_preserves_audit_provenance(tmp_path):
    record = make_conversion()
    path = tmp_path / "fx-audit.json"

    save_quote_conversions_json([record], path)
    restored = load_quote_conversions_json(path)

    assert len(restored) == 1
    assert restored[0] == record
    assert restored[0].original_quote == record.original_quote
    assert restored[0].converted_quote == record.converted_quote
    assert restored[0].exchange_rate == record.exchange_rate
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["records"][0]["exchange_rate"]["rate_date"] == "2026-12-18"
    assert payload["records"][0]["exchange_rate"]["source"] == "Frankfurter test fixture"


def test_quote_conversion_json_rejects_empty_export(tmp_path):
    with pytest.raises(ValueError, match="at least one"):
        save_quote_conversions_json([], tmp_path / "empty.json")


def test_quote_conversion_json_rejects_unsupported_schema(tmp_path):
    path = tmp_path / "future.json"
    path.write_text('{"schema_version": 2, "records": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="schema_version"):
        load_quote_conversions_json(path)


def test_quote_conversion_json_rejects_tampered_converted_amount(tmp_path):
    path = tmp_path / "tampered.json"
    save_quote_conversions_json([make_conversion()], path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["records"][0]["converted"]["goods_cost"] = "1"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="converted goods_cost"):
        load_quote_conversions_json(path)


def test_quote_conversion_json_rejects_timezone_naive_timestamp(tmp_path):
    path = tmp_path / "naive.json"
    save_quote_conversions_json([make_conversion()], path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["records"][0]["exchange_rate"]["fetched_at"] = "2026-12-21T08:30:00"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="timezone"):
        load_quote_conversions_json(path)


def test_quote_conversion_json_rejects_duplicate_keys(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"schema_version":1,"schema_version":1,"records":[]}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate JSON object key"):
        load_quote_conversions_json(path)


def test_quote_conversion_json_rejects_malformed_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"schema_version": ', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid quote conversion JSON"):
        load_quote_conversions_json(path)

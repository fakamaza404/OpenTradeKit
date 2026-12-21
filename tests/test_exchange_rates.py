import json
from datetime import date, datetime, timezone
from urllib.error import URLError

import pytest

from opentradekit import get_exchange_rate
import opentradekit.exchange_rates as exchange_rates


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_get_exchange_rate_returns_dated_rate(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url.endswith("/rate/usd/cny")
        assert timeout == 4
        return FakeResponse(
            {"date": "2026-12-18", "base": "USD", "quote": "CNY", "rate": 7.1}
        )

    monkeypatch.setattr(exchange_rates, "urlopen", fake_urlopen)

    result = get_exchange_rate(" usd ", "cny", timeout=4)

    assert result.base_currency == "USD"
    assert result.quote_currency == "CNY"
    assert result.rate == 7.1
    assert result.rate_date == date(2026, 12, 18)
    assert result.fetched_at.tzinfo == timezone.utc
    assert result.source == "Frankfurter"


def test_get_exchange_rate_supports_try(monkeypatch):
    def fake_urlopen(request, timeout):
        assert request.full_url.endswith("/rate/usd/try")
        return FakeResponse(
            {"date": "2026-12-18", "base": "USD", "quote": "TRY", "rate": 42.5}
        )

    monkeypatch.setattr(exchange_rates, "urlopen", fake_urlopen)

    result = get_exchange_rate("USD", "TRY")

    assert result.rate == 42.5
    assert result.quote_currency == "TRY"


def test_same_currency_returns_one_without_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("network should not be called")

    monkeypatch.setattr(exchange_rates, "urlopen", fail_if_called)

    result = get_exchange_rate("usd", "USD")

    assert result.rate == 1
    assert result.rate_date is None
    assert result.source == "Identity (no external rate)"


@pytest.mark.parametrize(
    ("base", "quote"),
    [("", "USD"), ("USD", ""), (None, "USD"), ("USD", None)],
)
def test_currency_codes_must_be_non_empty_strings(base, quote):
    with pytest.raises(ValueError):
        get_exchange_rate(base, quote)


@pytest.mark.parametrize("timeout", [0, -1, float("inf"), float("nan"), "bad"])
def test_timeout_must_be_positive_and_finite(timeout):
    with pytest.raises(ValueError, match="timeout"):
        get_exchange_rate("USD", "EUR", timeout=timeout)


def test_network_errors_are_reported(monkeypatch):
    def fail(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(exchange_rates, "urlopen", fail)

    with pytest.raises(RuntimeError, match="could not retrieve"):
        get_exchange_rate("USD", "EUR")


def test_mismatched_currency_pair_is_rejected(monkeypatch):
    monkeypatch.setattr(
        exchange_rates,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(
            {"date": "2026-12-18", "base": "EUR", "quote": "CNY", "rate": 7.1}
        ),
    )

    with pytest.raises(RuntimeError, match="different currency pair"):
        get_exchange_rate("USD", "CNY")


def test_invalid_rate_is_rejected(monkeypatch):
    monkeypatch.setattr(
        exchange_rates,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(
            {"date": "2026-12-18", "base": "USD", "quote": "CNY", "rate": "nan"}
        ),
    )

    with pytest.raises(RuntimeError, match="invalid rate"):
        get_exchange_rate("USD", "CNY")


def test_conversion_record_preserves_original_quote_and_rate():
    from opentradekit import (
        SupplierQuote,
        convert_supplier_quote_with_rate,
    )

    quote = SupplierQuote("Supplier A", "USD", 1000, freight=50)
    rate = exchange_rates.ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        source="Test provider",
    )

    conversion = convert_supplier_quote_with_rate(
        quote,
        exchange_rate=rate,
    )

    assert conversion.original_quote == quote
    assert conversion.converted_quote.currency == "CNY"
    assert conversion.converted_quote.goods_cost == 7100
    assert conversion.converted_quote.freight == 355
    assert conversion.exchange_rate == rate
    assert conversion.exchange_rate.rate_date == date(2026, 12, 18)


def test_conversion_record_rejects_wrong_base_currency():
    from opentradekit import SupplierQuote, convert_supplier_quote_with_rate

    quote = SupplierQuote("Supplier A", "EUR", 100)
    rate = exchange_rates.ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
    )

    with pytest.raises(ValueError, match="base currency"):
        convert_supplier_quote_with_rate(quote, exchange_rate=rate)


def test_conversion_record_requires_exchange_rate_object():
    from opentradekit import SupplierQuote, convert_supplier_quote_with_rate

    quote = SupplierQuote("Supplier A", "USD", 100)

    with pytest.raises(ValueError, match="ExchangeRate"):
        convert_supplier_quote_with_rate(quote, exchange_rate=7.1)



@pytest.mark.parametrize(
    ("base", "quote"),
    [("US", "EUR"), ("USD", "EURO"), ("12D", "EUR"), ("€UR", "USD")],
)
def test_exchange_rate_rejects_malformed_currency_code(base, quote):
    with pytest.raises(ValueError, match="three-letter ASCII"):
        get_exchange_rate(base, quote)



@pytest.mark.parametrize(
    "payload",
    [
        {"date": "2026-12-18", "base": "USD", "quote": "CNY", "rate": True},
        {"date": "2026-12-18", "base": "USD", "quote": "CNY", "rate": "7.1"},
        {"date": "2026-12-18", "base": None, "quote": "CNY", "rate": 7.1},
        {"date": 20261218, "base": "USD", "quote": "CNY", "rate": 7.1},
    ],
)
def test_malformed_provider_field_types_are_rejected(monkeypatch, payload):
    monkeypatch.setattr(
        exchange_rates,
        "urlopen",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    with pytest.raises(RuntimeError, match="missing valid rate data"):
        get_exchange_rate("USD", "CNY")


def test_timeout_rejects_integer_too_large_to_convert_to_float():
    with pytest.raises(ValueError, match="timeout"):
        get_exchange_rate("USD", "EUR", timeout=10**10000)



@pytest.mark.parametrize(
    "changes,match",
    [
        ({"rate": True}, "finite, positive"),
        ({"rate": float("inf")}, "finite, positive"),
        ({"base_currency": "US D"}, "three-letter ASCII"),
        ({"quote_currency": None}, "three-letter ASCII"),
        ({"fetched_at": datetime(2026, 12, 21)}, "timezone-aware"),
        ({"source": " "}, "source must not be empty"),
        ({"rate_date": "2026-12-18"}, "date or None"),
        ({"base_currency": "USD", "quote_currency": "USD", "rate": 2}, "identity"),
    ],
)
def test_conversion_rejects_malformed_exchange_rate_records(changes, match):
    from dataclasses import replace
    from opentradekit import SupplierQuote, convert_supplier_quote_with_rate

    rate = exchange_rates.ExchangeRate(
        base_currency="USD",
        quote_currency="CNY",
        rate=7.1,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        source="Test provider",
    )
    malformed = replace(rate, **changes)

    with pytest.raises(ValueError, match=match):
        convert_supplier_quote_with_rate(
            SupplierQuote("Supplier A", "USD", 100),
            exchange_rate=malformed,
        )

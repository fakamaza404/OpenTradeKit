import pytest

from opentradekit import SupplierQuote, convert_supplier_quote


def test_convert_supplier_quote_converts_all_money_fields():
    quote = SupplierQuote(
        "Supplier A",
        "USD",
        1000,
        freight=120,
        insurance=20,
        duty_rate=0.05,
        other_fees=30,
    )

    converted = convert_supplier_quote(
        quote,
        target_currency="eur",
        exchange_rate=0.9,
    )

    assert converted == SupplierQuote(
        "Supplier A",
        "EUR",
        900,
        freight=108,
        insurance=18,
        duty_rate=0.05,
        other_fees=27,
    )


def test_convert_supplier_quote_normalizes_currency_codes():
    quote = SupplierQuote("Supplier A", " usd ", 100)

    converted = convert_supplier_quote(
        quote,
        target_currency=" eur ",
        exchange_rate=0.9,
    )

    assert converted.currency == "EUR"


@pytest.mark.parametrize("rate", [0, -1, float("inf"), float("nan"), "invalid"])
def test_invalid_exchange_rate_is_rejected(rate):
    quote = SupplierQuote("Supplier A", "USD", 100)

    with pytest.raises(ValueError, match="exchange_rate"):
        convert_supplier_quote(
            quote,
            target_currency="EUR",
            exchange_rate=rate,
        )


def test_same_currency_requires_rate_of_one():
    quote = SupplierQuote("Supplier A", "USD", 100)

    with pytest.raises(ValueError, match="must be 1"):
        convert_supplier_quote(
            quote,
            target_currency="USD",
            exchange_rate=1.1,
        )


def test_same_currency_with_rate_one_preserves_amounts():
    quote = SupplierQuote("Supplier A", "USD", 100, freight=10)

    converted = convert_supplier_quote(
        quote,
        target_currency="USD",
        exchange_rate=1,
    )

    assert converted == quote


def test_conversion_rejects_negative_costs():
    quote = SupplierQuote("Supplier A", "USD", -100)

    with pytest.raises(ValueError):
        convert_supplier_quote(
            quote,
            target_currency="EUR",
            exchange_rate=0.9,
        )


@pytest.mark.parametrize(
    ("target_currency", "exchange_rate"),
    [("CNY", 7.2), ("TRY", 32.0)],
)
def test_conversion_supports_additional_currency_codes(
    target_currency,
    exchange_rate,
):
    quote = SupplierQuote("Supplier A", "USD", 100)

    converted = convert_supplier_quote(
        quote,
        target_currency=target_currency,
        exchange_rate=exchange_rate,
    )

    assert converted.currency == target_currency
    assert converted.goods_cost == 100 * exchange_rate

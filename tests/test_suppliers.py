
import pytest

from opentradekit import SupplierQuote, compare_suppliers, convert_supplier_quote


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


from datetime import date, datetime, timezone

from opentradekit import (
    ExchangeRate,
    compare_suppliers_in_currency,
)


def make_rate(base, quote, value):
    return ExchangeRate(
        base_currency=base,
        quote_currency=quote,
        rate=value,
        rate_date=date(2026, 12, 18),
        fetched_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
        source="Test provider",
    )


def test_mixed_currency_quotes_are_compared_in_target_currency():
    quotes = [
        SupplierQuote("USD supplier", "USD", 100, freight=10, duty_rate=0.1),
        SupplierQuote("TRY supplier", "TRY", 3000, freight=300, duty_rate=0.1),
        SupplierQuote("CNY supplier", "CNY", 700, freight=20, duty_rate=0.1),
    ]
    rates = [
        make_rate("USD", "CNY", 7.2),
        make_rate("TRY", "CNY", 0.2),
        make_rate("CNY", "CNY", 1),
    ]

    result = compare_suppliers_in_currency(
        quotes, exchange_rates=rates, target_currency="CNY"
    )

    assert [item.supplier for item in result] == [
        "TRY supplier",
        "CNY supplier",
        "USD supplier",
    ]
    assert all(item.currency == "CNY" for item in result)
    assert result[0].landed_cost.total == pytest.approx(726)
    assert result[0].conversion.original_quote.currency == "TRY"
    assert result[0].conversion.exchange_rate.rate == 0.2
    assert result[0].conversion.exchange_rate.source == "Test provider"


def test_common_currency_comparison_requires_a_rate_for_each_source():
    quotes = [
        SupplierQuote("A", "USD", 100),
        SupplierQuote("B", "EUR", 90),
    ]
    with pytest.raises(ValueError, match="missing exchange rate.*EUR"):
        compare_suppliers_in_currency(
            quotes,
            exchange_rates=[make_rate("USD", "CNY", 7.2)],
            target_currency="CNY",
        )


def test_common_currency_comparison_rejects_wrong_target_rate():
    with pytest.raises(ValueError, match="does not target"):
        compare_suppliers_in_currency(
            [SupplierQuote("A", "USD", 100)],
            exchange_rates=[make_rate("USD", "EUR", 0.9)],
            target_currency="CNY",
        )


def test_common_currency_comparison_rejects_duplicate_source_rates():
    with pytest.raises(ValueError, match="duplicate exchange rate"):
        compare_suppliers_in_currency(
            [SupplierQuote("A", "USD", 100)],
            exchange_rates=[
                make_rate("USD", "CNY", 7.2),
                make_rate("USD", "CNY", 7.3),
            ],
            target_currency="CNY",
        )


def test_common_currency_comparison_rejects_duplicate_suppliers():
    with pytest.raises(ValueError, match="duplicate supplier"):
        compare_suppliers_in_currency(
            [
                SupplierQuote("A", "USD", 100),
                SupplierQuote("a", "EUR", 90),
            ],
            exchange_rates=[
                make_rate("USD", "CNY", 7.2),
                make_rate("EUR", "CNY", 7.8),
            ],
            target_currency="CNY",
        )


def test_common_currency_comparison_preserves_original_quote_and_rate():
    quote = SupplierQuote("A", "USD", 100, freight=5)
    rate = make_rate("USD", "CNY", 7.2)

    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )[0]

    assert result.conversion.original_quote is quote
    assert result.conversion.exchange_rate is rate
    assert result.conversion.converted_quote.goods_cost == pytest.approx(720)
    assert result.landed_cost.total == pytest.approx(756)



@pytest.mark.parametrize("currency", ["US", "US D", "123", "€UR", ""])
def test_currency_conversion_rejects_malformed_currency_codes(currency):
    with pytest.raises(ValueError, match="currency code"):
        from opentradekit import convert_supplier_quote
        convert_supplier_quote(
            SupplierQuote("A", "USD", 100),
            target_currency=currency,
            exchange_rate=1.2,
        )


def test_currency_conversion_rejects_malformed_source_currency():
    from opentradekit import convert_supplier_quote
    with pytest.raises(ValueError, match="source currency"):
        convert_supplier_quote(
            SupplierQuote("A", "US D", 100),
            target_currency="CNY",
            exchange_rate=7.2,
        )


def test_currency_conversion_rejects_overflowed_amounts():
    from opentradekit import convert_supplier_quote
    with pytest.raises(ValueError, match="finite"):
        convert_supplier_quote(
            SupplierQuote("A", "USD", 1e308),
            target_currency="CNY",
            exchange_rate=10,
        )


from decimal import Decimal

from opentradekit import (
    DecimalSupplierQuote,
    compare_suppliers_decimal,
    compare_suppliers_in_currency_decimal,
    convert_supplier_quote_decimal,
)


def test_decimal_supplier_conversion_preserves_decimal_precision():
    quote = DecimalSupplierQuote(
        "Supplier A", "USD", Decimal("0.10"), freight=Decimal("0.20"),
        duty_rate=Decimal("0.05"),
    )
    result = convert_supplier_quote_decimal(
        quote, target_currency="CNY", exchange_rate="7.1"
    )
    assert result.converted_quote.goods_cost == Decimal("0.710")
    assert result.converted_quote.freight == Decimal("1.420")
    assert result.converted_quote.duty_rate == Decimal("0.05")
    assert result.exchange_rate == Decimal("7.1")


def test_decimal_supplier_conversion_accepts_string_amounts():
    quote = DecimalSupplierQuote("Supplier A", "USD", "0.10", freight="0.20")
    result = convert_supplier_quote_decimal(
        quote, target_currency="EUR", exchange_rate="0.92"
    )
    assert result.converted_quote.goods_cost == Decimal("0.0920")
    assert result.converted_quote.freight == Decimal("0.1840")


def test_decimal_supplier_conversion_rejects_non_identity_rate():
    quote = DecimalSupplierQuote("Supplier A", "USD", Decimal("10"))
    with pytest.raises(ValueError, match="must be 1"):
        convert_supplier_quote_decimal(
            quote, target_currency="USD", exchange_rate="1.01"
        )


def test_decimal_supplier_comparison_sorts_same_currency_quotes():
    quotes = [
        DecimalSupplierQuote("Supplier A", "USD", Decimal("0.30")),
        DecimalSupplierQuote("Supplier B", "USD", Decimal("0.10")),
    ]
    results = compare_suppliers_decimal(quotes)
    assert [item.supplier for item in results] == ["Supplier B", "Supplier A"]
    assert results[0].landed_cost.total == Decimal("0.10")


def test_decimal_mixed_currency_comparison_ranks_in_target_currency():
    quotes = [
        DecimalSupplierQuote("USD supplier", "USD", Decimal("0.10")),
        DecimalSupplierQuote("EUR supplier", "EUR", Decimal("0.20")),
    ]
    results = compare_suppliers_in_currency_decimal(
        quotes,
        exchange_rates={"USD": "0.90", "EUR": "1"},
        target_currency="EUR",
    )
    assert [item.supplier for item in results] == ["USD supplier", "EUR supplier"]
    assert results[0].landed_cost.total == Decimal("0.090")
    assert results[0].conversion.exchange_rate == Decimal("0.90")


def test_decimal_mixed_currency_comparison_requires_each_rate():
    with pytest.raises(ValueError, match="missing exchange rate.*EUR"):
        compare_suppliers_in_currency_decimal(
            [DecimalSupplierQuote("A", "EUR", Decimal("10"))],
            exchange_rates={"USD": "0.9"},
            target_currency="USD",
        )


def test_decimal_comparison_rejects_duplicate_supplier_names():
    with pytest.raises(ValueError, match="duplicate supplier"):
        compare_suppliers_decimal([
            DecimalSupplierQuote("A", "USD", Decimal("10")),
            DecimalSupplierQuote("a", "USD", Decimal("11")),
        ])


@pytest.mark.parametrize(
    "field,value",
    [
        ("goods_cost", "-0.01"),
        ("freight", "-1"),
        ("insurance", "NaN"),
        ("other_fees", "Infinity"),
        ("duty_rate", "-0.01"),
        ("duty_rate", "1.01"),
    ],
)
def test_decimal_supplier_quote_rejects_invalid_amounts_and_duty_rates(field, value):
    values = {
        "goods_cost": "10",
        "freight": "0",
        "insurance": "0",
        "duty_rate": "0",
        "other_fees": "0",
    }
    values[field] = value
    quote = DecimalSupplierQuote(supplier="Supplier A", currency="USD", **values)

    with pytest.raises(ValueError):
        compare_suppliers_decimal([quote])


@pytest.mark.parametrize("rate", ["0", "-1", "NaN", "Infinity"])
def test_decimal_supplier_conversion_rejects_invalid_exchange_rates(rate):
    quote = DecimalSupplierQuote("Supplier A", "USD", "10")

    with pytest.raises(ValueError):
        convert_supplier_quote_decimal(
            quote, target_currency="EUR", exchange_rate=rate
        )


def test_decimal_supplier_conversion_requires_identity_rate_of_one():
    quote = DecimalSupplierQuote("Supplier A", "USD", "10")

    with pytest.raises(ValueError, match="must be 1"):
        convert_supplier_quote_decimal(
            quote, target_currency="USD", exchange_rate="1.0001"
        )


def test_decimal_mixed_currency_comparison_rejects_duplicate_normalized_rate_keys():
    quote = DecimalSupplierQuote("Supplier A", "USD", "10")

    with pytest.raises(ValueError, match="duplicate exchange rate"):
        compare_suppliers_in_currency_decimal(
            [quote],
            exchange_rates={"USD": "1", " usd ": "1"},
            target_currency="USD",
        )


def test_decimal_same_currency_comparison_rejects_mixed_currencies():
    quotes = [
        DecimalSupplierQuote("Supplier A", "USD", "10"),
        DecimalSupplierQuote("Supplier B", "EUR", "9"),
    ]

    with pytest.raises(ValueError, match="same currency"):
        compare_suppliers_decimal(quotes)



def test_dated_rate_currency_codes_are_normalized_case_insensitively():
    quote = SupplierQuote("Supplier A", "usd", 10)
    rate = make_rate("usd", "cny", 7.2)

    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )[0]

    assert result.currency == "CNY"
    assert result.conversion.converted_quote.currency == "CNY"
    assert result.conversion.converted_quote.goods_cost == pytest.approx(72)



def test_currency_conversion_rejects_exchange_rate_too_large_for_float():
    from opentradekit import convert_supplier_quote

    with pytest.raises(ValueError, match="exchange_rate must be a number"):
        convert_supplier_quote(
            SupplierQuote("A", "USD", 100),
            target_currency="CNY",
            exchange_rate=10**10000,
        )



def test_mixed_currency_comparison_rejects_malformed_exchange_rate_fields():
    from dataclasses import replace
    from datetime import date, datetime, timezone

    from opentradekit import ExchangeRate, compare_suppliers_in_currency

    quote = SupplierQuote("Supplier A", "USD", 100)
    valid_rate = ExchangeRate(
        "USD", "CNY", 7.1, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "Test provider",
    )

    for malformed in (
        replace(valid_rate, base_currency=None),
        replace(valid_rate, quote_currency=7),
        replace(valid_rate, fetched_at=datetime(2026, 12, 21)),
        replace(valid_rate, rate_date=datetime(2026, 12, 18)),
    ):
        with pytest.raises(ValueError):
            compare_suppliers_in_currency(
                [quote], exchange_rates=[malformed], target_currency="CNY"
            )


def test_dated_conversion_rejects_non_string_quote_currency():
    from datetime import date, datetime, timezone

    from opentradekit import ExchangeRate, convert_supplier_quote_with_rate

    quote = SupplierQuote("Supplier A", None, 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.1, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "Test provider",
    )
    with pytest.raises(ValueError, match="source currency"):
        convert_supplier_quote_with_rate(quote, exchange_rate=rate)


def test_quote_conversion_rejects_boolean_exchange_rate():
    quote = SupplierQuote("Supplier A", "USD", 100)
    with pytest.raises(ValueError, match="exchange_rate"):
        convert_supplier_quote(quote, target_currency="EUR", exchange_rate=True)


def test_quote_conversion_rejects_empty_supplier_name():
    quote = SupplierQuote("", "USD", 100)
    with pytest.raises(ValueError, match="supplier"):
        convert_supplier_quote(quote, target_currency="EUR", exchange_rate=0.9)

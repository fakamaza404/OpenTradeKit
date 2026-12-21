"""Supplier quote comparison and currency conversion."""

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from .calculations import LandedCost, calculate_landed_cost
from .exchange_rates import ExchangeRate
from datetime import datetime, timezone


@dataclass(frozen=True)
class SupplierQuote:
    """A supplier's quote, with all monetary values in one currency."""

    supplier: str
    currency: str
    goods_cost: float
    freight: float = 0
    insurance: float = 0
    duty_rate: float = 0
    other_fees: float = 0


@dataclass(frozen=True)
class SupplierQuoteConversion:
    """A converted quote together with its original quote and rate provenance."""

    original_quote: SupplierQuote
    converted_quote: SupplierQuote
    exchange_rate: ExchangeRate


@dataclass(frozen=True)
class SupplierComparison:
    """A supplier quote together with its calculated landed cost."""

    supplier: str
    currency: str
    landed_cost: LandedCost


@dataclass(frozen=True)
class SupplierNormalizedComparison:
    """A common-currency landed-cost result with its complete FX audit trail."""

    conversion: SupplierQuoteConversion
    landed_cost: LandedCost

    @property
    def supplier(self) -> str:
        return self.conversion.original_quote.supplier.strip()

    @property
    def currency(self) -> str:
        return self.conversion.converted_quote.currency


def convert_supplier_quote(
    quote: SupplierQuote,
    *,
    target_currency: str,
    exchange_rate: float,
) -> SupplierQuote:
    """Convert a supplier quote using target-currency units per source unit.

    The exchange rate is supplied by the caller; no live rate is fetched.
    Monetary amounts are converted without rounding. The duty rate remains
    unchanged because it is a percentage, not a monetary amount.
    """
    if not isinstance(quote, SupplierQuote):
        raise ValueError("quote must be a SupplierQuote")

    if not isinstance(target_currency, str):
        raise ValueError("target_currency must be a non-empty currency code")
    if not isinstance(quote.currency, str):
        raise ValueError("source currency must be a non-empty currency code")

    source_currency = quote.currency.strip().upper()
    target = target_currency.strip().upper()

    if not source_currency or len(source_currency) != 3 or not source_currency.isascii() or not source_currency.isalpha():
        raise ValueError("source currency must be a three-letter ASCII currency code")
    if not target or len(target) != 3 or not target.isascii() or not target.isalpha():
        raise ValueError("target_currency must be a three-letter ASCII currency code")

    try:
        rate = float(exchange_rate)
    except (TypeError, ValueError) as exc:
        raise ValueError("exchange_rate must be a number") from exc

    if not isfinite(rate) or rate <= 0:
        raise ValueError("exchange_rate must be a finite, positive number")

    if source_currency == target and rate != 1:
        raise ValueError(
            "exchange_rate must be 1 when source and target currencies match"
        )

    calculate_landed_cost(
        goods_cost=quote.goods_cost,
        freight=quote.freight,
        insurance=quote.insurance,
        duty_rate=quote.duty_rate,
        other_fees=quote.other_fees,
    )

    converted = SupplierQuote(
        supplier=quote.supplier,
        currency=target,
        goods_cost=float(quote.goods_cost) * rate,
        freight=float(quote.freight) * rate,
        insurance=float(quote.insurance) * rate,
        duty_rate=quote.duty_rate,
        other_fees=float(quote.other_fees) * rate,
    )
    # Multiplication can overflow even when both inputs are finite.
    calculate_landed_cost(
        goods_cost=converted.goods_cost,
        freight=converted.freight,
        insurance=converted.insurance,
        duty_rate=converted.duty_rate,
        other_fees=converted.other_fees,
    )
    return converted


def convert_supplier_quote_with_rate(
    quote: SupplierQuote,
    *,
    exchange_rate: ExchangeRate,
) -> SupplierQuoteConversion:
    """Convert a quote and retain the dated exchange-rate record."""
    if not isinstance(quote, SupplierQuote):
        raise ValueError("quote must be a SupplierQuote")
    if not isinstance(exchange_rate, ExchangeRate):
        raise ValueError("exchange_rate must be an ExchangeRate")

    source_currency = quote.currency.strip().upper()
    if source_currency != exchange_rate.base_currency:
        raise ValueError(
            "exchange-rate base currency must match the supplier quote currency"
        )

    converted = convert_supplier_quote(
        quote,
        target_currency=exchange_rate.quote_currency,
        exchange_rate=exchange_rate.rate,
    )
    return SupplierQuoteConversion(
        original_quote=quote,
        converted_quote=converted,
        exchange_rate=exchange_rate,
    )


def compare_suppliers(
    quotes: Iterable[SupplierQuote],
) -> list[SupplierComparison]:
    """Return supplier quotes sorted by landed cost, lowest first."""
    quote_list = list(quotes)

    if not quote_list:
        raise ValueError("at least one supplier quote is required")

    comparisons = []
    seen_suppliers = set()
    currencies = set()

    for quote in quote_list:
        if not isinstance(quote, SupplierQuote):
            raise ValueError("each item must be a SupplierQuote")

        supplier = quote.supplier.strip()
        if not supplier:
            raise ValueError("supplier name must not be empty")

        supplier_key = supplier.casefold()
        if supplier_key in seen_suppliers:
            raise ValueError(f"duplicate supplier name: {supplier}")

        seen_suppliers.add(supplier_key)

        currency = quote.currency.strip().upper()
        if not currency:
            raise ValueError("currency must not be empty")

        currencies.add(currency)

        landed = calculate_landed_cost(
            goods_cost=quote.goods_cost,
            freight=quote.freight,
            insurance=quote.insurance,
            duty_rate=quote.duty_rate,
            other_fees=quote.other_fees,
        )

        comparisons.append(
            SupplierComparison(
                supplier=supplier,
                currency=currency,
                landed_cost=landed,
            )
        )

    if len(currencies) != 1:
        raise ValueError("all supplier quotes must use the same currency")

    return sorted(comparisons, key=lambda item: item.landed_cost.total)


def compare_suppliers_in_currency(
    quotes: Iterable[SupplierQuote],
    *,
    exchange_rates: Iterable[ExchangeRate],
    target_currency: str,
) -> list[SupplierNormalizedComparison]:
    """Compare quotes from different currencies using one target currency.

    Supply one rate per source currency. Each rate must convert directly into
    target_currency; cross-rate chaining is deliberately not performed.
    Results retain both the original quote and the exact rate provenance.
    """
    if not isinstance(target_currency, str) or not target_currency.strip():
        raise ValueError("target_currency must be a non-empty currency code")
    target = target_currency.strip().upper()

    quote_list = list(quotes)
    if not quote_list:
        raise ValueError("at least one supplier quote is required")

    rate_by_base: dict[str, ExchangeRate] = {}
    for rate in exchange_rates:
        if not isinstance(rate, ExchangeRate):
            raise ValueError("each exchange rate must be an ExchangeRate")
        base = rate.base_currency.strip().upper()
        quote_currency = rate.quote_currency.strip().upper()
        if not base or not quote_currency:
            raise ValueError("exchange-rate currencies must not be empty")
        if quote_currency != target:
            raise ValueError(
                f"exchange rate {base}/{quote_currency} does not target {target}"
            )
        if base in rate_by_base:
            raise ValueError(f"duplicate exchange rate for source currency: {base}")
        rate_by_base[base] = rate

    results = []
    seen_suppliers = set()
    for quote in quote_list:
        if not isinstance(quote, SupplierQuote):
            raise ValueError("each item must be a SupplierQuote")
        if not isinstance(quote.currency, str):
            raise ValueError("source currency must not be empty")

        supplier = quote.supplier.strip()
        if not supplier:
            raise ValueError("supplier name must not be empty")
        supplier_key = supplier.casefold()
        if supplier_key in seen_suppliers:
            raise ValueError(f"duplicate supplier name: {supplier}")
        seen_suppliers.add(supplier_key)

        source = quote.currency.strip().upper()
        if not source:
            raise ValueError("source currency must not be empty")
        rate = rate_by_base.get(source)
        if rate is None:
            raise ValueError(f"missing exchange rate for source currency: {source}")

        conversion = convert_supplier_quote_with_rate(
            quote, exchange_rate=rate
        )
        landed = calculate_landed_cost(
            goods_cost=conversion.converted_quote.goods_cost,
            freight=conversion.converted_quote.freight,
            insurance=conversion.converted_quote.insurance,
            duty_rate=conversion.converted_quote.duty_rate,
            other_fees=conversion.converted_quote.other_fees,
        )
        results.append(
            SupplierNormalizedComparison(
                conversion=conversion,
                landed_cost=landed,
            )
        )

    return sorted(results, key=lambda item: item.landed_cost.total)

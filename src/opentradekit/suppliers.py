"""Supplier quote comparison and currency conversion."""

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from .calculations import LandedCost, calculate_landed_cost
from .exchange_rates import ExchangeRate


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

    source_currency = quote.currency.strip().upper()
    target = target_currency.strip().upper()

    if not source_currency:
        raise ValueError("source currency must not be empty")
    if not target:
        raise ValueError("target currency must not be empty")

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

    # Validate all monetary inputs before converting them.
    calculate_landed_cost(
        goods_cost=quote.goods_cost,
        freight=quote.freight,
        insurance=quote.insurance,
        duty_rate=quote.duty_rate,
        other_fees=quote.other_fees,
    )

    return SupplierQuote(
        supplier=quote.supplier,
        currency=target,
        goods_cost=float(quote.goods_cost) * rate,
        freight=float(quote.freight) * rate,
        insurance=float(quote.insurance) * rate,
        duty_rate=quote.duty_rate,
        other_fees=float(quote.other_fees) * rate,
    )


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

    return sorted(
        comparisons,
        key=lambda item: item.landed_cost.total,
    )

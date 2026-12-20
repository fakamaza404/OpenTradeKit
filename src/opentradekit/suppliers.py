
"""Supplier quote comparison using a consistent landed-cost model."""

from dataclasses import dataclass
from typing import Iterable

from .calculations import LandedCost, calculate_landed_cost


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
class SupplierComparison:
    """A supplier quote together with its calculated landed cost."""

    supplier: str
    currency: str
    landed_cost: LandedCost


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

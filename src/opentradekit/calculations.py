"""Core calculations for landed cost and gross margin."""

from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation
from math import isfinite


def _non_negative(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a number") from exc
    if not isfinite(number) or number < 0:
        raise ValueError(f"{name} must be a finite, non-negative number")
    return number


def _rate(name: str, value: float) -> float:
    number = _non_negative(name, value)
    if number > 1:
        raise ValueError(f"{name} must be between 0 and 1 (for example, 0.05 for 5%)")
    return number


@dataclass(frozen=True)
class LandedCost:
    goods_cost: float
    freight: float
    insurance: float
    duty: float
    other_fees: float

    @property
    def total(self) -> float:
        return self.goods_cost + self.freight + self.insurance + self.duty + self.other_fees


@dataclass(frozen=True)
class Margin:
    cost: float
    selling_price: float
    gross_profit: float
    gross_margin_percent: float
    markup_percent: float


def calculate_landed_cost(
    *, goods_cost: float, freight: float = 0, insurance: float = 0,
    duty_rate: float = 0, other_fees: float = 0,
) -> LandedCost:
    """Calculate total landed cost; duty is applied to goods + freight + insurance.

    This is a configurable simplified model, not a statement of any country's
    customs valuation rules. Users must confirm the correct duty base locally.
    """
    goods = _non_negative("goods_cost", goods_cost)
    shipping = _non_negative("freight", freight)
    cover = _non_negative("insurance", insurance)
    fees = _non_negative("other_fees", other_fees)
    rate = _rate("duty_rate", duty_rate)
    duty = (goods + shipping + cover) * rate
    if not isfinite(duty):
        raise ValueError("calculated duty must be finite")
    result = LandedCost(goods, shipping, cover, duty, fees)
    if not isfinite(result.total):
        raise ValueError("total landed cost must be finite")
    return result


def calculate_margin(*, cost: float, selling_price: float) -> Margin:
    """Calculate gross profit, gross margin, and markup percentages."""
    base_cost = _non_negative("cost", cost)
    price = _non_negative("selling_price", selling_price)
    if price == 0:
        raise ValueError("selling_price must be greater than zero")
    profit = price - base_cost
    margin_percent = (profit / price) * 100
    markup_percent = (profit / base_cost) * 100 if base_cost else float("inf")
    if not isfinite(profit) or not isfinite(margin_percent):
        raise ValueError("calculated profit and margin must be finite")
    if base_cost and not isfinite(markup_percent):
        raise ValueError("calculated markup must be finite")
    return Margin(base_cost, price, profit, margin_percent, markup_percent)


# Decimal APIs are additive: existing float-based functions remain unchanged.


@dataclass(frozen=True)
class DecimalLandedCost:
    """Landed-cost components calculated with Decimal arithmetic."""

    goods_cost: Decimal
    freight: Decimal
    insurance: Decimal
    duty: Decimal
    other_fees: Decimal

    @property
    def total(self) -> Decimal:
        return (
            self.goods_cost
            + self.freight
            + self.insurance
            + self.duty
            + self.other_fees
        )


@dataclass(frozen=True)
class DecimalMargin:
    """Gross-profit and margin metrics calculated with Decimal arithmetic."""

    cost: Decimal
    selling_price: Decimal
    gross_profit: Decimal
    gross_margin_percent: Decimal
    markup_percent: Decimal


def _decimal_non_negative(name: str, value: object) -> Decimal:
    """Convert through str to avoid importing binary float artifacts."""
    try:
        number = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a decimal number") from exc
    if not number.is_finite() or number < 0:
        raise ValueError(f"{name} must be a finite, non-negative decimal")
    return number


def calculate_landed_cost_decimal(
    *,
    goods_cost: Decimal | str | int | float,
    freight: Decimal | str | int = 0,
    insurance: Decimal | str | int = 0,
    duty_rate: Decimal | str | int = 0,
    other_fees: Decimal | str | int = 0,
) -> DecimalLandedCost:
    """Calculate landed cost using Decimal without applying currency rounding.

    Duty is applied to goods + freight + insurance. This is a simplified,
    configurable model; users must confirm the correct customs duty base.
    Inputs supplied as floats are converted through their string form, but
    strings or Decimal values are recommended for exact decimal input.
    """
    goods = _decimal_non_negative("goods_cost", goods_cost)
    shipping = _decimal_non_negative("freight", freight)
    cover = _decimal_non_negative("insurance", insurance)
    fees = _decimal_non_negative("other_fees", other_fees)
    rate = _decimal_non_negative("duty_rate", duty_rate)
    if rate > 1:
        raise ValueError("duty_rate must be between 0 and 1 (for example, '0.05' for 5%)")
    try:
        duty = (goods + shipping + cover) * rate
        result = DecimalLandedCost(goods, shipping, cover, duty, fees)
        total = result.total
    except DecimalException as exc:
        raise ValueError("decimal landed-cost calculation exceeded the active decimal context") from exc
    if not duty.is_finite() or not total.is_finite():
        raise ValueError("calculated duty and total landed cost must be finite")
    return result


def calculate_margin_decimal(
    *,
    cost: Decimal | str | int,
    selling_price: Decimal | str | int,
) -> DecimalMargin:
    """Calculate gross profit, margin, and markup using Decimal arithmetic.

    No currency rounding is applied. Division precision follows the active
    Decimal context (28 significant digits by default in standard Python).
    """
    base_cost = _decimal_non_negative("cost", cost)
    price = _decimal_non_negative("selling_price", selling_price)
    if price == 0:
        raise ValueError("selling_price must be greater than zero")
    try:
        profit = price - base_cost
        margin_percent = (profit / price) * Decimal("100")
        markup_percent = (
            (profit / base_cost) * Decimal("100")
            if base_cost
            else Decimal("Infinity")
        )
    except DecimalException as exc:
        raise ValueError("decimal margin calculation exceeded the active decimal context") from exc
    if not profit.is_finite() or not margin_percent.is_finite():
        raise ValueError("calculated profit and margin must be finite")
    if base_cost and not markup_percent.is_finite():
        raise ValueError("calculated markup must be finite")
    return DecimalMargin(base_cost, price, profit, margin_percent, markup_percent)

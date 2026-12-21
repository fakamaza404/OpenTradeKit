"""Core calculations for landed cost and gross margin."""

from dataclasses import dataclass
from math import isfinite


def _non_negative(name: str, value: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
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

import pytest

from opentradekit import calculate_landed_cost, calculate_margin


def test_landed_cost_example():
    result = calculate_landed_cost(
        goods_cost=1000, freight=120, insurance=20,
        duty_rate=0.05, other_fees=30,
    )
    assert result.duty == pytest.approx(57)
    assert result.total == pytest.approx(1227)


def test_zero_duty_and_optional_costs():
    result = calculate_landed_cost(goods_cost=250)
    assert result.total == pytest.approx(250)
    assert result.duty == 0


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_rejects_invalid_costs(value):
    with pytest.raises(ValueError):
        calculate_landed_cost(goods_cost=value)


def test_rejects_rate_above_one():
    with pytest.raises(ValueError):
        calculate_landed_cost(goods_cost=100, duty_rate=5)


def test_margin():
    result = calculate_margin(cost=80, selling_price=100)
    assert result.gross_profit == pytest.approx(20)
    assert result.gross_margin_percent == pytest.approx(20)
    assert result.markup_percent == pytest.approx(25)


def test_margin_can_be_negative():
    result = calculate_margin(cost=120, selling_price=100)
    assert result.gross_profit == pytest.approx(-20)
    assert result.gross_margin_percent == pytest.approx(-20)


def test_margin_rejects_zero_selling_price():
    with pytest.raises(ValueError):
        calculate_margin(cost=10, selling_price=0)



def test_landed_cost_rejects_overflow_in_total():
    with pytest.raises(ValueError, match="finite"):
        calculate_landed_cost(
            goods_cost=1e308,
            freight=1e308,
        )


def test_margin_rejects_overflow_in_profit():
    with pytest.raises(ValueError, match="finite"):
        calculate_margin(cost=1e308, selling_price=1e-308)


from decimal import Decimal

from opentradekit import (
    DecimalLandedCost,
    DecimalMargin,
    calculate_landed_cost_decimal,
    calculate_margin_decimal,
)


def test_decimal_landed_cost_avoids_binary_float_artifacts():
    result = calculate_landed_cost_decimal(
        goods_cost="0.1",
        freight="0.2",
        duty_rate="0.05",
        other_fees="0.01",
    )
    assert isinstance(result, DecimalLandedCost)
    assert result.duty == Decimal("0.015")
    assert result.total == Decimal("0.325")


def test_decimal_landed_cost_accepts_decimal_and_integer_inputs():
    result = calculate_landed_cost_decimal(
        goods_cost=Decimal("100.25"),
        freight=10,
        insurance="2.50",
        duty_rate="0.10",
    )
    assert result.total == Decimal("124.0250")


@pytest.mark.parametrize("value", ["-0.01", "NaN", "Infinity", "not-a-number"])
def test_decimal_landed_cost_rejects_invalid_values(value):
    with pytest.raises(ValueError):
        calculate_landed_cost_decimal(goods_cost=value)


def test_decimal_landed_cost_rejects_duty_rate_above_one():
    with pytest.raises(ValueError, match="duty_rate"):
        calculate_landed_cost_decimal(goods_cost="100", duty_rate="1.01")


def test_decimal_margin_uses_decimal_arithmetic():
    result = calculate_margin_decimal(cost="0.10", selling_price="0.30")
    assert isinstance(result, DecimalMargin)
    assert result.gross_profit == Decimal("0.20")
    assert result.gross_margin_percent == Decimal("66.66666666666666666666666667")


def test_decimal_margin_preserves_zero_cost_infinite_markup_behavior():
    result = calculate_margin_decimal(cost="0", selling_price="12.50")
    assert result.gross_profit == Decimal("12.50")
    assert result.markup_percent == Decimal("Infinity")


def test_decimal_margin_rejects_zero_selling_price():
    with pytest.raises(ValueError, match="selling_price"):
        calculate_margin_decimal(cost="10", selling_price="0")


@pytest.mark.parametrize("value", [True, False, 10**10000])
def test_float_calculations_reject_boolean_and_overflow_inputs(value):
    with pytest.raises(ValueError):
        calculate_landed_cost(goods_cost=value)

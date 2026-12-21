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
        calculate_margin(cost=1e308, selling_price=1e308 * 1.9)

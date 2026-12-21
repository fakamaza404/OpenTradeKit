from decimal import Decimal

import pytest

from opentradekit import (
    ShipmentCharge,
    ShipmentLine,
    allocate_shipment_charges,
)


def test_allocates_shared_freight_by_goods_value():
    result = allocate_shipment_charges(
        [
            ShipmentLine("A", goods_value="100"),
            ShipmentLine("B", goods_value="300"),
        ],
        [ShipmentCharge("Ocean freight", "80", "value")],
    )
    assert [item.total for item in result] == [Decimal("20"), Decimal("60")]
    assert sum((item.total for item in result), Decimal("0")) == Decimal("80")


def test_allocates_by_quantity_and_weight():
    result = allocate_shipment_charges(
        [
            ShipmentLine("A", quantity="1", weight="10"),
            ShipmentLine("B", quantity="3", weight="30"),
        ],
        [
            ShipmentCharge("Handling", "40", "quantity"),
            ShipmentCharge("Heavy cargo", "20", "weight"),
        ],
    )
    assert result[0].total == Decimal("15")
    assert result[1].total == Decimal("45")


def test_equal_allocation_and_multiple_charges():
    result = allocate_shipment_charges(
        [ShipmentLine("A"), ShipmentLine("B"), ShipmentLine("C")],
        [ShipmentCharge("Fixed fee", "10", "equal")],
    )
    assert sum((item.total for item in result), Decimal("0")) == Decimal("10")
    assert result[-1].total == Decimal("10") - result[0].total - result[1].total


def test_last_line_absorbs_decimal_division_remainder():
    result = allocate_shipment_charges(
        [ShipmentLine("A", goods_value="1"), ShipmentLine("B", goods_value="1"),
         ShipmentLine("C", goods_value="1")],
        [ShipmentCharge("Fee", "1", "value")],
    )
    assert sum((item.total for item in result), Decimal("0")) == Decimal("1")


def test_empty_lines_rejected():
    with pytest.raises(ValueError, match="at least one"):
        allocate_shipment_charges([], [ShipmentCharge("Freight", "10")])


@pytest.mark.parametrize("basis", ["unknown", "", None])
def test_invalid_basis_rejected(basis):
    with pytest.raises(ValueError, match="allocation_basis"):
        allocate_shipment_charges(
            [ShipmentLine("A", goods_value="10")],
            [ShipmentCharge("Freight", "10", basis)],
        )


def test_zero_total_basis_rejected():
    with pytest.raises(ValueError, match="positive total"):
        allocate_shipment_charges(
            [ShipmentLine("A"), ShipmentLine("B")],
            [ShipmentCharge("Freight", "10", "weight")],
        )


def test_duplicate_line_ids_rejected_case_insensitively():
    with pytest.raises(ValueError, match="duplicate"):
        allocate_shipment_charges(
            [ShipmentLine("A"), ShipmentLine(" a ")],
            [ShipmentCharge("Freight", "10")],
        )


@pytest.mark.parametrize("amount", ["-1", "NaN", "Infinity", True])
def test_invalid_charge_amount_rejected(amount):
    with pytest.raises(ValueError):
        allocate_shipment_charges(
            [ShipmentLine("A", goods_value="10")],
            [ShipmentCharge("Freight", amount)],
        )


def test_invalid_basis_values_rejected():
    with pytest.raises(ValueError):
        allocate_shipment_charges(
            [ShipmentLine("A", goods_value="-1")],
            [ShipmentCharge("Freight", "10", "value")],
        )


def test_invalid_line_type_rejected():
    with pytest.raises(ValueError, match="ShipmentLine"):
        allocate_shipment_charges(["A"], [ShipmentCharge("Freight", "10")])

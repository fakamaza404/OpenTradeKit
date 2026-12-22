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


def test_allocates_by_volume_and_keeps_each_charge_total():
    result = allocate_shipment_charges(
        [
            ShipmentLine("A", volume="0.5"),
            ShipmentLine("B", volume="1.5"),
            ShipmentLine("C", volume="2"),
        ],
        [
            ShipmentCharge("Container freight", "400", "volume"),
            ShipmentCharge("Port handling", "80", "equal"),
        ],
    )

    assert [line.line_id for line in result] == ["A", "B", "C"]
    assert sum((line.allocations[0][1] for line in result), Decimal("0")) == Decimal("400")
    assert sum((line.allocations[1][1] for line in result), Decimal("0")) == Decimal("80")
    equal_share = Decimal("80") / Decimal("3")
    assert [line.total for line in result] == [
        Decimal("50") + equal_share,
        Decimal("150") + equal_share,
        Decimal("200") + (Decimal("80") - equal_share * 2),
    ]


def test_zero_charge_is_allocated_as_zero():
    result = allocate_shipment_charges(
        [ShipmentLine("A", goods_value="1"), ShipmentLine("B", goods_value="3")],
        [ShipmentCharge("No charge", "0", "value")],
    )

    assert [line.total for line in result] == [Decimal("0"), Decimal("0")]


def test_blank_line_identifier_rejected():
    with pytest.raises(ValueError, match="line_id"):
        allocate_shipment_charges(
            [ShipmentLine("   ")],
            [ShipmentCharge("Freight", "10")],
        )


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-0.01", True])
def test_non_finite_or_negative_line_basis_rejected(value):
    with pytest.raises(ValueError):
        allocate_shipment_charges(
            [ShipmentLine("A", weight=value)],
            [ShipmentCharge("Freight", "10", "weight")],
        )


def test_invalid_charge_record_rejected():
    with pytest.raises(ValueError, match="ShipmentCharge"):
        allocate_shipment_charges([ShipmentLine("A")], ["Freight"])


def test_blank_charge_description_rejected():
    with pytest.raises(ValueError, match="description"):
        allocate_shipment_charges(
            [ShipmentLine("A", goods_value="1")],
            [ShipmentCharge("   ", "10", "value")],
        )


def test_no_charges_returns_zero_allocations_for_each_line():
    result = allocate_shipment_charges(
        [ShipmentLine("A"), ShipmentLine("B")],
        [],
    )

    assert [line.line_id for line in result] == ["A", "B"]
    assert [line.allocations for line in result] == [(), ()]
    assert [line.total for line in result] == [Decimal("0"), Decimal("0")]

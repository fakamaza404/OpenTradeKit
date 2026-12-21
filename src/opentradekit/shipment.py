"""Allocate shared shipment charges across shipment lines using Decimal arithmetic."""

from dataclasses import dataclass
from decimal import Decimal, DecimalException, InvalidOperation
from typing import Iterable


ALLOCATION_BASES = {"equal", "quantity", "value", "weight", "volume"}


def _amount(name: str, value: object) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite, non-negative decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a decimal number") from exc
    if not result.is_finite() or result < 0:
        raise ValueError(f"{name} must be a finite, non-negative decimal")
    return result


@dataclass(frozen=True)
class ShipmentLine:
    """One shipment line; values are used only when the matching basis is selected."""

    line_id: str
    quantity: Decimal | str | int | float = Decimal("1")
    goods_value: Decimal | str | int | float = Decimal("0")
    weight: Decimal | str | int | float = Decimal("0")
    volume: Decimal | str | int | float = Decimal("0")


@dataclass(frozen=True)
class ShipmentCharge:
    """A shared shipment charge and the basis used to distribute it."""

    description: str
    amount: Decimal | str | int | float
    allocation_basis: str = "value"


@dataclass(frozen=True)
class ShipmentLineAllocation:
    """Shared charges allocated to one shipment line."""

    line_id: str
    allocations: tuple[tuple[str, Decimal], ...]

    @property
    def total(self) -> Decimal:
        return sum((amount for _, amount in self.allocations), Decimal("0"))


def allocate_shipment_charges(
    lines: Iterable[ShipmentLine],
    charges: Iterable[ShipmentCharge],
) -> list[ShipmentLineAllocation]:
    """Allocate shared charges by equal share, quantity, value, weight, or volume.

    All amounts must be expressed in one common currency. No currency rounding
    is applied. To preserve each charge total exactly at the active Decimal
    precision, any division remainder is assigned to the final input line.
    """
    line_list = list(lines)
    charge_list = list(charges)
    if not line_list:
        raise ValueError("at least one shipment line is required")

    normalized_lines = []
    seen_ids = set()
    for line in line_list:
        if not isinstance(line, ShipmentLine):
            raise ValueError("each line must be a ShipmentLine")
        if not isinstance(line.line_id, str) or not line.line_id.strip():
            raise ValueError("line_id must be a non-empty string")
        line_id = line.line_id.strip()
        if line_id.casefold() in seen_ids:
            raise ValueError(f"duplicate shipment line_id: {line_id}")
        seen_ids.add(line_id.casefold())
        normalized_lines.append((
            line_id,
            {
                "quantity": _amount("quantity", line.quantity),
                "value": _amount("goods_value", line.goods_value),
                "weight": _amount("weight", line.weight),
                "volume": _amount("volume", line.volume),
            },
        ))

    results = {line_id: [] for line_id, _ in normalized_lines}
    for charge in charge_list:
        if not isinstance(charge, ShipmentCharge):
            raise ValueError("each charge must be a ShipmentCharge")
        if not isinstance(charge.description, str) or not charge.description.strip():
            raise ValueError("charge description must be a non-empty string")
        description = charge.description.strip()
        basis = charge.allocation_basis
        if not isinstance(basis, str) or basis not in ALLOCATION_BASES:
            raise ValueError(
                "allocation_basis must be one of: equal, quantity, value, weight, volume"
            )
        amount = _amount("charge amount", charge.amount)
        weights = [
            Decimal("1") if basis == "equal" else values[basis]
            for _, values in normalized_lines
        ]
        try:
            total_weight = sum(weights, Decimal("0"))
            if total_weight <= 0:
                raise ValueError(f"allocation basis '{basis}' must have a positive total")
            remaining = amount
            for index, ((line_id, _), weight) in enumerate(zip(normalized_lines, weights)):
                share = (
                    remaining
                    if index == len(weights) - 1
                    else amount * weight / total_weight
                )
                if not share.is_finite() or share < 0:
                    raise ValueError("calculated allocation must be finite and non-negative")
                results[line_id].append((description, share))
                remaining -= share
        except DecimalException as exc:
            raise ValueError("shipment allocation exceeded the active decimal context") from exc

    return [
        ShipmentLineAllocation(line_id, tuple(results[line_id]))
        for line_id, _ in normalized_lines
    ]


"""CSV import and export helpers for supplier comparisons."""

import csv
from pathlib import Path
from typing import Iterable

from .suppliers import SupplierComparison, SupplierQuote


REQUIRED_COLUMNS = {"supplier", "currency", "goods_cost"}

OPTIONAL_COLUMNS = {
    "freight": 0,
    "insurance": 0,
    "duty_rate": 0,
    "other_fees": 0,
}


def load_supplier_quotes_csv(
    file_path: str | Path,
) -> list[SupplierQuote]:
    """Load supplier quotes from a CSV file."""
    quotes = []

    with open(file_path, "r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)

        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or has no header")

        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(
                f"Missing required CSV columns: {', '.join(sorted(missing))}"
            )

        for row_number, row in enumerate(reader, start=2):
            if not row or not any(
                value and value.strip() for value in row.values() if value
            ):
                continue

                       """CSV import and export helpers for supplier comparisons."""

import csv
from pathlib import Path
from typing import Iterable

from .suppliers import SupplierComparison, SupplierQuote


REQUIRED_COLUMNS = {"supplier", "currency", "goods_cost"}

OPTIONAL_COLUMNS = {
    "freight": 0,
    "insurance": 0,
    "duty_rate": 0,
    "other_fees": 0,
}


def load_supplier_quotes_csv(
    file_path: str | Path,
) -> list[SupplierQuote]:
    """Load supplier quotes from a CSV file."""
    quotes = []

    with open(file_path, "r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)

        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or has no header")

        missing = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing:
            raise ValueError(
                f"Missing required CSV columns: {', '.join(sorted(missing))}"
            )

        for row_number, row in enumerate(reader, start=2):
            if not row or not any(
                value and value.strip() for value in row.values() if value
            ):
                continue

            try:
                supplier = (row.get("supplier") or "").strip()
                currency = (row.get("currency") or "").strip()

                if not supplier:
                    raise ValueError("supplier name must not be empty")

                if not currency:
                    raise ValueError("currency must not be empty")

                values = {}
                for column, default in OPTIONAL_COLUMNS.items():
                    raw_value = row.get(column)
                    values[column] = (
                        float(raw_value)
                        if raw_value and raw_value.strip()
                        else default
                    )

                quotes.append(
                    SupplierQuote(
                        supplier=supplier,
                        currency=currency,
                        goods_cost=float(row["goods_cost"]),
                        **values,
                    )
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid data in CSV row {row_number}: {exc}"
                ) from exc

    if not quotes:
        raise ValueError("CSV file contains no supplier quotes")

    return quotes


def save_supplier_comparisons_csv(
    comparisons: Iterable[SupplierComparison],
    file_path: str | Path,
) -> None:
    """Save supplier comparison results to a CSV file."""
    fieldnames = [
        "supplier",
        "currency",
        "goods_cost",
        "freight",
        "insurance",
        "duty",
        "other_fees",
        "landed_cost",
    ]

    with open(file_path, "w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()

        for item in comparisons:
            cost = item.landed_cost
            writer.writerow(
                {
                    "supplier": item.supplier,
                    "currency": item.currency,
                    "goods_cost": cost.goods_cost,
                    "freight": cost.freight,
                    "insurance": cost.insurance,
                    "duty": cost.duty,
                    "other_fees": cost.other_fees,
                    "landed_cost": cost.total,
                }
            )

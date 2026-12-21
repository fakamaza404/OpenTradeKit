"""CSV import and export helpers for supplier comparisons."""

import csv
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from .calculations import calculate_landed_cost
from .exchange_rates import ExchangeRate
from .suppliers import (
    SupplierComparison,
    SupplierQuote,
    SupplierQuoteConversion,
    convert_supplier_quote_with_rate,
)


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

        fieldnames = [name.strip() for name in reader.fieldnames]
        if any(not name for name in fieldnames):
            raise ValueError("CSV header contains an empty column name")

        if len(fieldnames) != len(set(fieldnames)):
            raise ValueError("CSV header contains duplicate column names")

        reader.fieldnames = fieldnames

        missing = REQUIRED_COLUMNS - set(fieldnames)
        if missing:
            raise ValueError(
                f"Missing required CSV columns: {', '.join(sorted(missing))}"
            )

        for row_number, row in enumerate(reader, start=2):
            if not row or not any(
                value is not None and value.strip()
                for value in row.values()
                if isinstance(value, str)
            ):
                continue

            try:
                if row.get(None):
                    raise ValueError("row contains more values than the header")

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
                        if raw_value is not None and raw_value.strip()
                        else default
                    )

                quote = SupplierQuote(
                    supplier=supplier,
                    currency=currency,
                    goods_cost=float(row["goods_cost"]),
                    **values,
                )
                calculate_landed_cost(
                    goods_cost=quote.goods_cost,
                    freight=quote.freight,
                    insurance=quote.insurance,
                    duty_rate=quote.duty_rate,
                    other_fees=quote.other_fees,
                )
                quotes.append(quote)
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

def save_quote_conversions_csv(
    conversions: Iterable[SupplierQuoteConversion],
    file_path: str | Path,
) -> None:
    """Export quote conversions with original amounts and rate provenance."""
    fieldnames = [
        "supplier",
        "source_currency",
        "target_currency",
        "original_goods_cost",
        "original_freight",
        "original_insurance",
        "original_duty_rate",
        "original_other_fees",
        "converted_goods_cost",
        "converted_freight",
        "converted_insurance",
        "converted_duty_rate",
        "converted_other_fees",
        "exchange_rate",
        "rate_date",
        "rate_fetched_at",
        "rate_source",
    ]

    with open(file_path, "w", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()

        for record in conversions:
            if not isinstance(record, SupplierQuoteConversion):
                raise ValueError("each item must be a SupplierQuoteConversion")

            original = record.original_quote
            converted = record.converted_quote
            rate = record.exchange_rate
            expected = convert_supplier_quote_with_rate(
                original, exchange_rate=rate
            )
            if converted != expected.converted_quote:
                raise ValueError(
                    "converted quote does not match the original quote and exchange rate"
                )

            writer.writerow(
                {
                    "supplier": original.supplier,
                    "source_currency": original.currency,
                    "target_currency": converted.currency,
                    "original_goods_cost": original.goods_cost,
                    "original_freight": original.freight,
                    "original_insurance": original.insurance,
                    "original_duty_rate": original.duty_rate,
                    "original_other_fees": original.other_fees,
                    "converted_goods_cost": converted.goods_cost,
                    "converted_freight": converted.freight,
                    "converted_insurance": converted.insurance,
                    "converted_duty_rate": converted.duty_rate,
                    "converted_other_fees": converted.other_fees,
                    "exchange_rate": rate.rate,
                    "rate_date": rate.rate_date.isoformat() if rate.rate_date else "",
                    "rate_fetched_at": rate.fetched_at.isoformat(),
                    "rate_source": rate.source,
                }
            )



CONVERSION_COLUMNS = [
    "supplier",
    "source_currency",
    "target_currency",
    "original_goods_cost",
    "original_freight",
    "original_insurance",
    "original_duty_rate",
    "original_other_fees",
    "converted_goods_cost",
    "converted_freight",
    "converted_insurance",
    "converted_duty_rate",
    "converted_other_fees",
    "exchange_rate",
    "rate_date",
    "rate_fetched_at",
    "rate_source",
]


def load_quote_conversions_csv(
    file_path: str | Path,
) -> list[SupplierQuoteConversion]:
    """Load and validate conversion audit records from a CSV export."""
    records = []

    with open(file_path, "r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or has no header")

        fieldnames = [name.strip() for name in reader.fieldnames]
        if any(not name for name in fieldnames):
            raise ValueError("CSV header contains an empty column name")
        if len(fieldnames) != len(set(fieldnames)):
            raise ValueError("CSV header contains duplicate column names")
        reader.fieldnames = fieldnames

        missing = set(CONVERSION_COLUMNS) - set(fieldnames)
        if missing:
            raise ValueError(
                f"Missing required CSV columns: {', '.join(sorted(missing))}"
            )

        for row_number, row in enumerate(reader, start=2):
            if not row or not any(
                value is not None and value.strip()
                for value in row.values()
                if isinstance(value, str)
            ):
                continue

            try:
                if row.get(None):
                    raise ValueError("row contains more values than the header")

                supplier = (row.get("supplier") or "").strip()
                source_currency = (row.get("source_currency") or "").strip()
                target_currency = (row.get("target_currency") or "").strip()
                source_name = (row.get("rate_source") or "").strip()
                if not supplier or not source_currency or not target_currency:
                    raise ValueError("supplier and currency fields must not be empty")
                if not source_name:
                    raise ValueError("rate_source must not be empty")

                def number(column: str) -> float:
                    raw = row.get(column)
                    if raw is None or not raw.strip():
                        raise ValueError(f"{column} must not be empty")
                    return float(raw)

                original = SupplierQuote(
                    supplier=supplier,
                    currency=source_currency,
                    goods_cost=number("original_goods_cost"),
                    freight=number("original_freight"),
                    insurance=number("original_insurance"),
                    duty_rate=number("original_duty_rate"),
                    other_fees=number("original_other_fees"),
                )
                rate_date_raw = (row.get("rate_date") or "").strip()
                fetched_at_raw = (row.get("rate_fetched_at") or "").strip()
                if not fetched_at_raw:
                    raise ValueError("rate_fetched_at must not be empty")
                fetched_at = datetime.fromisoformat(fetched_at_raw)
                if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
                    raise ValueError("rate_fetched_at must include a timezone")

                rate = ExchangeRate(
                    base_currency=source_currency.upper(),
                    quote_currency=target_currency.upper(),
                    rate=number("exchange_rate"),
                    rate_date=date.fromisoformat(rate_date_raw) if rate_date_raw else None,
                    fetched_at=fetched_at,
                    source=source_name,
                )
                record = convert_supplier_quote_with_rate(
                    original, exchange_rate=rate
                )

                for column, actual in (
                    ("converted_goods_cost", record.converted_quote.goods_cost),
                    ("converted_freight", record.converted_quote.freight),
                    ("converted_insurance", record.converted_quote.insurance),
                    ("converted_duty_rate", record.converted_quote.duty_rate),
                    ("converted_other_fees", record.converted_quote.other_fees),
                ):
                    if number(column) != actual:
                        raise ValueError(
                            f"{column} does not match the original quote and exchange rate"
                        )

                records.append(record)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"Invalid data in CSV row {row_number}: {exc}"
                ) from exc

    if not records:
        raise ValueError("CSV file contains no quote conversion records")
    return records

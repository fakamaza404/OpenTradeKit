"""CSV import and export helpers for supplier comparisons."""

import csv
import json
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



def save_quote_conversions_json(
    conversions: Iterable[SupplierQuoteConversion],
    file_path: str | Path,
) -> None:
    """Save conversion audit records as versioned JSON with rate provenance."""
    records = []
    for record in conversions:
        if not isinstance(record, SupplierQuoteConversion):
            raise ValueError("each item must be a SupplierQuoteConversion")
        original = record.original_quote
        converted = record.converted_quote
        rate = record.exchange_rate
        expected = convert_supplier_quote_with_rate(original, exchange_rate=rate)
        if converted != expected.converted_quote:
            raise ValueError(
                "converted quote does not match the original quote and exchange rate"
            )
        records.append({
            "supplier": original.supplier,
            "source_currency": original.currency,
            "target_currency": converted.currency,
            "original": {
                "goods_cost": str(original.goods_cost),
                "freight": str(original.freight),
                "insurance": str(original.insurance),
                "duty_rate": str(original.duty_rate),
                "other_fees": str(original.other_fees),
            },
            "converted": {
                "goods_cost": str(converted.goods_cost),
                "freight": str(converted.freight),
                "insurance": str(converted.insurance),
                "duty_rate": str(converted.duty_rate),
                "other_fees": str(converted.other_fees),
            },
            "exchange_rate": {
                "rate": str(rate.rate),
                "rate_date": rate.rate_date.isoformat() if rate.rate_date else None,
                "fetched_at": rate.fetched_at.isoformat(),
                "source": rate.source,
            },
        })
    if not records:
        raise ValueError("at least one quote conversion record is required")
    payload = {"schema_version": 1, "records": records}
    with open(file_path, "w", encoding="utf-8", newline="\\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\\n")


def load_quote_conversions_json(
    file_path: str | Path,
) -> list[SupplierQuoteConversion]:
    """Load and validate version-1 JSON conversion audit records."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"invalid JSON numeric constant: {value}")

    try:
        with open(file_path, "r", encoding="utf-8") as stream:
            payload = json.load(
                stream, object_pairs_hook=unique_object, parse_constant=reject_constant
            )
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"invalid quote conversion JSON: {exc}") from exc

    if not isinstance(payload, dict) or set(payload) != {"schema_version", "records"}:
        raise ValueError("quote conversion JSON must contain schema_version and records")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError("unsupported quote conversion JSON schema_version; expected 1")
    if not isinstance(payload["records"], list) or not payload["records"]:
        raise ValueError("records must be a non-empty JSON array")

    record_fields = {
        "supplier", "source_currency", "target_currency",
        "original", "converted", "exchange_rate",
    }
    amount_fields = {"goods_cost", "freight", "insurance", "duty_rate", "other_fees"}
    rate_fields = {"rate", "rate_date", "fetched_at", "source"}
    result = []
    for index, raw in enumerate(payload["records"], start=1):
        try:
            if not isinstance(raw, dict) or set(raw) != record_fields:
                raise ValueError("record has missing or unknown fields")
            if any(not isinstance(raw[key], str) or not raw[key].strip()
                   for key in ("supplier", "source_currency", "target_currency")):
                raise ValueError("supplier and currency fields must be non-empty strings")
            original_raw = raw["original"]
            converted_raw = raw["converted"]
            rate_raw = raw["exchange_rate"]
            if not isinstance(original_raw, dict) or set(original_raw) != amount_fields:
                raise ValueError("original amounts have missing or unknown fields")
            if not isinstance(converted_raw, dict) or set(converted_raw) != amount_fields:
                raise ValueError("converted amounts have missing or unknown fields")
            if not isinstance(rate_raw, dict) or set(rate_raw) != rate_fields:
                raise ValueError("exchange_rate has missing or unknown fields")
            for group_name, group in (("original", original_raw), ("converted", converted_raw)):
                if any(not isinstance(value, str) for value in group.values()):
                    raise ValueError(f"{group_name} amounts must be decimal strings")
            if not isinstance(rate_raw["rate"], str) or not isinstance(rate_raw["fetched_at"], str):
                raise ValueError("exchange rate and fetched_at must be strings")
            if not isinstance(rate_raw["source"], str) or not rate_raw["source"].strip():
                raise ValueError("exchange rate source must be a non-empty string")
            if rate_raw["rate_date"] is not None and not isinstance(rate_raw["rate_date"], str):
                raise ValueError("rate_date must be an ISO date string or null")

            original = SupplierQuote(
                supplier=raw["supplier"],
                currency=raw["source_currency"],
                **{key: float(value) for key, value in original_raw.items()},
            )
            fetched_at = datetime.fromisoformat(rate_raw["fetched_at"])
            if fetched_at.tzinfo is None or fetched_at.utcoffset() is None:
                raise ValueError("fetched_at must include a timezone")
            rate = ExchangeRate(
                base_currency=raw["source_currency"].upper(),
                quote_currency=raw["target_currency"].upper(),
                rate=float(rate_raw["rate"]),
                rate_date=date.fromisoformat(rate_raw["rate_date"]) if rate_raw["rate_date"] else None,
                fetched_at=fetched_at,
                source=rate_raw["source"],
            )
            conversion = convert_supplier_quote_with_rate(original, exchange_rate=rate)
            if conversion.converted_quote.currency != raw["target_currency"].upper():
                raise ValueError("target currency does not match exchange-rate quote currency")
            for key, actual in (
                ("goods_cost", conversion.converted_quote.goods_cost),
                ("freight", conversion.converted_quote.freight),
                ("insurance", conversion.converted_quote.insurance),
                ("duty_rate", conversion.converted_quote.duty_rate),
                ("other_fees", conversion.converted_quote.other_fees),
            ):
                if float(converted_raw[key]) != actual:
                    raise ValueError(f"converted {key} does not match original amounts and exchange rate")
            result.append(conversion)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid quote conversion JSON record {index}: {exc}") from exc
    return result

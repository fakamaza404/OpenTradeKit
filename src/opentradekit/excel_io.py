"""Excel import and export helpers for supplier quotes."""

from pathlib import Path
from datetime import date, datetime, timezone
from typing import Iterable
from math import isfinite

from .calculations import calculate_landed_cost
from .exchange_rates import ExchangeRate
from .suppliers import (
    SupplierComparison,
    SupplierNormalizedComparison,
    SupplierQuote,
    SupplierQuoteConversion,
    convert_supplier_quote,
    convert_supplier_quote_with_rate,
)


REQUIRED_COLUMNS = {"supplier", "currency", "goods_cost"}
OPTIONAL_COLUMNS = {
    "freight": 0,
    "insurance": 0,
    "duty_rate": 0,
    "other_fees": 0,
}


def _openpyxl():
    try:
        import openpyxl
    except ImportError as exc:
        raise ImportError(
            "Excel support requires openpyxl. Install it with "
            'python -m pip install "opentradekit[excel]".'
        ) from exc
    return openpyxl


def load_supplier_quotes_excel(
    file_path: str | Path,
    *,
    sheet_name: str | int = 0,
) -> list[SupplierQuote]:
    """Load supplier quotes from the first row of an Excel worksheet.

    Column names match the CSV importer. Optional cost columns default to zero.
    The workbook is read without modifying the source file.
    """
    openpyxl = _openpyxl()
    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        if isinstance(sheet_name, bool):
            raise ValueError("sheet_name must be a worksheet name or zero-based index")
        if isinstance(sheet_name, int):
            if sheet_name < 0 or sheet_name >= len(workbook.worksheets):
                raise ValueError("worksheet index is out of range")
            worksheet = workbook.worksheets[sheet_name]
        elif isinstance(sheet_name, str):
            if sheet_name not in workbook.sheetnames:
                raise ValueError(f"worksheet not found: {sheet_name}")
            worksheet = workbook[sheet_name]
        else:
            raise ValueError("sheet_name must be a worksheet name or zero-based index")

        rows = worksheet.iter_rows(values_only=True)
        header = next(rows, None)
        if header is None:
            raise ValueError("Excel worksheet is empty or has no header")

        fieldnames = [
            str(value).strip() if value is not None else "" for value in header
        ]
        if any(not name for name in fieldnames):
            raise ValueError("Excel header contains an empty column name")
        if len(fieldnames) != len(set(fieldnames)):
            raise ValueError("Excel header contains duplicate column names")

        missing = REQUIRED_COLUMNS - set(fieldnames)
        if missing:
            raise ValueError(
                f"Missing required Excel columns: {', '.join(sorted(missing))}"
            )

        positions = {name: index for index, name in enumerate(fieldnames)}
        quotes = []
        for row_number, row in enumerate(rows, start=2):
            if not row or all(
                value is None or str(value).strip() == "" for value in row
            ):
                continue
            try:
                if len(row) > len(fieldnames) and any(
                    value is not None for value in row[len(fieldnames):]
                ):
                    raise ValueError("row contains more values than the header")

                def cell(column: str):
                    index = positions.get(column)
                    return row[index] if index is not None and index < len(row) else None

                supplier_value = cell("supplier")
                currency_value = cell("currency")
                supplier = str(supplier_value).strip() if supplier_value is not None else ""
                currency = str(currency_value).strip() if currency_value is not None else ""
                if not supplier:
                    raise ValueError("supplier name must not be empty")
                if not currency:
                    raise ValueError("currency must not be empty")

                def number(column: str, default=None) -> float:
                    value = cell(column)
                    if value is None or (isinstance(value, str) and not value.strip()):
                        if default is not None:
                            return float(default)
                        raise ValueError(f"{column} must not be empty")
                    if isinstance(value, bool):
                        raise ValueError(f"{column} must be a number, not a boolean")
                    result = float(value)
                    if not isfinite(result):
                        raise ValueError(f"{column} must be finite")
                    return result

                quote = SupplierQuote(
                    supplier=supplier,
                    currency=currency,
                    goods_cost=number("goods_cost"),
                    freight=number("freight", OPTIONAL_COLUMNS["freight"]),
                    insurance=number("insurance", OPTIONAL_COLUMNS["insurance"]),
                    duty_rate=number("duty_rate", OPTIONAL_COLUMNS["duty_rate"]),
                    other_fees=number("other_fees", OPTIONAL_COLUMNS["other_fees"]),
                )
                calculate_landed_cost(
                    goods_cost=quote.goods_cost,
                    freight=quote.freight,
                    insurance=quote.insurance,
                    duty_rate=quote.duty_rate,
                    other_fees=quote.other_fees,
                )
                quotes.append(quote)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"Invalid data in Excel row {row_number}: {exc}"
                ) from exc

        if not quotes:
            raise ValueError("Excel worksheet contains no supplier quotes")
        return quotes
    finally:
        workbook.close()


def save_supplier_comparisons_excel(
    comparisons: Iterable[SupplierComparison],
    file_path: str | Path,
) -> None:
    """Save supplier comparison results to a formatted Excel workbook."""
    openpyxl = _openpyxl()
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.title = "Supplier comparison"
    headers = [
        "supplier", "currency", "goods_cost", "freight", "insurance",
        "duty", "other_fees", "landed_cost",
    ]
    worksheet.append(headers)
    for item in comparisons:
        if not isinstance(item, SupplierComparison):
            raise ValueError("each item must be a SupplierComparison")
        cost = item.landed_cost
        worksheet.append([
            item.supplier, item.currency, cost.goods_cost, cost.freight,
            cost.insurance, cost.duty, cost.other_fees, cost.total,
        ])

    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="244062")
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for column_cells in worksheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 32)
        worksheet.column_dimensions[
            get_column_letter(column_cells[0].column)
        ].width = width

    workbook.save(file_path)
    workbook.close()



def save_normalized_supplier_comparisons_excel(
    comparisons: Iterable[SupplierNormalizedComparison],
    file_path: str | Path,
) -> None:
    """Export common-currency comparisons with original amounts and FX audit data.

    Each row includes the original supplier quote, converted monetary amounts,
    landed-cost breakdown in the target currency, and the exchange-rate
    observation/retrieval metadata used for the conversion.
    """
    openpyxl = _openpyxl()
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    items = list(comparisons)
    if not items:
        raise ValueError("at least one normalized supplier comparison is required")
    if any(not isinstance(item, SupplierNormalizedComparison) for item in items):
        raise ValueError("each item must be a SupplierNormalizedComparison")

    target_currencies = {item.currency for item in items}
    if len(target_currencies) != 1:
        raise ValueError("all normalized comparisons must use the same target currency")

    # Validate the audit trail before writing a report. These records may be
    # constructed by callers, so do not assume they came from our comparison API.
    for item in items:
        conversion = item.conversion
        if not isinstance(conversion, SupplierQuoteConversion):
            raise ValueError("each comparison must contain a SupplierQuoteConversion")
        original = conversion.original_quote
        converted = conversion.converted_quote
        rate = conversion.exchange_rate
        if not all(isinstance(value, expected) for value, expected in (
            (original, SupplierQuote), (converted, SupplierQuote),
        )):
            raise ValueError("conversion must contain valid original and converted quotes")
        if not isinstance(rate, ExchangeRate):
            raise ValueError("conversion must contain an ExchangeRate")
        if not isinstance(rate.base_currency, str) or not isinstance(rate.quote_currency, str):
            raise ValueError("exchange-rate currencies must be non-empty strings")
        base = rate.base_currency.strip().upper()
        target = rate.quote_currency.strip().upper()
        if not base or not target or original.currency.strip().upper() != base:
            raise ValueError("exchange-rate base currency must match the original quote")
        if converted.currency.strip().upper() != target:
            raise ValueError("exchange-rate quote currency must match the converted quote")
        if isinstance(rate.rate, bool) or not isinstance(rate.rate, (int, float)) or not isfinite(rate.rate) or rate.rate <= 0:
            raise ValueError("exchange rate must be finite and positive")
        if base == target and rate.rate != 1:
            raise ValueError("identity exchange rates must equal 1")
        if not isinstance(rate.source, str) or not rate.source.strip():
            raise ValueError("exchange-rate source must not be empty")
        if rate.rate_date is not None and not isinstance(rate.rate_date, date):
            raise ValueError("exchange-rate rate_date must be a date or None")
        if not isinstance(rate.fetched_at, datetime) or rate.fetched_at.tzinfo is None or rate.fetched_at.utcoffset() is None:
            raise ValueError("exchange-rate fetched_at must be timezone-aware")
        expected = convert_supplier_quote_with_rate(
            original, exchange_rate=rate
        ).converted_quote
        if converted != expected:
            raise ValueError("converted quote does not match the original quote and exchange rate")
        expected_cost = calculate_landed_cost(
            goods_cost=converted.goods_cost,
            freight=converted.freight,
            insurance=converted.insurance,
            duty_rate=converted.duty_rate,
            other_fees=converted.other_fees,
        )
        if item.landed_cost != expected_cost:
            raise ValueError("landed cost does not match the converted quote")

    workbook = openpyxl.Workbook()
    worksheet = workbook.active
    worksheet.title = "Normalized comparison"
    headers = [
        "rank",
        "supplier",
        "source_currency",
        "original_goods_cost",
        "original_freight",
        "original_insurance",
        "original_duty_rate",
        "original_other_fees",
        "target_currency",
        "fx_rate",
        "fx_rate_date",
        "fx_fetched_at_utc",
        "fx_source",
        "converted_goods_cost",
        "converted_freight",
        "converted_insurance",
        "converted_duty",
        "converted_other_fees",
        "landed_cost",
    ]
    worksheet.append(headers)

    for rank, item in enumerate(items, start=1):
        original = item.conversion.original_quote
        converted = item.conversion.converted_quote
        rate = item.conversion.exchange_rate
        cost = item.landed_cost
        worksheet.append([
            rank,
            item.supplier,
            original.currency,
            original.goods_cost,
            original.freight,
            original.insurance,
            original.duty_rate,
            original.other_fees,
            converted.currency,
            rate.rate,
            rate.rate_date.isoformat() if rate.rate_date else None,
            rate.fetched_at.astimezone(timezone.utc).isoformat(),
            rate.source,
            converted.goods_cost,
            converted.freight,
            converted.insurance,
            cost.duty,
            converted.other_fees,
            cost.total,
        ])

    for cell in worksheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="244062")
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions
    for column_cells in worksheet.columns:
        width = min(max(len(str(cell.value or "")) for cell in column_cells) + 2, 36)
        worksheet.column_dimensions[
            get_column_letter(column_cells[0].column)
        ].width = width

    notes = workbook.create_sheet("Methodology")
    notes.append(["Field", "Meaning"])
    notes.append(["Ranking", "Rows are ranked by landed cost, lowest first."])
    notes.append(["FX rate", "Target-currency units for one source-currency unit."])
    notes.append(["FX rate date", "Provider observation date; blank for identity rates."])
    notes.append(["FX fetched at", "UTC timestamp when the rate record was retrieved."])
    notes.append(["FX source", "Provider or identity-rate description recorded with the rate."])
    notes.append(["Duty rate", "Percentage retained from the original quote; duty is calculated on converted goods cost."])
    notes.append(["Landed cost", "Converted goods cost + freight + insurance + duty + other fees."])
    notes.append(["Rounding", "Amounts are exported as calculated; OpenTradeKit does not apply currency rounding."])
    for cell in notes[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="244062")
    notes.freeze_panes = "A2"
    notes.column_dimensions["A"].width = 24
    notes.column_dimensions["B"].width = 92

    workbook.save(file_path)
    workbook.close()

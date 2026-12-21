"""Excel import and export helpers for supplier quotes."""

from pathlib import Path
from typing import Iterable
from math import isfinite

from .calculations import calculate_landed_cost
from .suppliers import SupplierComparison, SupplierQuote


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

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



def save_trade_document_excel(document, file_path: str | Path) -> None:
    """Export a TradeDocument as a formatted, printable Excel workbook."""
    from .trade_documents import TradeDocument

    if not isinstance(document, TradeDocument):
        raise ValueError("document must be a TradeDocument")

    openpyxl = _openpyxl()
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    workbook = openpyxl.Workbook()
    sheet = workbook.active
    titles = {
        "commercial_invoice": "Commercial Invoice",
        "proforma_invoice": "Proforma Invoice",
        "packing_list": "Packing List",
    }
    sheet.title = titles[document.document_type][:31]
    sheet.sheet_view.showGridLines = False

    navy = "244062"
    light_blue = "D9EAF7"
    thin_gray = Side(style="thin", color="B7C9D6")

    sheet.merge_cells("A1:K1")
    sheet["A1"] = titles[document.document_type].upper()
    sheet["A1"].font = Font(size=16, bold=True, color="FFFFFF")
    sheet["A1"].fill = PatternFill("solid", fgColor=navy)
    sheet["A1"].alignment = Alignment(horizontal="center")
    sheet.row_dimensions[1].height = 30

    metadata = [
        ("Document number", document.document_number, "Issue date", document.issue_date.isoformat()),
        ("Seller", document.seller.name, "Buyer", document.buyer.name),
        ("Seller address", document.seller.address, "Buyer address", document.buyer.address),
        ("Seller country", document.seller.country, "Buyer country", document.buyer.country),
        ("Seller tax ID", document.seller.tax_id or "", "Buyer tax ID", document.buyer.tax_id or ""),
        ("Currency", document.currency, "Shipment reference", document.shipment_reference or ""),
        ("Incoterm", document.incoterm_code or "", "Named place", document.named_place or ""),
        ("Payment terms", document.payment_terms or "", "Notes", document.notes or ""),
    ]
    for row_num, values in enumerate(metadata, start=3):
        for col_num, value in zip((1, 2, 5, 6), values):
            cell = sheet.cell(row_num, col_num, value)
            if col_num in (1, 5):
                cell.font = Font(bold=True, color=navy)
                cell.fill = PatternFill("solid", fgColor=light_blue)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.merge_cells(start_row=row_num, start_column=2, end_row=row_num, end_column=4)
        sheet.merge_cells(start_row=row_num, start_column=6, end_row=row_num, end_column=8)

    header_row = 13
    if document.document_type == "packing_list":
        headers = ["No.", "Description", "Quantity", "Unit", "Packages",
                   "Net weight (kg)", "Gross weight (kg)", "HS code", "Country of origin"]
    else:
        headers = ["No.", "Description", "Quantity", "Unit", "Packages",
                   "Net weight (kg)", "Gross weight (kg)", "Unit price",
                   "Line total", "HS code", "Country of origin"]
    for col, header in enumerate(headers, start=1):
        cell = sheet.cell(header_row, col, header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=navy)
        cell.alignment = Alignment(wrap_text=True, vertical="center")
        cell.border = Border(bottom=thin_gray)
    sheet.row_dimensions[header_row].height = 30

    first_data_row = header_row + 1
    for index, item in enumerate(document.items, start=1):
        row = first_data_row + index - 1
        if document.document_type == "packing_list":
            values = [index, item.description, float(item.quantity), item.unit,
                      item.packages, float(item.net_weight_kg) if item.net_weight_kg is not None else None,
                      float(item.gross_weight_kg) if item.gross_weight_kg is not None else None,
                      item.hs_code, item.country_of_origin]
        else:
            values = [index, item.description, float(item.quantity), item.unit,
                      item.packages,
                      float(item.net_weight_kg) if item.net_weight_kg is not None else None,
                      float(item.gross_weight_kg) if item.gross_weight_kg is not None else None,
                      float(item.unit_price), float(item.line_total), item.hs_code,
                      item.country_of_origin]
        for col, value in enumerate(values, start=1):
            cell = sheet.cell(row, col, value)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(bottom=thin_gray)
            if col in (3, 5, 6, 7) and isinstance(value, (int, float)):
                cell.number_format = '#,##0.00'

    last_data_row = first_data_row + len(document.items) - 1
    total_row = last_data_row + 2
    if document.document_type == "packing_list":
        sheet.cell(total_row, 2, "TOTAL").font = Font(bold=True)
        for col in (3, 5, 6, 7):
            letter = get_column_letter(col)
            cell = sheet.cell(total_row, col, f"=SUM({letter}{first_data_row}:{letter}{last_data_row})")
            cell.font = Font(bold=True)
            cell.number_format = '#,##0.00'
        sheet.cell(total_row + 2, 2, "Total packages / weights are shown only when line data is provided.")
    else:
        sheet.cell(total_row, 5, "TOTAL").font = Font(bold=True)
        total = sheet.cell(total_row, 9, f"=SUM(I{first_data_row}:I{last_data_row})")
        total.font = Font(bold=True)
        total.number_format = '#,##0.00'
        sheet.cell(total_row + 1, 8, "Currency")
        sheet.cell(total_row + 1, 9, document.currency)

    footer_row = total_row + (4 if document.document_type == "packing_list" else 3)
    sheet.merge_cells(start_row=footer_row, start_column=1, end_row=footer_row, end_column=11)
    sheet.cell(footer_row, 1, "Prepared from supplied transaction data. Verify all details and applicable documentary requirements before use.")
    sheet.cell(footer_row, 1).font = Font(italic=True, color="666666", size=9)
    sheet.cell(footer_row, 1).alignment = Alignment(wrap_text=True)
    sheet.freeze_panes = f"A{first_data_row}"
    sheet.print_title_rows = f"1:{header_row}"
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True

    widths = [8, 32, 14, 13, 12, 16, 17, 16, 17, 18, 22]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.sheet_properties.pageSetUpPr.autoPageBreaks = False

    workbook.save(file_path)
    workbook.close()


def load_trade_document_excel(
    file_path: str | Path,
    *,
    sheet_name: str | None = None,
):
    """Load a trade document workbook produced by save_trade_document_excel.

    The importer reads the documented OpenTradeKit worksheet layout and
    validates line numbering, required metadata, and invoice line totals.
    It does not import arbitrary third-party invoice templates.
    """
    from datetime import date, datetime
    from decimal import Decimal, InvalidOperation
    from .trade_documents import TradeDocument, TradeLineItem, TradeParty

    openpyxl = _openpyxl()
    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        if sheet_name is None:
            if len(workbook.worksheets) != 1:
                raise ValueError("workbook must contain exactly one worksheet unless sheet_name is specified")
            sheet = workbook.worksheets[0]
        elif not isinstance(sheet_name, str) or not sheet_name.strip():
            raise ValueError("sheet_name must be a non-empty worksheet name")
        elif sheet_name not in workbook.sheetnames:
            raise ValueError(f"worksheet not found: {sheet_name}")
        else:
            sheet = workbook[sheet_name]

        titles = {
            "COMMERCIAL INVOICE": "commercial_invoice",
            "PROFORMA INVOICE": "proforma_invoice",
            "PACKING LIST": "packing_list",
        }
        title = sheet["A1"].value
        if not isinstance(title, str) or title.strip().upper() not in titles:
            raise ValueError("worksheet does not contain a recognized OpenTradeKit trade document title")
        document_type = titles[title.strip().upper()]

        def required_text(cell_ref: str, field: str) -> str:
            value = sheet[cell_ref].value
            if value is None or not str(value).strip():
                raise ValueError(f"{field} is missing from cell {cell_ref}")
            return str(value).strip()

        def optional_text(cell_ref: str) -> str | None:
            value = sheet[cell_ref].value
            return None if value is None or not str(value).strip() else str(value).strip()

        raw_date = sheet["F3"].value
        if isinstance(raw_date, datetime):
            issue_date = raw_date.date()
        elif isinstance(raw_date, date):
            issue_date = raw_date
        elif isinstance(raw_date, str):
            try:
                issue_date = date.fromisoformat(raw_date.strip())
            except ValueError as exc:
                raise ValueError("Issue date must be an Excel date or ISO date string") from exc
        else:
            raise ValueError("Issue date is missing or invalid")

        seller = TradeParty(
            required_text("B4", "seller name"),
            required_text("B5", "seller address"),
            required_text("B6", "seller country"),
            optional_text("B7"),
        )
        buyer = TradeParty(
            required_text("F4", "buyer name"),
            required_text("F5", "buyer address"),
            required_text("F6", "buyer country"),
            optional_text("F7"),
        )
        currency = required_text("B8", "currency")

        header_row = 13
        expected_headers = (
            ["No.", "Description", "Quantity", "Unit", "Packages",
             "Net weight (kg)", "Gross weight (kg)", "HS code", "Country of origin"]
            if document_type == "packing_list"
            else ["No.", "Description", "Quantity", "Unit", "Packages",
                  "Net weight (kg)", "Gross weight (kg)", "Unit price",
                  "Line total", "HS code", "Country of origin"]
        )
        actual_headers = [sheet.cell(header_row, col).value for col in range(1, len(expected_headers) + 1)]
        if actual_headers != expected_headers:
            raise ValueError("worksheet line-item headers do not match the OpenTradeKit trade document format")

        items = []
        for row_number in range(header_row + 1, sheet.max_row + 1):
            values = [sheet.cell(row_number, col).value for col in range(1, len(expected_headers) + 1)]
            if all(value is None for value in values):
                continue
            if values[0] is None:
                # The exporter places summary and explanatory rows after the
                # contiguous line-item block. A populated description without
                # a line number is still treated as malformed input.
                description = values[1]
                if description is None or str(description).strip() == "":
                    continue
                if str(description).strip().upper() == "TOTAL" or str(description).startswith("Total packages"):
                    continue
                raise ValueError(f"Missing line number in Excel row {row_number}")
            if isinstance(values[0], str) and values[0].startswith("Prepared from supplied"):
                break
            if not isinstance(values[0], int) or isinstance(values[0], bool) or values[0] != len(items) + 1:
                raise ValueError(f"Invalid line number in Excel row {row_number}")

            def numeric(value, field):
                if value is None or isinstance(value, bool):
                    raise ValueError(f"{field} must be a finite number")
                try:
                    result = Decimal(str(value))
                except (InvalidOperation, TypeError, ValueError) as exc:
                    raise ValueError(f"{field} must be a finite number") from exc
                if not result.is_finite():
                    raise ValueError(f"{field} must be a finite number")
                return result

            try:
                if document_type == "packing_list":
                    packages_raw = values[4]
                    if packages_raw is None:
                        packages = None
                    elif isinstance(packages_raw, bool) or not isinstance(packages_raw, int):
                        raise ValueError("packages must be an integer")
                    else:
                        packages = packages_raw
                    item = TradeLineItem(
                        description=required_text(f"B{row_number}", "description"),
                        quantity=numeric(values[2], "quantity"),
                        unit=required_text(f"D{row_number}", "unit"),
                        unit_price=0,
                        packages=packages,
                        net_weight_kg=numeric(values[5], "net weight") if values[5] is not None else None,
                        gross_weight_kg=numeric(values[6], "gross weight") if values[6] is not None else None,
                        hs_code=str(values[7]).strip() if values[7] is not None else None,
                        country_of_origin=str(values[8]).strip() if values[8] is not None else None,
                    )
                else:
                    item = TradeLineItem(
                        description=required_text(f"B{row_number}", "description"),
                        quantity=numeric(values[2], "quantity"),
                        unit=required_text(f"D{row_number}", "unit"),
                        packages=(
                            None if values[4] is None else
                            int(values[4]) if isinstance(values[4], int) and not isinstance(values[4], bool)
                            else (_ for _ in ()).throw(ValueError("packages must be an integer"))
                        ),
                        net_weight_kg=numeric(values[5], "net weight") if values[5] is not None else None,
                        gross_weight_kg=numeric(values[6], "gross weight") if values[6] is not None else None,
                        unit_price=numeric(values[7], "unit price"),
                        hs_code=str(values[9]).strip() if values[9] is not None else None,
                        country_of_origin=str(values[10]).strip() if values[10] is not None else None,
                    )
                    exported_total = numeric(values[8], "line total")
                    if exported_total != item.line_total:
                        raise ValueError("line total does not match quantity multiplied by unit price")
                items.append(item)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid data in Excel row {row_number}: {exc}") from exc

        if not items:
            raise ValueError("worksheet contains no trade document line items")

        return TradeDocument(
            document_type=document_type,
            document_number=required_text("B3", "document number"),
            issue_date=issue_date,
            seller=seller,
            buyer=buyer,
            currency=currency,
            items=tuple(items),
            incoterm_code=optional_text("B9"),
            named_place=optional_text("F9"),
            payment_terms=optional_text("B10"),
            shipment_reference=optional_text("F8"),
            notes=optional_text("F10"),
        )
    finally:
        workbook.close()

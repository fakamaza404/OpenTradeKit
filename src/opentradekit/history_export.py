"""Export filtered desktop history records to portable CSV and Excel files."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable, Mapping, Any


HEADERS = [
    "record_type", "record_id", "created_at_utc", "project", "name",
    "currency", "amount", "goods_cost", "freight", "insurance",
    "duty_rate", "other_fees", "calculation_inputs",
]


def _rows(records: Iterable[Mapping[str, Any]]) -> list[list[str | int | None]]:
    rows = []
    for record in records:
        data = record["data"]
        is_calculation = record["kind"] == "calculation"
        inputs = data.get("inputs_json", "") if is_calculation else ""
        rows.append([
            "Import cost calculation" if is_calculation else "Supplier quote",
            data.get("id"),
            record.get("date", ""),
            record.get("project_name") or "",
            record.get("name", ""),
            data.get("currency", ""),
            data.get("total") if is_calculation else data.get("goods_cost"),
            "" if is_calculation else data.get("goods_cost", ""),
            "" if is_calculation else data.get("freight", ""),
            "" if is_calculation else data.get("insurance", ""),
            "" if is_calculation else data.get("duty_rate", ""),
            "" if is_calculation else data.get("other_fees", ""),
            inputs,
        ])
    return rows


def export_history_csv(records: Iterable[Mapping[str, Any]], destination: str | Path) -> Path:
    target = Path(destination)
    rows = _rows(records)
    with target.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(HEADERS)
        writer.writerows(rows)
    return target


def export_history_excel(records: Iterable[Mapping[str, Any]], destination: str | Path) -> Path:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        from openpyxl.utils import get_column_letter
    except ImportError as exc:
        raise ImportError("Excel export requires openpyxl. Install OpenTradeKit with the desktop extra.") from exc

    target = Path(destination)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "History"
    sheet.append(HEADERS)
    for row in _rows(records):
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="243B5A")
    for column in sheet.columns:
        letter = get_column_letter(column[0].column)
        width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 12), 42)
        sheet.column_dimensions[letter].width = width
    workbook.save(target)
    return target

import csv

from opentradekit.history_export import export_history_csv, export_history_excel


def sample_records():
    return [
        {
            "kind": "calculation", "date": "2026-12-22T10:00:00+00:00",
            "name": "Import cost", "currency": "USD", "amount": "1250.50",
            "project_name": "Machinery import",
            "data": {"id": 7, "created_at": "2026-12-22T10:00:00+00:00",
                     "currency": "USD", "total": "1250.50",
                     "inputs_json": '{"goods_cost": "1000"}', "project_id": 2},
        },
        {
            "kind": "quote", "date": "2026-12-21T09:00:00+00:00",
            "name": "Supplier A", "currency": "EUR", "amount": "900",
            "project_name": "",
            "data": {"id": 8, "created_at": "2026-12-21T09:00:00+00:00",
                     "currency": "EUR", "goods_cost": "900", "freight": "40",
                     "insurance": "5", "duty_rate": "0.05", "other_fees": "10",
                     "project_id": None},
        },
    ]


def test_history_csv_exports_record_types_and_project_names(tmp_path):
    destination = tmp_path / "history.csv"
    export_history_csv(sample_records(), destination)

    with destination.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))

    assert len(rows) == 2
    assert rows[0]["record_type"] == "Import cost calculation"
    assert rows[0]["project"] == "Machinery import"
    assert rows[0]["calculation_inputs"] == '{"goods_cost": "1000"}'
    assert rows[1]["record_type"] == "Supplier quote"
    assert rows[1]["freight"] == "40"


def test_history_excel_exports_rows_and_filterable_header(tmp_path):
    openpyxl = __import__("pytest").importorskip("openpyxl")
    from openpyxl import load_workbook

    destination = tmp_path / "history.xlsx"
    export_history_excel(sample_records(), destination)

    workbook = load_workbook(destination, read_only=False)
    sheet = workbook["History"]
    assert sheet.max_row == 3
    assert sheet["A2"].value == "Import cost calculation"
    assert sheet["D2"].value == "Machinery import"
    assert sheet["A3"].value == "Supplier quote"
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref == sheet.dimensions

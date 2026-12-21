import pytest

openpyxl = pytest.importorskip("openpyxl")

from opentradekit import (
    SupplierQuote,
    compare_suppliers,
    load_supplier_quotes_excel,
    save_supplier_comparisons_excel,
)


def test_load_supplier_quotes_excel(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["supplier", "currency", "goods_cost", "freight", "duty_rate"])
    sheet.append(["Supplier A", "USD", 1000, 100, 0.05])
    sheet.append(["Supplier B", "USD", 900, 80, 0.05])
    workbook.save(path)

    quotes = load_supplier_quotes_excel(path)

    assert quotes == [
        SupplierQuote("Supplier A", "USD", 1000, freight=100, duty_rate=0.05),
        SupplierQuote("Supplier B", "USD", 900, freight=80, duty_rate=0.05),
    ]


def test_excel_optional_columns_default_to_zero(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(["supplier", "currency", "goods_cost"])
    sheet.append(["Supplier A", "USD", 250])
    workbook.save(path)

    quote = load_supplier_quotes_excel(path)[0]
    assert quote.freight == 0
    assert quote.insurance == 0
    assert quote.duty_rate == 0
    assert quote.other_fees == 0


def test_excel_can_select_named_worksheet(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.title = "Notes"
    sheet = workbook.create_sheet("Offers")
    sheet.append(["supplier", "currency", "goods_cost"])
    sheet.append(["Supplier A", "EUR", 500])
    workbook.save(path)

    assert load_supplier_quotes_excel(path, sheet_name="Offers")[0].supplier == "Supplier A"


def test_excel_rejects_missing_columns(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["supplier", "currency"])
    workbook.active.append(["Supplier A", "USD"])
    workbook.save(path)

    with pytest.raises(ValueError, match="Missing required Excel columns"):
        load_supplier_quotes_excel(path)


def test_excel_rejects_invalid_numeric_values_with_row_number(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["supplier", "currency", "goods_cost"])
    workbook.active.append(["Supplier A", "USD", "not-a-number"])
    workbook.save(path)

    with pytest.raises(ValueError, match="Excel row 2"):
        load_supplier_quotes_excel(path)


def test_save_supplier_comparisons_excel(tmp_path):
    path = tmp_path / "comparison.xlsx"
    quotes = [
        SupplierQuote("Supplier A", "USD", 1000, freight=100),
        SupplierQuote("Supplier B", "USD", 900, freight=50),
    ]

    save_supplier_comparisons_excel(compare_suppliers(quotes), path)

    workbook = openpyxl.load_workbook(path, data_only=True)
    sheet = workbook["Supplier comparison"]
    assert sheet.freeze_panes == "A2"
    assert sheet["A2"].value == "Supplier B"
    assert sheet["H2"].value == 950
    assert sheet.auto_filter.ref == "A1:H3"
    workbook.close()


def test_save_excel_rejects_invalid_items(tmp_path):
    with pytest.raises(ValueError, match="SupplierComparison"):
        save_supplier_comparisons_excel([object()], tmp_path / "bad.xlsx")

import pytest
from dataclasses import replace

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



from datetime import date, datetime, timezone

from opentradekit import (
    ExchangeRate,
    compare_suppliers_in_currency,
    save_normalized_supplier_comparisons_excel,
)


def test_export_normalized_comparison_includes_original_and_fx_audit(tmp_path):
    path = tmp_path / "normalized.xlsx"
    quotes = [
        SupplierQuote("Supplier USD", "USD", 100, freight=10, duty_rate=0.1),
        SupplierQuote("Supplier CNY", "CNY", 750, freight=15, duty_rate=0.1),
    ]
    rates = [
        ExchangeRate(
            "USD", "CNY", 7.2, date(2026, 12, 18),
            datetime(2026, 12, 21, tzinfo=timezone.utc), "Test provider",
        ),
        ExchangeRate(
            "CNY", "CNY", 1.0, None,
            datetime(2026, 12, 21, tzinfo=timezone.utc), "Identity (no external rate)",
        ),
    ]
    results = compare_suppliers_in_currency(
        quotes, exchange_rates=rates, target_currency="CNY"
    )

    save_normalized_supplier_comparisons_excel(results, path)

    workbook = openpyxl.load_workbook(path, data_only=True)
    sheet = workbook["Normalized comparison"]
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref == "A1:S3"
    assert sheet["B2"].value == "Supplier CNY"
    assert sheet["C2"].value == "CNY"
    assert sheet["J2"].value == 1
    assert sheet["K2"].value is None
    assert sheet["M2"].value == "Identity (no external rate)"
    usd_row = 3
    assert sheet[f"B{usd_row}"].value == "Supplier USD"
    assert sheet[f"C{usd_row}"].value == "USD"
    assert sheet[f"D{usd_row}"].value == 100
    assert sheet[f"I{usd_row}"].value == "CNY"
    assert sheet[f"J{usd_row}"].value == 7.2
    assert sheet[f"K{usd_row}"].value == "2026-12-18"
    assert sheet[f"M{usd_row}"].value == "Test provider"
    assert sheet[f"N{usd_row}"].value == pytest.approx(720)
    assert sheet[f"S{usd_row}"].value == pytest.approx(871.2)
    assert workbook["Methodology"]["B2"].value.startswith("Rows are ranked")
    workbook.close()


def test_export_normalized_comparison_accepts_single_target_currency(tmp_path):
    quotes = [
        SupplierQuote("Supplier USD", "USD", 100),
        SupplierQuote("Supplier EUR", "EUR", 100),
    ]
    rates = [
        ExchangeRate("USD", "CNY", 7.2, date(2026, 12, 18),
                     datetime(2026, 12, 21, tzinfo=timezone.utc), "test"),
        ExchangeRate("EUR", "CNY", 7.8, date(2026, 12, 18),
                     datetime(2026, 12, 21, tzinfo=timezone.utc), "test"),
    ]
    results = compare_suppliers_in_currency(
        quotes, exchange_rates=rates, target_currency="CNY"
    )
    # A valid result set always shares one target currency.
    assert len({item.currency for item in results}) == 1
    save_normalized_supplier_comparisons_excel(results, tmp_path / "valid.xlsx")


def test_export_normalized_comparison_rejects_empty_list(tmp_path):
    with pytest.raises(ValueError, match="at least one"):
        save_normalized_supplier_comparisons_excel([], tmp_path / "empty.xlsx")



def test_export_normalized_comparison_rejects_inconsistent_fx_currency(tmp_path):
    quote = SupplierQuote("Supplier USD", "USD", 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.2, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "test",
    )
    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )[0]
    bad_converted = replace(result.conversion.converted_quote, currency="EUR")
    bad_conversion = replace(result.conversion, converted_quote=bad_converted)
    bad_result = replace(result, conversion=bad_conversion)

    with pytest.raises(ValueError, match="quote currency must match"):
        save_normalized_supplier_comparisons_excel(
            [bad_result], tmp_path / "bad_currency.xlsx"
        )


def test_export_normalized_comparison_rejects_inconsistent_landed_cost(tmp_path):
    quote = SupplierQuote("Supplier USD", "USD", 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.2, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "test",
    )
    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )[0]
    bad_result = replace(
        result,
        landed_cost=replace(result.landed_cost, other_fees=99),
    )

    with pytest.raises(ValueError, match="Landed cost does not match|landed cost does not match"):
        save_normalized_supplier_comparisons_excel(
            [bad_result], tmp_path / "bad_landed_cost.xlsx"
        )



def test_normalized_excel_export_converts_fx_timestamp_to_utc(tmp_path):
    from datetime import timedelta

    quote = SupplierQuote("Supplier USD", "USD", 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.2, date(2026, 12, 18),
        datetime(2026, 12, 21, 15, 0, tzinfo=timezone(timedelta(hours=5))),
        "test",
    )
    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )
    path = tmp_path / "utc_timestamp.xlsx"

    save_normalized_supplier_comparisons_excel(result, path)

    workbook = openpyxl.load_workbook(path, data_only=True)
    assert workbook["Normalized comparison"]["L2"].value == "2026-12-21T10:00:00+00:00"
    workbook.close()



def test_excel_rejects_boolean_sheet_index(tmp_path):
    path = tmp_path / "quotes.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["supplier", "currency", "goods_cost"])
    workbook.active.append(["Supplier A", "USD", 100])
    workbook.save(path)

    with pytest.raises(ValueError, match="sheet_name"):
        load_supplier_quotes_excel(path, sheet_name=True)


def test_normalized_excel_export_rejects_boolean_exchange_rate(tmp_path):
    quote = SupplierQuote("Supplier USD", "USD", 100)
    rate = ExchangeRate(
        "USD", "CNY", 7.2, date(2026, 12, 18),
        datetime(2026, 12, 21, tzinfo=timezone.utc), "test",
    )
    result = compare_suppliers_in_currency(
        [quote], exchange_rates=[rate], target_currency="CNY"
    )[0]
    malformed_rate = replace(result.conversion.exchange_rate, rate=True)
    malformed_conversion = replace(result.conversion, exchange_rate=malformed_rate)
    malformed_result = replace(result, conversion=malformed_conversion)

    with pytest.raises(ValueError, match="finite and positive"):
        save_normalized_supplier_comparisons_excel(
            [malformed_result], tmp_path / "invalid_rate.xlsx"
        )


def test_excel_import_rejects_boolean_amounts(tmp_path):
    path = tmp_path / "boolean_amount.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active.append(["supplier", "currency", "goods_cost"])
    workbook.active.append(["Supplier A", "USD", True])
    workbook.save(path)

    with pytest.raises(ValueError, match="boolean"):
        load_supplier_quotes_excel(path)

from datetime import date

from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    save_trade_document_excel,
    load_trade_document_excel,
)


def _sample_document(document_type="commercial_invoice"):
    seller = TradeParty("Exporter Ltd", "1 Export Road", "China")
    buyer = TradeParty("Importer LLC", "2 Import Street", "Turkmenistan")
    item = TradeLineItem(
        "Industrial pump", 2, "pcs",
        125.5 if document_type != "packing_list" else 0,
        packages=2, net_weight_kg=18, gross_weight_kg=20,
        hs_code="841370", country_of_origin="China",
    )
    return TradeDocument(
        document_type, "DOC-2026-01", date(2026, 12, 21),
        seller, buyer, "USD", (item,),
        incoterm_code="CIP", named_place="Ashgabat, Turkmenistan",
    )


def test_trade_document_excel_invoice_layout_and_formula(tmp_path):
    path = tmp_path / "invoice.xlsx"
    save_trade_document_excel(_sample_document(), path)
    workbook = openpyxl.load_workbook(path, data_only=False)
    sheet = workbook["Commercial Invoice"]
    assert sheet["A1"].value == "COMMERCIAL INVOICE"
    assert sheet["A3"].value == "Document number"
    assert sheet["B3"].value == "DOC-2026-01"
    assert sheet["A13"].value == "No."
    assert sheet["B14"].value == "Industrial pump"
    assert sheet["F14"].value == 251
    assert sheet["F16"].value == "=SUM(F14:F14)"
    assert sheet.freeze_panes == "A14"
    assert sheet.page_setup.orientation == "landscape"
    workbook.close()


def test_trade_document_excel_packing_list_has_weights_and_no_price(tmp_path):
    path = tmp_path / "packing.xlsx"
    save_trade_document_excel(_sample_document("packing_list"), path)
    workbook = openpyxl.load_workbook(path, data_only=False)
    sheet = workbook["Packing List"]
    assert sheet["A1"].value == "PACKING LIST"
    assert sheet["E13"].value == "Packages"
    assert sheet["F14"].value == 18
    assert sheet["G14"].value == 20
    assert sheet["F16"].value == "=SUM(F14:F14)"
    assert "Unit price" not in [cell.value for cell in sheet[13]]
    workbook.close()


def test_trade_document_excel_rejects_non_document(tmp_path):
    with pytest.raises(ValueError, match="TradeDocument"):
        save_trade_document_excel(object(), tmp_path / "invalid.xlsx")


def test_trade_document_excel_round_trip_invoice(tmp_path):
    original = _sample_document()
    path = tmp_path / "invoice_roundtrip.xlsx"
    save_trade_document_excel(original, path)
    restored = load_trade_document_excel(path)
    assert restored == original


def test_trade_document_excel_round_trip_packing_list(tmp_path):
    original = _sample_document("packing_list")
    path = tmp_path / "packing_roundtrip.xlsx"
    save_trade_document_excel(original, path)
    restored = load_trade_document_excel(path)
    assert restored == original


def test_trade_document_excel_import_rejects_modified_line_total(tmp_path):
    path = tmp_path / "tampered_invoice.xlsx"
    save_trade_document_excel(_sample_document(), path)
    workbook = openpyxl.load_workbook(path)
    sheet = workbook["Commercial Invoice"]
    sheet["F14"] = 999
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="line total"):
        load_trade_document_excel(path)


def test_trade_document_excel_import_requires_opentradekit_layout(tmp_path):
    path = tmp_path / "other.xlsx"
    workbook = openpyxl.Workbook()
    workbook.active["A1"] = "Invoice"
    workbook.save(path)
    workbook.close()

    with pytest.raises(ValueError, match="recognized OpenTradeKit"):
        load_trade_document_excel(path)


def test_trade_document_excel_preserves_cyrillic_and_long_item_table(tmp_path):
    seller = TradeParty("Экспортёр ООО", "ул. Туркменбаши, 10", "Туркменистан")
    buyer = TradeParty("Импортёр Ltd", "Moscow, Russia", "Россия")
    original = TradeDocument(
        "commercial_invoice",
        "КС-2026-001",
        date(2026, 12, 22),
        seller,
        buyer,
        "USD",
        tuple(
            TradeLineItem(
                f"Запасная часть №{index:03d}",
                "1.5",
                "шт.",
                "12.34",
                hs_code="841370",
                country_of_origin="Китай",
            )
            for index in range(1, 81)
        ),
    )
    path = tmp_path / "cyrillic_long_invoice.xlsx"

    save_trade_document_excel(original, path)
    workbook = openpyxl.load_workbook(path, data_only=False)
    sheet = workbook["Commercial Invoice"]
    assert sheet["B3"].value == "КС-2026-001"
    assert sheet["B14"].value == "Запасная часть №001"
    assert sheet["B93"].value == "Запасная часть №080"
    workbook.close()

    restored = load_trade_document_excel(path)
    assert restored == original

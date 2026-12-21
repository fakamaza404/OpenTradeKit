"""End-to-end tests for common OpenTradeKit user workflows."""

from datetime import date, datetime, timezone

import pytest

from opentradekit import (
    ExchangeRate,
    SupplierQuote,
    TradeDocument,
    TradeLineItem,
    TradeParty,
    compare_suppliers,
    compare_suppliers_in_currency,
    convert_supplier_quote_with_rate,
    export_trade_document_csv,
    export_trade_document_pdf,
    import_trade_document_csv,
    load_quote_conversions_csv,
    load_supplier_quotes_csv,
    load_trade_document_excel,
    save_normalized_supplier_comparisons_excel,
    save_quote_conversions_csv,
    save_supplier_comparisons_csv,
    save_supplier_comparisons_excel,
    save_trade_document_excel,
)


def test_supplier_quote_to_comparison_csv_and_excel_workflow(tmp_path):
    source = tmp_path / "supplier_quotes.csv"
    source.write_text(
        "supplier,currency,goods_cost,freight,insurance,duty_rate,other_fees\n"
        "Supplier A,USD,1000,100,20,0.05,30\n"
        "Supplier B,USD,950,180,0,0.05,20\n",
        encoding="utf-8",
    )

    quotes = load_supplier_quotes_csv(source)
    comparison = compare_suppliers(quotes)
    assert [item.supplier for item in comparison] == ["Supplier A", "Supplier B"]

    csv_output = tmp_path / "comparison.csv"
    xlsx_output = tmp_path / "comparison.xlsx"
    save_supplier_comparisons_csv(comparison, csv_output)
    save_supplier_comparisons_excel(comparison, xlsx_output)

    assert "Supplier A" in csv_output.read_text(encoding="utf-8")
    openpyxl = pytest.importorskip("openpyxl")
    workbook = openpyxl.load_workbook(xlsx_output, data_only=True)
    try:
        sheet = workbook["Supplier comparison"]
        assert sheet["A2"].value == "Supplier A"
        assert sheet["H2"].value == pytest.approx(comparison[0].landed_cost.total)
    finally:
        workbook.close()


def test_dated_fx_conversion_to_auditable_csv_and_excel_workflow(tmp_path):
    quotes = [
        SupplierQuote("Supplier USD", "USD", 100, freight=10),
        SupplierQuote("Supplier EUR", "EUR", 90, freight=5),
    ]
    rates = [
        ExchangeRate(
            "USD", "CNY", 7.1, date(2026, 12, 18),
            datetime(2026, 12, 21, 9, tzinfo=timezone.utc), "Test provider",
        ),
        ExchangeRate(
            "EUR", "CNY", 8.2, date(2026, 12, 18),
            datetime(2026, 12, 21, 9, tzinfo=timezone.utc), "Test provider",
        ),
    ]
    normalized = compare_suppliers_in_currency(
        quotes, exchange_rates=rates, target_currency="CNY"
    )
    assert [item.supplier for item in normalized] == ["Supplier USD", "Supplier EUR"]

    conversions = [
        convert_supplier_quote_with_rate(quote, exchange_rate=rate)
        for quote, rate in zip(quotes, rates)
    ]
    conversion_csv = tmp_path / "fx_audit.csv"
    save_quote_conversions_csv(conversions, conversion_csv)
    restored = load_quote_conversions_csv(conversion_csv)
    assert restored == conversions

    comparison_xlsx = tmp_path / "normalized_comparison.xlsx"
    save_normalized_supplier_comparisons_excel(normalized, comparison_xlsx)
    openpyxl = pytest.importorskip("openpyxl")
    workbook = openpyxl.load_workbook(comparison_xlsx, data_only=True)
    try:
        assert "Normalized comparison" in workbook.sheetnames
        assert "Methodology" in workbook.sheetnames
        sheet = workbook["Normalized comparison"]
        assert sheet["B2"].value == "Supplier USD"
        assert sheet["L2"].value == "Test provider"
    finally:
        workbook.close()


def test_trade_document_create_export_import_across_formats(tmp_path):
    seller = TradeParty("Exporter Ltd", "1 Port Road", "China", "CN-001")
    buyer = TradeParty("Importer LLC", "2 Central Avenue", "Turkmenistan")
    document = TradeDocument(
        "commercial_invoice",
        "INV-E2E-001",
        date(2026, 12, 21),
        seller,
        buyer,
        "USD",
        (
            TradeLineItem(
                "Industrial pump", "2", "pcs", "125.50",
                hs_code="841370", country_of_origin="China",
                packages=2, net_weight_kg="18.25", gross_weight_kg="20",
            ),
        ),
        incoterm_code="CIP",
        named_place="Ashgabat, Turkmenistan",
        payment_terms="30% advance, balance before shipment",
        shipment_reference="SHIP-E2E-001",
    )

    csv_path = tmp_path / "invoice.csv"
    export_trade_document_csv(document, csv_path)
    assert import_trade_document_csv(csv_path) == document

    xlsx_path = tmp_path / "invoice.xlsx"
    save_trade_document_excel(document, xlsx_path)
    assert load_trade_document_excel(xlsx_path) == document

    pdf_path = tmp_path / "invoice.pdf"
    export_trade_document_pdf(document, pdf_path)
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 0

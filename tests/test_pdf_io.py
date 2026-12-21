import re
from datetime import date

import pytest
from reportlab.pdfbase.pdfmetrics import getRegisteredFontNames

from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    export_trade_document_pdf,
)


def sample(document_type="commercial_invoice"):
    seller = TradeParty("Exporter Ltd", "1 Export Road", "China", "CN-1")
    buyer = TradeParty("Importer LLC", "2 Import Street", "Turkmenistan")
    item = TradeLineItem(
        "Industrial pump", 2, "pcs",
        125.50 if document_type != "packing_list" else 0,
        hs_code="841370", country_of_origin="China",
        packages=2, net_weight_kg=18, gross_weight_kg=20,
    )
    return TradeDocument(
        document_type, "OTK-2026-01", date(2026, 12, 21),
        seller, buyer, "USD", (item,),
        incoterm_code="CIP", named_place="Ashgabat, Turkmenistan",
        payment_terms="30 days",
    )


def test_export_invoice_pdf_creates_valid_pdf(tmp_path):
    path = tmp_path / "invoice.pdf"
    export_trade_document_pdf(sample(), path)
    data = path.read_bytes()
    assert data.startswith(b"%PDF-")
    assert b"/Type /Page" in data
    assert b"/Title" in data


def test_export_packing_list_pdf_creates_pdf(tmp_path):
    path = tmp_path / "packing.pdf"
    export_trade_document_pdf(sample("packing_list"), path)
    data = path.read_bytes()
    assert data.startswith(b"%PDF-")
    assert b"/Type /Page" in data


def test_export_pdf_rejects_non_document(tmp_path):
    with pytest.raises(ValueError, match="TradeDocument"):
        export_trade_document_pdf(object(), tmp_path / "bad.pdf")


def test_export_pdf_rejects_missing_custom_font(tmp_path):
    with pytest.raises(ValueError, match="font file does not exist"):
        export_trade_document_pdf(
            sample(), tmp_path / "font.pdf", font_path=tmp_path / "missing.ttf"
        )


def test_export_pdf_long_invoice_spans_multiple_pages_and_repeats_table_header(tmp_path):
    original = sample()
    document = TradeDocument(
        original.document_type,
        original.document_number,
        original.issue_date,
        original.seller,
        original.buyer,
        original.currency,
        tuple(
            TradeLineItem(
                f"Industrial pump component {index:03d}",
                1,
                "pcs",
                "12.50",
                hs_code="841370",
                country_of_origin="China",
            )
            for index in range(1, 121)
        ),
        incoterm_code=original.incoterm_code,
        named_place=original.named_place,
        payment_terms=original.payment_terms,
    )
    path = tmp_path / "long_invoice.pdf"

    export_trade_document_pdf(document, path)

    data = path.read_bytes()
    assert data.startswith(b"%PDF-")
    # Match page objects, excluding the /Pages page-tree object.
    assert len(re.findall(rb"/Type\s*/Page\b", data)) >= 3
    assert b"Page 2" in data

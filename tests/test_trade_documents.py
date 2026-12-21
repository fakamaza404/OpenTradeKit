from datetime import date
from decimal import Decimal

import pytest

from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    export_trade_document_csv,
)


@pytest.fixture
def parties():
    return (
        TradeParty("Seller Ltd", "1 Export Road", "China", "CN123"),
        TradeParty("Buyer LLC", "2 Import Street", "Turkmenistan"),
    )


def test_commercial_invoice_calculates_totals_and_accepts_incoterm(parties):
    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-2026-001", date(2026, 12, 21),
        seller, buyer, "usd",
        (
            TradeLineItem("Pump", "2", "pcs", "125.50", hs_code="841370",
                          country_of_origin="China", packages=2,
                          net_weight_kg="18", gross_weight_kg="20"),
            TradeLineItem("Valve", "3", "pcs", "10", packages=1,
                          net_weight_kg="3", gross_weight_kg="4"),
        ),
        incoterm_code="CIP", named_place="Ashgabat, Turkmenistan",
        payment_terms="30% advance, balance before shipment",
    )
    assert document.currency == "USD"
    assert document.total_quantity == Decimal("5")
    assert document.total_amount == Decimal("281.00")
    assert document.total_packages == 3
    assert document.total_net_weight_kg == Decimal("21")
    assert document.total_gross_weight_kg == Decimal("24")


def test_proforma_invoice_has_amount_total(parties):
    seller, buyer = parties
    document = TradeDocument(
        "proforma_invoice", "PI-001", date(2026, 12, 21), seller, buyer,
        "EUR", (TradeLineItem("Textile", 10, "roll", "8.25"),),
    )
    assert document.total_amount == Decimal("82.50")


def test_packing_list_exposes_weights_but_no_invoice_total(parties):
    seller, buyer = parties
    document = TradeDocument(
        "packing_list", "PL-001", date(2026, 12, 21), seller, buyer, "USD",
        (TradeLineItem("Machine parts", 4, "carton", packages=4,
                       net_weight_kg="40", gross_weight_kg="46"),),
    )
    assert document.total_packages == 4
    assert document.total_gross_weight_kg == Decimal("46")
    with pytest.raises(ValueError, match="do not have an invoice total"):
        _ = document.total_amount


def test_packing_list_rejects_prices(parties):
    seller, buyer = parties
    with pytest.raises(ValueError, match="must not contain unit prices"):
        TradeDocument(
            "packing_list", "PL-002", date(2026, 12, 21), seller, buyer, "USD",
            (TradeLineItem("Item", 1, "pcs", 2),),
        )


def test_incoterm_requires_named_place(parties):
    seller, buyer = parties
    with pytest.raises(ValueError, match="named_place is required"):
        TradeDocument(
            "commercial_invoice", "INV-2", date(2026, 12, 21),
            seller, buyer, "USD", (TradeLineItem("Item", 1, "pcs", 1),),
            incoterm_code="FOB",
        )


@pytest.mark.parametrize("quantity", [0, -1, "NaN", "Infinity", True])
def test_invalid_quantity_rejected(quantity):
    with pytest.raises(ValueError):
        TradeLineItem("Item", quantity, "pcs", 1)


def test_net_weight_cannot_exceed_gross_weight():
    with pytest.raises(ValueError, match="net_weight_kg cannot exceed"):
        TradeLineItem("Item", 1, "pcs", net_weight_kg=11, gross_weight_kg=10)


def test_export_writes_header_and_one_row(tmp_path, parties):
    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-CSV", date(2026, 12, 21),
        seller, buyer, "USD",
        (TradeLineItem("Spare part", 2, "pcs", "5.25", packages=1),),
    )
    path = tmp_path / "invoice.csv"
    export_trade_document_csv(document, path)
    content = path.read_text(encoding="utf-8-sig")
    assert "INV-CSV" in content
    assert "Spare part" in content
    assert "10.50" in content

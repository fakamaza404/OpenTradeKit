from datetime import date, datetime
from decimal import Decimal

import pytest

from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    export_trade_document_csv,
    import_trade_document_csv,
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


def test_trade_document_csv_round_trip_preserves_document(tmp_path, parties):
    seller, buyer = parties
    original = TradeDocument(
        "commercial_invoice", "INV-ROUNDTRIP", date(2026, 12, 21),
        seller, buyer, "USD",
        (
            TradeLineItem("Pump, industrial", "2.5", "pcs", "125.50",
                          hs_code="841370", country_of_origin="China",
                          packages=2, net_weight_kg="18.25", gross_weight_kg="20"),
            TradeLineItem("Valve", 3, "pcs", "10.00"),
        ),
        incoterm_code="CIP", named_place="Ashgabat, Turkmenistan",
        payment_terms="30% advance", shipment_reference="SHIP-42",
        notes="Handle with care",
    )
    path = tmp_path / "roundtrip.csv"
    export_trade_document_csv(original, path)
    restored = import_trade_document_csv(path)
    assert restored == original


def test_packing_list_csv_round_trip(tmp_path, parties):
    seller, buyer = parties
    original = TradeDocument(
        "packing_list", "PL-ROUNDTRIP", date(2026, 12, 21),
        seller, buyer, "USD",
        (TradeLineItem("Machine parts", 4, "carton", packages=4,
                       net_weight_kg="40", gross_weight_kg="46"),),
    )
    path = tmp_path / "packing.csv"
    export_trade_document_csv(original, path)
    assert import_trade_document_csv(path) == original


def test_trade_document_csv_rejects_tampered_line_total(tmp_path, parties):
    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-TAMPER", date(2026, 12, 21),
        seller, buyer, "USD", (TradeLineItem("Item", 2, "pcs", "5"),),
    )
    path = tmp_path / "tampered.csv"
    export_trade_document_csv(document, path)
    content = path.read_text(encoding="utf-8-sig").replace(",10,", ",999,")
    path.write_text(content, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="line_total"):
        import_trade_document_csv(path)


def test_trade_document_csv_rejects_inconsistent_document_header(tmp_path, parties):
    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-MISMATCH", date(2026, 12, 21),
        seller, buyer, "USD",
        (TradeLineItem("Item A", 1, "pcs", 5), TradeLineItem("Item B", 1, "pcs", 6)),
    )
    path = tmp_path / "mismatch.csv"
    export_trade_document_csv(document, path)
    content = path.read_text(encoding="utf-8-sig").replace("INV-MISMATCH", "INV-OTHER", 1)
    path.write_text(content, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="document field document_number"):
        import_trade_document_csv(path)


def test_trade_document_rejects_datetime_as_issue_date(parties):
    seller, buyer = parties
    with pytest.raises(ValueError, match="date, not a datetime"):
        TradeDocument(
            "commercial_invoice", "INV-DATE", datetime(2026, 12, 21, 12, 30),
            seller, buyer, "USD", (TradeLineItem("Item", 1, "pcs", 1),),
        )


def test_trade_document_json_round_trip_preserves_decimal_values(tmp_path, parties):
    from opentradekit import (
        export_trade_document_json,
        import_trade_document_json,
    )

    seller, buyer = parties
    original = TradeDocument(
        "commercial_invoice", "INV-JSON", date(2026, 12, 22),
        seller, buyer, "USD",
        (
            TradeLineItem(
                "Precision component", "2.5", "pcs", "0.123456789",
                packages=1, net_weight_kg="0.00001", gross_weight_kg="0.00002",
            ),
        ),
        incoterm_code="CIP", named_place="Ashgabat, Turkmenistan",
    )
    path = tmp_path / "invoice.json"
    export_trade_document_json(original, path)

    assert import_trade_document_json(path) == original


def test_trade_document_json_rejects_unsupported_schema_version(tmp_path, parties):
    import json
    from opentradekit import export_trade_document_json, import_trade_document_json

    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-VERSION", date(2026, 12, 22),
        seller, buyer, "USD", (TradeLineItem("Item", 1, "pcs", 2),),
    )
    path = tmp_path / "version.json"
    export_trade_document_json(document, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["schema_version"] = 2
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="schema_version"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_duplicate_object_keys(tmp_path):
    from opentradekit import import_trade_document_json

    path = tmp_path / "duplicate.json"
    path.write_text('{"schema_version":1,"schema_version":1,"document":{}}', encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate JSON object key"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_tampered_line_total(tmp_path, parties):
    import json
    from opentradekit import export_trade_document_json, import_trade_document_json

    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-TAMPER-JSON", date(2026, 12, 22),
        seller, buyer, "USD", (TradeLineItem("Item", 2, "pcs", "5"),),
    )
    path = tmp_path / "tampered.json"
    export_trade_document_json(document, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["document"]["items"][0]["line_total"] = "999"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="line_total"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_unknown_fields(tmp_path, parties):
    import json
    from opentradekit import export_trade_document_json, import_trade_document_json

    seller, buyer = parties
    document = TradeDocument(
        "commercial_invoice", "INV-EXTRA", date(2026, 12, 22),
        seller, buyer, "USD", (TradeLineItem("Item", 1, "pcs", 2),),
    )
    path = tmp_path / "extra.json"
    export_trade_document_json(document, path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["document"]["unexpected"] = "must not be ignored"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="unknown fields"):
        import_trade_document_json(path)

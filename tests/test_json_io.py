from datetime import date
from decimal import Decimal

import pytest

from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    export_trade_document_json,
    import_trade_document_json,
)


@pytest.fixture
def document():
    return TradeDocument(
        "commercial_invoice",
        "INV-JSON-001",
        date(2026, 12, 21),
        TradeParty("Exporter Ltd", "1 Port Road", "China", "CN-001"),
        TradeParty("Импортёр ООО", "2 Central Avenue", "Turkmenistan"),
        "USD",
        (
            TradeLineItem(
                "Industrial pump", "2.50", "pcs", "125.500",
                hs_code="841370", country_of_origin="China",
                packages=2, net_weight_kg="18.250", gross_weight_kg="20.000",
            ),
            TradeLineItem("Spare valve", "1", "pcs", "10.00"),
        ),
        incoterm_code="CIP",
        named_place="Ashgabat, Turkmenistan",
        payment_terms="30% advance",
        shipment_reference="SHIP-JSON-001",
        notes="Handle with care",
    )


def test_trade_document_json_round_trip_preserves_decimal_values(tmp_path, document):
    path = tmp_path / "invoice.json"
    export_trade_document_json(document, path)

    content = path.read_text(encoding="utf-8")
    assert '"schema_version": 1' in content
    assert '"quantity": "2.50"' in content
    assert "Импортёр ООО" in content

    restored = import_trade_document_json(path)
    assert restored == document
    assert restored.items[0].quantity == Decimal("2.50")
    assert restored.items[0].unit_price == Decimal("125.500")


def test_trade_document_json_rejects_unsupported_schema_version(tmp_path, document):
    path = tmp_path / "future.json"
    export_trade_document_json(document, path)
    content = path.read_text(encoding="utf-8").replace('"schema_version": 1', '"schema_version": 2')
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="unsupported.*schema_version"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_tampered_line_total(tmp_path, document):
    path = tmp_path / "tampered.json"
    export_trade_document_json(document, path)
    content = path.read_text(encoding="utf-8").replace('"line_total": "313.75000"', '"line_total": "999.00"')
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="line_total"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_unknown_fields(tmp_path, document):
    path = tmp_path / "unknown.json"
    export_trade_document_json(document, path)
    content = path.read_text(encoding="utf-8").replace('"schema_version": 1,', '"schema_version": 1,\n  "unexpected": true,')
    path.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="unknown fields"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_duplicate_keys(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"schema_version": 1, "schema_version": 1, "document": {}}', encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate JSON object key"):
        import_trade_document_json(path)


def test_trade_document_json_rejects_malformed_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text('{"schema_version": ', encoding="utf-8")

    with pytest.raises(ValueError, match="invalid trade document JSON"):
        import_trade_document_json(path)

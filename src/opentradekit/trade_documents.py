"""Structured trade document data models and CSV export."""

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Iterable

from .incoterms import get_incoterm


def _decimal(name: str, value: object, *, allow_zero: bool = True) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite decimal number")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a decimal number") from exc
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0):
        qualifier = "positive" if not allow_zero else "non-negative"
        raise ValueError(f"{name} must be finite and {qualifier}")
    return result


@dataclass(frozen=True)
class TradeParty:
    """A seller, buyer, consignee, or other party named on a trade document."""

    name: str
    address: str
    country: str
    tax_id: str | None = None

    def __post_init__(self) -> None:
        for field_name in ("name", "address", "country"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if self.tax_id is not None and not isinstance(self.tax_id, str):
            raise ValueError("tax_id must be a string or None")


@dataclass(frozen=True)
class TradeLineItem:
    """One invoice or packing-list line. Monetary and weight values use Decimal."""

    description: str
    quantity: Decimal | str | int | float
    unit: str
    unit_price: Decimal | str | int | float = Decimal("0")
    hs_code: str | None = None
    country_of_origin: str | None = None
    packages: int | None = None
    net_weight_kg: Decimal | str | int | float | None = None
    gross_weight_kg: Decimal | str | int | float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("line description must be a non-empty string")
        if not isinstance(self.unit, str) or not self.unit.strip():
            raise ValueError("line unit must be a non-empty string")
        quantity = _decimal("quantity", self.quantity, allow_zero=False)
        price = _decimal("unit_price", self.unit_price)
        object.__setattr__(self, "quantity", quantity)
        object.__setattr__(self, "unit_price", price)
        for field_name in ("hs_code", "country_of_origin"):
            value = getattr(self, field_name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValueError(f"{field_name} must be a non-empty string or None")
        if self.packages is not None and (
            isinstance(self.packages, bool) or not isinstance(self.packages, int)
            or self.packages < 0
        ):
            raise ValueError("packages must be a non-negative integer or None")
        for field_name in ("net_weight_kg", "gross_weight_kg"):
            value = getattr(self, field_name)
            if value is not None:
                object.__setattr__(self, field_name, _decimal(field_name, value))
        if (self.net_weight_kg is not None and self.gross_weight_kg is not None
                and self.net_weight_kg > self.gross_weight_kg):
            raise ValueError("net_weight_kg cannot exceed gross_weight_kg")

    @property
    def line_total(self) -> Decimal:
        return self.quantity * self.unit_price


@dataclass(frozen=True)
class TradeDocument:
    """Common data record used to prepare an invoice or packing list.

    This is structured source data, not a legally complete document template.
    """

    document_type: str
    document_number: str
    issue_date: date
    seller: TradeParty
    buyer: TradeParty
    currency: str
    items: tuple[TradeLineItem, ...]
    incoterm_code: str | None = None
    named_place: str | None = None
    payment_terms: str | None = None
    shipment_reference: str | None = None
    notes: str | None = None

    def __post_init__(self) -> None:
        allowed = {"commercial_invoice", "proforma_invoice", "packing_list"}
        if self.document_type not in allowed:
            raise ValueError(f"document_type must be one of: {', '.join(sorted(allowed))}")
        if not isinstance(self.document_number, str) or not self.document_number.strip():
            raise ValueError("document_number must be a non-empty string")
        if isinstance(self.issue_date, datetime) or not isinstance(self.issue_date, date):
            raise ValueError("issue_date must be a date, not a datetime")
        if not isinstance(self.seller, TradeParty) or not isinstance(self.buyer, TradeParty):
            raise ValueError("seller and buyer must be TradeParty records")
        if not isinstance(self.items, tuple) or not self.items:
            raise ValueError("items must be a non-empty tuple of TradeLineItem records")
        if any(not isinstance(item, TradeLineItem) for item in self.items):
            raise ValueError("every item must be a TradeLineItem")
        if not isinstance(self.currency, str) or len(self.currency.strip()) != 3 or not self.currency.strip().isascii() or not self.currency.strip().isalpha():
            raise ValueError("currency must be a three-letter ASCII code")
        object.__setattr__(self, "currency", self.currency.strip().upper())
        if self.incoterm_code is not None:
            rule = get_incoterm(self.incoterm_code)
            object.__setattr__(self, "incoterm_code", rule.code)
            if not isinstance(self.named_place, str) or not self.named_place.strip():
                raise ValueError("named_place is required when an Incoterm is specified")
        for field_name in ("payment_terms", "shipment_reference", "notes"):
            value = getattr(self, field_name)
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{field_name} must be a string or None")
        if self.document_type == "packing_list" and any(item.unit_price != 0 for item in self.items):
            raise ValueError("packing_list items must not contain unit prices")

    @property
    def total_quantity(self) -> Decimal:
        return sum((item.quantity for item in self.items), Decimal("0"))

    @property
    def total_amount(self) -> Decimal:
        if self.document_type == "packing_list":
            raise ValueError("packing lists do not have an invoice total")
        return sum((item.line_total for item in self.items), Decimal("0"))

    @property
    def total_packages(self) -> int | None:
        if any(item.packages is None for item in self.items):
            return None
        return sum(item.packages or 0 for item in self.items)

    @property
    def total_net_weight_kg(self) -> Decimal | None:
        if any(item.net_weight_kg is None for item in self.items):
            return None
        return sum((item.net_weight_kg for item in self.items), Decimal("0"))

    @property
    def total_gross_weight_kg(self) -> Decimal | None:
        if any(item.gross_weight_kg is None for item in self.items):
            return None
        return sum((item.gross_weight_kg for item in self.items), Decimal("0"))


def export_trade_document_csv(document: TradeDocument, file_path: str | Path) -> None:
    """Export a trade document's header and line data as a flat UTF-8 CSV."""
    if not isinstance(document, TradeDocument):
        raise ValueError("document must be a TradeDocument")
    fields = [
        "document_type", "document_number", "issue_date", "seller_name",
        "seller_address", "seller_country", "seller_tax_id", "buyer_name",
        "buyer_address", "buyer_country", "buyer_tax_id", "currency",
        "incoterm_code", "named_place", "payment_terms", "shipment_reference",
        "notes", "line_number", "description", "quantity", "unit",
        "unit_price", "line_total", "hs_code", "country_of_origin", "packages",
        "net_weight_kg", "gross_weight_kg",
    ]
    with open(file_path, "w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for index, item in enumerate(document.items, start=1):
            writer.writerow({
                "document_type": document.document_type,
                "document_number": document.document_number,
                "issue_date": document.issue_date.isoformat(),
                "seller_name": document.seller.name,
                "seller_address": document.seller.address,
                "seller_country": document.seller.country,
                "seller_tax_id": document.seller.tax_id or "",
                "buyer_name": document.buyer.name,
                "buyer_address": document.buyer.address,
                "buyer_country": document.buyer.country,
                "buyer_tax_id": document.buyer.tax_id or "",
                "currency": document.currency,
                "incoterm_code": document.incoterm_code or "",
                "named_place": document.named_place or "",
                "payment_terms": document.payment_terms or "",
                "shipment_reference": document.shipment_reference or "",
                "notes": document.notes or "",
                "line_number": index,
                "description": item.description,
                "quantity": str(item.quantity),
                "unit": item.unit,
                "unit_price": str(item.unit_price),
                "line_total": str(item.line_total),
                "hs_code": item.hs_code or "",
                "country_of_origin": item.country_of_origin or "",
                "packages": "" if item.packages is None else item.packages,
                "net_weight_kg": "" if item.net_weight_kg is None else str(item.net_weight_kg),
                "gross_weight_kg": "" if item.gross_weight_kg is None else str(item.gross_weight_kg),
            })


def import_trade_document_csv(file_path: str | Path) -> TradeDocument:
    """Load and validate a trade document previously exported to CSV.

    The importer expects the complete flat schema produced by
    :func:`export_trade_document_csv`. Repeated document-level fields must
    agree on every row, line numbers must be sequential, and exported line
    totals are checked against quantity multiplied by unit price.
    """
    fields = {
        "document_type", "document_number", "issue_date",
        "seller_name", "seller_address", "seller_country", "seller_tax_id",
        "buyer_name", "buyer_address", "buyer_country", "buyer_tax_id",
        "currency", "incoterm_code", "named_place", "payment_terms",
        "shipment_reference", "notes", "line_number", "description",
        "quantity", "unit", "unit_price", "line_total", "hs_code",
        "country_of_origin", "packages", "net_weight_kg", "gross_weight_kg",
    }
    document_fields = fields - {
        "line_number", "description", "quantity", "unit", "unit_price",
        "line_total", "hs_code", "country_of_origin", "packages",
        "net_weight_kg", "gross_weight_kg",
    }
    optional_text = {
        "seller_tax_id", "buyer_tax_id", "incoterm_code", "named_place",
        "payment_terms", "shipment_reference", "notes", "hs_code",
        "country_of_origin",
    }

    with open(file_path, "r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None:
            raise ValueError("CSV file is empty or has no header")
        headers = [name.strip() for name in reader.fieldnames]
        if any(not name for name in headers):
            raise ValueError("CSV header contains an empty column name")
        if len(headers) != len(set(headers)):
            raise ValueError("CSV header contains duplicate column names")
        missing = fields - set(headers)
        if missing:
            raise ValueError(
                f"Missing required trade document CSV columns: {', '.join(sorted(missing))}"
            )
        reader.fieldnames = headers

        rows = []
        for row_number, row in enumerate(reader, start=2):
            if row.get(None):
                raise ValueError(f"Invalid data in CSV row {row_number}: too many values")
            if not row or not any(value and value.strip() for value in row.values() if isinstance(value, str)):
                continue
            if any(value is None for value in row.values()):
                raise ValueError(f"Invalid data in CSV row {row_number}: missing column value")
            rows.append((row_number, row))

    if not rows:
        raise ValueError("CSV file contains no trade document line items")

    first = rows[0][1]
    for row_number, row in rows[1:]:
        for field in document_fields:
            if row[field] != first[field]:
                raise ValueError(
                    f"Invalid data in CSV row {row_number}: document field {field} changes between rows"
                )

    items = []
    for expected_number, (row_number, row) in enumerate(rows, start=1):
        try:
            raw_line_number = row["line_number"].strip()
            if not raw_line_number.isascii() or not raw_line_number.isdigit():
                raise ValueError("line_number must be a positive integer")
            if int(raw_line_number) != expected_number:
                raise ValueError("line_number values must be sequential starting at 1")

            def optional_decimal(field):
                raw = row[field].strip()
                return None if not raw else raw

            packages_raw = row["packages"].strip()
            if packages_raw:
                if not packages_raw.isascii() or not packages_raw.isdigit():
                    raise ValueError("packages must be a non-negative integer")
                packages = int(packages_raw)
            else:
                packages = None

            item = TradeLineItem(
                description=row["description"],
                quantity=row["quantity"],
                unit=row["unit"],
                unit_price=row["unit_price"],
                hs_code=row["hs_code"] or None,
                country_of_origin=row["country_of_origin"] or None,
                packages=packages,
                net_weight_kg=optional_decimal("net_weight_kg"),
                gross_weight_kg=optional_decimal("gross_weight_kg"),
            )
            if Decimal(row["line_total"]) != item.line_total:
                raise ValueError("line_total does not match quantity multiplied by unit_price")
            items.append(item)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid data in CSV row {row_number}: {exc}") from exc

    try:
        issue_date = date.fromisoformat(first["issue_date"])
        return TradeDocument(
            document_type=first["document_type"],
            document_number=first["document_number"],
            issue_date=issue_date,
            seller=TradeParty(
                first["seller_name"], first["seller_address"], first["seller_country"],
                first["seller_tax_id"] or None,
            ),
            buyer=TradeParty(
                first["buyer_name"], first["buyer_address"], first["buyer_country"],
                first["buyer_tax_id"] or None,
            ),
            currency=first["currency"],
            items=tuple(items),
            incoterm_code=first["incoterm_code"] or None,
            named_place=first["named_place"] or None,
            payment_terms=first["payment_terms"] or None,
            shipment_reference=first["shipment_reference"] or None,
            notes=first["notes"] or None,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid trade document metadata: {exc}") from exc



def export_trade_document_json(document: TradeDocument, file_path: str | Path) -> None:
    """Export a trade document as versioned UTF-8 JSON.

    Decimal values are serialized as strings to preserve their exact decimal
    representation. The schema version allows future format changes to be
    handled explicitly by importers.
    """
    if not isinstance(document, TradeDocument):
        raise ValueError("document must be a TradeDocument")

    payload = {
        "schema_version": 1,
        "document": {
            "document_type": document.document_type,
            "document_number": document.document_number,
            "issue_date": document.issue_date.isoformat(),
            "seller": {
                "name": document.seller.name,
                "address": document.seller.address,
                "country": document.seller.country,
                "tax_id": document.seller.tax_id,
            },
            "buyer": {
                "name": document.buyer.name,
                "address": document.buyer.address,
                "country": document.buyer.country,
                "tax_id": document.buyer.tax_id,
            },
            "currency": document.currency,
            "incoterm_code": document.incoterm_code,
            "named_place": document.named_place,
            "payment_terms": document.payment_terms,
            "shipment_reference": document.shipment_reference,
            "notes": document.notes,
            "items": [
                {
                    "description": item.description,
                    "quantity": str(item.quantity),
                    "unit": item.unit,
                    "unit_price": str(item.unit_price),
                    "line_total": str(item.line_total),
                    "hs_code": item.hs_code,
                    "country_of_origin": item.country_of_origin,
                    "packages": item.packages,
                    "net_weight_kg": (
                        None if item.net_weight_kg is None else str(item.net_weight_kg)
                    ),
                    "gross_weight_kg": (
                        None if item.gross_weight_kg is None else str(item.gross_weight_kg)
                    ),
                }
                for item in document.items
            ],
        },
    }
    with open(file_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def import_trade_document_json(file_path: str | Path) -> TradeDocument:
    """Load a version-1 OpenTradeKit trade-document JSON file.

    The importer rejects duplicate object keys, unknown/missing fields,
    unsupported schema versions, and line totals inconsistent with quantity
    multiplied by unit price.
    """
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    try:
        with open(file_path, "r", encoding="utf-8") as stream:
            payload = json.load(stream, object_pairs_hook=unique_object)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"invalid trade document JSON: {exc}") from exc

    def require_object(value, expected_keys, label):
        if not isinstance(value, dict):
            raise ValueError(f"{label} must be a JSON object")
        actual = set(value)
        missing = expected_keys - actual
        extra = actual - expected_keys
        if missing or extra:
            details = []
            if missing:
                details.append("missing fields: " + ", ".join(sorted(missing)))
            if extra:
                details.append("unknown fields: " + ", ".join(sorted(extra)))
            raise ValueError(f"{label} has " + "; ".join(details))
        return value

    envelope = require_object(payload, {"schema_version", "document"}, "JSON envelope")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise ValueError("unsupported trade document JSON schema_version; expected 1")

    document_fields = {
        "document_type", "document_number", "issue_date", "seller", "buyer",
        "currency", "incoterm_code", "named_place", "payment_terms",
        "shipment_reference", "notes", "items",
    }
    raw = require_object(envelope["document"], document_fields, "document")
    party_fields = {"name", "address", "country", "tax_id"}
    seller = require_object(raw["seller"], party_fields, "seller")
    buyer = require_object(raw["buyer"], party_fields, "buyer")
    item_fields = {
        "description", "quantity", "unit", "unit_price", "line_total",
        "hs_code", "country_of_origin", "packages", "net_weight_kg",
        "gross_weight_kg",
    }
    if not isinstance(raw["items"], list) or not raw["items"]:
        raise ValueError("items must be a non-empty JSON array")

    items = []
    for index, value in enumerate(raw["items"], start=1):
        try:
            row = require_object(value, item_fields, f"items[{index - 1}]")
            item = TradeLineItem(
                description=row["description"],
                quantity=row["quantity"],
                unit=row["unit"],
                unit_price=row["unit_price"],
                hs_code=row["hs_code"],
                country_of_origin=row["country_of_origin"],
                packages=row["packages"],
                net_weight_kg=row["net_weight_kg"],
                gross_weight_kg=row["gross_weight_kg"],
            )
            if not isinstance(row["line_total"], str) or Decimal(row["line_total"]) != item.line_total:
                raise ValueError("line_total does not match quantity multiplied by unit_price")
            items.append(item)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid trade document JSON item {index}: {exc}") from exc

    try:
        if not isinstance(raw["issue_date"], str):
            raise ValueError("issue_date must be an ISO date string")
        return TradeDocument(
            document_type=raw["document_type"],
            document_number=raw["document_number"],
            issue_date=date.fromisoformat(raw["issue_date"]),
            seller=TradeParty(**seller),
            buyer=TradeParty(**buyer),
            currency=raw["currency"],
            items=tuple(items),
            incoterm_code=raw["incoterm_code"],
            named_place=raw["named_place"],
            payment_terms=raw["payment_terms"],
            shipment_reference=raw["shipment_reference"],
            notes=raw["notes"],
        )
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid trade document JSON metadata: {exc}") from exc

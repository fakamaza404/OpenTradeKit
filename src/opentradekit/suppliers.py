"""Supplier quote comparison and currency conversion."""

from dataclasses import dataclass
import json
from datetime import date, datetime, timezone
from decimal import Decimal, DecimalException, InvalidOperation
from math import isfinite
from typing import Iterable

from .calculations import (
    DecimalLandedCost,
    LandedCost,
    calculate_landed_cost,
    calculate_landed_cost_decimal,
)
from .exchange_rates import ExchangeRate


@dataclass(frozen=True)
class SupplierQuote:
    """A supplier's quote, with all monetary values in one currency."""

    supplier: str
    currency: str
    goods_cost: float
    freight: float = 0
    insurance: float = 0
    duty_rate: float = 0
    other_fees: float = 0


@dataclass(frozen=True)
class SupplierQuoteConversion:
    """A converted quote together with its original quote and rate provenance."""

    original_quote: SupplierQuote
    converted_quote: SupplierQuote
    exchange_rate: ExchangeRate


@dataclass(frozen=True)
class SupplierComparison:
    """A supplier quote together with its calculated landed cost."""

    supplier: str
    currency: str
    landed_cost: LandedCost


@dataclass(frozen=True)
class SupplierNormalizedComparison:
    """A common-currency landed-cost result with its complete FX audit trail."""

    conversion: SupplierQuoteConversion
    landed_cost: LandedCost

    @property
    def supplier(self) -> str:
        return self.conversion.original_quote.supplier.strip()

    @property
    def currency(self) -> str:
        return self.conversion.converted_quote.currency


def convert_supplier_quote(
    quote: SupplierQuote,
    *,
    target_currency: str,
    exchange_rate: float,
) -> SupplierQuote:
    """Convert a supplier quote using target-currency units per source unit.

    The exchange rate is supplied by the caller; no live rate is fetched.
    Monetary amounts are converted without rounding. The duty rate remains
    unchanged because it is a percentage, not a monetary amount.
    """
    if not isinstance(quote, SupplierQuote):
        raise ValueError("quote must be a SupplierQuote")

    if not isinstance(target_currency, str):
        raise ValueError("target_currency must be a non-empty currency code")
    if not isinstance(quote.currency, str):
        raise ValueError("source currency must be a non-empty currency code")
    if not isinstance(quote.supplier, str) or not quote.supplier.strip():
        raise ValueError("supplier name must be a non-empty string")

    source_currency = quote.currency.strip().upper()
    target = target_currency.strip().upper()

    if not source_currency or len(source_currency) != 3 or not source_currency.isascii() or not source_currency.isalpha():
        raise ValueError("source currency must be a three-letter ASCII currency code")
    if not target or len(target) != 3 or not target.isascii() or not target.isalpha():
        raise ValueError("target_currency must be a three-letter ASCII currency code")

    if isinstance(exchange_rate, bool):
        raise ValueError("exchange_rate must be a number")
    try:
        rate = float(exchange_rate)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("exchange_rate must be a number") from exc

    if not isfinite(rate) or rate <= 0:
        raise ValueError("exchange_rate must be a finite, positive number")

    if source_currency == target and rate != 1:
        raise ValueError(
            "exchange_rate must be 1 when source and target currencies match"
        )

    calculate_landed_cost(
        goods_cost=quote.goods_cost,
        freight=quote.freight,
        insurance=quote.insurance,
        duty_rate=quote.duty_rate,
        other_fees=quote.other_fees,
    )

    converted = SupplierQuote(
        supplier=quote.supplier,
        currency=target,
        goods_cost=float(quote.goods_cost) * rate,
        freight=float(quote.freight) * rate,
        insurance=float(quote.insurance) * rate,
        duty_rate=quote.duty_rate,
        other_fees=float(quote.other_fees) * rate,
    )
    # Multiplication can overflow even when both inputs are finite.
    calculate_landed_cost(
        goods_cost=converted.goods_cost,
        freight=converted.freight,
        insurance=converted.insurance,
        duty_rate=converted.duty_rate,
        other_fees=converted.other_fees,
    )
    return converted


def _validate_exchange_rate(exchange_rate: ExchangeRate) -> None:
    """Validate externally constructed exchange-rate records before use."""
    if not isinstance(exchange_rate, ExchangeRate):
        raise ValueError("exchange_rate must be an ExchangeRate")
    for name, value in (
        ("base_currency", exchange_rate.base_currency),
        ("quote_currency", exchange_rate.quote_currency),
    ):
        if not isinstance(value, str):
            raise ValueError(f"{name} must be a three-letter ASCII currency code")
        code = value.strip().upper()
        if len(code) != 3 or not code.isascii() or not code.isalpha():
            raise ValueError(f"{name} must be a three-letter ASCII currency code")
    if isinstance(exchange_rate.rate, bool) or not isinstance(exchange_rate.rate, (int, float)):
        raise ValueError("exchange rate must be a finite, positive number")
    try:
        numeric_rate = float(exchange_rate.rate)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("exchange rate must be a finite, positive number") from exc
    if not isfinite(numeric_rate) or numeric_rate <= 0:
        raise ValueError("exchange rate must be a finite, positive number")
    if exchange_rate.base_currency.strip().upper() == exchange_rate.quote_currency.strip().upper() and numeric_rate != 1:
        raise ValueError("identity exchange rates must equal 1")
    if exchange_rate.rate_date is not None and (
        not isinstance(exchange_rate.rate_date, date)
        or isinstance(exchange_rate.rate_date, datetime)
    ):
        raise ValueError("exchange-rate rate_date must be a date or None")
    if not isinstance(exchange_rate.fetched_at, datetime) or exchange_rate.fetched_at.tzinfo is None or exchange_rate.fetched_at.utcoffset() is None:
        raise ValueError("exchange-rate fetched_at must be timezone-aware")
    if not isinstance(exchange_rate.source, str) or not exchange_rate.source.strip():
        raise ValueError("exchange-rate source must not be empty")


def convert_supplier_quote_with_rate(
    quote: SupplierQuote,
    *,
    exchange_rate: ExchangeRate,
) -> SupplierQuoteConversion:
    """Convert a quote and retain the dated exchange-rate record."""
    if not isinstance(quote, SupplierQuote):
        raise ValueError("quote must be a SupplierQuote")
    _validate_exchange_rate(exchange_rate)

    if not isinstance(quote.currency, str):
        raise ValueError("source currency must be a non-empty currency code")
    source_currency = quote.currency.strip().upper()
    rate_base = exchange_rate.base_currency.strip().upper()
    rate_target = exchange_rate.quote_currency.strip().upper()
    if source_currency != rate_base:
        raise ValueError(
            "exchange-rate base currency must match the supplier quote currency"
        )

    converted = convert_supplier_quote(
        quote,
        target_currency=rate_target,
        exchange_rate=exchange_rate.rate,
    )
    return SupplierQuoteConversion(
        original_quote=quote,
        converted_quote=converted,
        exchange_rate=exchange_rate,
    )


def compare_suppliers(
    quotes: Iterable[SupplierQuote],
) -> list[SupplierComparison]:
    """Return supplier quotes sorted by landed cost, lowest first."""
    quote_list = list(quotes)

    if not quote_list:
        raise ValueError("at least one supplier quote is required")

    comparisons = []
    seen_suppliers = set()
    currencies = set()

    for quote in quote_list:
        if not isinstance(quote, SupplierQuote):
            raise ValueError("each item must be a SupplierQuote")

        if not isinstance(quote.supplier, str):
            raise ValueError("supplier name must be a non-empty string")
        if not isinstance(quote.currency, str):
            raise ValueError("currency must be a non-empty string")
        supplier = quote.supplier.strip()
        if not supplier:
            raise ValueError("supplier name must not be empty")

        supplier_key = supplier.casefold()
        if supplier_key in seen_suppliers:
            raise ValueError(f"duplicate supplier name: {supplier}")

        seen_suppliers.add(supplier_key)

        currency = quote.currency.strip().upper()
        if not currency:
            raise ValueError("currency must not be empty")

        currencies.add(currency)

        landed = calculate_landed_cost(
            goods_cost=quote.goods_cost,
            freight=quote.freight,
            insurance=quote.insurance,
            duty_rate=quote.duty_rate,
            other_fees=quote.other_fees,
        )

        comparisons.append(
            SupplierComparison(
                supplier=supplier,
                currency=currency,
                landed_cost=landed,
            )
        )

    if len(currencies) != 1:
        raise ValueError("all supplier quotes must use the same currency")

    return sorted(comparisons, key=lambda item: item.landed_cost.total)


def compare_suppliers_in_currency(
    quotes: Iterable[SupplierQuote],
    *,
    exchange_rates: Iterable[ExchangeRate],
    target_currency: str,
) -> list[SupplierNormalizedComparison]:
    """Compare quotes from different currencies using one target currency.

    Supply one rate per source currency. Each rate must convert directly into
    target_currency; cross-rate chaining is deliberately not performed.
    Results retain both the original quote and the exact rate provenance.
    """
    if not isinstance(target_currency, str) or not target_currency.strip():
        raise ValueError("target_currency must be a non-empty currency code")
    target = target_currency.strip().upper()

    quote_list = list(quotes)
    if not quote_list:
        raise ValueError("at least one supplier quote is required")

    rate_by_base: dict[str, ExchangeRate] = {}
    for rate in exchange_rates:
        _validate_exchange_rate(rate)
        base = rate.base_currency.strip().upper()
        quote_currency = rate.quote_currency.strip().upper()
        if not base or not quote_currency:
            raise ValueError("exchange-rate currencies must not be empty")
        if quote_currency != target:
            raise ValueError(
                f"exchange rate {base}/{quote_currency} does not target {target}"
            )
        if base in rate_by_base:
            raise ValueError(f"duplicate exchange rate for source currency: {base}")
        rate_by_base[base] = rate

    results = []
    seen_suppliers = set()
    for quote in quote_list:
        if not isinstance(quote, SupplierQuote):
            raise ValueError("each item must be a SupplierQuote")
        if not isinstance(quote.currency, str):
            raise ValueError("source currency must not be empty")

        supplier = quote.supplier.strip()
        if not supplier:
            raise ValueError("supplier name must not be empty")
        supplier_key = supplier.casefold()
        if supplier_key in seen_suppliers:
            raise ValueError(f"duplicate supplier name: {supplier}")
        seen_suppliers.add(supplier_key)

        source = quote.currency.strip().upper()
        if not source:
            raise ValueError("source currency must not be empty")
        rate = rate_by_base.get(source)
        if rate is None:
            raise ValueError(f"missing exchange rate for source currency: {source}")

        conversion = convert_supplier_quote_with_rate(
            quote, exchange_rate=rate
        )
        landed = calculate_landed_cost(
            goods_cost=conversion.converted_quote.goods_cost,
            freight=conversion.converted_quote.freight,
            insurance=conversion.converted_quote.insurance,
            duty_rate=conversion.converted_quote.duty_rate,
            other_fees=conversion.converted_quote.other_fees,
        )
        results.append(
            SupplierNormalizedComparison(
                conversion=conversion,
                landed_cost=landed,
            )
        )

    return sorted(results, key=lambda item: item.landed_cost.total)


# Decimal supplier APIs are additive; the existing float models stay stable.


@dataclass(frozen=True)
class DecimalSupplierQuote:
    """Supplier quote whose monetary fields use exact decimal values."""

    supplier: str
    currency: str
    goods_cost: Decimal | str | int | float
    freight: Decimal | str | int | float = Decimal("0")
    insurance: Decimal | str | int | float = Decimal("0")
    duty_rate: Decimal | str | int | float = Decimal("0")
    other_fees: Decimal | str | int | float = Decimal("0")


@dataclass(frozen=True)
class DecimalSupplierQuoteConversion:
    """Decimal conversion with the original quote and applied rate retained."""

    original_quote: DecimalSupplierQuote
    converted_quote: DecimalSupplierQuote
    exchange_rate: Decimal


@dataclass(frozen=True)
class DecimalSupplierComparison:
    """Supplier comparison ranked by Decimal landed cost."""

    supplier: str
    currency: str
    landed_cost: DecimalLandedCost
    conversion: DecimalSupplierQuoteConversion | None = None


def _as_decimal(name: str, value: object) -> Decimal:
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a decimal number") from exc
    if not result.is_finite():
        raise ValueError(f"{name} must be finite")
    return result


def _validate_decimal_quote(quote: DecimalSupplierQuote) -> None:
    if not isinstance(quote, DecimalSupplierQuote):
        raise ValueError("each item must be a DecimalSupplierQuote")
    if not isinstance(quote.supplier, str) or not quote.supplier.strip():
        raise ValueError("supplier name must not be empty")
    if not isinstance(quote.currency, str):
        raise ValueError("currency must be a three-letter ASCII currency code")
    currency = quote.currency.strip().upper()
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        raise ValueError("currency must be a three-letter ASCII currency code")
    # Centralized validation of all monetary inputs and duty-rate semantics.
    calculate_landed_cost_decimal(
        goods_cost=quote.goods_cost,
        freight=quote.freight,
        insurance=quote.insurance,
        duty_rate=quote.duty_rate,
        other_fees=quote.other_fees,
    )


def convert_supplier_quote_decimal(
    quote: DecimalSupplierQuote,
    *,
    target_currency: str,
    exchange_rate: Decimal | str | int | float,
) -> DecimalSupplierQuoteConversion:
    """Convert every monetary quote component using Decimal arithmetic.

    The rate is target-currency units per one source-currency unit. No
    currency rounding is applied. Pass the rate as a string or Decimal for
    exact input; float inputs are converted through their string form.
    """
    _validate_decimal_quote(quote)
    if not isinstance(target_currency, str):
        raise ValueError("target_currency must be a three-letter ASCII currency code")
    target = target_currency.strip().upper()
    if len(target) != 3 or not target.isascii() or not target.isalpha():
        raise ValueError("target_currency must be a three-letter ASCII currency code")
    rate = _as_decimal("exchange_rate", exchange_rate)
    if rate <= 0:
        raise ValueError("exchange_rate must be positive")
    source = quote.currency.strip().upper()
    if source == target and rate != 1:
        raise ValueError("exchange_rate must be 1 when source and target currencies match")
    goods = _as_decimal("goods_cost", quote.goods_cost)
    freight = _as_decimal("freight", quote.freight)
    insurance = _as_decimal("insurance", quote.insurance)
    duty_rate = _as_decimal("duty_rate", quote.duty_rate)
    other_fees = _as_decimal("other_fees", quote.other_fees)
    try:
        converted = DecimalSupplierQuote(
            supplier=quote.supplier.strip(),
            currency=target,
            goods_cost=goods * rate,
            freight=freight * rate,
            insurance=insurance * rate,
            duty_rate=duty_rate,
            other_fees=other_fees * rate,
        )
    except DecimalException as exc:
        raise ValueError("decimal currency conversion exceeded the active decimal context") from exc
    _validate_decimal_quote(converted)
    return DecimalSupplierQuoteConversion(quote, converted, rate)


def compare_suppliers_decimal(
    quotes: Iterable[DecimalSupplierQuote],
) -> list[DecimalSupplierComparison]:
    """Compare same-currency Decimal quotes by landed cost, lowest first."""
    quote_list = list(quotes)
    if not quote_list:
        raise ValueError("at least one supplier quote is required")
    results = []
    seen = set()
    currencies = set()
    for quote in quote_list:
        _validate_decimal_quote(quote)
        supplier = quote.supplier.strip()
        key = supplier.casefold()
        if key in seen:
            raise ValueError(f"duplicate supplier name: {supplier}")
        seen.add(key)
        currency = quote.currency.strip().upper()
        currencies.add(currency)
        landed = calculate_landed_cost_decimal(
            goods_cost=quote.goods_cost,
            freight=quote.freight,
            insurance=quote.insurance,
            duty_rate=quote.duty_rate,
            other_fees=quote.other_fees,
        )
        results.append(DecimalSupplierComparison(supplier, currency, landed))
    if len(currencies) != 1:
        raise ValueError("all supplier quotes must use the same currency")
    return sorted(results, key=lambda item: item.landed_cost.total)


def compare_suppliers_in_currency_decimal(
    quotes: Iterable[DecimalSupplierQuote],
    *,
    exchange_rates: dict[str, Decimal | str | int | float],
    target_currency: str,
) -> list[DecimalSupplierComparison]:
    """Compare mixed-currency Decimal quotes using direct rates to one target.

    exchange_rates maps each source currency code to target-currency units
    per source unit. Cross-rate chaining is deliberately not performed.
    """
    if not isinstance(target_currency, str):
        raise ValueError("target_currency must be a three-letter ASCII currency code")
    target = target_currency.strip().upper()
    if len(target) != 3 or not target.isascii() or not target.isalpha():
        raise ValueError("target_currency must be a three-letter ASCII currency code")
    if not isinstance(exchange_rates, dict):
        raise ValueError("exchange_rates must be a mapping of source currencies to rates")
    normalized_rates = {}
    for code, raw_rate in exchange_rates.items():
        if not isinstance(code, str):
            raise ValueError("exchange-rate currency keys must be three-letter ASCII codes")
        key = code.strip().upper()
        if len(key) != 3 or not key.isascii() or not key.isalpha():
            raise ValueError("exchange-rate currency keys must be three-letter ASCII codes")
        if key in normalized_rates:
            raise ValueError(f"duplicate exchange rate for source currency: {key}")
        rate = _as_decimal("exchange rate", raw_rate)
        if rate <= 0:
            raise ValueError("exchange rates must be positive")
        normalized_rates[key] = rate
    quote_list = list(quotes)
    if not quote_list:
        raise ValueError("at least one supplier quote is required")
    seen = set()
    results = []
    for quote in quote_list:
        _validate_decimal_quote(quote)
        supplier = quote.supplier.strip()
        key = supplier.casefold()
        if key in seen:
            raise ValueError(f"duplicate supplier name: {supplier}")
        seen.add(key)
        source = quote.currency.strip().upper()
        if source not in normalized_rates:
            raise ValueError(f"missing exchange rate for source currency: {source}")
        conversion = convert_supplier_quote_decimal(
            quote, target_currency=target, exchange_rate=normalized_rates[source]
        )
        converted = conversion.converted_quote
        landed = calculate_landed_cost_decimal(
            goods_cost=converted.goods_cost,
            freight=converted.freight,
            insurance=converted.insurance,
            duty_rate=converted.duty_rate,
            other_fees=converted.other_fees,
        )
        results.append(DecimalSupplierComparison(supplier, target, landed, conversion))
    return sorted(results, key=lambda item: item.landed_cost.total)



def export_supplier_quotes_json(quotes: Iterable[SupplierQuote | DecimalSupplierQuote], file_path: str) -> None:
    """Export homogeneous supplier quotes to a versioned UTF-8 JSON file.

    Monetary values are stored as decimal strings. The schema records whether
    the imported records should use the float or Decimal quote model.
    """
    quote_list = list(quotes)
    if not quote_list:
        raise ValueError("at least one supplier quote is required")
    if all(isinstance(item, SupplierQuote) for item in quote_list):
        quote_type = "float"
    elif all(isinstance(item, DecimalSupplierQuote) for item in quote_list):
        quote_type = "decimal"
    else:
        raise ValueError("quotes must all use the same supplier quote type")

    records = []
    for quote in quote_list:
        if quote_type == "decimal":
            _validate_decimal_quote(quote)
        else:
            if not isinstance(quote.supplier, str) or not quote.supplier.strip():
                raise ValueError("supplier name must not be empty")
            if not isinstance(quote.currency, str):
                raise ValueError("currency must be a three-letter ASCII code")
            currency = quote.currency.strip().upper()
            if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                raise ValueError("currency must be a three-letter ASCII code")
            calculate_landed_cost(
                goods_cost=quote.goods_cost, freight=quote.freight,
                insurance=quote.insurance, duty_rate=quote.duty_rate,
                other_fees=quote.other_fees,
            )
        records.append({
            "supplier": quote.supplier.strip(),
            "currency": quote.currency.strip().upper(),
            "goods_cost": str(quote.goods_cost),
            "freight": str(quote.freight),
            "insurance": str(quote.insurance),
            "duty_rate": str(quote.duty_rate),
            "other_fees": str(quote.other_fees),
        })

    payload = {"schema_version": 1, "quote_type": quote_type, "quotes": records}
    with open(file_path, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def load_supplier_quotes_json(file_path: str) -> list[SupplierQuote] | list[DecimalSupplierQuote]:
    """Load version-1 supplier quote JSON with strict schema validation."""
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON object key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"invalid JSON numeric constant: {value}")

    try:
        with open(file_path, "r", encoding="utf-8") as stream:
            payload = json.load(
                stream, object_pairs_hook=unique_object, parse_constant=reject_constant
            )
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"invalid supplier quote JSON: {exc}") from exc

    if not isinstance(payload, dict) or set(payload) != {"schema_version", "quote_type", "quotes"}:
        raise ValueError("supplier quote JSON must contain schema_version, quote_type, and quotes")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError("unsupported supplier quote JSON schema_version; expected 1")
    quote_type = payload["quote_type"]
    if quote_type not in {"float", "decimal"}:
        raise ValueError("quote_type must be 'float' or 'decimal'")
    if not isinstance(payload["quotes"], list) or not payload["quotes"]:
        raise ValueError("quotes must be a non-empty JSON array")

    fields = {
        "supplier", "currency", "goods_cost", "freight", "insurance",
        "duty_rate", "other_fees",
    }
    result = []
    for index, raw in enumerate(payload["quotes"], start=1):
        if not isinstance(raw, dict) or set(raw) != fields:
            raise ValueError(f"quote {index} has missing or unknown fields")
        for field in ("supplier", "currency", "goods_cost", "freight",
                      "insurance", "duty_rate", "other_fees"):
            if not isinstance(raw[field], str):
                raise ValueError(f"quote {index} field {field} must be a string")
        try:
            if quote_type == "decimal":
                quote = DecimalSupplierQuote(
                    supplier=raw["supplier"], currency=raw["currency"],
                    goods_cost=Decimal(raw["goods_cost"]), freight=Decimal(raw["freight"]),
                    insurance=Decimal(raw["insurance"]), duty_rate=Decimal(raw["duty_rate"]),
                    other_fees=Decimal(raw["other_fees"]),
                )
                _validate_decimal_quote(quote)
            else:
                quote = SupplierQuote(
                    supplier=raw["supplier"], currency=raw["currency"],
                    goods_cost=float(raw["goods_cost"]), freight=float(raw["freight"]),
                    insurance=float(raw["insurance"]), duty_rate=float(raw["duty_rate"]),
                    other_fees=float(raw["other_fees"]),
                )
                if not quote.supplier.strip():
                    raise ValueError("supplier name must not be empty")
                currency = quote.currency.strip().upper()
                if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
                    raise ValueError("currency must be a three-letter ASCII code")
                calculate_landed_cost(
                    goods_cost=quote.goods_cost, freight=quote.freight,
                    insurance=quote.insurance, duty_rate=quote.duty_rate,
                    other_fees=quote.other_fees,
                )
                quote = SupplierQuote(
                    quote.supplier.strip(), currency, quote.goods_cost,
                    quote.freight, quote.insurance, quote.duty_rate, quote.other_fees,
                )
        except (TypeError, ValueError, InvalidOperation, OverflowError) as exc:
            raise ValueError(f"invalid supplier quote JSON record {index}: {exc}") from exc
        result.append(quote)
    return result

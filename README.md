# OpenTradeKit

A small, open-source Python toolkit for transparent import-cost and trade-margin calculations.

> OpenTradeKit does not provide legal, customs, tax, or financial advice. It calculates from rates and amounts supplied by the user; verify local rules with the relevant authorities.

## Project roadmap

See [ROADMAP.md](ROADMAP.md) for completed MVP capabilities and post-MVP priorities. The 0.1.0 [release checklist](RELEASE_CHECKLIST.md) and [draft release notes](RELEASE_NOTES_0.1.0.md) are available; no release has been published.

## Current scope

- Calculate landed cost from item cost, freight, insurance, duty, and other fees.
- Calculate gross profit and gross margin from a selling price.
- Compare supplier quotes using a consistent landed-cost model.
- Convert supplier quote amounts using an exchange rate supplied by the user.
- Import supplier quotes from CSV or Excel and export comparison results to CSV or Excel.
- Keep calculations deterministic and easy to test.
- Include inline type information for Python type checkers (PEP 561).

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/fakamaza404/OpenTradeKit.git
cd OpenTradeKit
python -m pip install -e .
python -m pip install -e ".[test]"
python -m pytest
```

## Examples

### 1. Calculate landed cost and margin

```python
from opentradekit import calculate_landed_cost, calculate_margin

landed = calculate_landed_cost(
    goods_cost=1000,
    freight=120,
    insurance=20,
    duty_rate=0.05,
    other_fees=30,
)

print(landed.total)  # 1227.0

margin = calculate_margin(
    cost=landed.total,
    selling_price=1500,
)

print(margin.gross_margin_percent)
```

### 2. Compare supplier quotes

```python
from opentradekit import SupplierQuote, compare_suppliers

quotes = [
    SupplierQuote("Supplier A", "USD", 1000, freight=200),
    SupplierQuote("Supplier B", "USD", 900, freight=50),
]

results = compare_suppliers(quotes)

for result in results:
    print(result.supplier, result.currency, result.landed_cost.total)
```

All quotes passed to `compare_suppliers` must use the same currency. Duplicate supplier names are rejected.

### Compare suppliers across currencies

Use `compare_suppliers_in_currency` when supplier quotes are denominated in different currencies. Provide one direct rate per source currency, with every rate quoted into the same target currency:

```python
from opentradekit import (
    SupplierQuote,
    compare_suppliers_in_currency,
    get_exchange_rate,
)

quotes = [
    SupplierQuote("Supplier A", "USD", 1000, freight=100),
    SupplierQuote("Supplier B", "TRY", 30000, freight=800),
]

rates = [
    get_exchange_rate("USD", "CNY"),
    get_exchange_rate("TRY", "CNY"),
]

ranked = compare_suppliers_in_currency(
    quotes,
    exchange_rates=rates,
    target_currency="CNY",
)

for result in ranked:
    print(result.supplier, result.currency, result.landed_cost.total)
    print("Original:", result.conversion.original_quote)
    print("FX rate:", result.conversion.exchange_rate)
```

The function ranks suppliers by calculated landed cost in the target currency. It requires a direct rate for every source currency (including an identity rate when a quote is already in the target currency); it does not chain or infer cross-rates. Each result retains the original quote, converted quote, and complete exchange-rate record for traceability. The existing `compare_suppliers` function remains unchanged and still requires all quotes to share one currency.

### 3. Convert a supplier quote

```python
from opentradekit import SupplierQuote, convert_supplier_quote

quote_usd = SupplierQuote(
    supplier="Supplier A",
    currency="USD",
    goods_cost=1000,
    freight=120,
    insurance=20,
    duty_rate=0.05,
    other_fees=30,
)

quote_eur = convert_supplier_quote(
    quote_usd,
    target_currency="EUR",
    exchange_rate=0.92,
)

print(quote_eur.currency)    # EUR
print(quote_eur.goods_cost)  # 920.0
```

The exchange rate means **target-currency units for one source-currency unit**.

### 4. Fetch a reference exchange rate

OpenTradeKit can retrieve a dated reference rate from [Frankfurter](https://frankfurter.dev/) without an API key:

```python
from opentradekit import SupplierQuote, convert_supplier_quote, get_exchange_rate

rate = get_exchange_rate("USD", "CNY")

quote_usd = SupplierQuote("Supplier A", "USD", goods_cost=1000)
quote_cny = convert_supplier_quote(
    quote_usd,
    target_currency=rate.quote_currency,
    exchange_rate=rate.rate,
)

print(quote_cny.goods_cost)
print(rate.rate_date)  # Date of the provider's observation
print(rate.fetched_at)  # When this computer retrieved the rate (UTC)
print(rate.source)

```

If you need an auditable conversion record, use `convert_supplier_quote_with_rate` instead. It returns the original quote, converted quote, and complete `ExchangeRate` object together:

```python
from opentradekit import (
    SupplierQuote,
    convert_supplier_quote_with_rate,
    get_exchange_rate,
)

original = SupplierQuote("Supplier A", "USD", goods_cost=1000)
rate = get_exchange_rate("USD", "TRY")
record = convert_supplier_quote_with_rate(original, exchange_rate=rate)

print(record.original_quote)
print(record.converted_quote)
print(record.exchange_rate.rate)
print(record.exchange_rate.rate_date)
print(record.exchange_rate.source)
```

The same function supports pairs such as `USD/TRY`, `CNY/USD`, and `TRY/EUR`, subject to provider coverage. It returns an `ExchangeRate` containing the currency pair, rate, observation date, retrieval timestamp, and source. Network failures and invalid provider responses raise `RuntimeError`; invalid arguments raise `ValueError`.

**Important:** Frankfurter supplies reference middle rates, not live executable bid/ask prices. Rates are published by contributing sources once or a few times per day and may not reflect a bank's, payment provider's, or exchange desk's actual transaction rate. For auditability, keep the returned rate and its observation date with the transaction. For customs, tax, or regulatory reporting, use the specific official rate required by the relevant authority.


Currency codes are validated for a three-letter ASCII format; this does not guarantee that a code is officially assigned under ISO 4217 or supported by the rate provider. You can use codes such as `CNY`, `TRY`, `USD`, and `EUR`, subject to provider coverage when fetching rates. You may supply an exchange rate directly to `convert_supplier_quote`, or retrieve a dated reference rate with `get_exchange_rate`. The rate should match the transaction's chosen source and date. For customs, tax, or regulatory reporting, use the specific official rate required by the relevant authority. In the example above, 1 USD = 0.92 EUR. Converted monetary amounts are not rounded automatically. The duty percentage is unchanged.

**Numeric precision:** the current public calculation and quote models use Python `float`. This is convenient for general estimates but uses binary floating-point arithmetic and may produce small representation differences. Do not treat results as exact accounting or settlement amounts. Workflows requiring exact decimal arithmetic need a `Decimal`-based API; currency- and transaction-specific rounding should be applied at the appropriate business boundary.

## Exact decimal calculations

The existing `calculate_landed_cost` and `calculate_margin` functions remain float-based for backward compatibility. For calculations that need decimal arithmetic, use the additive Decimal APIs:

```python
from opentradekit import (
    calculate_landed_cost_decimal,
    calculate_margin_decimal,
)

landed = calculate_landed_cost_decimal(
    goods_cost="1000.10",
    freight="120.25",
    insurance="20.00",
    duty_rate="0.05",
    other_fees="30.00",
)
print(landed.total)  # Decimal('1228.8675')

margin = calculate_margin_decimal(
    cost=landed.total,
    selling_price="1500.00",
)
print(margin.gross_profit)
print(margin.gross_margin_percent)
```

Pass monetary values as decimal strings, integers, or `Decimal` objects. Avoid constructing a `Decimal` from a float (for example, `Decimal(0.1)`); use `Decimal("0.1")` or the string `"0.1"` instead. These functions do not apply currency rounding: the appropriate number of decimal places and rounding rule depend on the currency, transaction, and applicable accounting or regulatory requirements. Decimal division follows Python's active decimal context (28 significant digits by default). The Decimal supplier APIs described below provide exact decimal quote conversion and comparison without changing the existing float-based `SupplierQuote`, CSV, or Excel APIs.

## Decimal supplier quotes and currency comparison

For quote workflows that need decimal arithmetic across conversion and supplier ranking, use `DecimalSupplierQuote` and the Decimal supplier functions. Monetary values and exchange rates should be passed as strings or `Decimal` values:

```python
from opentradekit import (
    DecimalSupplierQuote,
    compare_suppliers_in_currency_decimal,
)

quotes = [
    DecimalSupplierQuote("Supplier A", "USD", "1000.10", freight="25.50"),
    DecimalSupplierQuote("Supplier B", "EUR", "920.00", freight="18.00"),
]

ranked = compare_suppliers_in_currency_decimal(
    quotes,
    exchange_rates={"USD": "0.92", "EUR": "1"},
    target_currency="EUR",
)

for result in ranked:
    print(result.supplier, result.landed_cost.total)
    if result.conversion:
        print("Original:", result.conversion.original_quote)
        print("FX rate:", result.conversion.exchange_rate)
```

Available functions are `convert_supplier_quote_decimal`, `compare_suppliers_decimal`, and `compare_suppliers_in_currency_decimal`. The mixed-currency comparison expects a direct source-to-target rate for every source currency; it does not chain cross-rates. Duty rates remain percentages and are not converted. Decimal results are not rounded automatically, and division precision (where applicable) follows the active Decimal context. The rate dictionary stores numeric rates, not dated provider records; use the existing float-based `ExchangeRate` workflow when you need Frankfurter date/source provenance and CSV/Excel audit exports. Decimal supplier quotes are not currently supported by the existing CSV/Excel import/export functions.

## Supplier quote JSON import and export

Supplier quotes can be exchanged as versioned JSON. The file records whether
quotes use the existing float model or the exact `DecimalSupplierQuote`
model. Monetary values are serialized as strings; Decimal values retain their
precision on round trip.

```python
from opentradekit import (
    DecimalSupplierQuote,
    export_supplier_quotes_json,
    load_supplier_quotes_json,
)

quotes = [
    DecimalSupplierQuote("Supplier A", "USD", "1250.0001", freight="35.25"),
    DecimalSupplierQuote("Supplier B", "USD", "1210.50", freight="80"),
]

export_supplier_quotes_json(quotes, "supplier_quotes.json")
restored_quotes = load_supplier_quotes_json("supplier_quotes.json")
```

The importer validates the schema version, quote type, required fields,
currency format, and numeric values. It rejects duplicate JSON keys,
unknown/missing fields, empty quote lists, and mixed float/Decimal collections.
The format is OpenTradeKit's own interchange schema; it is not a universal
supplier-platform standard.

## Shipment charge allocation

Use `allocate_shipment_charges` to distribute shared shipment costs across
individual shipment lines. Allocation is performed with `Decimal` arithmetic
and supports five bases:

- `value`: proportion of each line's goods value;
- `quantity`: proportion of units;
- `weight`: proportion of line weight;
- `volume`: proportion of line volume;
- `equal`: equal share per line.

```python
from opentradekit import (
    ShipmentCharge,
    ShipmentLine,
    allocate_shipment_charges,
)

lines = [
    ShipmentLine("SKU-001", quantity="10", goods_value="500", weight="20"),
    ShipmentLine("SKU-002", quantity="5", goods_value="1500", weight="80"),
]

charges = [
    ShipmentCharge("Ocean freight", "600", allocation_basis="weight"),
    ShipmentCharge("Export handling", "100", allocation_basis="equal"),
]

allocations = allocate_shipment_charges(lines, charges)
for line in allocations:
    print(line.line_id, line.allocations, line.total)
```

All charge amounts must use the same currency. The library does not convert
currencies, determine customs values, or decide which allocation basis is
legally required. Choose a basis appropriate to the charge and applicable
contractual, accounting, and customs rules. No currency rounding is applied;
any Decimal division remainder is assigned to the final input line so that
each charge is fully allocated. The allocation output is a cost-distribution
result, not a customs valuation ruling.

## Incoterms 2020 reference

OpenTradeKit includes reference profiles for all 11 Incoterms 2020 rules. Use
`get_incoterm` to inspect one rule or `list_incoterms` to list all rules or
filter by transport mode:

```python
from opentradekit import get_incoterm, list_incoterms

rule = get_incoterm("CIP")
print(rule.name)
print(rule.delivery_point)
print(rule.risk_transfer)
print(rule.seller_must_arrange_insurance)

sea_rules = list_incoterms(transport="sea")  # FAS, FOB, CFR, CIF
```

`transport="any"` returns the seven rules suitable for any mode of transport;
`transport="sea"` returns the four sea and inland-waterway rules. Rule
profiles summarize delivery and risk-transfer events, who arranges main
carriage and export/import clearance, seller insurance obligations, and
destination unloading responsibility.

These profiles are an informational reference based on Incoterms 2020, not
a substitute for the ICC rules, the sales contract, or legal advice. Always
state the exact named place or port and the version (for example,
`FCA Shanghai, Incoterms 2020`) in the contract. A rule's named destination
does not necessarily identify the point where risk transfers: under CPT,
CIP, CFR, and CIF, the seller may pay carriage to the destination while risk
transfers earlier. Incoterms do not determine transfer of ownership, payment
terms, product specifications, or remedies for breach. Confirm details against
the official ICC publication and the transaction's actual contract.

## Trade document data and CSV export

OpenTradeKit provides shared, validated data structures for three common trade
documents: commercial invoices, proforma invoices, and packing lists. Create
the party and line-item records once, then identify the document type:

```python
from datetime import date
from opentradekit import (
    TradeDocument,
    TradeLineItem,
    TradeParty,
    export_trade_document_csv,
    export_trade_document_json,
    import_trade_document_json,
)

seller = TradeParty("Exporter Ltd", "1 Export Road, Shenzhen", "China")
buyer = TradeParty("Importer LLC", "10 Main Street, Ashgabat", "Turkmenistan")

invoice = TradeDocument(
    document_type="commercial_invoice",
    document_number="INV-2026-001",
    issue_date=date.today(),
    seller=seller,
    buyer=buyer,
    currency="USD",
    incoterm_code="CIP",
    named_place="Ashgabat, Turkmenistan",
    payment_terms="30% advance, balance before shipment",
    items=(
        TradeLineItem(
            "Industrial pump", quantity="2", unit="pcs",
            unit_price="1250.00", hs_code="841370",
            country_of_origin="China", packages=2,
            net_weight_kg="180", gross_weight_kg="205",
        ),
    ),
)

print(invoice.total_amount)
export_trade_document_csv(invoice, "commercial_invoice_data.csv")
export_trade_document_json(invoice, "commercial_invoice.json")
restored = import_trade_document_json("commercial_invoice.json")
assert restored == invoice
```

Use `document_type="proforma_invoice"` for a proforma invoice. For a
`packing_list`, set each line's unit price to zero; the packing-list model
reports package counts and weights and deliberately has no invoice total.
Optional line fields include HS code, country of origin, package count, and
net/gross weight. Decimal arithmetic is used for quantities, prices, and
weights.

The Incoterm code must be one of the Incoterms 2020 rules. When supplied, the
named place is mandatory. The library does not decide the correct Incoterm,
HS classification, customs value, tax treatment, origin eligibility, or
documentary requirements for a particular jurisdiction or letter of credit.
Verify these with the contract, customs broker, bank, and relevant authorities.

CSV export produces structured line-level data, not a formatted or signed
commercial document. PDF/Excel document layouts, signatures, seals, and
jurisdiction-specific declarations are not currently generated.
### Import trade documents from CSV

Reload a previously exported document and reconstruct its validated data model:

```python
from opentradekit import import_trade_document_csv

document = import_trade_document_csv("commercial_invoice_data.csv")
print(document.document_number, document.total_amount)
```

The importer expects the complete schema produced by
`export_trade_document_csv`. It checks repeated document metadata, sequential
line numbers, numeric fields, and each exported line total. It reconstructs
the `TradeDocument` data model but does not verify CSV authenticity or replace
original signed commercial records.

### Export trade documents to PDF

PDF support is optional. Install it with:

```bash
python -m pip install -e ".[pdf]"
```

Export a commercial invoice, proforma invoice, or packing list from the same
validated data model:

```python
from opentradekit import export_trade_document_pdf

export_trade_document_pdf(invoice, "commercial_invoice.pdf")
```

Packing lists are laid out in landscape orientation; invoice documents use
portrait A4. Long tables repeat their header on subsequent pages, and the
footer includes the document number, issue date, and page number.

ReportLab's built-in Helvetica font covers a limited character set. For
Cyrillic or other scripts, supply a licensed TrueType font that contains the
required glyphs:

```python
export_trade_document_pdf(
    invoice,
    "invoice.pdf",
    font_path="/path/to/your/unicode-font.ttf",
)
```

The caller is responsible for font licensing and embedding rights. PDF and
Excel exports are practical starting layouts, not legally complete or
jurisdiction-certified trade documents. Verify required fields and local
customs, tax, banking, and contractual requirements before issuing them.

### Export trade documents to Excel

The same trade-document data model can be exported to a formatted workbook.
The exporter creates a printable worksheet with seller/buyer details, shipment
terms, line items, and spreadsheet total formulas:

```python
from opentradekit import save_trade_document_excel

save_trade_document_excel(invoice, "commercial_invoice.xlsx")
```

For a packing list, pass a `TradeDocument` with
`document_type="packing_list"`; the worksheet contains package counts and
net/gross weights without unit prices. Excel support requires the optional
`openpyxl` dependency installed with `opentradekit[excel]`. Formula results
are calculated by spreadsheet software when the workbook is opened; OpenTradeKit
does not calculate or cache Excel formula results itself.


To reload a workbook created by OpenTradeKit, use
`load_trade_document_excel`:

```python
from opentradekit import load_trade_document_excel

restored = load_trade_document_excel("commercial_invoice.xlsx")
print(restored.document_number, restored.total_amount)
```

The importer validates the OpenTradeKit worksheet title, metadata, line-item
headers, sequential line numbers, and invoice line totals. It supports the
workbook layout generated by `save_trade_document_excel`; it is not a general
parser for arbitrary supplier or customer Excel templates.
## CSV import and export

Create a CSV file with these columns:

```csv
supplier,currency,goods_cost,freight,insurance,duty_rate,other_fees
Supplier A,USD,1000,100,20,0.05,30
Supplier B,USD,900,80,15,0.05,25
```

Required columns: `supplier`, `currency`, and `goods_cost`. Other columns are optional and default to zero.

Load quotes:

```python
from opentradekit import load_supplier_quotes_csv

quotes = load_supplier_quotes_csv("suppliers.csv")
```

Export comparison results:

```python
from opentradekit import compare_suppliers, save_supplier_comparisons_csv

results = compare_suppliers(quotes)
save_supplier_comparisons_csv(results, "comparison_results.csv")
```

### Export conversion history

You can export auditable conversion records to CSV, including the original and converted amounts, exchange rate, provider observation date, retrieval timestamp, and source:

```python
from opentradekit import (
    SupplierQuote,
    convert_supplier_quote_with_rate,
    get_exchange_rate,
    save_quote_conversions_csv,
)

quote = SupplierQuote("Supplier A", "USD", goods_cost=1000, freight=100)
rate = get_exchange_rate("USD", "CNY")
record = convert_supplier_quote_with_rate(quote, exchange_rate=rate)

save_quote_conversions_csv([record], "conversion_history.csv")

# Reopen the exported audit records later
from opentradekit import load_quote_conversions_csv

history = load_quote_conversions_csv("conversion_history.csv")
for item in history:
    print(item.original_quote, item.converted_quote, item.exchange_rate)
```

The importer validates the required fields, timezone-aware retrieval timestamp, and converted monetary amounts against the original quote and recorded rate. This detects inconsistent or manually altered conversion values, but a CSV file is not a cryptographically signed record. It does not replace the original supplier invoice or official customs and accounting records.

## FX conversion audit JSON

Currency-conversion records can also be exported and restored as versioned JSON.
The audit record includes the original supplier quote, converted quote,
exchange-rate observation date, retrieval timestamp, and rate source. The
importer recalculates the conversion and rejects inconsistent converted values.

```python
from opentradekit import (
    load_quote_conversions_json,
    save_quote_conversions_json,
)

save_quote_conversions_json(conversions, "fx_audit.json")
restored = load_quote_conversions_json("fx_audit.json")
```

This JSON format is OpenTradeKit's own versioned interchange schema. It does
not turn reference rates into executable transaction rates or replace
jurisdiction-specific accounting and customs records.

## Excel import and export

Excel support is optional. Install it with:

```bash
python -m pip install -e ".[excel]"
```

The importer uses the same column names and validation rules as the CSV importer. It reads the first worksheet by default; select another worksheet by its name or zero-based index:

```python
from opentradekit import load_supplier_quotes_excel

quotes = load_supplier_quotes_excel("supplier_offers.xlsx")
# Or: load_supplier_quotes_excel("supplier_offers.xlsx", sheet_name="Offers")
```

Compare the quotes and export a formatted workbook:

```python
from opentradekit import (
    compare_suppliers,
    save_supplier_comparisons_excel,
)

results = compare_suppliers(quotes)
save_supplier_comparisons_excel(results, "supplier_comparison.xlsx")
```

The comparison workbook includes the cost breakdown and landed cost, with a frozen header row and filters. Excel formulas are not evaluated by OpenTradeKit; import reads cached cell values when available.

For cross-currency comparisons, export the normalized results with the original quote and FX audit trail:

```python
from opentradekit import (
    compare_suppliers_in_currency,
    save_normalized_supplier_comparisons_excel,
)

ranked = compare_suppliers_in_currency(
    quotes,
    exchange_rates=rates,
    target_currency="CNY",
)
save_normalized_supplier_comparisons_excel(
    ranked,
    "supplier_comparison_cny.xlsx",
)
```

The **Normalized comparison** worksheet contains original quote amounts, source and target currencies, the applied rate, provider observation date, UTC retrieval timestamp, converted cost components, and landed cost. A second **Methodology** worksheet explains the calculation fields. Results are ranked by landed cost in the target currency. Identity conversions have no provider observation date, which is left blank rather than fabricated.


## Command-line interface

Install OpenTradeKit, then run `opentradekit` (or
`python -m opentradekit.cli`) from a terminal.

Calculate landed cost using decimal arithmetic:

```bash
opentradekit landed-cost --goods-cost 1000 --freight 120 --insurance 20 --duty-rate 0.05 --other-fees 30
```

Calculate gross margin and markup:

```bash
opentradekit margin --cost 1228.50 --selling-price 1500
```

Inspect one Incoterms 2020 rule or list rules for a transport mode:

```bash
opentradekit incoterms CIP
opentradekit incoterms --transport sea
```

Compare quotes from a CSV file and optionally save the ranked result:

```bash
opentradekit compare-csv suppliers.csv --output comparison.csv
```

The landed-cost duty base follows the library's documented simplified model
(goods + freight + insurance); confirm the legally applicable customs value
and duty base for the destination country. The CLI does not fetch exchange
rates or convert currencies. Supplier CSV comparisons require all quotes to
use the same currency. Monetary calculations do not apply currency rounding.


## Desktop application (early development)

The repository includes a cross-platform desktop interface built with PySide6
for macOS and Windows. Current screens include:

- Import-cost calculator with local calculation history.
- Supplier comparison with CSV/Excel quote import and CSV export.
- Shipment shared-cost allocation by value, quantity, weight, volume, or equal share.
- Trade-project management and project links for calculations and supplier quotes.
- Versioned JSON export/import of a complete project, including its calculations and supplier quotes.
- Searchable calculation and supplier-quote history with filtered CSV and Excel export.
- Edit and delete saved supplier quotes from the history view; edits preserve the original date and project association.
- SQLite database backup/restore, with validation and an automatic safety backup before restore.
- Trade-document entry for commercial invoices, proforma invoices, and packing lists.
- Trade-document export to PDF, CSV, and JSON.
- Incoterms 2020 reference browser covering all 11 rules, with transport filters.

Install the desktop dependencies and launch the application:

```bash
python -m pip install -e ".[desktop,excel]"
opentradekit-desktop
```

The desktop extra includes PySide6, ReportLab for PDF export, and openpyxl for Excel import/export. PDF documents can use a user-selected TrueType font for
Cyrillic and other scripts. Use a font with the required glyphs and confirm
that its licence permits embedding.

The desktop database is stored in the operating system's application-data
directory. It is local to the computer and is not synchronized to a cloud
account. Use **Export selected project** to move one project and its related
records as a portable JSON file, or **Import project** to add that file to
another OpenTradeKit database. Import does not overwrite an existing project
with the same name. Use the database backup controls to move the entire local
database, including all projects and history. The application remains in alpha; validate generated documents and
all transaction details before using them commercially.

GitHub Actions builds experimental application bundles for macOS Apple
Silicon and Windows x64. These are CI artifacts, not signed/notarized public
installers. Do not treat them as a stable production release.

## Contributing

Issues and pull requests are welcome. Please include tests for bug fixes and new calculations. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

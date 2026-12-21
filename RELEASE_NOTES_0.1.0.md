# OpenTradeKit 0.1.0 — Release Notes (Draft)

**Status:** Draft only. No GitHub Release or PyPI publication has been made.

## Highlights

OpenTradeKit 0.1.0 is the first planned public release of a Python toolkit for transparent import-cost calculations and common trade-document workflows.

### Calculations and supplier comparison
- Landed-cost and gross-margin calculations with float and Decimal APIs.
- Supplier quote comparison in one currency and normalized comparison across currencies.
- Direct quote conversion and dated reference exchange rates from Frankfurter.
- Conversion records retain the original quote, converted quote, rate date, retrieval timestamp, and source.

### Shipment and trade references
- Decimal allocation of shared shipment charges by value, quantity, weight, volume, or equal share.
- Reference profiles for all 11 Incoterms 2020 rules.

### Trade documents and file workflows
- Validated data models for commercial invoices, proforma invoices, and packing lists.
- CSV import/export for supplier quotes, conversion history, and trade documents.
- Optional Excel import/export, including FX audit reports and trade-document templates.
- Optional PDF export for invoices and packing lists.

### Command line
- Landed-cost and margin calculations.
- Incoterms lookup and transport-mode filtering.
- Supplier comparison from CSV.

### Compatibility and quality
- Python 3.10–3.13.
- Automated test matrix, source/wheel builds, distribution metadata checks, and installed-wheel smoke tests.
- PEP 561 py.typed marker.

## Installation

Core package:

    python -m pip install opentradekit

Optional features:

    python -m pip install "opentradekit[excel]"
    python -m pip install "opentradekit[pdf]"

## Important limitations

- Frankfurter provides reference rates, not executable bid/ask transaction rates.
- Currency codes are checked for three-letter ASCII format, not fully validated against ISO 4217.
- Monetary calculations do not apply currency-specific rounding automatically.
- Customs duty bases, tax treatment, HS classification, origin eligibility, and jurisdiction-specific document requirements must be verified with authoritative sources and qualified professionals.
- Excel/PDF templates are starting points, not jurisdiction-certified or digitally signed documents.
- Decimal supplier APIs are not yet integrated with CSV/Excel supplier import/export.

## Before publication

- Confirm the release version and date.
- Review the complete changelog and run the release checklist.
- Verify package name availability and trusted publishing configuration on PyPI.
- Build and inspect source and wheel distributions from the release commit.
- Create a Git tag and GitHub Release only after explicit maintainer approval.
- Publish to PyPI only after explicit maintainer approval.

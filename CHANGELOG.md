# Changelog

All notable changes to OpenTradeKit are documented in this file.

This project follows a lightweight Keep a Changelog format. Dates and release
versions will be added when a release is published.

## [Unreleased]

### Added
- Versioned JSON import/export for FX conversion audit records, preserving original and converted amounts plus exchange-rate provenance.
- Versioned JSON import/export for supplier quotes using float or Decimal models, string-encoded monetary values, and strict schema validation.
- Versioned JSON import/export for trade documents, with exact Decimal string serialization and strict schema/line-total validation.
- End-to-end workflow tests for supplier CSV comparison, dated FX audit exports, and trade-document CSV/Excel/PDF round trips.
- Project roadmap with MVP milestones and explicit non-goals.
- Command-line interface for landed-cost and margin calculations, Incoterms lookup, and CSV supplier comparison.
- Validated Excel import for OpenTradeKit trade-document workbooks, enabling invoice and packing-list round trips.
- Validated CSV import for commercial invoices, proforma invoices, and packing lists, including line-total and repeated-header checks.
- Optional ReportLab PDF export for invoices and packing lists, with multi-page tables and configurable TrueType fonts.
- Formatted Excel export for commercial invoices, proforma invoices, and packing lists.
- Structured trade-document data models for commercial invoices, proforma invoices, and packing lists, with validated line items and CSV export.
- Incoterms 2020 reference profiles and lookup/filter helpers for all 11 rules.
- Decimal-based allocation of shared shipment charges by value, quantity, weight, volume, or equal share.
- Float- and Decimal-based landed-cost and margin calculations.
- Supplier quote comparison in a shared currency and across currencies.
- Dated reference exchange-rate retrieval through Frankfurter, with conversion
  provenance retained in comparison results.
- CSV import/export for supplier quotes, comparisons, and conversion audit
  records.
- Optional Excel import/export, including normalized comparisons with an FX
  audit trail.
- Regression coverage for invalid numeric values, malformed exchange-rate
  records, and CSV/Excel validation.

### Changed
- Trade-document issue dates now reject `datetime` values, which are not valid date-only document dates.
- Corrected the build-artifact ignore rule and removed accidentally tracked Python bytecode files.

### Changed
- Strengthened validation of numeric inputs, supplier names, currency fields,
  exchange-rate records, and Excel monetary cells.
- Boolean values are rejected where numeric amounts or exchange rates are
  expected.
- Oversized values that cannot be represented as finite floats are rejected
  with a clear validation error.

### Notes
- No PyPI release has been published by this changelog entry.
- Currency rounding is not applied automatically; callers remain responsible
  for applying the appropriate currency- and transaction-specific rules.
- Frankfurter rates are reference rates, not executable bid/ask prices.

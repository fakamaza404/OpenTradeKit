# OpenTradeKit Roadmap

This roadmap separates capabilities already present from work that remains. It is a project plan, not a promise that every future item will be implemented.

## Current baseline

The repository currently provides:

- Landed-cost and gross-margin calculations, including additive Decimal APIs.
- Supplier quote validation, comparison, direct-currency normalization, and versioned JSON interchange for float and Decimal quote records.
- Dated reference exchange rates from Frankfurter, with conversion provenance.
- CSV and Excel supplier workflows, including normalized comparison exports.
- Shipment-level charge allocation across five allocation bases.
- Incoterms 2020 reference data for all 11 rules.
- Commercial invoice, proforma invoice, and packing-list data models.
- Trade-document JSON and CSV import/export, formatted Excel import/export, and optional PDF export.
- A command-line interface for common calculations, Incoterms lookup, and same-currency CSV comparison.
- Automated tests and package-build checks for Python 3.10–3.13.

## MVP completion

The next milestone is a dependable first public release candidate.

- [x] Core calculation, supplier, currency, shipment, and Incoterms modules.
- [x] Trade-document data model and CSV/Excel/PDF workflows.
- [x] Initial CLI and packaging configuration.
- [x] CI matrix and package build validation.
- [x] End-to-end integration tests covering complete supplier and document workflows.
- [x] API and CLI reference documentation with realistic, copy-paste examples.
- [x] Review validation, error messages, and optional-dependency behavior across supported Python versions.
- [x] Prepare the 0.1.0 release checklist and draft release notes.
- [ ] Execute the release process after maintainer approval (final artifact inspection, tag, GitHub Release, and PyPI publication).

## Post-MVP priorities

### Interoperability
- [x] Versioned JSON import/export for trade documents.
- [x] Versioned JSON import/export for supplier quote records (float and Decimal models).
- Stable, documented schemas and explicit schema-version handling.
- More CLI workflows, including document validation and export.

### Trade operations
- Configurable landed-cost scenarios and transparent cost breakdowns.
- Additional shipment and supplier comparison reports.
- Reusable templates and sample datasets for common workflows.

### Data integrations
- Additional exchange-rate providers behind a consistent interface.
- Optional integrations for tariff and customs reference data only where authoritative, licensed, and maintainable sources are available.
- Clear source, observation-date, and retrieval-time provenance for external data.

### Quality and adoption
- Type-checking and linting in CI.
- Documentation site or structured API reference.
- Compatibility and security review of dependencies.
- Community contribution examples and issue triage.

## Explicit non-goals without reliable data sources

- Automatically assigning legally binding HS classifications.
- Claiming universal or country-specific customs duty accuracy without current authoritative tariff data.
- Replacing customs brokers, legal or tax professionals, banks, freight forwarders, or accounting systems.
- Processing payments, storing credentials, or submitting customs declarations.

## Release principles

- Do not silently round monetary values; document rounding boundaries and let callers apply transaction-specific rules.
- Preserve original values and provenance when converting currencies.
- Prefer deterministic calculations and testable inputs over opaque estimates.
- Treat external rates and trade references as dated data, not guaranteed transaction terms.
- Do not publish a release until the release checklist and CI are complete.

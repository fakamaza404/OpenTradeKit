# OpenTradeKit

A small, open-source Python toolkit for transparent import-cost and trade-margin calculations.

> OpenTradeKit does not provide legal, customs, tax, or financial advice. It calculates from rates and amounts supplied by the user; verify local rules with the relevant authorities.

## Current scope

- Calculate landed cost from item cost, freight, insurance, duty, and other fees.
- Calculate gross profit and gross margin from a selling price.
- Compare supplier quotes using a consistent landed-cost model.
- Convert supplier quote amounts using an exchange rate supplied by the user.
- Import supplier quotes from CSV and export comparison results.
- Keep calculations deterministic and easy to test.

## Quick start

Requires Python 3.10+.

```bash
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

Currency codes are not restricted to a built-in list. You can use codes such as `CNY` (Chinese yuan) and `TRY` (Turkish lira), as well as `USD`, `EUR`, or other currencies. For example, set `target_currency="CNY"` or `target_currency="TRY"` when converting a quote. The exchange rate must be supplied by you and should match the transaction's chosen source and date. In this example, 1 USD = 0.92 EUR. The rate must be supplied by the caller; OpenTradeKit does not fetch live exchange rates or determine which rate is appropriate for a transaction. Converted monetary amounts are not rounded automatically. The duty percentage is unchanged.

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

## Contributing

Issues and pull requests are welcome. Please include tests for bug fixes and new calculations. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

# OpenTradeKit

A small, open-source Python toolkit for transparent import-cost and trade-margin calculations.

> OpenTradeKit does not provide legal, customs, tax, or financial advice. It calculates from rates and amounts supplied by the user; verify local rules with the relevant authorities.

## Current scope

- Calculate landed cost from item cost, freight, insurance, duty, and other fees.
- Calculate gross profit and gross margin from a selling price.
- Keep calculations deterministic and easy to test.
- Provide a small Python API that can later support a CLI and CSV workflows.

## Quick start

Requires Python 3.10+.

```bash
python -m pip install -e .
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
    SupplierQuote(
        supplier="Supplier A",
        currency="USD",
        goods_cost=1000,
        freight=200,
    ),
    SupplierQuote(
        supplier="Supplier B",
        currency="USD",
        goods_cost=900,
        freight=50,
    ),
    SupplierQuote(
        supplier="Supplier C",
        currency="USD",
        goods_cost=1100,
    ),
]

results = compare_suppliers(quotes)

for result in results:
    print(
        result.supplier,
        result.currency,
        result.landed_cost.total,
    )
```

The results are sorted from the lowest to the highest landed cost.

All quotes must use the same currency. Duplicate supplier names are rejected.

## Contributing

Issues and pull requests are welcome. Please include tests for bug fixes and new calculations. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

## CSV Import and Export

OpenTradeKit supports importing supplier quotes from CSV files and exporting comparison results.

### Import supplier quotes

Create a CSV file with the following columns:

```csv
supplier,currency,goods_cost,freight,insurance,duty_rate,other_fees
Supplier A,USD,1000,100,20,0.05,30
Supplier B,USD,900,80,15,0.05,25

Supplier A,USD,1000,100,20,0.05,30
Supplier B,USD,900,80,15,0.05,25

Обязательные столбцы:
- `supplier` — название поставщика.
- `currency` — валюта.
- `goods_cost` — стоимость товара.

Остальные столбцы необязательны. Если они отсутствуют, их значения принимаются равными `0`.

### Загрузка данных

```python
from opentradekit import load_supplier_quotes_csv

quotes = load_supplier_quotes_csv("suppliers.csv")
```

### Экспорт результатов сравнения

```python
from opentradekit import (
    compare_suppliers,
    save_supplier_comparisons_csv,
)

results = compare_suppliers(quotes)

save_supplier_comparisons_csv(
    results,
    "comparison_results.csv",
)
```

В итоговый CSV-файл включаются данные о поставщиках и рассчитанная стоимость поставки (landed cost).

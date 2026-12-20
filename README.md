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

## Example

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

margin = calculate_margin(cost=landed.total, selling_price=1500)
print(margin.gross_margin_percent)
```

All monetary inputs must use the same currency. Rates are decimals (5% = `0.05`).

## Contributing

Issues and pull requests are welcome. Please include tests for bug fixes and new calculations. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).

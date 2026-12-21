"""Command-line interface for common OpenTradeKit workflows."""

import argparse
import sys

from .calculations import calculate_landed_cost_decimal, calculate_margin_decimal
from .csv_io import load_supplier_quotes_csv, save_supplier_comparisons_csv
from .incoterms import get_incoterm, list_incoterms
from .suppliers import compare_suppliers


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="opentradekit",
        description="Practical calculations and reference tools for international trade.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    landed = commands.add_parser("landed-cost", help="Calculate estimated landed cost.")
    landed.add_argument("--goods-cost", required=True)
    landed.add_argument("--freight", default="0")
    landed.add_argument("--insurance", default="0")
    landed.add_argument("--duty-rate", default="0", help="Fraction, e.g. 0.05 for 5%%.")
    landed.add_argument("--other-fees", default="0")

    margin = commands.add_parser("margin", help="Calculate gross profit and margin.")
    margin.add_argument("--cost", required=True)
    margin.add_argument("--selling-price", required=True)

    incoterms = commands.add_parser("incoterms", help="Inspect Incoterms 2020 reference rules.")
    incoterms.add_argument("code", nargs="?")
    incoterms.add_argument("--transport", choices=("any", "sea"))

    compare = commands.add_parser("compare-csv", help="Compare supplier quotes from CSV.")
    compare.add_argument("input", help="Input CSV containing supplier quotes.")
    compare.add_argument("--output", help="Optional path for comparison-results CSV.")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "landed-cost":
            result = calculate_landed_cost_decimal(
                goods_cost=args.goods_cost,
                freight=args.freight,
                insurance=args.insurance,
                duty_rate=args.duty_rate,
                other_fees=args.other_fees,
            )
            print(f"Goods cost:  {result.goods_cost}")
            print(f"Freight:     {result.freight}")
            print(f"Insurance:   {result.insurance}")
            print(f"Duty:        {result.duty}")
            print(f"Other fees:  {result.other_fees}")
            print(f"Landed cost: {result.total}")
        elif args.command == "margin":
            result = calculate_margin_decimal(
                cost=args.cost, selling_price=args.selling_price
            )
            print(f"Gross profit:       {result.gross_profit}")
            print(f"Gross margin:       {result.gross_margin_percent}%")
            print(f"Markup:             {result.markup_percent}%")
        elif args.command == "incoterms":
            if args.code:
                if args.transport:
                    parser.error("--transport cannot be combined with an Incoterm code")
                rules = (get_incoterm(args.code),)
            else:
                rules = list_incoterms(transport=args.transport)
            for rule in rules:
                print(f"{rule.code} — {rule.name}")
                print(f"  Transport: {', '.join(rule.transport_modes)}")
                print(f"  Delivery: {rule.delivery_point}")
                print(f"  Risk transfer: {rule.risk_transfer}")
        elif args.command == "compare-csv":
            results = compare_suppliers(load_supplier_quotes_csv(args.input))
            for rank, item in enumerate(results, start=1):
                print(f"{rank}. {item.supplier}: {item.landed_cost.total:.2f} {item.currency}")
            if args.output:
                save_supplier_comparisons_csv(results, args.output)
                print(f"Saved comparison: {args.output}")
        return 0
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

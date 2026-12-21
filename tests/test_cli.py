"""Tests for the OpenTradeKit command-line interface."""

from opentradekit.cli import main


def test_landed_cost_cli(capsys):
    assert main([
        "landed-cost", "--goods-cost", "1000", "--freight", "100",
        "--duty-rate", "0.1",
    ]) == 0
    output = capsys.readouterr().out
    assert "Duty:        110.0" in output
    assert "Landed cost: 1210.0" in output


def test_margin_cli(capsys):
    assert main(["margin", "--cost", "80", "--selling-price", "100"]) == 0
    output = capsys.readouterr().out
    assert "Gross profit:       20.00" in output
    assert "Gross margin:       20.00%" in output


def test_incoterms_cli(capsys):
    assert main(["incoterms", "CIP"]) == 0
    output = capsys.readouterr().out
    assert "CIP — Carriage and Insurance Paid To" in output
    assert "first carrier" in output


def test_incoterms_filter_cli(capsys):
    assert main(["incoterms", "--transport", "sea"]) == 0
    output = capsys.readouterr().out
    assert "FOB — Free on Board" in output
    assert "EXW — Ex Works" not in output


def test_compare_csv_cli(tmp_path, capsys):
    source = tmp_path / "quotes.csv"
    source.write_text(
        "supplier,currency,goods_cost,freight\n"
        "Supplier A,USD,100,10\nSupplier B,USD,90,30\n",
        encoding="utf-8",
    )
    destination = tmp_path / "comparison.csv"
    assert main(["compare-csv", str(source), "--output", str(destination)]) == 0
    output = capsys.readouterr().out
    assert "1. Supplier A: 110.00 USD" in output
    assert destination.exists()
    assert "landed_cost" in destination.read_text(encoding="utf-8")


def test_invalid_landed_cost_returns_error(capsys):
    assert main(["landed-cost", "--goods-cost", "-1"]) == 2
    assert "error:" in capsys.readouterr().err

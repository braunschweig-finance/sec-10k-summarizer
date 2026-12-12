"""
Offline tests for the cash-quality metrics (quality.py). Made-up 10-K inputs, so every expected value can be checked by hand.
Run from api/:  python -m pytest tests
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

import quality
from test_valuation import fund, hit


def with_lines(f, **lines):
    f["years"][-1]["values"].update({k: hit(v) for k, v in lines.items()})
    return f


def by_name(result):
    return {m["metric"]: m for m in result["metrics"]}


def base():
    # Revenue 1,000M, EBIT 200M, D&A 50M, debt 300M, cash 100M, equity 800M, 100M shares at $20 = 2,000M market value
    return with_lines(fund("AAA"), **{"Operating Cash Flow": 250e6, "Capital Expenditures": 70e6, "Share Repurchases": 60e6,
                                      "Income Tax Expense": 25e6, "Pretax Income": 100e6})


def test_hand_checked_values():
    m = by_name(quality.metrics(base(), 20.0, date(2026, 6, 30)))
    assert m["FCF Margin"]["value"] == pytest.approx(18.0)          # (250 - 70) / 1,000
    assert m["ROIC"]["tax_rate"] == pytest.approx(0.25)             # 25 / 100
    assert m["ROIC"]["invested_capital"] == pytest.approx(1000e6)   # 300 + 800 - 100
    assert m["ROIC"]["value"] == pytest.approx(15.0)                # 200 x 0.75 / 1,000
    assert m["Debt / EBITDA"]["value"] == pytest.approx(1.2)        # 300 / (200 + 50)
    assert m["Buyback Yield"]["value"] == pytest.approx(3.0)        # 60 / 2,000
    assert all(i["concept"] and i["accn"] for x in m.values() for i in x["inputs"])


def test_odd_tax_rate_falls_back_to_statutory():
    f = with_lines(base(), **{"Pretax Income": -10e6})
    roic = by_name(quality.metrics(f, 20.0, date(2026, 6, 30)))["ROIC"]
    assert roic["tax_rate"] == 0.21 and "21%" in roic["note"]
    assert roic["value"] == pytest.approx(200 * 0.79 / 1000 * 100)


def test_missing_lines_and_banks():
    f = fund("BANK", sic="6022")
    m = by_name(quality.metrics(f, 20.0, date(2026, 6, 30)))
    assert m["FCF Margin"]["value"] is None and m["FCF Margin"]["note"]
    assert m["ROIC"]["value"] is None and "Not meaningful" in m["ROIC"]["note"]
    assert m["Debt / EBITDA"]["value"] is None
    assert m["Buyback Yield"]["value"] is None and m["Buyback Yield"]["note"]


def test_negative_ebitda_is_not_meaningful():
    f = fund("LOSS", ebit=-300e6, da=50e6)
    m = by_name(quality.metrics(f, 20.0, date(2026, 6, 30)))
    assert m["Debt / EBITDA"]["value"] is None and "Not meaningful" in m["Debt / EBITDA"]["note"]

"""Cash-quality metrics from the latest 10-K: FCF margin, ROIC, debt/EBITDA and buyback yield.

Every input is a us-gaap line as first filed in the 10-K (sec_core.valuation_year), with its accession, and the debt,
cash, EBIT, EBITDA and market value are the same numbers the fair value estimate uses (valuation.build_row), so the
two tabs never disagree.

  FCF margin     = (operating cash flow - capital expenditures) / revenue
  ROIC           = EBIT x (1 - effective tax rate) / (debt + shareholders' equity - cash)
                   effective tax rate = income tax expense / pretax income; when that isn't meaningful (pretax income
                   not positive, or the rate outside 0-50%), the 21% US federal rate is used and the note says so
  Debt / EBITDA  = debt / (EBIT + depreciation & amortization)
  Buyback yield  = cash paid to repurchase common stock / market value of equity

Debt and EBITDA mean something different for banks, insurers and REITs (debt is part of the business), so ROIC and
debt/EBITDA are shown as "not meaningful" for the Financials and Real Estate sectors, as the fair value tab does.
"""

import sectors
import valuation

STATUTORY_TAX = 0.21
NM_SECTORS = valuation.EQUITY_SECTORS


def _line(year, name):
    hit = year["values"].get(name)
    return {"name": name, "value": hit["value"], "concept": hit["concept"], "accn": hit.get("accn"), "url": hit.get("url")} if hit else None


def _metric(name, unit, value, formula, inputs, note=None):
    return {"metric": name, "unit": unit, "value": value, "formula": formula, "inputs": [i for i in inputs if i], "note": note}


def metrics(fund, price, price_date):
    """The four metrics for the latest fiscal year at this share price, or {"available": False, "reason": ...}."""
    row = valuation.build_row(fund, price, price_date)
    year, _ = valuation.pick_years(fund)
    if row is None or year is None:
        return {"available": False, "reason": "The latest 10-K doesn't have the revenue and share count these metrics need."}
    g = lambda n: valuation._v(year, n)
    sector = sectors.sector(fund.get("sic"))
    nm = sector in NM_SECTORS
    revenue = g("Revenue")
    ebit, ebitda = row["figures"]["EBIT"], row["figures"]["EBITDA"]
    debt, cash, equity, mcap = row["debt"], row["cash"], g("Shareholders' Equity"), row["market_cap"]
    debt_lines = [_line(year, p) for p in row["debt_parts"]]
    out = []

    # FCF margin
    ocf, capex = g("Operating Cash Flow"), g("Capital Expenditures")
    fcf = ocf - capex if ocf is not None and capex is not None else None
    out.append(_metric(
        "FCF Margin", "pct", fcf / revenue * 100 if fcf is not None and revenue and revenue > 0 else None,
        "(Operating cash flow - Capital expenditures) / Revenue",
        [_line(year, "Operating Cash Flow"), _line(year, "Capital Expenditures"), _line(year, "Revenue")],
        None if fcf is not None else "Operating cash flow or capital expenditures isn't tagged in the 10-K."))

    # ROIC
    if nm:
        out.append(_metric("ROIC", "pct", None, "EBIT x (1 - tax rate) / (Debt + Equity - Cash)", [],
                           f"Not meaningful for {sector}: debt is part of the business."))
    else:
        tax, pretax = g("Income Tax Expense"), g("Pretax Income")
        rate, rate_note = STATUTORY_TAX, "21% US federal rate used: the filed tax rate isn't meaningful this year."
        if tax is not None and pretax and pretax > 0 and 0 <= tax / pretax <= 0.5:
            rate, rate_note = tax / pretax, None
        invested = (debt or 0) + equity - (cash or 0) if equity is not None else None
        value = ebit * (1 - rate) / invested * 100 if ebit is not None and invested and invested > 0 else None
        note = rate_note
        if invested is not None and invested <= 0:
            note = "Not meaningful: invested capital (debt + equity - cash) is zero or negative."
        out.append(_metric(
            "ROIC", "pct", value, "EBIT x (1 - tax rate) / (Debt + Equity - Cash)",
            [_line(year, "Operating Income"), _line(year, "Income Tax Expense"), _line(year, "Pretax Income"),
             *debt_lines, _line(year, "Shareholders' Equity")],
            note) | {"tax_rate": rate, "invested_capital": invested})

    # Debt / EBITDA
    if nm:
        out.append(_metric("Debt / EBITDA", "x", None, "Debt / (EBIT + D&A)", [], f"Not meaningful for {sector}: debt is part of the business."))
    else:
        value = (debt or 0) / ebitda if ebitda and ebitda > 0 else None
        note = None if value is not None else "Not meaningful: EBITDA is zero, negative or not tagged."
        if value is not None and debt is None:
            note = "No debt is tagged in the 10-K, so debt is counted as zero."
        out.append(_metric("Debt / EBITDA", "x", value, "Debt / (EBIT + D&A)",
                           [*[d for d in debt_lines if d and d["name"] not in ("Cash", "Short-term Investments")],
                            _line(year, "Operating Income"), _line(year, "Depreciation & Amortization")], note)
                   | {"ebitda": ebitda, "debt": debt})

    # Buyback yield
    buybacks = g("Share Repurchases")
    out.append(_metric(
        "Buyback Yield", "pct", buybacks / mcap * 100 if buybacks is not None and mcap > 0 else None,
        "Cash paid to repurchase common stock / Market value of equity",
        [_line(year, "Share Repurchases")],
        None if buybacks is not None else "No share repurchases are tagged in the 10-K (likely none that year).")
        | {"market_cap": mcap, "shares": row["shares"], "shares_source": row["shares_source"]})

    return {"available": True, "ticker": fund["ticker"], "name": fund.get("name", ""), "sector": sector,
            "fiscal_year": year.get("fiscal_year"), "fy_end": year["fy_end"], "price": price,
            "price_date": row["price_date"], "metrics": out}

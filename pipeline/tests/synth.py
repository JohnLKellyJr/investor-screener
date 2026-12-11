"""Build synthetic SEC "company facts" payloads for tests and the offline UI demo.

The shape matches data.sec.gov/api/xbrl/companyfacts: each 10-K reports the current year and two
prior years, so most periods appear in several filings, as they do in real data.
"""
from __future__ import annotations

from datetime import date

DURATION_TAGS = {
    "revenue": ("Revenues", "USD"),
    "gross_profit": ("GrossProfit", "USD"),
    "operating_income": ("OperatingIncomeLoss", "USD"),
    "pretax_income": ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "USD"),
    "income_tax": ("IncomeTaxExpenseBenefit", "USD"),
    "net_income": ("NetIncomeLoss", "USD"),
    "interest_expense": ("InterestExpense", "USD"),
    "eps_diluted": ("EarningsPerShareDiluted", "USD/shares"),
    "shares_diluted": ("WeightedAverageNumberOfDilutedSharesOutstanding", "shares"),
    "dna": ("DepreciationDepletionAndAmortization", "USD"),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", "USD"),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities", "USD"),
    "sbc": ("ShareBasedCompensation", "USD"),
    "dividends": ("PaymentsOfDividendsCommonStock", "USD"),
    "buybacks": ("PaymentsForRepurchaseOfCommonStock", "USD"),
}
INSTANT_TAGS = {
    "equity": ("StockholdersEquity", "USD"),
    "total_assets": ("Assets", "USD"),
    "current_assets": ("AssetsCurrent", "USD"),
    "current_liabilities": ("LiabilitiesCurrent", "USD"),
    "cash": ("CashAndCashEquivalentsAtCarryingValue", "USD"),
    "lt_debt_noncurrent": ("LongTermDebtNoncurrent", "USD"),
    "inventory": ("InventoryNet", "USD"),
}


def company(start_year=2015, years=10, revenue=10e9, growth=0.08, gross_margin=0.55, op_margin=0.30,
            tax=0.21, debt=5e9, cash=4e9, shares=1e9, share_drift=-0.015, capex_pct=0.04, dna_pct=0.035,
            sbc_pct=0.01, payout=0.6, interest=150e6, equity0=8e9, losses=(), fy_month=12, inventory_pct=0.10,
            inventory_growth=None):
    """Return {year: {field: value}} for a steady synthetic business."""
    data = {}
    equity = equity0
    for i in range(years):
        y = start_year + i
        rev = revenue * (1 + growth) ** i
        oi = rev * op_margin
        pretax = oi - interest
        ni = pretax * (1 - tax)
        if y in losses:
            ni = -abs(ni) * 0.3
            pretax = ni
            oi = ni  # an operating loss, not just a write-down below the operating line
        sh = shares * (1 + share_drift) ** i
        div = max(ni, 0) * payout
        equity += ni - div - (abs(share_drift) * sh * 20 if share_drift < 0 else 0)
        data[y] = {
            "revenue": rev, "gross_profit": rev * gross_margin, "operating_income": oi, "pretax_income": pretax,
            "income_tax": pretax * tax, "net_income": ni, "interest_expense": interest, "eps_diluted": ni / sh,
            "shares_diluted": sh, "dna": rev * dna_pct, "capex": rev * capex_pct,
            "operating_cash_flow": ni + rev * dna_pct, "buybacks": max(ni, 0) * 0.3, "sbc": rev * sbc_pct, "dividends": div,
            "equity": equity, "total_assets": equity + debt + 3e9, "current_assets": cash + rev * 0.2,
            "current_liabilities": rev * 0.12, "cash": cash, "lt_debt_noncurrent": debt,
            "inventory": (revenue * inventory_pct * (1 + (growth if inventory_growth is None else inventory_growth)) ** i
                          if inventory_pct else None),
        }
    return data


def facts_from(data: dict, fy_month=12) -> dict:
    """Turn {year: {field: value}} into a company-facts payload."""
    facts: dict = {"us-gaap": {}, "dei": {}}
    years = sorted(data)

    def end_of(y):
        return date(y, fy_month, 28 if fy_month == 2 else 30 if fy_month in (4, 6, 9, 11) else 31)

    def add(tag, unit, item):
        facts["us-gaap"].setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(item)

    for filing_year in years:
        filed = date(filing_year + (1 if fy_month == 12 else 0), 2 if fy_month == 12 else 11, 15).isoformat()
        for y in (filing_year - 2, filing_year - 1, filing_year):
            if y not in data:
                continue
            end = end_of(y)
            start = date.fromordinal(end.toordinal() - 364)
            for field, (tag, unit) in DURATION_TAGS.items():
                val = data[y].get(field)
                if val is None:
                    continue
                add(tag, unit, {"start": start.isoformat(), "end": end.isoformat(), "val": val,
                                "fy": filing_year, "fp": "FY", "form": "10-K", "filed": filed})
            for field, (tag, unit) in INSTANT_TAGS.items():
                val = data[y].get(field)
                if val is None or y < filing_year - 1:
                    continue
                add(tag, unit, {"end": end.isoformat(), "val": val, "fy": filing_year, "fp": "FY",
                                "form": "10-K", "filed": filed})
    last = years[-1]
    facts["dei"]["EntityCommonStockSharesOutstanding"] = {"units": {"shares": [
        {"end": date(last + 1, 1, 31).isoformat(), "val": data[last]["shares_diluted"] * 0.99,
         "fy": last, "fp": "FY", "form": "10-K", "filed": date(last + 1, 2, 15).isoformat()}]}}
    return {"cik": 1, "entityName": "Synthetic Co", "facts": facts}

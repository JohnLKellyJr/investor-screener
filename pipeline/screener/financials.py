"""Turn SEC EDGAR XBRL "company facts" into a clean table of annual (10-K) figures.

Companies use different XBRL tags for the same line item, and tags change over time
(for example revenue before and after ASC 606). Each field below lists tags in order of
preference; a later tag only fills years the earlier tags leave empty.
"""
from __future__ import annotations

from datetime import date, timedelta

ANNUAL_FORMS = ("10-K", "10-K/A", "10-KT", "10-KT/A")

# field -> (taxonomy, [tags], unit, kind)
DURATION = "duration"
INSTANT = "instant"

FIELDS: dict[str, tuple[str, list[str], str, str]] = {
    "revenue": ("us-gaap", [
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
        "SalesRevenueGoodsNet",
        "SalesRevenueServicesNet",
    ], "USD", DURATION),
    "gross_profit": ("us-gaap", ["GrossProfit"], "USD", DURATION),
    "cost_of_revenue": ("us-gaap", [
        "CostOfRevenue",
        "CostOfGoodsAndServicesSold",
        "CostOfGoodsSold",
        "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
    ], "USD", DURATION),
    "operating_income": ("us-gaap", ["OperatingIncomeLoss"], "USD", DURATION),
    "pretax_income": ("us-gaap", [
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
        "IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic",
    ], "USD", DURATION),
    "income_tax": ("us-gaap", ["IncomeTaxExpenseBenefit"], "USD", DURATION),
    "net_income": ("us-gaap", ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"], "USD", DURATION),
    "interest_expense": ("us-gaap", [
        "InterestExpense",
        "InterestExpenseNonoperating",
        "InterestExpenseDebt",
        "InterestAndDebtExpense",
        "InterestExpenseNet",
    ], "USD", DURATION),
    "eps_diluted": ("us-gaap", ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"], "USD/shares", DURATION),
    "shares_diluted": ("us-gaap", ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted", "WeightedAverageNumberOfSharesOutstandingBasic"], "shares", DURATION),
    "dna": ("us-gaap", [
        "DepreciationDepletionAndAmortization",
        "DepreciationAmortizationAndAccretionNet",
        "DepreciationAndAmortization",
        "Depreciation",
    ], "USD", DURATION),
    "capex": ("us-gaap", ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"], "USD", DURATION),
    "operating_cash_flow": ("us-gaap", [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ], "USD", DURATION),
    "sbc": ("us-gaap", ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"], "USD", DURATION),
    "buybacks": ("us-gaap", ["PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"], "USD", DURATION),
    "dividends": ("us-gaap", ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends", "DividendsCommonStockCash", "DividendsCommonStock"], "USD", DURATION),
    # Balance sheet (instants)
    "equity": ("us-gaap", ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"], "USD", INSTANT),
    "total_assets": ("us-gaap", ["Assets"], "USD", INSTANT),
    "liabilities_reported": ("us-gaap", ["Liabilities"], "USD", INSTANT),
    "equity_incl_nci": ("us-gaap", ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity"], "USD", INSTANT),
    "current_assets": ("us-gaap", ["AssetsCurrent"], "USD", INSTANT),
    "current_liabilities": ("us-gaap", ["LiabilitiesCurrent"], "USD", INSTANT),
    "cash": ("us-gaap", [
        "CashAndCashEquivalentsAtCarryingValue",
        "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
        "Cash",
    ], "USD", INSTANT),
    "short_investments": ("us-gaap", ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"], "USD", INSTANT),
    "lt_debt_noncurrent": ("us-gaap", [
        "LongTermDebtNoncurrent",
        "LongTermDebtAndCapitalLeaseObligations",
        "LongTermNotesPayable",
        "SeniorLongTermNotes",
    ], "USD", INSTANT),
    "lt_debt_current": ("us-gaap", ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"], "USD", INSTANT),
    "lt_debt_total": ("us-gaap", ["LongTermDebt"], "USD", INSTANT),
    "short_debt": ("us-gaap", ["ShortTermBorrowings", "CommercialPaper", "DebtCurrent"], "USD", INSTANT),
    "inventory": ("us-gaap", ["InventoryNet", "InventoryGross", "RetailRelatedInventoryMerchandise"], "USD", INSTANT),
    "goodwill": ("us-gaap", ["Goodwill"], "USD", INSTANT),
    "intangibles": ("us-gaap", ["IntangibleAssetsNetExcludingGoodwill"], "USD", INSTANT),
    # Companies that split intangibles into finite- and indefinite-lived (e.g. purchased fund management
    # contracts) are summed in _derive.
    "intangibles_finite": ("us-gaap", ["FiniteLivedIntangibleAssetsNet"], "USD", INSTANT),
    "intangibles_indefinite": ("us-gaap", ["IndefiniteLivedIntangibleAssetsExcludingGoodwill"], "USD", INSTANT),
    "shares_outstanding": ("us-gaap", ["CommonStockSharesOutstanding"], "shares", INSTANT),
    # Banks
    "net_interest_income": ("us-gaap", ["InterestIncomeExpenseNet", "InterestIncomeExpenseAfterProvisionForLoanLoss"], "USD", DURATION),
    "noninterest_income": ("us-gaap", ["NoninterestIncome"], "USD", DURATION),
    "noninterest_expense": ("us-gaap", ["NoninterestExpense"], "USD", DURATION),
    "credit_provision": ("us-gaap", [
        "ProvisionForLoanLeaseAndOtherLosses",
        "ProvisionForLoanAndLeaseLosses",
        "ProvisionForCreditLossesNet",
        "FinancingReceivableCreditLossExpenseReversal",
        "ProvisionForLoanLossesExpensed",
    ], "USD", DURATION),
    "loans": ("us-gaap", [
        "LoansAndLeasesReceivableNetReportedAmount",
        "FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss",
        "LoansAndLeasesReceivableNetOfDeferredIncome",
        "LoansReceivableNet",
    ], "USD", INSTANT),
    # Insurers
    "premiums_earned": ("us-gaap", ["PremiumsEarnedNet", "PremiumsEarnedNetPropertyAndCasualty"], "USD", DURATION),
    "claims": ("us-gaap", ["PolicyholderBenefitsAndClaimsIncurredNet", "IncurredClaimsPropertyCasualtyAndLiability", "BenefitsLossesAndExpenses"], "USD", DURATION),
    "acquisition_costs": ("us-gaap", ["DeferredPolicyAcquisitionCostAmortizationExpense"], "USD", DURATION),
    "other_underwriting": ("us-gaap", ["OtherUnderwritingExpense", "GeneralAndAdministrativeExpense"], "USD", DURATION),
}

# Fields whose values are per-share or share counts, and so need stock-split adjustment.
SHARE_FIELDS = {"eps_diluted", "shares_diluted", "shares_outstanding"}


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _facts_for(facts: dict, taxonomy: str, tag: str, unit: str) -> list[dict]:
    return facts.get("facts", {}).get(taxonomy, {}).get(tag, {}).get("units", {}).get(unit, [])


def annual_values(facts: dict, taxonomy: str, tags: list[str], unit: str, kind: str) -> dict[str, tuple[float, str]]:
    """Return {period_end: (value, filed_date)} from annual reports.

    For each period end, the most recently filed value wins, so restated and split-adjusted
    comparatives in later 10-Ks replace the originals. Earlier tags win over later tags.
    """
    out: dict[str, tuple[float, str]] = {}
    for tag in tags:
        best: dict[str, tuple[float, str]] = {}
        for f in _facts_for(facts, taxonomy, tag, unit):
            if f.get("form") not in ANNUAL_FORMS or "end" not in f or f.get("val") is None:
                continue
            if kind == DURATION:
                if "start" not in f:
                    continue
                days = (_d(f["end"]) - _d(f["start"])).days
                if not 330 <= days <= 400:
                    continue
            end = f["end"]
            filed = f.get("filed", "")
            if end not in best or filed > best[end][1]:
                best[end] = (float(f["val"]), filed)
        for end, v in best.items():
            out.setdefault(end, v)
    return out


def _nearest(values: dict[str, tuple[float, str]], end: date, tolerance_days: int = 10):
    best = None
    for e, v in values.items():
        gap = abs((_d(e) - end).days)
        if gap <= tolerance_days and (best is None or gap < best[0]):
            best = (gap, v)
    return best[1] if best else None


def fiscal_label(end: date) -> int:
    """Fiscal year label: a year ending in Jan-May belongs to the previous year (retail calendars)."""
    return end.year if end.month >= 6 else end.year - 1


def annual_table(facts: dict, max_years: int = 11) -> list[dict]:
    """Build rows (oldest first) keyed by fiscal year end, using net income periods as the anchor."""
    raw = {name: annual_values(facts, tax, tags, unit, kind) for name, (tax, tags, unit, kind) in FIELDS.items()}
    anchor = raw["net_income"]
    if not anchor:
        return []
    # Collapse anchor ends that fall within a couple of weeks of each other (52/53-week years).
    ends: list[date] = []
    for e in sorted((_d(x) for x in anchor), reverse=True):
        if all(abs((e - kept).days) > 300 for kept in ends):
            ends.append(e)
    ends = sorted(ends)[-max_years:]

    rows = []
    for end in ends:
        row: dict = {"fy_end": end.isoformat(), "fy": fiscal_label(end), "_filed": {}}
        for name, values in raw.items():
            hit = _nearest(values, end)
            row[name] = hit[0] if hit else None
            if hit and name in SHARE_FIELDS:
                row["_filed"][name] = hit[1]
        rows.append(row)
    _derive(rows)
    return rows


def _derive(rows: list[dict]) -> None:
    for r in rows:
        # Multi-class companies (e.g. Visa) report EPS only per class; derive a total figure.
        if r["eps_diluted"] is None and r["net_income"] is not None and r["shares_diluted"]:
            r["eps_diluted"] = r["net_income"] / r["shares_diluted"]
            r["_filed"]["eps_diluted"] = r["_filed"].get("shares_diluted", "")
        if r["gross_profit"] is None and r["revenue"] is not None and r["cost_of_revenue"] is not None:
            r["gross_profit"] = r["revenue"] - r["cost_of_revenue"]
        if r["lt_debt_total"] is not None:
            lt = r["lt_debt_total"]
            # LongTermDebt usually includes the current portion; fall back if it looks smaller than noncurrent.
            if r["lt_debt_noncurrent"] is not None and r["lt_debt_noncurrent"] > lt:
                lt = r["lt_debt_noncurrent"] + (r["lt_debt_current"] or 0)
        else:
            lt = None if r["lt_debt_noncurrent"] is None else r["lt_debt_noncurrent"] + (r["lt_debt_current"] or 0)
        r["long_term_debt"] = lt
        short = r["short_debt"] or 0
        r["total_debt"] = (lt or 0) + short if (lt is not None or r["short_debt"] is not None) else None
        # Some companies (J&J, Merck) don't tag operating income; use pre-tax income plus interest.
        if r.get("operating_income") is None and r.get("pretax_income") is not None:
            r["operating_income"] = r["pretax_income"] + (r.get("interest_expense") or 0)
            r["_filed"]["operating_income"] = r["_filed"].get("pretax_income", "")
        # Many companies don't tag total liabilities; then it is total assets minus all equity.
        if r.get("liabilities_reported") is not None:
            r["total_liabilities"] = r["liabilities_reported"]
        elif r.get("total_assets") is not None and r.get("equity_incl_nci") is not None:
            r["total_liabilities"] = r["total_assets"] - r["equity_incl_nci"]
        else:
            r["total_liabilities"] = None
        if r.get("intangibles") is None and (r.get("intangibles_finite") is not None or r.get("intangibles_indefinite") is not None):
            r["intangibles"] = (r.get("intangibles_finite") or 0) + (r.get("intangibles_indefinite") or 0)
        r["free_cash_flow"] = (r["operating_cash_flow"] - (r["capex"] or 0)) if r["operating_cash_flow"] is not None else None


def apply_splits(rows: list[dict], splits: list[tuple[str, float]]) -> None:
    """Put per-share fields on today's share basis.

    A value filed before a split is multiplied (share counts) or divided (EPS) by that split's
    ratio. Values filed after the split were already restated by the company.
    """
    if not splits:
        return
    for r in rows:
        for field in SHARE_FIELDS:
            val = r.get(field)
            filed = r["_filed"].get(field)
            if val is None or not filed:
                continue
            factor = 1.0
            for split_date, ratio in splits:
                if split_date > filed and split_date > r["fy_end"] and ratio > 0:
                    factor *= ratio
            if factor != 1.0:
                r[field] = val / factor if field == "eps_diluted" else val * factor


def latest_shares_outstanding(facts: dict) -> tuple[float, str] | None:
    """Total common shares outstanding from the most recent cover page (all share classes summed)."""
    items = _facts_for(facts, "dei", "EntityCommonStockSharesOutstanding", "shares")
    if not items:
        return None
    latest_end = max(f["end"] for f in items if "end" in f)
    latest = [f for f in items if f.get("end") == latest_end]
    # The same figure can appear in several filings; keep one per accession, newest filing.
    newest_filed = max(f.get("filed", "") for f in latest)
    vals = [f["val"] for f in latest if f.get("filed", "") == newest_filed]
    return float(sum(vals)), newest_filed


QUARTERLY_FORMS = ("10-Q", "10-Q/A")
TTM_FIELDS = ("net_income", "dna", "capex", "sbc", "operating_cash_flow", "revenue", "operating_income")


def _ytd_facts(facts: dict, field: str) -> list[tuple[date, date, float, str]]:
    """(start, end, value, filed) for 10-Q duration facts of one field, first tag that has any."""
    tax, tags, unit, kind = FIELDS[field]
    for tag in tags:
        out = []
        for f in _facts_for(facts, tax, tag, unit):
            if f.get("form") in QUARTERLY_FORMS and "start" in f and "end" in f and f.get("val") is not None:
                out.append((_d(f["start"]), _d(f["end"]), float(f["val"]), f.get("filed", "")))
        if out:
            return out
    return []


def trailing_twelve_months(facts: dict, rows: list[dict]) -> dict | None:
    """Last-12-months figures from the latest 10-Q: last annual + this year-to-date − last
    year's same year-to-date. None when no 10-Q has been filed since the last 10-K."""
    if not rows:
        return None
    last = rows[-1]
    fy_end = _d(last["fy_end"])
    out: dict = {}
    for field in TTM_FIELDS:
        annual = last.get(field)
        facts_q = _ytd_facts(facts, field)
        # Year-to-date of the current fiscal year: starts just after the last fiscal year end.
        cur = [f for f in facts_q if abs((f[0] - fy_end).days) <= 10 and f[1] > fy_end]
        if annual is None or not cur:
            continue
        start, end, val, _ = max(cur, key=lambda f: (f[1], f[3]))
        days = (end - start).days
        prev = [f for f in facts_q if abs((f[1] - (end - timedelta(days=364))).days) <= 10
                and abs((f[1] - f[0]).days - days) <= 10]
        if not prev:
            continue
        prev_val = max(prev, key=lambda f: f[3])[2]
        out[field] = annual + val - prev_val
        out.setdefault("end", end.isoformat())
        out.setdefault("months", round(days / 30.4))
    return out if "net_income" in out else None

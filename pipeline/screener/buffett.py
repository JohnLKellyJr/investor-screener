"""Warren Buffett module: knockouts, quality score, price score and the Buffett matrix.

Follows docs/modules/buffett.md. Every threshold is in this file so the spec and the code can
be compared line by line. Inputs are the annual table from financials.annual_table() (already
split-adjusted), the company's SEC profile, its price history and the 10-year Treasury yield.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

IDEAL, OK, POOR, NA = "Ideal", "OK", "Poor", "n/a"
POINTS = {IDEAL: 1.0, OK: 0.5, POOR: 0.0}

WONDERFUL, GOOD, FAILS = "Wonderful", "Good/Fair", "Fails"
AMAZING, FAIR, FULL = "Amazing price", "Fair price", "Full price"

# (quality, price) -> (verdict, rank) ; lower rank sorts first on the leaderboard
MATRIX = {
    (WONDERFUL, AMAZING): ("Strong buy candidate", 1),
    (WONDERFUL, FAIR): ("Buffett buy zone", 2),
    (WONDERFUL, FULL): ("Watchlist", 3),
    (GOOD, AMAZING): ("Cigar butt", 4),
    (GOOD, FAIR): ("Pass", 5),
    (GOOD, FULL): ("Avoid", 7),
    (FAILS, AMAZING): ("Value trap risk", 6),
    (FAILS, FAIR): ("Avoid", 7),
    (FAILS, FULL): ("Avoid", 7),
}

CATEGORY_WEIGHTS = {
    "Moat & profitability": 35,
    "Consistency & growth": 20,
    "Financial strength": 15,
    "Cash generation": 15,
    "Capital allocation": 15,
}

DISCOUNT_RATE = 0.10
TERMINAL_GROWTH = 0.03
MAX_GROWTH = 0.15
BUFFETTOLOGY_RETURN = 0.15
MAX_PE = 25.0
DEFAULT_TAX = 0.21
SHORT_HISTORY_PENALTY = 3  # quality points lost per missing year below 10 (7 years minimum)

MANUAL_CHECKS = {
    "circle_of_competence": "Circle of competence: can I explain how it makes money in two sentences?",
    "moat_type": "Moat type: brand, network effect, switching costs, low cost, or regulatory licence?",
    "ten_year_test": "The 10-year test: will people still need this, and will this company still lead, in 10 years?",
    "management": "Management: honest letters, insiders with real stakes, sensible acquisitions?",
}


# ---------------------------------------------------------------------------
# small helpers

def _vals(rows, key):
    return [r.get(key) for r in rows]


def _clean(xs):
    return [x for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]


def median(xs):
    xs = _clean(xs)
    return statistics.median(xs) if xs else None


def cagr(first, last, years):
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


def smoothed_cagr(series, years_apart=None):
    """Growth rate between the ends of a series; if an end is not positive, use 3-year averages."""
    s = [x for x in series]
    if len(s) < 4:
        return None
    n = years_apart if years_apart is not None else len(s) - 1
    g = cagr(s[0], s[-1], n)
    if g is not None:
        return g
    head, tail = _clean(s[:3]), _clean(s[-3:])
    if len(head) < 2 or len(tail) < 2:
        return None
    return cagr(sum(head) / len(head), sum(tail) / len(tail), n - 2)


def return_trend(series):
    """(10-year median, last-3-year average, declining?) for a series of yearly returns.
    Declining means the recent average is more than 3 points and more than 20% below the median."""
    med = median(series[-10:])
    recent_vals = _clean(series[-3:])
    recent = sum(recent_vals) / len(recent_vals) if recent_vals else None
    declining = bool(med and recent is not None and med > 0 and recent < med - 0.03 and recent < 0.8 * med)
    return med, recent, declining


def band(value, ideal, ok, higher_is_better=True):
    """Rate a value: Ideal if beyond `ideal`, OK if beyond `ok`, else Poor."""
    if value is None:
        return NA
    if higher_is_better:
        return IDEAL if value >= ideal else OK if value >= ok else POOR
    return IDEAL if value < ideal else OK if value <= ok else POOR


def pct(x, digits=1):
    return None if x is None else f"{x * 100:.{digits}f}%"


def money(x):
    if x is None:
        return None
    sign = "-" if x < 0 else ""
    x = abs(x)
    for unit, div in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if x >= div:
            return f"{sign}${x / div:.2f}{unit}"
    return f"{sign}${x:,.0f}"


def metric(key, label, category, value, rating, display, rule, note=None):
    m = {"key": key, "label": label, "category": category, "value": value,
         "rating": rating, "display": display if display is not None else "n/a", "rule": rule}
    if note:
        m["note"] = note
    return m


# ---------------------------------------------------------------------------
# per-year building blocks

def roic_by_year(rows):
    out = []
    prev_ic = None
    for r in rows:
        oi = r.get("operating_income")
        if oi is None and r.get("pretax_income") is not None:
            oi = r["pretax_income"] + (r.get("interest_expense") or 0)
        tax = DEFAULT_TAX
        if r.get("pretax_income") and r["pretax_income"] > 0 and r.get("income_tax") is not None:
            t = r["income_tax"] / r["pretax_income"]
            if 0 <= t <= 0.5:
                tax = t
        ic = None
        if r.get("equity") is not None:
            ic = r["equity"] + (r.get("total_debt") or 0) - (r.get("cash") or 0)
        avg_ic = (ic + prev_ic) / 2 if (ic is not None and prev_ic is not None) else ic
        prev_ic = ic
        if oi is None or avg_ic is None:
            out.append(None)
            continue
        nopat = oi * (1 - tax)
        if avg_ic <= 0:
            out.append(1.0 if nopat > 0 else None)  # tiny or negative capital base: cap at 100%
        else:
            out.append(max(min(nopat / avg_ic, 1.0), -1.0))
    return out


def roa_by_year(rows):
    out, prev = [], None
    for r in rows:
        ta = r.get("total_assets")
        avg = (ta + prev) / 2 if (ta is not None and prev is not None) else ta
        prev = ta
        ni = r.get("net_income")
        out.append(ni / avg if (ni is not None and avg and avg > 0) else None)
    return out


def stable_cash_flow(ten) -> bool:
    """Operating cash flow positive in every year we have (at least 7) and never below half
    its median: the kind of franchise (Coca-Cola, Pepsi) that can carry more debt safely."""
    ocf = [r.get("operating_cash_flow") for r in ten]
    if len(ocf) < 7 or any(x is None or x <= 0 for x in ocf):
        return False
    return min(ocf) >= 0.5 * statistics.median(ocf)


def roe_by_year(rows):
    out, prev = [], None
    for r in rows:
        eq = r.get("equity")
        avg = (eq + prev) / 2 if (eq is not None and prev is not None) else eq
        prev = eq
        ni = r.get("net_income")
        out.append(ni / avg if (ni is not None and avg and avg > 0) else None)
    return out


def owner_earnings(r):
    ni = r.get("net_income")
    if ni is None:
        return None
    dna = r.get("dna")
    capex = r.get("capex")
    sbc = r.get("sbc") or 0
    if dna is None:
        return ni - sbc
    maintenance = min(capex, dna) if capex is not None else dna
    return ni + dna - maintenance - sbc


def bvps(r):
    if r.get("equity") is None or not r.get("shares_diluted"):
        return None
    return r["equity"] / r["shares_diluted"]


# ---------------------------------------------------------------------------
# main entry

@dataclass
class Inputs:
    ticker: str
    name: str
    kind: str                      # company | bank | insurer
    rows: list                     # annual table, oldest first, split-adjusted
    price: float | None
    price_as_of: str | None
    shares_outstanding: float | None
    price_history: object | None   # prices.PriceHistory
    treasury_10y: float
    restatements: list
    auditor_changes: list
    amended_10k: list
    overrides: dict | None = None
    exchange: str = ""
    sector: str = ""
    ttm: dict | None = None        # last-12-months figures from the latest 10-Q


def ttm_owner_earnings(inp, last):
    """Owner earnings over the last 12 months, filling missing parts from the last annual report."""
    if not inp.ttm:
        return None
    r = {k: inp.ttm.get(k, last.get(k)) for k in ("net_income", "dna", "capex", "sbc")}
    return owner_earnings(r)


def recent_trend_metric(inp, last):
    """Last 12 months' net income against the last annual report (part of the quality score)."""
    change = None
    if inp.ttm and last.get("net_income") and last["net_income"] > 0:
        change = inp.ttm["net_income"] / last["net_income"] - 1
    note = None if inp.ttm else "No 10-Q since the last annual report"
    return metric("recent_trend", "Recent earnings (last 12 months vs last annual)", "Consistency & growth",
                  change, band(change, -0.05, -0.20), pct(change),
                  "Ideal: down less than 5% · OK: down 5–20% · Poor: down more than 20%", note)


def recent_earnings_warning(inp, last):
    """Warn when the last 12 months' net income is well below the last annual report's."""
    if not inp.ttm or last.get("net_income") is None or last["net_income"] <= 0:
        return None
    ttm_ni, annual = inp.ttm["net_income"], last["net_income"]
    if ttm_ni >= 0.8 * annual:
        return None
    change = ttm_ni / annual - 1
    return (f"Recent earnings falling: net income over the 12 months to {inp.ttm['end']} was {money(ttm_ni)}, "
            f"{pct(change)} against fiscal {last['fy']} ({money(annual)}). The price is judged on the lower figure.")


def insurer_paper_loss_ok(kind, ni) -> bool:
    """Since 2018 (ASU 2016-01) insurers report unrealized gains and losses on stocks they hold
    as net income, so a bad market year can show a loss with a healthy business underneath.
    Allow insurers one loss year in the last ten."""
    if kind != "insurer":
        return False
    vals = [x for x in ni[-10:] if x is not None]
    return len(vals) >= 7 and sum(1 for x in vals if x <= 0) <= 1


def paper_loss_reason(kind, rows) -> str | None:
    """Why a single loss year in the last ten can be forgiven, or None.

    - insurers: paper losses on stock holdings count as net income (see above);
    - anyone: the business itself made an operating profit that year, so the loss came from
      below the operating line, such as an investment write-down (Amazon's Rivian stake in 2022).
    """
    ten = rows[-10:]
    ni = [r.get("net_income") for r in ten]
    if insurer_paper_loss_ok(kind, ni):
        return "insurer"
    vals = [x for x in ni if x is not None]
    losses = [r for r in ten if r.get("net_income") is not None and r["net_income"] <= 0]
    if len(vals) >= 7 and len(losses) == 1 and (losses[0].get("operating_income") or 0) > 0:
        return "operating"
    return None


def evaluate(inp: Inputs) -> dict:
    rows = inp.rows[-11:]
    ten = rows[-10:]
    n_years = len(ten)
    notes = []
    financial = inp.kind in ("bank", "insurer")

    ni = _vals(ten, "net_income")
    roic = roic_by_year(rows)[-10:]
    roe = roe_by_year(rows)[-10:]
    market_cap = inp.price * inp.shares_outstanding if (inp.price and inp.shares_outstanding) else None

    # ---------------- Layer 1: knockouts ----------------
    knockouts = []

    def ko(key, label, passed, detail, rule):
        knockouts.append({"key": key, "label": label, "passed": passed, "detail": detail, "rule": rule})

    positives = sum(1 for x in ni if x is not None and x > 0)
    last5 = ni[-5:]
    paper_reason = paper_loss_reason(inp.kind, rows)
    paper_loss = paper_reason is not None
    profit_ok = n_years >= 7 and positives >= n_years - 1 and (all(x is not None and x > 0 for x in last5) or paper_loss)
    ko("profitable", "Profitable history", profit_ok,
       f"Profitable in {positives} of {n_years} years" + ("" if all(x is not None and x > 0 for x in last5) else "; loss in the last 5 years"),
       "Net income positive in ≥9 of the last 10 years, no loss in the last 5 "
       "(one loss year is allowed if the business still made an operating profit that year, or for insurers, "
       "whose stock-market swings now count as profit or loss)")

    if inp.kind == "bank":
        med_roe = median(roe)
        med_roa = median(roa_by_year(rows)[-10:])
        ko("min_quality", "Minimum quality (ROE or ROA)",
           (med_roe is not None and med_roe >= 0.10) or (med_roa is not None and med_roa >= 0.01),
           f"10-year median ROE {pct(med_roe)}, ROA {pct(med_roa)}",
           "Banks and brokers: 10-year median ROE ≥ 10% or ROA ≥ 1% (debt payoff, interest burden and ROIC don't apply to lenders)")
    elif financial:
        med_roe = median(roe)
        ko("min_quality", "Minimum quality (ROE)", med_roe is not None and med_roe >= 0.12,
           f"10-year median ROE {pct(med_roe)}", "Insurers: 10-year median ROE ≥ 12% (ROIC is not meaningful for insurers)")
    else:
        med_roic = median(roic)
        ko("min_quality", "Minimum quality (ROIC)", med_roic is not None and med_roic >= 0.12,
           f"10-year median ROIC {pct(med_roic)}", "10-year median ROIC ≥ 12%")

        last = ten[-1] if ten else {}
        avg_ni5 = statistics.mean(_clean(ni[-5:])) if _clean(ni[-5:]) else None
        ltd = last.get("long_term_debt") or 0
        stable = stable_cash_flow(ten)
        limit = 6 if stable else 4
        debt_ok = avg_ni5 is not None and avg_ni5 > 0 and ltd <= limit * avg_ni5
        ratio = (ltd / avg_ni5) if (avg_ni5 and avg_ni5 > 0) else None
        ko("debt", "Debt payoff", debt_ok,
           (f"Long-term debt {money(ltd)} = {ratio:.1f}× average net income"
            + (" (limit 6×: very steady cash flow)" if stable else "")) if ratio is not None else "Average net income not positive",
           "Long-term debt ≤ 4× average net income (last 5 years); ≤ 6× if operating cash flow was positive "
           "every year and never fell below half its median")

        oi3 = _clean(_vals(ten[-3:], "operating_income"))
        ie3 = _clean(_vals(ten[-3:], "interest_expense"))
        oi_sum = sum(oi3) if oi3 else None
        ie_sum = sum(ie3) if ie3 else 0.0
        burden = (ie_sum / oi_sum) if (oi_sum and oi_sum > 0) else None
        ko("interest", "Interest burden", burden is not None and burden < 0.15,
           f"Interest is {pct(burden)} of operating income (last 3 years)" if burden is not None else "Operating income not positive",
           "Interest expense < 15% of operating income")

    ko("track_record", "Track record", n_years >= 7,
       f"{n_years} years of annual SEC data" + (" (penalty applied)" if 7 <= n_years < 10 else ""),
       "At least 10 years; 7–9 allowed with a score penalty")

    integrity_ok = not inp.restatements
    detail = "No 8-K non-reliance (restatement) notices in 3 years"
    if inp.restatements:
        detail = "8-K item 4.02 (financials can no longer be relied on) filed " + ", ".join(inp.restatements)
    ko("integrity", "Integrity flag", integrity_ok, detail,
       "No restatements, auditor resignation or accounting investigation")
    if inp.auditor_changes:
        notes.append("Auditor change (8-K item 4.01) filed " + ", ".join(inp.auditor_changes) + ". Check whether the auditor resigned.")
    if inp.amended_10k:
        notes.append("Amended 10-K filed " + ", ".join(inp.amended_10k) + ". Often routine; check it is not a restatement.")

    passed = all(k["passed"] for k in knockouts)

    # ---------------- Layer 2: quality ----------------
    metrics = quality_metrics_financial(inp, rows, ten, roe, market_cap) if financial else quality_metrics(inp, rows, ten, roic, market_cap)
    metrics.append(recent_trend_metric(inp, ten[-1] if ten else {}))
    recent_drop = recent_earnings_warning(inp, ten[-1] if ten else {})
    quality_score = score(metrics)
    if 7 <= n_years < 10:
        quality_score = max(0.0, quality_score - SHORT_HISTORY_PENALTY * (10 - n_years))
    quality_grade = WONDERFUL if quality_score >= 80 else GOOD if quality_score >= 60 else FAILS

    # manual checklist overrides
    manual, downgraded = [], False
    ov = inp.overrides or {}
    for key, question in MANUAL_CHECKS.items():
        ans = ov.get(key)
        manual.append({"key": key, "question": question, "answer": ans})
        if isinstance(ans, bool) and ans is False or (isinstance(ans, str) and ans.strip().lower() == "no"):
            downgraded = True
    if downgraded:
        quality_grade = {WONDERFUL: GOOD, GOOD: FAILS, FAILS: FAILS}[quality_grade]
        notes.append("Quality grade lowered one step by a 'no' on the manual checklist.")

    # ---------------- Layer 3: price ----------------
    price = valuation_financial(inp, ten, roe, market_cap) if financial else valuation(inp, rows, ten, market_cap)
    trend = next((m for m in metrics if m["key"] == "recent_trend"), None)
    if trend and trend["value"] is not None and trend["value"] < -0.05 and price.get("rating") == "Amazing price":
        # Buffett wants earnings he can predict; falling recent earnings are not an amazing price yet.
        price["rating"] = "Fair price"
        price["notes"].append(f"Capped at Fair price: last-12-months net income is {pct(trend['value'])} against "
                              "the last annual report, and Amazing needs steady or rising recent earnings.")

    verdict, rank = (None, 99)
    if passed and price.get("rating"):
        verdict, rank = MATRIX[(quality_grade, price["rating"])]

    warnings = []
    if paper_loss and not all(x is not None and x > 0 for x in last5):
        if paper_reason == "insurer":
            warnings.append("One loss year allowed: insurers must count paper gains and losses on their stock "
                            "holdings as profit, so a falling market can show a loss (Berkshire in 2022). "
                            "Check operating earnings in the 10-K.")
        else:
            loss = next(r for r in ten if r.get("net_income") is not None and r["net_income"] <= 0)
            warnings.append(f"One loss year allowed: fiscal {loss['fy']} showed a net loss of {money(loss['net_income'])}, "
                            f"but the business made an operating profit of {money(loss['operating_income'])}, so the loss "
                            "came from below the operating line (often an investment write-down). Check the 10-K.")
    if recent_drop:
        warnings.append(recent_drop)
    label, series = ("ROE", roe) if financial else ("ROIC", roic)
    med_r, recent_r, falling = return_trend(series)
    if falling:
        tail = ("The value uses the 10-year median; the range shows it on recent returns." if financial
                else "Check whether the business is losing its edge; the quality score uses the 10-year record.")
        warnings.append(f"Returns declining: {label} averaged {pct(recent_r)} over the last 3 years, "
                        f"against a 10-year median of {pct(med_r)}. {tail}")

    latest = ten[-1] if ten else {}
    return {
        "ticker": inp.ticker,
        "name": inp.name,
        "exchange": inp.exchange,
        "sector": inp.sector,
        "kind": inp.kind,
        "price": inp.price,
        "price_as_of": inp.price_as_of,
        "market_cap": market_cap,
        "latest_fiscal_year": latest.get("fy"),
        "years_of_data": n_years,
        "passed_knockouts": passed,
        "knockouts": knockouts,
        "quality_score": round(quality_score, 1),
        "quality_grade": quality_grade,
        "metrics": metrics,
        "valuation": price,
        "verdict": verdict,
        "verdict_rank": rank,
        "manual_checklist": manual,
        "notes": notes,
        "warnings": warnings,
        "ttm": inp.ttm,
        "recent_earnings_falling": bool(recent_drop),
        "history": history_table(ten, roic, roe),
    }


# ---------------------------------------------------------------------------
# quality: operating companies

def quality_metrics(inp, rows, ten, roic, market_cap):
    M = []
    cat = "Moat & profitability"
    med_roic = median(roic)
    M.append(metric("roic_median", "10-year median ROIC", cat, med_roic, band(med_roic, 0.20, 0.12), pct(med_roic),
                    "Ideal ≥20% · OK 12–20% · Poor <12%"))
    min_roic = min(_clean(roic)) if _clean(roic) else None
    M.append(metric("roic_min", "Lowest ROIC in 10 years", cat, min_roic, band(min_roic, 0.15, 0.10), pct(min_roic),
                    "Ideal ≥15% · OK 10–15% · Poor <10%"))
    gms = [r["gross_profit"] / r["revenue"] for r in ten if r.get("gross_profit") is not None and r.get("revenue")]
    gm = median(gms)
    M.append(metric("gross_margin", "Gross margin (10-year median)", cat, gm, band(gm, 0.40, 0.25), pct(gm),
                    "Ideal ≥40% · OK 25–40% · Poor <25%",
                    None if gms else "No gross profit line (common for service and financial firms)"))
    gm_sd = statistics.pstdev(gms) if len(gms) >= 5 else None
    M.append(metric("gross_margin_stability", "Gross margin variability", cat, gm_sd,
                    band(gm_sd * 100 if gm_sd is not None else None, 3, 6, higher_is_better=False),
                    f"{gm_sd * 100:.1f} pts" if gm_sd is not None else None,
                    "Ideal σ <3 pts · OK 3–6 pts · Poor >6 pts"))
    M += growth_metrics(rows, ten)

    cat = "Financial strength"
    last = ten[-1]
    ni3 = _clean(_vals(ten[-3:], "net_income"))
    avg_ni3 = sum(ni3) / len(ni3) if ni3 else None
    net_debt = (last.get("total_debt") or 0) - (last.get("cash") or 0) - (last.get("short_investments") or 0)
    if net_debt <= 0:
        d_rating, d_val, d_disp = IDEAL, net_debt / avg_ni3 if avg_ni3 else None, f"Net cash {money(-net_debt)}"
    elif avg_ni3 and avg_ni3 > 0:
        d_val = net_debt / avg_ni3
        d_rating, d_disp = band(d_val, 2, 4, higher_is_better=False), f"{d_val:.1f}×"
    else:
        d_rating, d_val, d_disp = POOR, None, "Net debt with no average profit"
    M.append(metric("debt_to_income", "Net debt ÷ net income", cat, d_val, d_rating, d_disp,
                    "Ideal net cash or <2× · OK 2–4× · Poor >4×"))
    cr = (last["current_assets"] / last["current_liabilities"]) if (last.get("current_assets") and last.get("current_liabilities")) else None
    M.append(metric("current_ratio", "Current ratio", cat, cr, band(cr, 1.5, 1.0), f"{cr:.2f}" if cr is not None else None,
                    "Ideal ≥1.5 · OK 1–1.5 · Poor <1", None if cr is not None else "No classified balance sheet"))

    cat = "Cash generation"
    pairs = [(r["free_cash_flow"], r["net_income"]) for r in ten if r.get("free_cash_flow") is not None and r.get("net_income") is not None]
    fcf_ratio = (sum(p[0] for p in pairs) / sum(p[1] for p in pairs)) if pairs and sum(p[1] for p in pairs) > 0 else None
    M.append(metric("fcf_conversion", "Free cash flow ÷ net income (10-year)", cat, fcf_ratio, band(fcf_ratio, 0.90, 0.70), pct(fcf_ratio, 0),
                    "Ideal ≥90% · OK 70–90% · Poor <70%"))
    cpairs = [(r["capex"], r["net_income"]) for r in ten if r.get("capex") is not None and r.get("net_income") is not None]
    capex_ratio = (sum(p[0] for p in cpairs) / sum(p[1] for p in cpairs)) if cpairs and sum(p[1] for p in cpairs) > 0 else None
    M.append(metric("capex_ratio", "Capex ÷ net income (10-year)", cat, capex_ratio, band(capex_ratio, 0.25, 0.50, higher_is_better=False),
                    pct(capex_ratio, 0), "Ideal <25% · OK 25–50% · Poor >50%"))
    spairs = [((r.get("sbc") or 0), r["revenue"]) for r in ten[-3:] if r.get("revenue")]
    sbc_ratio = (sum(p[0] for p in spairs) / sum(p[1] for p in spairs)) if spairs else None
    M.append(metric("sbc_ratio", "Stock pay ÷ revenue (3-year)", cat, sbc_ratio, band(sbc_ratio, 0.02, 0.05, higher_is_better=False),
                    pct(sbc_ratio), "Ideal <2% · OK 2–5% · Poor >5%"))

    M += capital_allocation_metrics(inp, rows, market_cap)
    return M


def growth_metrics(rows, ten):
    M = []
    cat = "Consistency & growth"
    eps = _vals(rows, "eps_diluted")
    if len(_clean(eps)) < 4:
        eps = _vals(rows, "net_income")
    comps = [(a, b) for a, b in zip(eps[:-1], eps[1:]) if a is not None and b is not None][-10:]
    grew = sum(1 for a, b in comps if b > a)
    frac = grew / len(comps) if comps else None
    M.append(metric("eps_years_up", "Years EPS grew", cat, grew if comps else None,
                    band(frac, 0.8, 0.6) if frac is not None else NA,
                    f"{grew} of {len(comps)}" if comps else None, "Ideal ≥8 of 10 · OK 6–7 · Poor ≤5"))
    eps10 = [r.get("eps_diluted") for r in ten]
    g, g_note = None, None
    if len(_clean(eps10)) >= 4:
        g = smoothed_cagr(eps10)
    else:
        g = smoothed_cagr([r.get("net_income") for r in ten])
        g_note = "EPS not reported for all classes; net income growth used instead" if g is not None else None
    M.append(metric("eps_growth", "EPS growth per year (10-year)", cat, g, band(g, 0.10, 0.05), pct(g),
                    "Ideal ≥10% · OK 5–10% · Poor <5%", g_note))
    bv = [bvps(r) for r in ten]
    bg = smoothed_cagr(bv) if len(_clean(bv)) >= 4 else None
    M.append(metric("bvps_growth", "Book value per share growth", cat, bg, band(bg, 0.08, 0.04), pct(bg),
                    "Ideal ≥8%/yr · OK 4–8% · Poor <4%",
                    "Buybacks above book value shrink this; read with the share count line" if bg is not None and bg < 0.04 else None))
    return M


def buyback_timing(rows, ph):
    """Weighted P/E at which the company bought back stock, divided by its median P/E.
    Below 1 means it bought more when shares were cheap. Needs 3+ years of buybacks."""
    if ph is None:
        return None, None, None
    pes, spend = [], []
    for r in rows[-10:]:
        eps, b = r.get("eps_diluted"), r.get("buybacks") or 0
        px = ph.close_on_or_before(r["fy_end"])
        if eps and eps > 0 and px:
            pes.append(px / eps)
            if b > 0:
                spend.append((b, px / eps))
    if len(spend) < 3 or len(pes) < 5:
        return None, None, "Few or no buybacks in the last 10 years" if len(spend) < 3 else None
    weighted = sum(b * pe for b, pe in spend) / sum(b for b, _ in spend)
    usual = median(pes)
    ratio = weighted / usual
    return ratio, f"{weighted:.1f}× vs {usual:.1f}× median", None


def capital_allocation_metrics(inp, rows, market_cap):
    M = []
    cat = "Capital allocation"
    sh = _vals(rows, "shares_diluted")
    change = None
    if len(sh) >= 6 and sh[-1] and sh[-6]:
        change = sh[-1] / sh[-6] - 1
    rating = NA if change is None else IDEAL if change < -0.05 else OK if change <= 0.02 else POOR
    M.append(metric("share_change_5y", "Share count change (5 years)", cat, change, rating, pct(change),
                    "Ideal down >5% · OK roughly flat (−5% to +2%) · Poor rising"))

    # Management signals from SEC data
    change10 = None
    if len(sh) >= 11 and sh[-1] and sh[-11]:
        change10 = sh[-1] / sh[-11] - 1
    elif len(sh) >= 8 and sh[-1] and sh[0]:
        change10 = sh[-1] / sh[0] - 1
    rating = NA if change10 is None else IDEAL if change10 < -0.10 else OK if change10 <= 0.04 else POOR
    M.append(metric("share_change_10y", "Share count change (10 years)", cat, change10, rating, pct(change10),
                    "Ideal down >10% · OK −10% to +4% · Poor rising (dilution)"))

    ni3 = [(r.get("sbc") or 0, r.get("net_income")) for r in rows[-3:] if r.get("net_income")]
    ni_sum = sum(n for _, n in ni3)
    sbc_ni = (sum(s for s, _ in ni3) / ni_sum) if ni3 and ni_sum > 0 else None
    M.append(metric("sbc_to_earnings", "Stock pay ÷ net income (3-year)", cat, sbc_ni,
                    band(sbc_ni, 0.05, 0.15, higher_is_better=False), pct(sbc_ni, 0),
                    "Ideal <5% · OK 5–15% · Poor >15% of profits paid in stock"))

    timing, t_disp, t_note = buyback_timing(rows, inp.price_history)
    t_rating = NA if timing is None else IDEAL if timing <= 0.95 else OK if timing <= 1.05 else POOR
    M.append(metric("buyback_timing", "Buyback timing (P/E paid vs. usual)", cat, timing, t_rating, t_disp,
                    "Ideal: buys back more when the P/E is low · OK: no pattern · Poor: buys more when expensive",
                    t_note))

    # $1 test
    val, disp, note = None, None, None
    ph = inp.price_history
    if market_cap and ph is not None and len(rows) >= 6:
        then = rows[-6]
        px_then = ph.close_on_or_before(then["fy_end"])
        sh_then = then.get("shares_diluted")
        retained = sum((r.get("net_income") or 0) - (r.get("dividends") or 0) for r in rows[-5:])
        if px_then and sh_then and retained > 0:
            gain = market_cap - px_then * sh_then
            val = gain / retained
            disp = f"${val:.2f} per $1 kept"
        elif retained <= 0:
            note = "Paid out all profits over 5 years, so nothing was kept to test"
    rating = band(val, 1.5, 1.0) if val is not None else NA
    M.append(metric("one_dollar_test", "$1 test (5 years)", cat, val, rating, disp,
                    "Ideal ≥$1.50 · OK $1–1.50 · Poor <$1 of market value per $1 of retained profit", note))
    return M


# ---------------------------------------------------------------------------
# quality: banks and insurers

def quality_metrics_financial(inp, rows, ten, roe, market_cap):
    M = []
    cat = "Moat & profitability"
    med_roe = median(roe)
    M.append(metric("roe_median", "10-year median ROE", cat, med_roe, band(med_roe, 0.15, 0.12), pct(med_roe),
                    "Ideal ≥15% · OK 12–15% · Poor <12%"))
    if inp.kind == "bank":
        roa = [r["net_income"] / r["total_assets"] for r in ten if r.get("net_income") is not None and r.get("total_assets")]
        med_roa = median(roa)
        M.append(metric("roa_median", "10-year median ROA", cat, med_roa, band(med_roa, 0.012, 0.010), pct(med_roa, 2),
                        "Ideal ≥1.2% · OK 1.0–1.2% · Poor <1%"))
        eff = []
        for r in ten:
            rev = (r.get("net_interest_income") or 0) + (r.get("noninterest_income") or 0)
            if r.get("noninterest_expense") is not None and rev > 0:
                eff.append(r["noninterest_expense"] / rev)
        med_eff = median(eff)
        M.append(metric("efficiency", "Efficiency ratio (median)", cat, med_eff, band(med_eff, 0.60, 0.70, higher_is_better=False), pct(med_eff),
                        "Ideal <60% · OK 60–70% · Poor >70%"))
    else:
        crs = []
        for r in ten:
            prem = r.get("premiums_earned")
            if prem and r.get("claims") is not None:
                crs.append((r["claims"] + (r.get("acquisition_costs") or 0) + (r.get("other_underwriting") or 0)) / prem)
        good = sum(1 for c in crs if c < 1.0)
        frac = good / len(crs) if crs else None
        M.append(metric("combined_ratio", "Underwriting profit (combined ratio <100%)", cat, good if crs else None,
                        band(frac, 0.8, 0.6) if frac is not None else NA,
                        f"{good} of {len(crs)} years" if crs else None,
                        "Ideal in ≥8 of 10 years · OK 6–7 · Poor ≤5",
                        "Approximate: built from claims, acquisition costs and other underwriting expense tags"))
    M += growth_metrics(rows, ten)
    M += capital_allocation_metrics(inp, rows, market_cap)
    return M


def score(metrics):
    by_cat: dict[str, list[float]] = {}
    for m in metrics:
        if m["rating"] in POINTS:
            by_cat.setdefault(m["category"], []).append(POINTS[m["rating"]])
    by_cat = {c: p for c, p in by_cat.items() if c in CATEGORY_WEIGHTS}
    total_w = sum(CATEGORY_WEIGHTS[c] for c in by_cat)
    if not total_w:
        return 0.0
    return sum(CATEGORY_WEIGHTS[c] * (sum(p) / len(p)) for c, p in by_cat.items()) / total_w * 100


# ---------------------------------------------------------------------------
# price: operating companies

def dcf_value(oe, g):
    pv = 0.0
    cash = oe
    for t in range(1, 11):
        cash *= (1 + g)
        pv += cash / (1 + DISCOUNT_RATE) ** t
    terminal = cash * (1 + TERMINAL_GROWTH) / (DISCOUNT_RATE - TERMINAL_GROWTH)
    return pv + terminal / (1 + DISCOUNT_RATE) ** 10


def buffettology_value_per_share(eps, g, pe):
    return eps * (1 + g) ** 10 * pe / (1 + BUFFETTOLOGY_RETURN) ** 10


def median_pe(rows, ph, min_points: int = 3):
    if ph is None:
        return None
    pes = []
    for r in rows[-10:]:
        eps = r.get("eps_diluted")
        px = ph.close_on_or_before(r["fy_end"])
        if eps and eps > 0 and px:
            pes.append(px / eps)
    return median(pes) if len(pes) >= min_points else None


def price_rating(mos, oey, t):
    if mos is None or oey is None:
        return None
    amazing_yield = max(2 * t, t + 0.02)
    if mos >= 0.30 and oey >= amazing_yield:
        return AMAZING
    if mos >= 0 and oey >= t + 0.02:
        return FAIR
    return FULL


def _finish_price(methods, market_cap, oey, t, oey_label, notes):
    values = [m["value"] for m in methods if m.get("value") is not None]
    intrinsic = statistics.median(values) if values else None
    mos = None
    if intrinsic is not None and market_cap:
        mos = 1 - market_cap / intrinsic if intrinsic > 0 else -1.0
    rating = price_rating(mos, oey, t)
    amazing_yield = max(2 * t, t + 0.02)
    lines = [
        metric("margin_of_safety", "Margin of safety", "Price", mos,
               NA if mos is None else IDEAL if mos >= 0.30 else OK if mos >= 0 else POOR,
               pct(mos, 0), "Ideal ≥30% below value · OK 0–30% below · Poor above value"),
        metric("owner_earnings_yield", oey_label, "Price", oey,
               NA if oey is None else IDEAL if oey >= amazing_yield else OK if oey >= t + 0.02 else POOR,
               pct(oey), f"Ideal ≥{pct(amazing_yield)} (2× Treasury) · OK ≥{pct(t + 0.02)} (Treasury + 2%) · Poor below"),
    ]
    value_range = [min(values), max(values)] if len(values) > 1 else None
    return {
        "intrinsic_value": intrinsic,
        "value_range": value_range,
        "market_cap": market_cap,
        "margin_of_safety": mos,
        "owner_earnings_yield": oey,
        "treasury_10y": t,
        "rating": rating,
        "methods": methods,
        "lines": lines,
        "notes": notes,
    }


def valuation(inp, rows, ten, market_cap):
    t = inp.treasury_10y
    notes = []
    if not market_cap:
        return {"rating": None, "methods": [], "lines": [], "notes": ["No price available, so price was not scored."]}
    last = ten[-1]
    oes = _clean([owner_earnings(r) for r in ten[-3:]])
    oe = sum(oes) / len(oes) if oes else None
    oe_label = "3-year average"
    oe_ttm = ttm_owner_earnings(inp, last)
    if oe_ttm is not None and (oe is None or oe_ttm < oe):
        oe, oe_label = oe_ttm, f"last 12 months to {inp.ttm['end']}, lower than the 3-year average"
    net_debt = (last.get("total_debt") or 0) - (last.get("cash") or 0) - (last.get("short_investments") or 0)
    ev = market_cap + net_debt
    oey = oe / ev if (oe is not None and ev > 0) else None
    if ev <= 0:
        notes.append("Cash exceeds market value plus debt; yield shown against market value instead.")
        oey = oe / market_cap if oe is not None else None

    eps_series = [r.get("eps_diluted") for r in ten]
    g_hist = smoothed_cagr(eps_series) if len(_clean(eps_series)) >= 4 else None
    if g_hist is None:
        g_hist = smoothed_cagr([r.get("net_income") for r in ten])
    g = min(max(g_hist if g_hist is not None else 0.0, 0.0), MAX_GROWTH)

    methods = []
    # 1. owner-earnings yield method: the value at which the yield equals Treasury + 2%
    if oe is not None:
        v1 = oe / (t + 0.02) - net_debt
        methods.append({"key": "oe_yield", "label": "Owner-earnings yield", "value": v1,
                        "detail": f"Owner earnings {money(oe)} ({oe_label}) priced to yield {pct(t + 0.02)} (Treasury + 2%), less net debt {money(net_debt)}"})
    # 2. two-stage DCF on owner earnings
    if oe is not None and oe > 0:
        v2 = dcf_value(oe, g) - net_debt
        methods.append({"key": "dcf", "label": "Two-stage DCF", "value": v2,
                        "detail": f"{pct(g)} growth for 10 years, then 3%, discounted at 10%; less net debt"})
    # 3. Buffettology
    eps_now = last.get("eps_diluted")
    if eps_now and inp.ttm and last.get("net_income") and last["net_income"] > 0 and inp.ttm["net_income"] < last["net_income"]:
        eps_now = eps_now * max(inp.ttm["net_income"], 0) / last["net_income"]  # last 12 months, same share count
    roe_now = median(roe_by_year(rows)[-3:])
    payout = None
    if last.get("dividends") is not None and last.get("net_income") and last["net_income"] > 0:
        payout = min(max(last["dividends"] / last["net_income"], 0.0), 1.0)
    sustainable = roe_now * (1 - payout) if (roe_now is not None and payout is not None) else roe_now
    g3_candidates = [x for x in (g_hist, sustainable) if x is not None]
    g3 = min(max(min(g3_candidates), 0.0), MAX_GROWTH) if g3_candidates else 0.0
    pe = median_pe(rows, inp.price_history)
    pe_note = ""
    if pe is None:
        # Backup prices (Massive's free plan) cover only 2 years: use the P/E at those 2 year-ends
        # rather than a flat 15x, which undervalued every growth company priced from the backup.
        pe = median_pe(rows, inp.price_history, min_points=2)
        if pe is not None:
            pe_note = " (median P/E of the last 2 years; older prices unavailable)"
    if pe is None:
        pe, pe_note = 15.0, " (no price history, so a 15× P/E is assumed)"
    pe = min(pe, MAX_PE)
    if eps_now and eps_now > 0 and inp.shares_outstanding:
        per_share = buffettology_value_per_share(eps_now, g3, pe)
        methods.append({"key": "buffettology", "label": "Buffettology", "value": per_share * inp.shares_outstanding,
                        "per_share": per_share,
                        "detail": f"EPS ${eps_now:.2f} grown {pct(g3)} a year for 10 years × {pe:.1f} P/E{pe_note}, discounted at 15%"})
    out = _finish_price(methods, market_cap, oey, t, "Owner-earnings yield", notes)
    out["owner_earnings"] = oe
    out["enterprise_value"] = ev
    out["growth_used"] = g
    return out


def valuation_financial(inp, ten, roe, market_cap):
    t = inp.treasury_10y
    notes = []
    if not market_cap:
        return {"rating": None, "methods": [], "lines": [], "notes": ["No price available, so price was not scored."]}
    last = ten[-1]
    book = last.get("equity")
    if book is None:
        return {"rating": None, "methods": [], "lines": [], "notes": ["No book value reported."]}
    label = "book"
    if inp.kind == "bank":
        book = book - (last.get("goodwill") or 0) - (last.get("intangibles") or 0)
        label = "tangible book"
    med_roe = median(roe) or 0.0
    r_used = min(med_roe, 0.25)
    multiple = max((r_used - TERMINAL_GROWTH) / (DISCOUNT_RATE - TERMINAL_GROWTH), 0.0)
    intrinsic = book * multiple
    ni3 = _clean(_vals(ten[-3:], "net_income"))
    ni_used = (sum(ni3) / len(ni3)) if ni3 else None
    if inp.ttm and ni_used is not None:
        ni_used = min(ni_used, inp.ttm["net_income"])
    ey = ni_used / market_cap if ni_used is not None else None
    methods = [{"key": "justified_pb", "label": f"Price to {label}", "value": intrinsic,
                "detail": f"{label.capitalize()} {money(book)} × {multiple:.2f} justified multiple "
                          f"(ROE {pct(r_used)} − 3% growth) ÷ (10% − 3%); trades at {market_cap / book:.2f}× {label}" if book > 0 else "Book value not positive"}]
    out = _finish_price(methods, market_cap, ey, t, "Earnings yield", notes)
    out["price_to_book"] = market_cap / book if book > 0 else None
    # Range: the same formula on the last 3 years' average ROE, next to the 10-year median.
    _, recent_roe, _ = return_trend(roe)
    if recent_roe is not None and book > 0:
        r_recent = min(recent_roe, 0.25)
        recent_value = book * max((r_recent - TERMINAL_GROWTH) / (DISCOUNT_RATE - TERMINAL_GROWTH), 0.0)
        out["value_range"] = sorted([recent_value, intrinsic])
        out["range_detail"] = (f"{money(recent_value)} using the last 3 years' ROE ({pct(r_recent)}) to "
                               f"{money(intrinsic)} using the 10-year median ({pct(r_used)})")
    return out


# ---------------------------------------------------------------------------

def history_table(ten, roic, roe):
    hist = []
    for r, ri, re in zip(ten, roic, roe):
        hist.append({
            "fy": r["fy"], "fy_end": r["fy_end"],
            "revenue": r.get("revenue"), "net_income": r.get("net_income"), "eps": r.get("eps_diluted"),
            "gross_margin": (r["gross_profit"] / r["revenue"]) if (r.get("gross_profit") is not None and r.get("revenue")) else None,
            "roic": ri, "roe": re, "free_cash_flow": r.get("free_cash_flow"),
            "owner_earnings": owner_earnings(r), "long_term_debt": r.get("long_term_debt"),
            "shares": r.get("shares_diluted"),
        })
    return hist

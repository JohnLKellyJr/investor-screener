"""Compounders module: small companies that could grow 10-fold in 10–15 years.

Follows docs/modules/compounders.md. Every threshold is in this file. The traits come from
Christopher Mayer's "100 Baggers" (2015), which studied the 365 US stocks that returned 100-to-1
from 1962 to 2014 (after Thomas Phelps's "100 to 1 in the Stock Market", 1972). The same traits
drive smaller multi-baggers, so the target here is a more realistic 10×. Inputs are the same
annual table, last-12-months figures, price and market cap the other modules use, plus the
shares officers and directors reported owning (SEC Forms 3, 4 and 5). No extra price calls.

What it looks for, in Mayer's words:
- Start small: "acorns grow into oak trees." Mayer's 100-baggers typically began small, around $500M.
- High returns on capital, kept up for years: the business can reinvest and still earn a lot.
- Growth in sales and earnings per share, from that reinvestment.
- "The twin engines": earnings growth plus a higher P/E later. A reasonable P/E today leaves
  room for the second engine; a sky-high one can work against you.
- Owner-operators: managers with a big stake act like owners.
- Then "buy right and hold on": 10× in 12 years is about 21% a year; in 15 years, about 17%.

It is a hunting list, not a buy list. Most stocks on it will not go up 10-fold.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .buffett import IDEAL, NA, OK, POINTS, POOR, _clean, band, cagr, median, metric, money, pct, roic_by_year, smoothed_cagr
from .lynch import big_drops, is_cyclical_industry
from .young_buffett import is_financial_sic

MIN_YEARS = 6               # five full years of growth
MAX_CAP = 10_000_000_000    # above this, 10× means a company worth $100B+; not scored
SMALL_CAP = 1_000_000_000
MID_CAP = 2_000_000_000

CANDIDATE_SCORE = 75
COMPOUNDER_SCORE = 65
GROWTH_CAP = 0.40           # "years to 10×" uses at most this growth rate
TARGET = 10                 # 10× in 10–15 years needs about 17–26% a year

CATEGORY_WEIGHTS = {"Start small": 10, "Return on capital": 25, "Growth engine": 30, "Price": 15, "Owners and balance sheet": 20}

VERDICTS = {
    "Compounder candidate": 1,
    "Compounder in the making": 2,
    "Great engine, wait for price": 3,
    "Fast grower, returns unproven": 4,
    "Off your list": 5,
    "Not a compounder setup": 6,
}

# Industries on the owner's avoid list (fashion and clothing moats; housing; cyclicals).
FASHION_SIC = [(2300, 2399), (3020, 3021), (3100, 3199), (5130, 5139), (5600, 5699)]
HOUSING_SIC = [(1520, 1531), (2451, 2452)]

MANUAL_CHECKS = [
    "How long is the runway? Can sales grow 10× before the market is saturated?",
    "Can it keep reinvesting most of its profits at these returns for 10+ years, or is the growth bought with acquisitions?",
    "Is there a moat (brand, network, low cost, switching costs) that protects those returns from competitors?",
    "Is the founder or a big shareholder still running it? Check the proxy statement (DEF 14A) for insider ownership.",
    "Could I hold through a 50% drop? Most big winners had several. Mayer: \"buy right and hold on\".",
]


@dataclass
class Inputs:
    ticker: str
    name: str
    kind: str
    rows: list
    price: float | None
    price_as_of: str | None
    market_cap: float | None
    shares_now: float | None = None
    ttm: dict | None = None
    sic: int | None = None
    exchange: str = ""
    sector: str = ""
    restatements: list | None = None
    insiders: dict | None = None    # insiders.Insiders.summary() entry for this company
    insider_data: bool = False


def eligibility(rows, kind, sic=0) -> str | None:
    """None when the company can be scored. Banks, insurers, lenders and funds are left out:
    return on invested capital means little for a balance sheet made of loans."""
    if kind in ("bank", "insurer", "reit", "utility", "spac") or is_financial_sic(sic):
        return "excluded_type"
    if len(rows or []) < MIN_YEARS:
        return "too_short"
    return None


def _in(sic, ranges) -> bool:
    return sic is not None and any(lo <= int(sic) <= hi for lo, hi in ranges)


def off_list_reason(sic) -> str | None:
    """Why the user's own filters set this industry aside, or None."""
    if _in(sic, FASHION_SIC):
        return "Fashion and clothing"
    if _in(sic, HOUSING_SIC):
        return "Housing"
    if is_cyclical_industry(sic) and int(sic) != 3674:   # semiconductors kept: many past compounders
        return "Cyclical industry"
    return None


def latest_earnings(rows, ttm) -> float | None:
    if ttm and ttm.get("net_income") is not None:
        return ttm["net_income"]
    return rows[-1].get("net_income") if rows else None


def invested_capital(r) -> float | None:
    if r.get("equity") is None:
        return None
    return r["equity"] + (r.get("total_debt") or 0) - (r.get("cash") or 0)


def years_to_10x(g) -> float | None:
    """Years for a 10-fold gain if earnings grow at g a year and the P/E stays where it is."""
    if g is None or g < 0.03:
        return None
    g = min(g, GROWTH_CAP)
    return math.log(TARGET) / math.log(1 + g)


def red_flags(inp: Inputs, rows, roic) -> list[str]:
    flags = []
    ni = latest_earnings(rows, inp.ttm)
    if ni is not None and ni <= 0:
        flags.append(f"Losing money: net income over the last 12 months was {money(ni)}.")
    med, recent = median(roic[-5:]), _clean(roic[-2:])
    if med and med > 0 and recent and sum(recent) / len(recent) < 0.7 * med:
        flags.append(f"Returns fading: return on capital averaged {pct(sum(recent) / len(recent), 0)} in the last 2 years "
                     f"against a 5-year median of {pct(med, 0)}.")
    rev_ttm, rev_last = (inp.ttm or {}).get("revenue"), rows[-1].get("revenue")
    if rev_ttm and rev_last and rev_ttm < 0.95 * rev_last:
        flags.append(f"Sales slipping: revenue over the last 12 months is {pct(1 - rev_ttm / rev_last, 0)} below the last annual report.")
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    if len(_clean(sh)) >= 2 and sh[0] and sh[-1]:
        d = cagr(sh[0], sh[-1], len(sh) - 1)
        if d is not None and d > 0.08:
            flags.append(f"Heavy dilution: share count up {pct(d, 0)} a year over 3 years.")
    eps = [r.get("eps_diluted") for r in rows]
    losses = sum(1 for r in rows[-6:] if r.get("net_income") is not None and r["net_income"] <= 0)
    if big_drops(eps) >= 3 or losses >= 2:
        flags.append("Boom-and-bust earnings: profits fell sharply or turned to losses in several of the last 10 years.")
    if inp.restatements:
        flags.append("Integrity flag: an 8-K said past financials can no longer be relied on (" + ", ".join(inp.restatements) + ").")
    return flags


def score(metrics) -> float:
    by_cat: dict[str, list[float]] = {}
    for m in metrics:
        if m["rating"] in POINTS and m["category"] in CATEGORY_WEIGHTS:
            by_cat.setdefault(m["category"], []).append(POINTS[m["rating"]])
    total_w = sum(CATEGORY_WEIGHTS[c] for c in by_cat)
    if not total_w:
        return 0.0
    return sum(CATEGORY_WEIGHTS[c] * (sum(p) / len(p)) for c, p in by_cat.items()) / total_w * 100


# ---------------------------------------------------------------------------

def evaluate(inp: Inputs) -> dict:
    rows = inp.rows[-10:]
    last = rows[-1]
    six = rows[-6:]
    mcap = inp.market_cap
    roic = roic_by_year(rows)
    M = []

    cat = "Start small"
    M.append(metric("size", "Market cap", cat, mcap,
                    NA if mcap is None else IDEAL if mcap <= SMALL_CAP else OK if mcap <= MID_CAP else POOR,
                    money(mcap), "Ideal ≤$1B · OK ≤$2B · Poor above (Mayer's 100-baggers typically started near $500M)"))

    cat = "Return on capital"
    roic_med = median(roic[-5:])
    M.append(metric("roic", "Return on invested capital (5-year median)", cat, roic_med, band(roic_med, 0.20, 0.12),
                    pct(roic_med, 0), "Ideal ≥20% · OK ≥12% · Poor below (after-tax operating profit ÷ debt + equity − cash)"))
    recent = _clean(roic[-2:])
    recent_avg = sum(recent) / len(recent) if recent else None
    hold = (recent_avg / roic_med) if (recent_avg is not None and roic_med and roic_med > 0) else None
    M.append(metric("roic_holding", "Returns holding up (last 2 years vs 5-year median)", cat, hold,
                    NA if hold is None else IDEAL if hold >= 0.95 else OK if hold >= 0.8 else POOR,
                    None if recent_avg is None else f"{pct(recent_avg, 0)} recently",
                    "Ideal at or above the median · OK within 20% · Poor lower (high returns must last)"))
    gm = (last["gross_profit"] / last["revenue"]) if (last.get("gross_profit") is not None and last.get("revenue")) else None
    M.append(metric("gross_margin", "Gross margin", cat, gm, band(gm, 0.40, 0.25), pct(gm, 0),
                    "Ideal ≥40% · OK ≥25% · Poor below (pricing power); n/a when not reported"))

    cat = "Growth engine"
    rev_g = cagr(six[0].get("revenue"), six[-1].get("revenue"), len(six) - 1)
    M.append(metric("revenue_growth", "Revenue growth (5 years, per year)", cat, rev_g,
                    band(rev_g, 0.15, 0.08) if rev_g is not None else POOR, pct(rev_g, 1),
                    "Ideal ≥15% · OK ≥8% · Poor below"))
    eps_g = smoothed_cagr([r.get("eps_diluted") for r in six])
    M.append(metric("eps_growth", "Earnings per share growth (5 years, per year)", cat, eps_g,
                    band(eps_g, 0.15, 0.08) if eps_g is not None else POOR, pct(eps_g, 1) if eps_g is not None else "No steady earnings",
                    "Ideal ≥15% · OK ≥8% · Poor below (per share, so dilution counts)"))
    ic0, ic1 = invested_capital(six[0]), invested_capital(six[-1])
    ic_g = cagr(ic0, ic1, len(six) - 1)
    if ic_g is None and ic1 is not None and ic1 <= 0:
        ic_m = metric("reinvestment", "Capital reinvested (growth in invested capital)", cat, None, NA,
                      "Needs little capital", "Ideal ≥12% a year · OK ≥5% · Poor below (growth must come from reinvesting profits)",
                      "More cash than debt plus equity: an asset-light business, not scored")
    else:
        ic_m = metric("reinvestment", "Capital reinvested (growth in invested capital)", cat, ic_g,
                      band(ic_g, 0.12, 0.05) if ic_g is not None else NA, pct(ic_g, 1),
                      "Ideal ≥12% a year · OK ≥5% · Poor below (growth must come from reinvesting profits)")
    M.append(ic_m)
    prev_rev = rows[-2].get("revenue") if len(rows) >= 2 else None
    yoy = (last["revenue"] / prev_rev - 1) if (last.get("revenue") and prev_rev and prev_rev > 0) else None
    M.append(metric("recent_growth", "Revenue growth, latest year", cat, yoy, band(yoy, 0.15, 0.05) if yoy is not None else NA,
                    pct(yoy, 1), "Ideal ≥15% · OK ≥5% · Poor below (is the engine still running?)"))

    cat = "Price"
    earn = latest_earnings(rows, inp.ttm)
    pe = (mcap / earn) if (mcap and earn and earn > 0) else None
    M.append(metric("pe", "P/E (last 12 months)", cat, pe, band(pe, 20, 35, higher_is_better=False) if pe is not None else POOR,
                    f"{pe:.1f}" if pe is not None else "No earnings",
                    "Ideal ≤20 · OK ≤35 · Poor above (room for the second engine: a higher P/E later)"))

    cat = "Owners and balance sheet"
    oi = (inp.ttm or {}).get("operating_income")
    if oi is None:
        oi = last.get("operating_income")
    net_debt = (last.get("total_debt") or 0) - (last.get("cash") or 0) - (last.get("short_investments") or 0)
    if net_debt <= 0:
        nd_val, nd_rating, nd_disp = 0.0, IDEAL, "More cash than debt"
    elif oi and oi > 0:
        nd_val = net_debt / oi
        nd_rating, nd_disp = band(nd_val, 1.0, 3.0, higher_is_better=False), f"{nd_val:.1f}× operating profit"
    else:
        nd_val, nd_rating, nd_disp = None, POOR, f"Net debt {money(net_debt)}, no operating profit"
    M.append(metric("net_debt", "Net debt ÷ operating profit", cat, nd_val, nd_rating, nd_disp,
                    "Ideal ≤1× · OK ≤3× · Poor above (debt can end the ride before the 10–15 years are up)"))
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    dil = cagr(sh[0], sh[-1], len(sh) - 1) if (len(sh) >= 2 and sh[0] and sh[-1]) else None
    M.append(metric("dilution", "Share count change (3 years, per year)", cat, dil,
                    band(dil, 0.01, 0.04, higher_is_better=False) if dil is not None else NA,
                    None if dil is None else f"{dil * 100:+.1f}%", "Ideal ≤1% · OK ≤4% · Poor above (buybacks count in its favour)"))
    M.append(insider_metric(inp))

    s = score(M)
    flags = red_flags(inp, rows, roic)
    off = off_list_reason(inp.sic)
    g_for_years = min([g for g in (rev_g, eps_g) if g is not None], default=None)
    yrs = years_to_10x(g_for_years)
    engines = bool(roic_med and roic_med >= 0.15 and rev_g and rev_g >= 0.12 and eps_g and eps_g >= 0.10)
    if off:
        verdict = "Off your list"
    elif engines and s >= CANDIDATE_SCORE and pe is not None and pe <= 25 and mcap and mcap <= MID_CAP and not flags:
        verdict = "Compounder candidate"
    elif (s >= COMPOUNDER_SCORE and roic_med and roic_med >= 0.12 and rev_g and rev_g >= 0.08
          and pe is not None and pe <= 35 and len(flags) <= 1):
        verdict = "Compounder in the making"
    elif engines and len(flags) <= 1:
        verdict = "Great engine, wait for price"
    elif rev_g is not None and rev_g >= 0.20:
        verdict = "Fast grower, returns unproven"
    else:
        verdict = "Not a compounder setup"

    notes = []
    if off:
        notes.append(f"{off}: an industry you said you avoid, so it is kept off the top lists whatever it scores.")
    return {
        "module": "compounders",
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(rows),
        "metrics": M, "score": round(s, 1), "verdict": verdict, "verdict_rank": VERDICTS[verdict],
        "flags": flags, "off_list": off, "twin_engines": engines,
        "roic": roic_med, "revenue_growth": rev_g, "eps_growth": eps_g, "pe": pe, "gross_margin": gm,
        "insider_pct": next((m["value"] for m in M if m["key"] == "insider_ownership"), None),
        "years_to_10x": yrs, "growth_used": min(g_for_years, GROWTH_CAP) if g_for_years is not None else None,
        "target_cap": mcap * TARGET if mcap else None,
        "manual_checklist": [{"question": q, "answer": None} for q in MANUAL_CHECKS],
        "notes": notes, "warnings": [],
        "history": [{
            "fy": r["fy"], "revenue": r.get("revenue"), "net_income": r.get("net_income"), "eps": r.get("eps_diluted"),
            "roic": roic[i], "invested_capital": invested_capital(r), "shares": r.get("shares_diluted"),
        } for i, r in enumerate(rows)],
    }


def insider_metric(inp: Inputs):
    """Share of the company owned by officers and directors, from their own SEC filings in the
    last 12 months. A lower bound (insiders who filed nothing are missed), so a low figure is not
    held against a company: only a big stake scores."""
    rule = "Ideal ≥10% · OK ≥3% (owner-operators) · otherwise not scored: insiders who filed nothing this year are missed"
    label = "Owned by officers and directors"
    if not inp.insider_data:
        return metric("insider_ownership", label, "Owners and balance sheet", None, NA, None, rule,
                      "SEC insider data was not available this run")
    s = inp.insiders or {}
    held = s.get("insider_shares")
    if not held or not inp.shares_now:
        return metric("insider_ownership", label, "Owners and balance sheet", None, NA, "None reported", rule)
    share = held / inp.shares_now
    if share > 1.0:   # mixed share classes or units; can't be trusted
        return metric("insider_ownership", label, "Owners and balance sheet", None, NA, "Unclear (share classes)", rule)
    rating = IDEAL if share >= 0.10 else OK if share >= 0.03 else NA
    who = s.get("insider_holders")
    return metric("insider_ownership", label, "Owners and balance sheet", share, rating,
                  f"{pct(share, 1)}" + (f" ({who} people)" if who else ""), rule)


def sort_key(row: dict):
    """Best verdict first; within a verdict, fewest red flags, highest score, then smallest."""
    return (row.get("verdict_rank", 9), row.get("flag_count", 0), -row.get("score", 0), row.get("market_cap") or 9e15)


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "score", "verdict", "verdict_rank",
            "roic", "revenue_growth", "eps_growth", "pe", "gross_margin", "insider_pct", "years_to_10x", "off_list", "twin_engines")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["flag_count"] = len(res.get("flags") or [])
    row["flags"] = [f.split(":")[0] for f in res.get("flags") or []]
    return row

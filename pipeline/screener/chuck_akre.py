"""Chuck Akre module: the "three-legged stool".

Follows docs/modules/chuck_akre.md. Every threshold is in this file. Chuck Akre founded Akre
Capital Management in 1989; the Akre Focus Fund is now run by his successors John Neff and Chris
Cerrone with the same method. He looks for three things at once, a "three-legged stool":

1. An extraordinary business: high returns on the owners' capital, kept up for years, with
   plenty of free cash flow.
2. Talented management with integrity, who allocate capital well: buy back stock sensibly, earn
   high returns on each new dollar they invest, own a real stake, and don't over-borrow.
3. A long runway to reinvest: room to keep putting free cash flow to work at those high returns,
   so the value compounds.

Then he holds for a very long time ("compounding machines") and avoids overpaying. A stool with
a missing leg falls over, so the verdict needs all three. Akre Capital's latest 13F shows what
the fund owns.
"""
from __future__ import annotations

from dataclasses import dataclass

from .buffett import DEFAULT_TAX, IDEAL, NA, OK, POINTS, POOR, _clean, band, cagr, median, metric, money, pct, roic_by_year, smoothed_cagr
from .terry_smith import BUY_MIN_YEARS, eligibility as _smith_eligibility, fcf_after_stock_pay, margin, score, short_record_note

MIN_YEARS = 6
LEG_BUSINESS = "Extraordinary business"
LEG_PEOPLE = "Talented management"
LEG_RUNWAY = "Reinvestment runway"
CATEGORY_WEIGHTS = {LEG_BUSINESS: 40, LEG_PEOPLE: 30, LEG_RUNWAY: 30}
LEG_PASS = {LEG_BUSINESS: 0.70, LEG_PEOPLE: 0.60, LEG_RUNWAY: 0.60}   # share of points needed for a leg to stand
PRICE_CATEGORY = "Price"

VERDICTS = {
    "Three legs, fair price": 1,
    "Three legs, pricey": 2,
    "Two legs standing": 3,
    "Not an Akre business": 4,
}
SHORT = {"Three legs, fair price": "Akre buy", "Three legs, pricey": "Pricey", "Two legs standing": "Two legs"}

MANUAL_CHECKS = [
    "Do I trust these managers? Read several years of shareholder letters: do they say what they will do, then do it?",
    "How do they spend the free cash flow: reinvesting at high returns, sensible acquisitions, buybacks at good prices, or empire building?",
    "Is management paid for per-share value and return on capital, or for size and adjusted earnings?",
    "How long is the runway? Can it keep reinvesting at these returns for another 10 years?",
    "What would make the returns fall: competition, regulation, technology change?",
    "Can I hold it through a long, dull stretch? Akre's best holdings were owned for decades.",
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
    insiders: dict | None = None
    insider_data: bool = False


def eligibility(rows, kind, sic=0) -> str | None:
    return _smith_eligibility(rows, kind, sic)


def invested_capital(r) -> float | None:
    if r.get("equity") is None:
        return None
    return r["equity"] + (r.get("total_debt") or 0) - (r.get("cash") or 0)


def nopat(r) -> float | None:
    oi = r.get("operating_income")
    if oi is None:
        return None
    tax = DEFAULT_TAX
    if r.get("pretax_income") and r["pretax_income"] > 0 and r.get("income_tax") is not None:
        t = r["income_tax"] / r["pretax_income"]
        if 0 <= t <= 0.5:
            tax = t
    return oi * (1 - tax)


def legs(metrics) -> dict[str, float | None]:
    """Share of points each leg earned (None when nothing in it could be scored)."""
    out = {}
    for leg in CATEGORY_WEIGHTS:
        pts = [POINTS[m["rating"]] for m in metrics if m["category"] == leg and m["rating"] in POINTS]
        out[leg] = sum(pts) / len(pts) if pts else None
    return out


def red_flags(inp: Inputs, rows, roic) -> list[str]:
    flags = []
    ttm = inp.ttm or {}
    ni = ttm.get("net_income", rows[-1].get("net_income"))
    if ni is not None and ni <= 0:
        flags.append(f"Losing money: net income over the last 12 months was {money(ni)}.")
    med, recent = median(roic[-10:]), _clean(roic[-2:])
    if med and med > 0 and recent and sum(recent) / len(recent) < 0.75 * med:
        flags.append(f"Returns fading: return on capital averaged {pct(sum(recent) / len(recent), 0)} in the last 2 years "
                     f"against a median of {pct(med, 0)}.")
    rev_ttm, rev_last = ttm.get("revenue"), rows[-1].get("revenue")
    if rev_ttm and rev_last and rev_ttm < 0.95 * rev_last:
        flags.append(f"Sales slipping: revenue over the last 12 months is {pct(1 - rev_ttm / rev_last, 0)} below the last annual report.")
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    if len(_clean(sh)) >= 2 and sh[0] and sh[-1]:
        d = cagr(sh[0], sh[-1], len(sh) - 1)
        if d is not None and d > 0.05:
            flags.append(f"Heavy dilution: share count up {pct(d, 0)} a year over 3 years.")
    if inp.restatements:
        flags.append("Integrity flag: an 8-K said past financials can no longer be relied on (" + ", ".join(inp.restatements) + ").")
    return flags


def evaluate(inp: Inputs) -> dict:
    rows = inp.rows[-10:]
    last = rows[-1]
    six = rows[-6:]
    five = rows[-5:]
    ttm = inp.ttm or {}
    mcap = inp.market_cap
    roic = roic_by_year(rows)
    M = []

    cat = LEG_BUSINESS
    roic_med = median(roic)
    M.append(metric("roic", f"Return on invested capital ({len(rows)}-year median)", cat, roic_med, band(roic_med, 0.20, 0.15),
                    pct(roic_med, 0), "Ideal ≥20% · OK ≥15% · Poor below (after-tax operating profit ÷ debt + equity − cash)"))
    vals = _clean(roic)
    above = sum(1 for x in vals if x >= 0.15)
    share = above / len(vals) if vals else None
    M.append(metric("roic_years", "Years with return on capital of 15%+", cat, share,
                    NA if share is None else IDEAL if share >= 0.9 else OK if share >= 0.7 else POOR,
                    None if share is None else f"{above} of {len(vals)}", "Ideal 90%+ of years · OK 70% · Poor fewer"))
    fcf = [r.get("free_cash_flow") for r in five]
    revs = [r.get("revenue") for r in five]
    fcf_m = (sum(fcf) / sum(revs)) if (len(_clean(fcf)) == 5 and len(_clean(revs)) == 5 and sum(revs) > 0) else None
    M.append(metric("fcf_margin", "Free cash flow ÷ sales (5 years)", cat, fcf_m, band(fcf_m, 0.20, 0.10) if fcf_m is not None else NA,
                    pct(fcf_m, 0), "Ideal ≥20% · OK ≥10% · Poor below (a business that throws off cash)"))

    cat = LEG_PEOPLE
    ic0, ic1 = invested_capital(six[0]), invested_capital(last)
    n0, n1 = nopat(six[0]), nopat(last)
    rule = "Ideal ≥20% · OK ≥12% · Poor below (extra profit ÷ extra capital over 5 years: are new dollars well spent?)"
    if None in (ic0, ic1, n0, n1):
        inc, inc_r, inc_d = None, NA, None
    elif ic1 - ic0 <= 0:
        inc, inc_r, inc_d = None, (IDEAL if n1 > n0 else POOR), ("Grew profit with less capital" if n1 > n0 else "Less capital and less profit")
    else:
        inc = (n1 - n0) / (ic1 - ic0)
        inc_r, inc_d = band(inc, 0.20, 0.12), pct(inc, 0)
    M.append(metric("incremental_roic", "Return on new capital (5 years)", cat, inc, inc_r, inc_d, rule))
    sh = [r.get("shares_diluted") for r in six]
    sh_g = cagr(sh[0], sh[-1], len(sh) - 1) if (sh[0] and sh[-1]) else None
    M.append(metric("share_count", "Share count change (5 years, per year)", cat, sh_g,
                    band(sh_g, -0.01, 0.01, higher_is_better=False) if sh_g is not None else NA,
                    None if sh_g is None else f"{sh_g * 100:+.1f}%",
                    "Ideal shrinking 1%+ a year · OK within +1% · Poor above (buybacks vs dilution)"))
    oi = ttm.get("operating_income", last.get("operating_income"))
    net_debt = (last.get("total_debt") or 0) - (last.get("cash") or 0) - (last.get("short_investments") or 0)
    if net_debt <= 0:
        nd_val, nd_rating, nd_disp = 0.0, IDEAL, "More cash than debt"
    elif oi and oi > 0:
        nd_val = net_debt / oi
        nd_rating, nd_disp = band(nd_val, 2.0, 3.5, higher_is_better=False), f"{nd_val:.1f}× operating profit"
    else:
        nd_val, nd_rating, nd_disp = None, POOR, f"Net debt {money(net_debt)}, no operating profit"
    M.append(metric("net_debt", "Net debt ÷ operating profit", cat, nd_val, nd_rating, nd_disp,
                    "Ideal under 2× · OK ≤3.5× · Poor above (sensible borrowing)"))
    M.append(insider_metric(inp))

    cat = LEG_RUNWAY
    nopat5 = [nopat(r) for r in five]
    reinv = None
    if ic0 is not None and ic1 is not None and len(_clean(nopat5)) == 5 and sum(nopat5) > 0:
        reinv = max(ic1 - ic0, 0) / sum(nopat5)
    M.append(metric("reinvestment_rate", "Share of profit reinvested (5 years)", cat, reinv,
                    band(reinv, 0.40, 0.20) if reinv is not None else NA, pct(reinv, 0),
                    "Ideal ≥40% · OK ≥20% · Poor below (growth in invested capital ÷ after-tax operating profit)"))
    eps_g = smoothed_cagr([r.get("eps_diluted") for r in six])
    M.append(metric("eps_growth", "Earnings per share growth (5 years, per year)", cat, eps_g,
                    band(eps_g, 0.12, 0.07) if eps_g is not None else POOR,
                    pct(eps_g, 1) if eps_g is not None else "No steady earnings", "Ideal ≥12% · OK ≥7% · Poor below"))
    rev_g = cagr(six[0].get("revenue"), last.get("revenue"), len(six) - 1)
    M.append(metric("revenue_growth", "Revenue growth (5 years, per year)", cat, rev_g,
                    band(rev_g, 0.10, 0.05) if rev_g is not None else POOR, pct(rev_g, 1),
                    "Ideal ≥10% · OK ≥5% · Poor below (is there still room to grow?)"))

    cat = PRICE_CATEGORY
    src = ttm if ttm.get("operating_cash_flow") is not None else last
    f_now = fcf_after_stock_pay(src)
    fy = (f_now / mcap) if (f_now is not None and mcap) else None
    M.append(metric("fcf_yield", "Free cash flow yield (after stock pay)", cat, fy,
                    band(fy, 0.05, 0.03) if fy is not None else NA,
                    pct(fy, 1) + (f" ({1 / fy:.0f}× free cash flow)" if fy and fy > 0 else "") if fy is not None else None,
                    "Ideal ≥5% (≤20× free cash flow) · OK ≥3% (≤33×) · Poor below"))

    res = {
        "module": "chuck_akre",
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "sic": inp.sic, "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(rows),
        "metrics": M, "flags": red_flags(inp, rows, roic),
        "roic": roic_med, "fcf_margin": fcf_m, "incremental_roic": inc, "share_change": sh_g,
        "reinvestment_rate": reinv, "eps_growth": eps_g, "revenue_growth": rev_g, "fcf_yield": fy,
        "insider_pct": next((m["value"] for m in M if m["key"] == "insider_ownership"), None),
        "manual_checklist": [{"question": q, "answer": None} for q in MANUAL_CHECKS],
        "notes": [], "warnings": [],
        "history": [{
            "fy": r["fy"], "revenue": r.get("revenue"), "eps": r.get("eps_diluted"), "roic": roic[i],
            "free_cash_flow": r.get("free_cash_flow"), "invested_capital": invested_capital(r), "shares": r.get("shares_diluted"),
        } for i, r in enumerate(rows)],
    }
    finish(res)
    return res


def insider_metric(inp: Inputs):
    """Officers' and directors' stake from their SEC filings in the last 12 months. A lower bound,
    so a low figure is not held against the company: only a real stake scores."""
    rule = "Ideal ≥5% · OK ≥1% · otherwise not scored (insiders who filed nothing this year are missed)"
    label = "Owned by officers and directors"
    if not inp.insider_data:
        return metric("insider_ownership", label, LEG_PEOPLE, None, NA, None, rule, "SEC insider data was not available this run")
    held = (inp.insiders or {}).get("insider_shares")
    if not held or not inp.shares_now:
        return metric("insider_ownership", label, LEG_PEOPLE, None, NA, "None reported", rule)
    share = held / inp.shares_now
    if share > 1.0:
        return metric("insider_ownership", label, LEG_PEOPLE, None, NA, "Unclear (share classes)", rule)
    return metric("insider_ownership", label, LEG_PEOPLE, share, IDEAL if share >= 0.05 else OK if share >= 0.01 else NA,
                  pct(share, 1), rule)


def finish(res: dict) -> None:
    M = res["metrics"]
    q = score(M, CATEGORY_WEIGHTS)
    standing = legs(M)
    up = [leg for leg, v in standing.items() if v is not None and v >= LEG_PASS[leg]]
    price_ok = all(m["rating"] in (IDEAL, OK) for m in M if m["category"] == PRICE_CATEGORY)
    flags = res["flags"]
    if len(up) == 3 and not flags and price_ok:
        verdict = "Three legs, fair price"
    elif len(up) == 3 and len(flags) <= 1:
        verdict = "Three legs, pricey"
    elif len(up) == 2 and LEG_BUSINESS in up and len(flags) <= 1:
        verdict = "Two legs standing"
    else:
        verdict = "Not an Akre business"
    short = res.get("years_of_data", 99) < BUY_MIN_YEARS
    if short and VERDICTS[verdict] <= 2:
        verdict = "Two legs standing"
    res["short_record"] = short
    res["warnings"] = [w for w in res["warnings"] if not w.startswith("Short record")]
    if short:
        res["warnings"].append(short_record_note(res["years_of_data"]))
    res.update(quality_score=round(q, 1), price_ok=price_ok, verdict=verdict, verdict_rank=VERDICTS[verdict],
               legs={k: (None if v is None else round(v, 3)) for k, v in standing.items()}, legs_up=up)
    res["missing_leg"] = next((leg for leg in CATEGORY_WEIGHTS if leg not in up), None) if len(up) == 2 else None


def sort_key(row: dict):
    return (row.get("verdict_rank", 9), row.get("flag_count", 0), -row.get("quality_score", 0), -(row.get("fcf_yield") or -1))


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "quality_score", "verdict", "verdict_rank",
            "roic", "fcf_margin", "incremental_roic", "share_change", "reinvestment_rate", "eps_growth", "fcf_yield",
            "insider_pct", "price_ok", "legs_up", "missing_leg", "short_record")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["flag_count"] = len(res.get("flags") or [])
    row["flags"] = [f.split(":")[0] for f in res.get("flags") or []]
    return row

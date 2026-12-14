"""Nick Sleep module: "scale economies shared".

Follows docs/modules/nick_sleep.md. Every threshold is in this file. Nick Sleep and Qais Zakaria
ran the Nomad Investment Partnership from 2001 to 2014 and returned about 921% before fees. Their
favourite business model was "scale economies shared": a company that grows, uses its growing
size to cut costs, and hands those savings to customers as lower prices. Customers reward it
with more business, which brings more scale and lower costs again. Costco, Amazon and Ryanair
were the classic examples, and all three looked expensive on reported profits for years because
they chose low prices over high margins.

So this screen does not ask for high margins. It asks:
- Is the business getting bigger, year after year?
- Are margins flat or falling while it grows (savings passed on), not rising (savings kept)?
- Does it turn its capital over fast (high sales per dollar of capital)? Low prices with high
  volume can still earn a good return on capital.
- Does it reinvest rather than pay out, and act like an owner (little dilution, modest stock pay)?
- Price: market value against gross profit, so thin reported profits are not held against it.

Nomad closed in 2014 and files no 13F, so there is no "owns it" tag.
"""
from __future__ import annotations

from dataclasses import dataclass

from .buffett import IDEAL, NA, OK, POOR, _clean, band, cagr, median, metric, money, pct, roic_by_year
from .terry_smith import BUY_MIN_YEARS, eligibility as _smith_eligibility, margin, score, short_record_note

MIN_YEARS = 6
STRONG = 75
EARLY = 60
MAX_GROSS_MARGIN = 0.50       # above this it is a premium-price business, not a low-price one
DRUG_SIC = (2834, 2835, 2836)  # drugmakers: patent-protected prices, the opposite of the model

CATEGORY_WEIGHTS = {"Growing scale": 30, "Sharing the savings": 25, "Return on capital": 20, "Reinvesting": 15,
                    "Owner-like": 10}
PRICE_CATEGORY = "Price"

VERDICTS = {
    "Scale economies shared": 1,
    "Scale story, pricey": 2,
    "Early scale story": 3,
    "Not a scale-economies business": 4,
}
SHORT = {"Scale economies shared": "Sleep buy", "Scale story, pricey": "Pricey", "Early scale story": "Early"}

MANUAL_CHECKS = [
    "Does the company pass its cost savings on to customers as lower prices, or keep them as profit? Look at its prices against rivals'.",
    "Is there a flywheel: lower prices bring more customers, more customers bring more scale, and more scale lowers costs again?",
    "Would customers be worse off if the company disappeared? Sleep looked for businesses customers love, not just tolerate.",
    "Is management thinking in decades: spending on the long term even when it hurts this year's profits?",
    "How big can it get? Its share of its market today against what it could be in 10–20 years.",
    "Is the low margin by choice (low prices) or because it has no pricing power at all?",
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
    ttm: dict | None = None
    sic: int | None = None
    exchange: str = ""
    sector: str = ""
    restatements: list | None = None


def eligibility(rows, kind, sic=0) -> str | None:
    """Same universe as the Terry Smith module: no banks, insurers, lenders, funds, REITs,
    utilities or SPACs, and at least 6 years of data."""
    return _smith_eligibility(rows, kind, sic)


def invested_capital(r) -> float | None:
    if r.get("equity") is None:
        return None
    return r["equity"] + (r.get("total_debt") or 0) - (r.get("cash") or 0)


def red_flags(inp: Inputs, rows, roic) -> list[str]:
    flags = []
    ttm = inp.ttm or {}
    rev_ttm, rev_last = ttm.get("revenue"), rows[-1].get("revenue")
    if rev_ttm and rev_last and rev_ttm < 0.95 * rev_last:
        flags.append(f"Sales slipping: revenue over the last 12 months is {pct(1 - rev_ttm / rev_last, 0)} below the last annual report.")
    ocf = ttm.get("operating_cash_flow", rows[-1].get("operating_cash_flow"))
    if ocf is not None and ocf <= 0:
        flags.append(f"Burning cash: operating cash flow over the last 12 months was {money(ocf)}.")
    med, recent = median(roic[-5:]), _clean(roic[-2:])
    if med and med > 0 and recent and sum(recent) / len(recent) < 0.6 * med:
        flags.append(f"Returns falling: return on capital averaged {pct(sum(recent) / len(recent), 0)} in the last 2 years "
                     f"against a 5-year median of {pct(med, 0)}.")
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
    ttm = inp.ttm or {}
    mcap = inp.market_cap
    roic = roic_by_year(rows)
    M = []

    cat = "Growing scale"
    rev_g = cagr(six[0].get("revenue"), six[-1].get("revenue"), len(six) - 1)
    M.append(metric("revenue_growth", "Revenue growth (5 years, per year)", cat, rev_g,
                    band(rev_g, 0.15, 0.08) if rev_g is not None else POOR, pct(rev_g, 1),
                    "Ideal ≥15% · OK ≥8% · Poor below (scale comes from growing volume)"))
    revs = [r.get("revenue") for r in six]
    ups = sum(1 for a, b in zip(revs, revs[1:]) if a and b and b > a)
    M.append(metric("years_up", "Years with higher sales (last 5)", cat, ups, IDEAL if ups == 5 else OK if ups == 4 else POOR,
                    f"{ups} of 5", "Ideal 5 of 5 · OK 4 · Poor fewer (the flywheel keeps turning)"))
    prev = rows[-2].get("revenue") if len(rows) >= 2 else None
    yoy = (last["revenue"] / prev - 1) if (last.get("revenue") and prev and prev > 0) else None
    M.append(metric("recent_growth", "Revenue growth, latest year", cat, yoy, band(yoy, 0.10, 0.05) if yoy is not None else NA,
                    pct(yoy, 1), "Ideal ≥10% · OK ≥5% · Poor below"))

    cat = "Sharing the savings"
    gm0, gm1 = margin(six[0].get("gross_profit"), six[0].get("revenue")), margin(last.get("gross_profit"), last.get("revenue"))
    om0, om1 = margin(six[0].get("operating_income"), six[0].get("revenue")), margin(last.get("operating_income"), last.get("revenue"))
    m0, m1, which = (gm0, gm1, "Gross") if (gm0 is not None and gm1 is not None) else (om0, om1, "Operating")
    rule = ("Ideal flat or lower (≤ +1 point) · OK ≤ +4 points · Poor higher (savings kept, not shared); "
            "n/a when sales grew under 5% a year")
    if m0 is None or m1 is None:
        M.append(metric("margin_shared", "Margin while growing (5-year change)", cat, None, NA, None, rule))
        change = None
    else:
        change = m1 - m0
        rating = NA if (rev_g is None or rev_g < 0.05) else IDEAL if change <= 0.01 else OK if change <= 0.04 else POOR
        M.append(metric("margin_shared", f"{which} margin while growing (5-year change)", cat, change, rating,
                        f"{pct(m0, 0)} → {pct(m1, 0)} ({change * 100:+.1f} pts)", rule))
    ic = invested_capital(last)
    rev = ttm.get("revenue", last.get("revenue"))
    if ic is not None and ic <= 0 and rev:
        turn, t_rating, t_disp = None, IDEAL, "Runs on customers' and suppliers' money"
    else:
        turn = (rev / ic) if (rev and ic) else None
        t_rating, t_disp = (band(turn, 3.0, 1.5) if turn is not None else NA), (f"{turn:.1f}×" if turn is not None else None)
    M.append(metric("capital_turnover", "Sales per dollar of capital (asset turnover)", cat, turn, t_rating, t_disp,
                    "Ideal ≥3× · OK ≥1.5× · Poor below (low prices, high volume; capital = equity + debt − cash)"))

    cat = "Return on capital"
    roic_med = median(roic[-5:])
    M.append(metric("roic", "Return on invested capital (5-year median)", cat, roic_med, band(roic_med, 0.15, 0.10),
                    pct(roic_med, 0), "Ideal ≥15% · OK ≥10% · Poor below (after-tax operating profit ÷ debt + equity − cash)"))
    recent = _clean(roic[-2:])
    recent_avg = sum(recent) / len(recent) if recent else None
    hold = (recent_avg / roic_med) if (recent_avg is not None and roic_med and roic_med > 0) else None
    M.append(metric("roic_trend", "Returns holding or rising (last 2 years vs 5-year median)", cat, hold,
                    NA if hold is None else IDEAL if hold >= 1.0 else OK if hold >= 0.8 else POOR,
                    None if recent_avg is None else f"{pct(recent_avg, 0)} recently",
                    "Ideal at or above the median · OK within 20% · Poor lower (scale should lift returns over time)"))

    cat = "Reinvesting"
    ic0 = invested_capital(six[0])
    ic_g = cagr(ic0, ic, len(six) - 1)
    if ic_g is None and ic is not None and ic <= 0:
        M.append(metric("reinvestment", "Capital reinvested (growth in invested capital)", cat, None, NA, "Needs little capital",
                        "Ideal ≥10% a year · OK ≥5% · Poor below", "More cash than debt plus equity: not scored"))
    else:
        M.append(metric("reinvestment", "Capital reinvested (growth in invested capital)", cat, ic_g,
                        band(ic_g, 0.10, 0.05) if ic_g is not None else NA, pct(ic_g, 1),
                        "Ideal ≥10% a year · OK ≥5% · Poor below (growth funded by reinvesting, not paid out)"))
    divs = sum(r.get("dividends") or 0 for r in rows[-5:])
    ni = sum(r.get("net_income") or 0 for r in rows[-5:])
    payout = (divs / ni) if ni > 0 else None
    M.append(metric("payout", "Dividends ÷ profit (5 years)", cat, payout,
                    band(payout, 0.25, 0.60, higher_is_better=False) if payout is not None else NA, pct(payout, 0),
                    "Ideal under 25% · OK ≤60% · Poor above (Sleep preferred reinvesting to paying out)"))

    cat = "Owner-like"
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    dil = cagr(sh[0], sh[-1], len(sh) - 1) if (len(sh) >= 2 and sh[0] and sh[-1]) else None
    M.append(metric("dilution", "Share count change (3 years, per year)", cat, dil,
                    band(dil, 0.01, 0.03, higher_is_better=False) if dil is not None else NA,
                    None if dil is None else f"{dil * 100:+.1f}%", "Ideal ≤1% · OK ≤3% · Poor above"))
    sbc = margin(ttm.get("sbc", last.get("sbc")), rev)
    M.append(metric("stock_pay", "Stock pay ÷ sales", cat, sbc,
                    band(sbc, 0.02, 0.05, higher_is_better=False) if sbc is not None else NA, pct(sbc, 1),
                    "Ideal under 2% · OK ≤5% · Poor above"))

    cat = PRICE_CATEGORY
    gp = last.get("gross_profit")
    if gp is not None and rev and last.get("revenue"):
        gp = gp * rev / last["revenue"]       # scale to last-12-months sales
    p_gp = (mcap / gp) if (mcap and gp and gp > 0) else None
    M.append(metric("price_to_gross_profit", "Market value ÷ gross profit", cat, p_gp,
                    band(p_gp, 4, 8, higher_is_better=False) if p_gp is not None else NA,
                    f"{p_gp:.1f}×" if p_gp is not None else "n/a",
                    "Ideal under 4× · OK ≤8× · Poor above (gross profit, not net profit, so low prices aren't held against it)"))

    res = {
        "module": "nick_sleep",
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "sic": inp.sic, "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(rows),
        "metrics": M, "flags": red_flags(inp, rows, roic),
        "revenue_growth": rev_g, "margin_change": change, "capital_turnover": turn, "roic": roic_med,
        "price_to_gross_profit": p_gp, "gross_margin": gm1,
        "manual_checklist": [{"question": q, "answer": None} for q in MANUAL_CHECKS],
        "notes": [], "warnings": [],
        "history": [{
            "fy": r["fy"], "revenue": r.get("revenue"), "gross_margin": margin(r.get("gross_profit"), r.get("revenue")),
            "operating_margin": margin(r.get("operating_income"), r.get("revenue")), "roic": roic[i],
            "invested_capital": invested_capital(r), "net_income": r.get("net_income"),
        } for i, r in enumerate(rows)],
    }
    finish(res)
    return res


def outside_model(res: dict) -> str | None:
    """Why the company can't be a scale-economies-shared business whatever its numbers, or None."""
    if res.get("sic") in DRUG_SIC:
        return "Drugmaker: patent-protected prices are the opposite of sharing savings through low prices."
    gm = res.get("gross_margin")
    if gm is not None and gm > MAX_GROSS_MARGIN:
        return (f"Premium pricing: gross margin is {pct(gm, 0)}, above {MAX_GROSS_MARGIN:.0%}. Sleep's model is low prices "
                "and high volume (Costco about 13%, Amazon under 50%).")
    return None


def finish(res: dict) -> None:
    M = res["metrics"]
    q = score(M, CATEGORY_WEIGHTS)
    price_ok = all(m["rating"] in (IDEAL, OK) for m in M if m["category"] == PRICE_CATEGORY)
    flags = res["flags"]
    outside = outside_model(res)
    short = res.get("years_of_data", 99) < BUY_MIN_YEARS
    res["warnings"] = [w for w in res["warnings"] if not w.startswith("Short record")]
    res["notes"] = [n for n in res["notes"] if not n.startswith(("Drugmaker", "Premium pricing"))]
    if outside:
        res["notes"].insert(0, outside)
    if short:
        res["warnings"].append(short_record_note(res["years_of_data"]))
    if outside:
        verdict = "Not a scale-economies business"
    elif q >= STRONG and not flags and price_ok and not short:
        verdict = "Scale economies shared"
    elif q >= STRONG and len(flags) <= 1 and not short:
        verdict = "Scale story, pricey"
    elif q >= EARLY and len(flags) <= 1 and (price_ok or short):
        verdict = "Early scale story"
    else:
        verdict = "Not a scale-economies business"
    res.update(quality_score=round(q, 1), price_ok=price_ok, verdict=verdict, verdict_rank=VERDICTS[verdict],
               short_record=short, outside_model=outside.split(":")[0] if outside else None)


def sort_key(row: dict):
    return (row.get("verdict_rank", 9), row.get("flag_count", 0), -row.get("quality_score", 0),
            row.get("price_to_gross_profit") or 99)


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "quality_score", "verdict", "verdict_rank",
            "revenue_growth", "margin_change", "capital_turnover", "roic", "price_to_gross_profit", "gross_margin", "price_ok",
            "short_record", "outside_model")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["flag_count"] = len(res.get("flags") or [])
    row["flags"] = [f.split(":")[0] for f in res.get("flags") or []]
    return row

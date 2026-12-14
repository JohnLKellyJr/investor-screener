"""Terry Smith module: "Buy good companies. Don't overpay. Do nothing."

Follows docs/modules/terry_smith.md. Every threshold is in this file. Terry Smith has run the
Fundsmith Equity Fund since 2010. His annual letters compare the fund's companies with the market
on the same few numbers every year (2024 letter, weighted averages; S&P 500 in brackets):
return on capital employed 32% (16%), gross margin 60% (45%), operating margin 27% (16%),
cash conversion 92% (85%), interest cover 24× (9×), free cash flow yield 3.2% (3.7%).

What it looks for:
- Good companies: high returns on capital, kept up through bad years, from businesses with
  pricing power (high gross margins) that turn their profits into cash, need little capital,
  borrow little, and keep growing.
- Better than their rivals: the screen compares each company's returns and margins with the
  other US-listed companies in the same industry, and checks whether it is the industry leader.
- Don't overpay: free cash flow yield, after counting stock pay as a cost, plus growth.
- Do nothing: hold for years. Sell only when the company stops being good (returns fading).

Industries Smith says he avoids (banks, insurers, real estate, utilities, airlines, autos,
chemicals, resources, construction and other cyclicals) are left out or marked "Outside his circle".
"""
from __future__ import annotations

from dataclasses import dataclass

from .buffett import IDEAL, NA, OK, POINTS, POOR, _clean, band, cagr, median, metric, money, pct, smoothed_cagr
from .lynch import big_drops, is_cyclical_industry
from .young_buffett import is_financial_sic

MIN_YEARS = 6                 # five full years of growth and cash flow
FUNDSMITH_GRADE = 80          # quality score (out of 100) for "good company"
NEARLY = 65
GROWTH_CAP = 0.12             # growth used in the implied return is capped here
FCF_YIELD_OK = 0.02
IMPLIED_OK = 0.08

BUY_MIN_YEARS = 8             # a buy needs a record through good and bad years


def short_record_note(years: int) -> str:
    return (f"Short record: only {years} years of SEC data. A buy needs {BUY_MIN_YEARS}+ years, so the company has "
            "been tested by at least one bad stretch; until then it is capped one level below a buy.")

CATEGORY_WEIGHTS = {"Returns": 25, "Moat and margins": 20, "Better than rivals": 15, "Cash": 15,
                    "Growth": 15, "Balance sheet": 10}
PRICE_CATEGORY = "Don't overpay"

VERDICTS = {
    "Good company, fair price": 1,
    "Good company, pricey": 2,
    "Nearly Fundsmith quality": 3,
    "Outside his circle": 4,
    "Not Fundsmith quality": 5,
}
SHORT = {"Good company, fair price": "Smith buy", "Good company, pricey": "Pricey",
         "Nearly Fundsmith quality": "Nearly"}

# Industries Smith avoids beyond the excluded financials, REITs and utilities: cyclicals
# (Lynch's list: oil, metals, chemicals, autos, airlines, building materials and so on),
# construction and housing, and mining, oil and gas (SIC 1000–1799). Semiconductors are kept: the numbers
# (returns through the cycle, margin stability) judge them.
CONSTRUCTION_SIC = [(1000, 1499), (1500, 1799), (2451, 2452)]

PEER_MIN = 6                  # a peer group needs at least this many companies with values

MANUAL_CHECKS = [
    "What stops a rival from taking its customers: a brand, a network, a patent, switching costs or a low-cost position? Will that still hold in 10 years?",
    "Is the industry growing? Smith wants companies that can reinvest at high returns, not just defend a shrinking market.",
    "Does it sell many small, everyday items to many customers (low-ticket, repeat purchases)? Smith prefers those to big, one-off sales.",
    "Is it at risk from technology change or from a single customer, supplier or government decision?",
    "Is management paying itself in stock or chasing growth with big acquisitions? Smith counts stock pay as a cost.",
    "Could I hold it for 10 years without trading? \"Do nothing\" is the hardest part of the method.",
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
    treasury_10y: float | None = None


def eligibility(rows, kind, sic=0) -> str | None:
    """None when the company can be scored. Banks, insurers, lenders, funds, REITs, utilities and
    SPACs are left out: Smith doesn't own them, and return on capital doesn't describe them."""
    if kind in ("bank", "insurer", "reit", "utility", "spac") or is_financial_sic(sic):
        return "excluded_type"
    if len(rows or []) < MIN_YEARS:
        return "too_short"
    return None


def outside_circle(sic) -> str | None:
    """Why Smith would pass on this industry whatever the numbers, or None."""
    if sic is None:
        return None
    s = int(sic)
    if any(lo <= s <= hi for lo, hi in CONSTRUCTION_SIC):
        return "Mining, oil, construction and housing"
    if is_cyclical_industry(s) and s != 3674:
        return "Cyclical industry"
    return None


# ---------------------------------------------------------------------------
# per-year building blocks

def capital_employed(r) -> float | None:
    if r.get("equity") is None:
        return None
    return r["equity"] + (r.get("total_debt") or 0) - (r.get("cash") or 0)


def roce_by_year(rows) -> list[float | None]:
    """Pre-tax operating profit ÷ average capital employed (equity + debt − cash), as in Fundsmith's
    letters. Goodwill stays in, so paying up for acquisitions counts against the return. Capped
    at 100%; a company with negative capital and a profit (big buybacks) shows 100%."""
    out, prev = [], None
    for r in rows:
        ce = capital_employed(r)
        avg = (ce + prev) / 2 if (ce is not None and prev is not None) else ce
        prev = ce
        oi = r.get("operating_income")
        if oi is None or avg is None:
            out.append(None)
        elif avg <= 0:
            out.append(1.0 if oi > 0 else None)
        else:
            out.append(max(min(oi / avg, 1.0), -1.0))
    return out


def margin(num, den) -> float | None:
    return num / den if (num is not None and den and den > 0) else None


def fcf_after_stock_pay(src: dict | None) -> float | None:
    if not src or src.get("operating_cash_flow") is None:
        return None
    return src["operating_cash_flow"] - (src.get("capex") or 0) - (src.get("sbc") or 0)


def score(metrics, categories=CATEGORY_WEIGHTS) -> float:
    by_cat: dict[str, list[float]] = {}
    for m in metrics:
        if m["rating"] in POINTS and m["category"] in categories:
            by_cat.setdefault(m["category"], []).append(POINTS[m["rating"]])
    total_w = sum(categories[c] for c in by_cat)
    if not total_w:
        return 0.0
    return sum(categories[c] * (sum(p) / len(p)) for c, p in by_cat.items()) / total_w * 100


def red_flags(inp: Inputs, rows, roce, op_margins) -> list[str]:
    flags = []
    ttm = inp.ttm or {}
    ni = ttm.get("net_income", rows[-1].get("net_income"))
    if ni is not None and ni <= 0:
        flags.append(f"Losing money: net income over the last 12 months was {money(ni)}.")
    med, recent = median(roce[-10:]), _clean(roce[-2:])
    if med and med > 0 and recent and sum(recent) / len(recent) < 0.75 * med:
        flags.append(f"Returns fading: return on capital averaged {pct(sum(recent) / len(recent), 0)} in the last 2 years "
                     f"against a median of {pct(med, 0)}. Smith sells when a company stops being good.")
    om_med = median(op_margins[-10:])
    om_ttm = margin(ttm.get("operating_income"), ttm.get("revenue"))
    if om_med and om_med > 0 and om_ttm is not None and om_ttm < 0.7 * om_med:
        flags.append(f"Margins squeezed: operating margin over the last 12 months is {pct(om_ttm, 0)}, "
                     f"against a median of {pct(om_med, 0)}.")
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


# ---------------------------------------------------------------------------

def evaluate(inp: Inputs) -> dict:
    rows = inp.rows[-10:]
    last = rows[-1]
    six = rows[-6:]
    five = rows[-5:]
    ttm = inp.ttm or {}
    mcap = inp.market_cap
    roce = roce_by_year(rows)
    op_margins = [margin(r.get("operating_income"), r.get("revenue")) for r in rows]
    M = []

    cat = "Returns"
    roce_med = median(roce)
    M.append(metric("roce", f"Return on capital employed ({len(rows)}-year median)", cat, roce_med, band(roce_med, 0.25, 0.15),
                    pct(roce_med, 0), "Ideal ≥25% · OK ≥15% · Poor below (Fundsmith's companies 32%, S&P 500 16%)"))
    vals = _clean(roce)
    above = sum(1 for x in vals if x >= 0.15)
    share = above / len(vals) if vals else None
    M.append(metric("roce_years", "Years with return on capital of 15%+", cat, share,
                    NA if share is None else IDEAL if share >= 1 else OK if share >= 0.8 else POOR,
                    None if share is None else f"{above} of {len(vals)}",
                    "Ideal every year · OK 80% of years · Poor fewer (good companies stay good in bad years)"))
    recent = _clean(roce[-3:])
    recent_avg = sum(recent) / len(recent) if recent else None
    hold = (recent_avg / roce_med) if (recent_avg is not None and roce_med and roce_med > 0) else None
    M.append(metric("roce_holding", "Returns holding up (last 3 years vs median)", cat, hold,
                    NA if hold is None else IDEAL if hold >= 0.95 else OK if hold >= 0.8 else POOR,
                    None if recent_avg is None else f"{pct(recent_avg, 0)} recently",
                    "Ideal at or above the median · OK within 20% · Poor lower"))

    cat = "Moat and margins"
    gm = margin(last.get("gross_profit"), last.get("revenue"))
    M.append(metric("gross_margin", "Gross margin", cat, gm, band(gm, 0.60, 0.40), pct(gm, 0),
                    "Ideal ≥60% · OK ≥40% · Poor below (pricing power; Fundsmith 60%, S&P 500 45%); n/a when not reported"))
    om = margin(ttm.get("operating_income"), ttm.get("revenue")) if ttm.get("revenue") else op_margins[-1]
    M.append(metric("operating_margin", "Operating margin (last 12 months)", cat, om, band(om, 0.25, 0.15), pct(om, 0),
                    "Ideal ≥25% · OK ≥15% · Poor below (Fundsmith 27%, S&P 500 16%)"))
    oms = _clean(op_margins)
    om_med = median(oms)
    steady = (min(oms) / om_med) if (oms and om_med and om_med > 0) else None
    M.append(metric("margin_stability", "Steady margins (worst year ÷ median)", cat, steady,
                    NA if steady is None else band(steady, 0.7, 0.5),
                    None if steady is None else f"Worst {pct(min(oms), 0)} vs median {pct(om_med, 0)}",
                    "Ideal ≥0.7 · OK ≥0.5 · Poor below (a moat keeps margins up in a downturn)"))

    cat = "Cash"
    fcf5 = [r.get("free_cash_flow") for r in five]
    ni5 = [r.get("net_income") for r in five]
    conv = None
    if len(_clean(fcf5)) == len(five) and len(_clean(ni5)) == len(five) and sum(ni5) > 0:
        conv = sum(fcf5) / sum(ni5)
    M.append(metric("cash_conversion", "Cash conversion (free cash flow ÷ net income, 5 years)", cat, conv,
                    band(conv, 0.95, 0.80) if conv is not None else NA, pct(conv, 0),
                    "Ideal ≥95% · OK ≥80% · Poor below (are the profits real cash? Fundsmith 92%, S&P 500 85%)"))
    cap = [margin(r.get("capex"), r.get("revenue")) for r in five]
    cap_int = median(cap)
    M.append(metric("capex_intensity", "Capital spending ÷ sales (5-year median)", cat, cap_int,
                    band(cap_int, 0.05, 0.10, higher_is_better=False) if cap_int is not None else NA, pct(cap_int, 1),
                    "Ideal under 5% · OK ≤10% · Poor above (growth that needs little capital)"))

    cat = "Growth"
    rev_g = cagr(six[0].get("revenue"), six[-1].get("revenue"), len(six) - 1)
    M.append(metric("revenue_growth", "Revenue growth (5 years, per year)", cat, rev_g,
                    band(rev_g, 0.08, 0.04) if rev_g is not None else POOR, pct(rev_g, 1),
                    "Ideal ≥8% · OK ≥4% · Poor below (a growing market to reinvest in)"))
    fcfps = [margin(r.get("free_cash_flow"), r.get("shares_diluted")) for r in six]
    fcf_g = smoothed_cagr(fcfps) if all(x is not None for x in fcfps) else None
    M.append(metric("fcf_growth", "Free cash flow per share growth (5 years, per year)", cat, fcf_g,
                    band(fcf_g, 0.10, 0.05) if fcf_g is not None else POOR,
                    pct(fcf_g, 1) if fcf_g is not None else "No steady cash flow",
                    "Ideal ≥10% · OK ≥5% · Poor below (Fundsmith's companies grew it 11% in 2024)"))

    cat = "Balance sheet"
    oi = ttm.get("operating_income", last.get("operating_income"))
    interest = last.get("interest_expense")
    if not interest or interest <= 0:
        cover, cover_r, cover_d = None, IDEAL, "No interest expense"
    elif oi is not None:
        cover = oi / interest
        cover_r, cover_d = band(cover, 15, 8), f"{cover:.0f}×"
    else:
        cover, cover_r, cover_d = None, NA, None
    M.append(metric("interest_cover", "Interest cover (operating profit ÷ interest)", cat, cover, cover_r, cover_d,
                    "Ideal ≥15× · OK ≥8× · Poor below (Fundsmith 24×, S&P 500 9×)"))
    net_debt = (last.get("total_debt") or 0) - (last.get("cash") or 0) - (last.get("short_investments") or 0)
    if net_debt <= 0:
        nd_val, nd_rating, nd_disp = 0.0, IDEAL, "More cash than debt"
    elif oi and oi > 0:
        nd_val = net_debt / oi
        nd_rating, nd_disp = band(nd_val, 1.5, 3.0, higher_is_better=False), f"{nd_val:.1f}× operating profit"
    else:
        nd_val, nd_rating, nd_disp = None, POOR, f"Net debt {money(net_debt)}, no operating profit"
    M.append(metric("net_debt", "Net debt ÷ operating profit", cat, nd_val, nd_rating, nd_disp,
                    "Ideal under 1.5× · OK ≤3× · Poor above (Smith avoids companies that need debt to make a return)"))

    cat = PRICE_CATEGORY
    src = ttm if ttm.get("operating_cash_flow") is not None else last
    fcf_now = fcf_after_stock_pay(src)
    fy = (fcf_now / mcap) if (fcf_now is not None and mcap) else None
    t = inp.treasury_10y
    M.append(metric("fcf_yield", "Free cash flow yield (after stock pay)", cat, fy,
                    band(fy, 0.04, FCF_YIELD_OK) if fy is not None else NA, pct(fy, 1),
                    "Ideal ≥4% · OK ≥2% · Poor below (cash flow − capital spending − stock pay, ÷ market cap; "
                    "Fundsmith's portfolio 3.2%)",
                    None if (fy is None or t is None) else f"10-year Treasury yield is {pct(t, 1)}."))
    g_used = min([g for g in (rev_g, fcf_g) if g is not None], default=None)
    g_used = None if g_used is None else max(0.0, min(g_used, GROWTH_CAP))
    implied = (fy + g_used) if (fy is not None and g_used is not None) else None
    M.append(metric("implied_return", "Implied return (FCF yield + growth)", cat, implied,
                    band(implied, 0.11, IMPLIED_OK) if implied is not None else NA, pct(implied, 1),
                    f"Ideal ≥11% · OK ≥8% · Poor below (yield plus the lower of sales and FCF growth, capped at {GROWTH_CAP:.0%})"))

    res = {
        "module": "terry_smith",
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "sic": inp.sic, "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(rows),
        "metrics": M,
        "flags": red_flags(inp, rows, roce, op_margins), "outside_circle": outside_circle(inp.sic),
        "roce": roce_med, "gross_margin": gm, "operating_margin": om, "cash_conversion": conv,
        "revenue_growth": rev_g, "fcf_growth": fcf_g, "fcf_yield": fy, "implied_return": implied, "growth_used": g_used,
        "interest_cover": cover, "revenue": ttm.get("revenue", last.get("revenue")),
        "manual_checklist": [{"question": q, "answer": None} for q in MANUAL_CHECKS],
        "notes": [], "warnings": [],
        "history": [{
            "fy": r["fy"], "revenue": r.get("revenue"), "gross_margin": margin(r.get("gross_profit"), r.get("revenue")),
            "operating_margin": op_margins[i], "roce": roce[i], "free_cash_flow": r.get("free_cash_flow"),
            "net_income": r.get("net_income"), "sbc": r.get("sbc"),
        } for i, r in enumerate(rows)],
    }
    finish(res)
    return res


def finish(res: dict) -> None:
    """Score and verdict from the metrics. Run again after peer metrics are added."""
    M = res["metrics"]
    q = score(M)
    price_ok = all(m["rating"] in (IDEAL, OK) for m in M if m["category"] == PRICE_CATEGORY)
    flags = res["flags"]
    if res.get("outside_circle"):
        verdict = "Outside his circle"
    elif q >= FUNDSMITH_GRADE and not flags and price_ok:
        verdict = "Good company, fair price"
    elif q >= FUNDSMITH_GRADE and len(flags) <= 1:
        verdict = "Good company, pricey"
    elif q >= NEARLY and len(flags) <= 1 and price_ok:
        verdict = "Nearly Fundsmith quality"
    else:
        verdict = "Not Fundsmith quality"
    short = res.get("years_of_data", 99) < BUY_MIN_YEARS
    if short and VERDICTS[verdict] <= 2:
        verdict = "Nearly Fundsmith quality"
    res["short_record"] = short
    res["warnings"] = [w for w in res["warnings"] if not w.startswith("Short record")]
    if short:
        res["warnings"].append(short_record_note(res["years_of_data"]))
    res["quality_score"] = round(q, 1)
    res["price_ok"] = price_ok
    res["verdict"] = verdict
    res["verdict_rank"] = VERDICTS[verdict]
    res["notes"] = [n for n in res["notes"] if not n.startswith("Outside his circle")]
    if res.get("outside_circle"):
        res["notes"].insert(0, f"Outside his circle: {res['outside_circle'].lower()} is an industry Smith avoids, "
                               "so it is kept off the top lists whatever it scores.")


# ---------------------------------------------------------------------------
# Better than rivals: compare with the other scored companies in the same industry.

def _peer_key(sic, digits: int):
    if sic is None:
        return None
    return int(sic) // (10 ** (4 - digits))


def _groups(results: list[dict], field: str, digits_options=(3, 2)) -> dict[int, tuple[int, dict]]:
    """For each result index, the narrowest SIC group with at least PEER_MIN values of `field`."""
    out = {}
    for digits in digits_options:
        buckets: dict = {}
        for i, r in enumerate(results):
            k = _peer_key(r.get("sic"), digits)
            if k is not None and r.get(field) is not None:
                buckets.setdefault(k, []).append(i)
        for k, idxs in buckets.items():
            if len(idxs) < PEER_MIN:
                continue
            for i in idxs:
                out.setdefault(i, (digits, idxs))
    return out


def _percentile(value, others) -> float:
    """Share of peers (not counting itself) this value beats or ties."""
    if not others:
        return 1.0
    return sum(1 for x in others if value >= x) / len(others)


def apply_peers(results: list[dict]) -> None:
    """Add 'Better than rivals' metrics to every result, then rescore. Peers are the other US-listed
    companies scored by this module in the same SIC industry (3-digit, or 2-digit when fewer than
    6), so foreign rivals and private companies are not counted."""
    rule_pct = "Ideal top 20% · OK top half · Poor lower half (vs US-listed companies in the same industry)"
    for field, key, label in (("roce", "roce_vs_peers", "Return on capital vs industry"),
                              ("operating_margin", "margin_vs_peers", "Operating margin vs industry")):
        groups = _groups(results, field)
        for i, r in enumerate(results):
            r["metrics"] = [m for m in r["metrics"] if m["key"] != key]
            g = groups.get(i)
            if g is None or r.get(field) is None:
                r["metrics"].append(metric(key, label, "Better than rivals", None, NA, "Too few peers",
                                           rule_pct, f"Fewer than {PEER_MIN} scored companies in its industry"))
                continue
            digits, idxs = g
            others = [results[j][field] for j in idxs if j != i]
            p = _percentile(r[field], others)
            med = median(others)
            rating = IDEAL if p >= 0.8 else OK if p >= 0.5 else POOR
            r["metrics"].append(metric(key, label, "Better than rivals", p, rating,
                                       f"Beats {p:.0%} of {len(others)} · industry median {pct(med, 0)}", rule_pct,
                                       f"Industry: SIC {_peer_key(r['sic'], digits)}{'x' * (4 - digits)}"))
            r.setdefault("peers", {})[field] = {"percentile": p, "median": med, "count": len(others), "sic_prefix": digits}
    # Industry leader: largest sales among peers with the same 4-digit SIC (3-digit when too few).
    for i, r in enumerate(results):
        r["metrics"] = [m for m in r["metrics"] if m["key"] != "industry_leader"]
        rule = "Ideal #1 by sales or 30%+ of peer sales · OK top 3 or 10%+ · Poor otherwise (US-listed peers only)"
        idxs = None
        for digits in (4, 3):
            k = _peer_key(r.get("sic"), digits)
            cand = [j for j, x in enumerate(results) if k is not None and _peer_key(x.get("sic"), digits) == k and x.get("revenue")]
            if len(cand) >= 3:
                idxs = cand
                break
        if not idxs or not r.get("revenue"):
            r["metrics"].append(metric("industry_leader", "Industry position (sales rank)", "Better than rivals", None, NA,
                                       "Too few peers", rule))
            continue
        revs = sorted((results[j]["revenue"] for j in idxs), reverse=True)
        rank = revs.index(r["revenue"]) + 1
        share = r["revenue"] / sum(revs)
        rating = IDEAL if (rank == 1 or share >= 0.30) else OK if (rank <= 3 or share >= 0.10) else POOR
        r["metrics"].append(metric("industry_leader", "Industry position (sales rank)", "Better than rivals", share, rating,
                                   f"#{rank} of {len(revs)} · {pct(share, 0)} of their sales", rule))
        r["industry_rank"] = rank
    for r in results:
        finish(r)


def sort_key(row: dict):
    """Best verdict first; within a verdict, fewest red flags, highest quality, then best implied return."""
    return (row.get("verdict_rank", 9), row.get("flag_count", 0), -row.get("quality_score", 0),
            -(row.get("implied_return") or -1))


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "quality_score", "verdict", "verdict_rank",
            "roce", "gross_margin", "operating_margin", "cash_conversion", "revenue_growth", "fcf_yield", "implied_return",
            "outside_circle", "price_ok", "industry_rank", "short_record")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["flag_count"] = len(res.get("flags") or [])
    row["flags"] = [f.split(":")[0] for f in res.get("flags") or []]
    return row

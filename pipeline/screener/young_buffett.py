"""Young Buffett module: the partnership-years playbook (1956–69), when Buffett ran small sums
and earned about 30% a year buying cheap, overlooked stocks with Benjamin Graham's tests.

Follows docs/modules/young_buffett.md. Every threshold is in this file. Inputs are the same
annual table, last-12-months figures, price and market cap the other modules use, but the
universe goes down to a $50M market cap, because small and ignored companies were the point.

What it looks for, in Buffett's and Graham's words:
- "Net-nets": a price below two-thirds of net current asset value (current assets minus all
  liabilities), Graham's margin of safety. Bought as a basket, because some are traps.
- "Generals": cheap on earnings and book value, with a sound balance sheet.
- Small companies: "it's a huge structural advantage not to have a lot of money" (1999).

It does not ask whether the business is wonderful (that is the classic Buffett module). It
asks whether the stock is cheap enough that a mediocre business still pays, and flags the
usual value traps clearly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .buffett import IDEAL, NA, OK, POINTS, POOR, _clean, band, cagr, metric, money, pct

MIN_YEARS = 5
NET_NET = 0.67              # price ÷ NCAV at or below this is a Graham net-net
BARGAIN_SCORE = 75
CHEAP_SCORE = 60
WATCH_SCORE = 50
SMALL_CAP = 1_000_000_000
MID_CAP = 3_000_000_000

CATEGORY_WEIGHTS = {"Cheapness": 50, "Safety": 30, "Small and overlooked": 20}

VERDICTS = {
    "Net-net bargain": 1,
    "Graham bargain": 2,
    "Cheap, check the traps": 3,
    "Cheap enough to watch": 4,
    "Likely value trap": 5,
    "Not a bargain": 6,
}
CHEAP_PE = 15             # above this P/E a stock is not cheap on earnings, whatever its book value
CHEAP_PTB_NO_EARNINGS = 0.8  # with no earnings, cheap only if well below tangible book

MANUAL_CHECKS = [
    "Why is it this cheap? Is there a catalyst (buyback, sale, activist, liquidation) that would close the gap?",
    "Are the current assets real: is inventory sellable and are receivables collectable at book value?",
    "Is management burning the cash, or using it to buy back stock cheaply?",
    "Are there off-balance-sheet debts (leases, pensions, lawsuits) not in the liabilities?",
    "Can I buy enough shares? Check daily trading volume before sizing a position.",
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
    exchange: str = ""
    sector: str = ""
    restatements: list | None = None
    sic: int | None = None


def is_financial_sic(sic) -> bool:
    """Lenders, brokers, funds and BDCs: SIC 6000–6231 and 6700–6799, or no SIC code at all
    (business development companies and closed-end funds usually have none)."""
    if sic is None:
        return True
    return 6000 <= sic <= 6231 or 6700 <= sic <= 6799


def eligibility(rows, kind, sic=0) -> str | None:
    """None when the company can be scored, otherwise the reason it can't. Banks, insurers,
    lenders, funds and other financials are left out: their balance sheets have no current
    assets in Graham's sense."""
    if kind in ("bank", "insurer", "reit", "utility", "spac") or is_financial_sic(sic):
        return "excluded_type"
    if len(rows or []) < MIN_YEARS:
        return "too_short"
    return None


# ---------------------------------------------------------------------------
# building blocks

def ncav(r) -> float | None:
    """Net current asset value: current assets minus ALL liabilities (Graham)."""
    ca, tl = r.get("current_assets"), r.get("total_liabilities")
    if ca is None or tl is None:
        return None
    return ca - tl


ASSET_MANAGER_SIC = {6282}   # investment advice: fund managers


def tangible_book(r, sic=None) -> float | None:
    if r.get("equity") is None:
        return None
    tb = r["equity"] - (r.get("goodwill") or 0) - (r.get("intangibles") or 0)
    if sic in ASSET_MANAGER_SIC and r.get("total_assets") is not None and r.get("current_assets") is not None:
        # A fund manager's long-term assets are mostly purchased fund contracts and goodwill, which some
        # tag in ways the SEC data misses; they can vanish when clients leave, so count only current assets.
        tb = min(tb, r["equity"] - (r["total_assets"] - r["current_assets"]))
    return tb


def normal_earnings(rows, ttm) -> float | None:
    """The lower of the 3-year average and the last 12 months: Graham priced on average earnings,
    and a recent slump should count."""
    ni3 = _clean([r.get("net_income") for r in rows[-3:]])
    avg = sum(ni3) / len(ni3) if ni3 else None
    if ttm and ttm.get("net_income") is not None:
        return ttm["net_income"] if avg is None else min(avg, ttm["net_income"])
    return avg


def graham_value(earnings, tbook) -> float | None:
    """Graham number for the whole company: sqrt(22.5 × earnings × tangible book), i.e. the
    most a defensive investor should pay (P/E 15 × P/B 1.5)."""
    if not earnings or not tbook or earnings <= 0 or tbook <= 0:
        return None
    return math.sqrt(22.5 * earnings * tbook)


def trap_flags(inp: Inputs, rows) -> list[str]:
    """Plain-language value-trap warnings. Each one is a reason a cheap stock may stay cheap."""
    flags = []
    revs = [r.get("revenue") for r in rows[-4:]]
    if len(_clean(revs)) == 4 and revs[0] > 0 and revs[-1] is not None:
        g = cagr(revs[0], revs[-1], 3)
        if g is not None and g < -0.05:
            flags.append(f"Shrinking sales: revenue fell {pct(-g, 0)} a year over 3 years.")
    ni_now = (inp.ttm or {}).get("net_income")
    if ni_now is None and rows:
        ni_now = rows[-1].get("net_income")
    if ni_now is not None and ni_now <= 0:
        flags.append(f"Losing money: net income over the last 12 months was {money(ni_now)}.")
        nc_now = ncav(rows[-1]) if rows else None
        if nc_now and nc_now > 0 and -ni_now > 0.2 * nc_now:
            # Graham's margin of safety is the net current assets; a big loss spends it.
            flags.append(f"Eating its assets: a year of losses at this rate would use up {pct(-ni_now / nc_now, 0)} "
                         "of its net current assets.")
    ni_then = rows[-4].get("net_income") if len(rows) >= 4 else None
    ni_recent = [x for x in (rows[-1].get("net_income") if rows else None, (inp.ttm or {}).get("net_income")) if x is not None]
    if ni_then and ni_then > 0 and ni_recent and 0 < min(ni_recent) < 0.5 * ni_then:
        flags.append(f"Earnings collapsing: net income fell from {money(ni_then)} three years ago to {money(min(ni_recent))}.")
    fcf = [r.get("free_cash_flow") for r in rows[-3:]]
    if sum(1 for x in fcf if x is not None and x < 0) >= 2:
        flags.append("Burning cash: free cash flow was negative in 2 of the last 3 years.")
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    if len(_clean(sh)) >= 2 and sh[0] and sh[-1] and sh[-1] > sh[0] * 1.10:
        flags.append(f"Diluting shareholders: share count up {pct(sh[-1] / sh[0] - 1, 0)} in 3 years.")
    nc = [ncav(r) for r in rows[-4:]]
    if nc[0] and nc[-1] is not None and nc[0] > 0 and nc[-1] < 0.75 * nc[0]:
        flags.append(f"Net current assets shrinking: down {pct(1 - nc[-1] / nc[0], 0)} in 3 years.")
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
    rows = inp.rows
    ten = rows[-10:]
    last = ten[-1]
    mcap = inp.market_cap
    M = []

    cat = "Cheapness"
    nc = ncav(last)
    p_ncav = (mcap / nc) if (mcap and nc and nc > 0) else None
    M.append(metric("price_to_ncav", "Price ÷ net current assets", cat, p_ncav,
                    band(p_ncav, NET_NET, 1.0, higher_is_better=False) if p_ncav is not None else POOR,
                    f"{p_ncav:.2f}×" if p_ncav is not None else ("Net current assets negative" if nc is not None else None),
                    "Ideal ≤0.67× (Graham net-net) · OK ≤1.0× · Poor above",
                    None if nc is None else f"Net current asset value {money(nc)} (current assets minus all liabilities)"))
    earn = normal_earnings(rows, inp.ttm)
    pe = (mcap / earn) if (mcap and earn and earn > 0) else None
    M.append(metric("pe", "P/E on normal earnings", cat, pe,
                    band(pe, 8, 12, higher_is_better=False) if pe is not None else POOR,
                    f"{pe:.1f}" if pe is not None else "No earnings",
                    "Ideal ≤8 · OK ≤12 · Poor above (earnings: lower of 3-year average and last 12 months)"))
    tb = tangible_book(last, inp.sic)
    p_tb = (mcap / tb) if (mcap and tb and tb > 0) else None
    M.append(metric("price_to_tangible_book", "Price ÷ tangible book", cat, p_tb,
                    band(p_tb, 1.0, 1.5, higher_is_better=False) if p_tb is not None else POOR,
                    f"{p_tb:.2f}×" if p_tb is not None else "Tangible book negative",
                    "Ideal ≤1.0× · OK ≤1.5× · Poor above"))

    cat = "Safety"
    cr = (last["current_assets"] / last["current_liabilities"]) if (last.get("current_assets") is not None and last.get("current_liabilities")) else None
    M.append(metric("current_ratio", "Current ratio", cat, cr, band(cr, 2.0, 1.5), f"{cr:.2f}" if cr is not None else None,
                    "Ideal ≥2.0 (Graham) · OK ≥1.5 · Poor below"))
    wc = (last["current_assets"] - last["current_liabilities"]) if (last.get("current_assets") is not None and last.get("current_liabilities") is not None) else None
    ltd = last.get("long_term_debt") or 0
    if ltd <= 0:
        d_val, d_rating, d_disp = 0.0, IDEAL, "No long-term debt"
    elif wc and wc > 0:
        d_val = ltd / wc
        d_rating, d_disp = band(d_val, 0.5, 1.0, higher_is_better=False), f"{d_val:.2f}×"
    else:
        d_val, d_rating, d_disp = None, POOR, f"Debt {money(ltd)}, working capital not positive"
    M.append(metric("debt_vs_working_capital", "Long-term debt ÷ working capital", cat, d_val, d_rating, d_disp,
                    "Ideal ≤0.5× · OK ≤1.0× (Graham: debt no more than working capital) · Poor above"))
    ni5 = [r.get("net_income") for r in ten[-5:]]
    pos = sum(1 for x in ni5 if x is not None and x > 0)
    M.append(metric("earnings_record", "Profitable years (last 5)", cat, pos,
                    IDEAL if pos == 5 else OK if pos == 4 else POOR, f"{pos} of {len(ni5)}",
                    "Ideal 5 of 5 · OK 4 of 5 · Poor 3 or fewer"))

    cat = "Small and overlooked"
    M.append(metric("size", "Market cap", cat, mcap,
                    NA if mcap is None else IDEAL if mcap <= SMALL_CAP else OK if mcap <= MID_CAP else POOR,
                    money(mcap), "Ideal ≤$1B · OK ≤$3B · Poor above (big funds can't buy the small ones)"))

    s = score(M)
    flags = trap_flags(inp, ten)
    net_net = p_ncav is not None and p_ncav <= NET_NET
    pe_ok = pe is not None and pe <= 12
    cheap = net_net or (pe is not None and pe <= CHEAP_PE) or (pe is None and p_tb is not None and p_tb <= CHEAP_PTB_NO_EARNINGS)
    if net_net and len(flags) <= 1:
        verdict = "Net-net bargain"
    elif s >= BARGAIN_SCORE and not flags and pe_ok:
        verdict = "Graham bargain"
    elif cheap and len(flags) >= 2:
        # e.g. a cash-rich biotech that loses money and burns cash: cheap on paper, cash shrinking
        verdict = "Likely value trap"
    elif cheap and s >= CHEAP_SCORE and flags:
        verdict = "Cheap, check the traps"
    elif cheap and s >= WATCH_SCORE:
        verdict = "Cheap enough to watch"
    else:
        verdict = "Not a bargain"

    gv = graham_value(earn, tb)
    notes = []
    if last.get("total_liabilities") is None:
        notes.append("Total liabilities not reported, so net current asset value can't be worked out.")
    return {
        "module": "young_buffett",
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(ten),
        "metrics": M, "score": round(s, 1), "verdict": verdict, "verdict_rank": VERDICTS[verdict],
        "flags": flags, "net_net": net_net,
        "ncav": nc, "price_to_ncav": p_ncav, "pe": pe, "normal_earnings": earn,
        "tangible_book": tb, "price_to_tangible_book": p_tb, "current_ratio": cr,
        "graham_value": gv, "upside": (gv / mcap - 1) if (gv and mcap) else None,
        "ncav_upside": (nc / mcap - 1) if (nc and nc > 0 and mcap) else None,
        "manual_checklist": [{"question": q, "answer": None} for q in MANUAL_CHECKS],
        "notes": notes, "warnings": [],
        "history": [{
            "fy": r["fy"], "revenue": r.get("revenue"), "net_income": r.get("net_income"),
            "free_cash_flow": r.get("free_cash_flow"), "ncav": ncav(r), "tangible_book": tangible_book(r),
            "shares": r.get("shares_diluted"),
        } for r in ten],
    }


def sort_key(row: dict):
    """Best verdict first; within a verdict, fewest trap flags, then highest score, then cheapest
    against net current assets."""
    p = row.get("price_to_ncav")
    return (row.get("verdict_rank", 9), row.get("flag_count", 0), -row.get("score", 0), p if p is not None else 99)


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "score", "verdict", "verdict_rank",
            "net_net", "price_to_ncav", "pe", "price_to_tangible_book", "current_ratio", "graham_value", "upside")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["flag_count"] = len(res.get("flags") or [])
    row["flags"] = [f.split(":")[0] for f in res.get("flags") or []]
    row["share_count_changed"] = any(w.startswith("Share count changed") for w in res.get("warnings", []))
    return row

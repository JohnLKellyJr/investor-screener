"""Peter Lynch module: sort each stock into one of his six categories, run the checks he used
for that kind of stock, and price it with the PEG ratio (P/E ÷ growth rate).

Follows docs/modules/lynch.md. Every threshold is in this file. Inputs are the same annual
table, last-12-months figures, price and market cap the Buffett module uses.

Sources: *One Up on Wall Street* (1989) and *Beating the Street* (1993).
"""
from __future__ import annotations

from dataclasses import dataclass

from .sectors import sector_group
from .buffett import IDEAL, NA, OK, POINTS, POOR, _clean, band, cagr, median, median_pe, metric, money, pct, smoothed_cagr

SLOW, STALWART, FAST, CYCLICAL, TURNAROUND, ASSET = (
    "Slow grower", "Stalwart", "Fast grower", "Cyclical", "Turnaround", "Asset play")
CATEGORIES = [FAST, STALWART, SLOW, CYCLICAL, TURNAROUND, ASSET]

CATEGORY_BLURB = {
    SLOW: "Big, mature company growing earnings under 5% a year. Owned mainly for the dividend.",
    STALWART: "Large, steady company growing earnings 5–15% a year. Lynch bought these for 30–50% gains and sold when the P/E ran ahead of growth.",
    FAST: "Earnings growing 15% a year or more. Lynch's favourite kind of stock, as long as the balance sheet is clean and growth is not too fast to last.",
    CYCLICAL: "Profits rise and fall with the economy (autos, airlines, steel, chemicals, energy, mining). A low P/E can mean earnings are at a peak, so timing matters.",
    TURNAROUND: "Lost money in the last three years and is profitable again. Lynch asked whether it can survive its debts and what earnings look like when it recovers.",
    ASSET: "The company owns something worth more than the share price, here cash or tangible assets. Lynch asked whether the market had missed it.",
}

STRONG, MIXED, WEAK = "Strong", "Mixed", "Weak"
UNDER, FAIRLY, OVER = "Undervalued", "Fairly priced", "Overpriced"

# (story, price) -> (verdict, rank); lower rank sorts first
MATRIX = {
    (STRONG, UNDER): ("Lynch buy candidate", 1),
    (STRONG, FAIRLY): ("Good stock, fair price", 2),
    (MIXED, UNDER): ("Cheap, check the story", 3),
    (STRONG, OVER): ("Watchlist", 4),
    (MIXED, FAIRLY): ("Pass", 5),
    (WEAK, UNDER): ("Value trap risk", 6),
    (MIXED, OVER): ("Avoid", 7),
    (WEAK, FAIRLY): ("Avoid", 7),
    (WEAK, OVER): ("Avoid", 7),
}

STRONG_SCORE = 80
MIXED_SCORE = 55
UNDER_PEG = 0.75          # PEG below this is Undervalued (Lynch: half the growth rate is very positive)
FAIR_PEG = 1.5
# Financial companies (banks, insurers, lenders, asset managers) run on borrowed money and the credit
# cycle, so the market always prices them at a lower P/E: in our data the median financial P/E is about
# half the rest of the market's, and over the long run it is about two-thirds. Judged on the plain PEG
# they look like bargains all the time and crowd out everything else, so their PEG bands and fair P/E
# are scaled by this factor: Undervalued <0.5, Fairly priced 0.5-1.0.
FIN_PE_FACTOR = 2 / 3
MIN_YEARS = 5
SLOW_MAX = 0.05            # EPS growth per year below this: slow grower
FAST_MIN = 0.15            # at or above this: fast grower
GROWTH_CAP = 0.25          # Lynch doubted growth above 25% a year could last; PEG uses at most this
TOO_CHEAP_PE = 6           # below this P/E, Lynch would ask what the market fears
INSIDER_MIN_BUY = 100_000  # open-market buying that counts as a signal (or 2+ insiders buying)
RECOVERY_PE = 15           # turnarounds: value = normal (10-year median) earnings × 15
CYCLICAL_DROPS = 2         # cyclical industry and at least this many years with EPS down >20%

# SIC ranges of industries Lynch called cyclical.
CYCLICAL_SIC = [
    (1000, 1499),  # metal mining, coal, oil and gas extraction, quarrying
    (1520, 1531),  # homebuilders
    (2400, 2499),  # lumber
    (2600, 2699),  # paper
    (2800, 2829), (2860, 2899),  # chemicals (not drugs or soaps)
    (2900, 2999),  # oil refining
    (3200, 3299),  # glass, cement, building materials
    (3310, 3399),  # steel and metals
    (3523, 3537),  # farm, construction and mining machinery
    (3674, 3674),  # semiconductors
    (3711, 3716),  # autos and trucks
    (4400, 4499),  # shipping
    (4512, 4522),  # airlines
    (7011, 7011),  # hotels
]

MANUAL_CHECKS = {
    "two_minute_story": "The two-minute drill: can I explain why I own it, what has to happen for it to do well, and what could go wrong?",
    "know_the_product": "Do I know the product or service from my own life or work? Lynch's best ideas came from the mall, not Wall Street.",
    "dull_or_overlooked": "Is it dull, disagreeable, overlooked by Wall Street, or a spin-off? Lynch liked those.",
    "not_diworsifying": "Is it avoiding 'diworseification', buying unrelated businesses with its profits?",
}

def is_cyclical_industry(sic) -> bool:
    return sic is not None and any(lo <= int(sic) <= hi for lo, hi in CYCLICAL_SIC)


@dataclass
class Inputs:
    ticker: str
    name: str
    kind: str                       # company | bank | insurer | utility
    rows: list                      # annual table, oldest first, split-adjusted
    price: float | None
    price_as_of: str | None
    market_cap: float | None
    price_history: object | None    # prices.PriceHistory
    sic: int | None = None
    ttm: dict | None = None
    exchange: str = ""
    sector: str = ""
    overrides: dict | None = None
    restatements: list | None = None
    insiders: dict | None = None    # insiders.Insiders.summary() entry for this company
    insider_data: bool = False      # whether insider data was available this run at all


# ---------------------------------------------------------------------------
# eligibility and building blocks

def latest_earnings(rows, ttm) -> float | None:
    if ttm and ttm.get("net_income") is not None:
        return ttm["net_income"]
    return rows[-1].get("net_income") if rows else None


def eligibility(rows, ttm, kind) -> str | None:
    """None when the company can be scored, otherwise the reason it can't."""
    if kind in ("reit", "spac"):
        return "excluded_type"
    if len(rows or []) < MIN_YEARS:
        return "too_short"
    ni = latest_earnings(rows, ttm)
    if ni is None or ni <= 0:
        return "losing_money"
    return None


def one_off_gain(rows, ttm):
    """(earnings, warning) when last-12-months net income jumped far more than operating income,
    which means a gain below the operating line, such as a rise in the value of a stake in
    another company. Lynch priced stocks on earnings from the business, so the P/E then uses
    last year's net income grown at the operating income's pace. None otherwise."""
    if not ttm or not rows:
        return None
    last = rows[-1]
    ni, oi = ttm.get("net_income"), ttm.get("operating_income")
    ni0, oi0 = last.get("net_income"), last.get("operating_income")
    if not (ni and oi and ni0 and oi0) or ni0 <= 0 or oi0 <= 0 or oi <= 0:
        return None
    ni_growth, oi_growth = ni / ni0 - 1, oi / oi0 - 1
    if ni_growth <= 0.15 or ni_growth - oi_growth <= 0.15:
        return None
    adjusted = ni0 * oi / oi0
    return adjusted, (f"One-off gain: net income over the 12 months to {ttm.get('end')} was {money(ni)}, up "
                      f"{pct(ni_growth, 0)}, while operating income rose {pct(oi_growth, 0)}. The extra likely came from "
                      f"below the operating line (often a gain on investments). The P/E uses {money(adjusted)}: "
                      "last year's net income grown at the operating income's pace.")


def eps_series(rows):
    eps = [r.get("eps_diluted") for r in rows]
    if len(_clean(eps)) >= 4:
        return eps, "EPS"
    return [r.get("net_income") for r in rows], "net income"


def growth_rate(series, years):
    """Growth per year over the last `years` years; 3-year averages if an end is not positive."""
    s = series[-(years + 1):]
    if len(_clean(s)) < min(4, years + 1):
        return None
    return smoothed_cagr(s, len(s) - 1)


def big_drops(series) -> int:
    pairs = [(a, b) for a, b in zip(series[:-1], series[1:]) if a is not None and b is not None and a > 0]
    return sum(1 for a, b in pairs if b < 0.8 * a)


def tangible_book(r) -> float | None:
    if r.get("equity") is None:
        return None
    return r["equity"] - (r.get("goodwill") or 0) - (r.get("intangibles") or 0)


def net_cash(r) -> float:
    return (r.get("cash") or 0) + (r.get("short_investments") or 0) - (r.get("total_debt") or 0)


def classify(inp: Inputs, rows, g5, g10):
    """(category, reason). Order matters: turnaround, cyclical and asset play describe the
    situation better than the growth rate does, so they are checked first."""
    ten = rows[-10:]
    last = rows[-1]
    financial = inp.kind in ("bank", "insurer")
    # A loss caused by a write-down below the operating line (the business itself made an
    # operating profit) is a one-off, not a turnaround.
    recent_losses = [r for r in rows[-3:] if r.get("net_income") is not None and r["net_income"] <= 0
                     and not (r.get("operating_income") or 0) > 0]
    if recent_losses:
        yrs = ", ".join(str(r["fy"]) for r in recent_losses)
        return TURNAROUND, f"Lost money in fiscal {yrs} and has been profitable over the last 12 months."
    eps, _ = eps_series(ten)
    drops = big_drops(eps)
    # A company that compounded 15%+ a year for a decade is a grower, whatever its industry (Nvidia).
    if is_cyclical_industry(inp.sic) and drops >= CYCLICAL_DROPS and not (g10 is not None and g10 >= FAST_MIN):
        return CYCLICAL, (f"Cyclical industry ({inp.sector or 'SIC ' + str(inp.sic)}) and earnings fell more than 20% "
                          f"in {drops} of the last {len(ten) - 1} years.")
    if not financial and inp.market_cap:
        nc = net_cash(last)
        tb = tangible_book(last)
        if nc >= 0.4 * inp.market_cap:
            return ASSET, f"Net cash of {money(nc)} is {nc / inp.market_cap:.0%} of the market value."
        if tb and tb > 0 and inp.market_cap < 0.8 * tb:
            return ASSET, f"Market value is {inp.market_cap / tb:.2f}× tangible book value ({money(tb)})."
    g = steady_growth(g5, g10)
    if g is None:
        return SLOW, "Earnings growth could not be measured; treated as a slow grower."
    basis = "a year (the lower of the 5- and 10-year rates)" if (g5 is not None and g10 is not None) else "a year"
    if g < SLOW_MAX:
        return SLOW, f"Earnings grew {pct(g)} {basis}, under {SLOW_MAX:.0%}."
    if g < FAST_MIN:
        return STALWART, f"Earnings grew {pct(g)} {basis}, between {SLOW_MAX:.0%} and {FAST_MIN:.0%}."
    return FAST, f"Earnings grew {pct(g)} {basis}, {FAST_MIN:.0%} or more."


def steady_growth(g5, g10):
    """The lower of the 5- and 10-year EPS growth rates. Five years back is 2020 for many
    companies, a slump year (Covid, bank and insurer losses), which makes 5-year growth look
    far faster than the business really grows."""
    vals = [g for g in (g5, g10) if g is not None]
    return min(vals) if vals else None


# ---------------------------------------------------------------------------
# main entry

def evaluate(inp: Inputs) -> dict:
    rows = inp.rows[-11:]
    ten = rows[-10:]
    last = rows[-1]
    financial = inp.kind in ("bank", "insurer")
    fin_sector = financial or sector_group(inp.sic) == "Financials"
    notes, warnings = [], []

    eps, eps_label = eps_series(rows)
    g5 = growth_rate(eps, 5)
    g3 = growth_rate(eps, 3)
    g10 = growth_rate(eps[-11:], min(10, len(eps) - 1))
    if eps_label != "EPS":
        notes.append("EPS is not reported for every year (common with several share classes); net income growth is used.")

    earnings = latest_earnings(rows, inp.ttm)
    one_off = one_off_gain(rows, inp.ttm)
    if one_off:
        earnings, msg = one_off
        warnings.append(msg)
    mcap = inp.market_cap
    pe = mcap / earnings if (mcap and earnings and earnings > 0) else None
    divs = last.get("dividends")
    yld = (divs / mcap) if (divs and mcap) else 0.0
    category, why = classify(inp, rows, g5, g10)

    # growth rate behind the PEG: the lower of 5 and 10 years; cyclicals use the whole cycle (10 years)
    g_used = g10 if category == CYCLICAL and g10 is not None else steady_growth(g5, g10)
    g_capped = min(g_used, GROWTH_CAP) if g_used is not None else None
    if g_used is not None and g_used > GROWTH_CAP:
        notes.append(f"Growth of {pct(g_used)} a year is capped at {GROWTH_CAP:.0%} for the PEG: Lynch doubted faster growth could last.")
    if financial and g_capped is not None:
        sg = sustainable_growth(rows)
        if sg is not None and g_capped > sg:
            notes.append(f"Growth for the PEG is capped at {pct(sg)}, the rate this {'bank' if inp.kind == 'bank' else 'insurer'} "
                         f"can grow from its own profits (return on equity × share of profit kept, last 3 years). Past growth "
                         f"of {pct(g_capped)} came partly from recovering after 2020 or from raising capital.")
            g_capped = max(sg, 0.0)
    peg = pe / (g_capped * 100) if (pe and g_capped and g_capped > 0) else None
    total = (max(g_capped or 0, 0) + yld)
    pegy = pe / (total * 100) if (pe and total > 0) else None

    M = []
    # ---------------- price ----------------
    cat = "Price"
    hist_pe = median_pe(rows, inp.price_history)
    if category == TURNAROUND:
        normal = median([r.get("net_income") for r in ten])
        rpe = mcap / normal if (mcap and normal and normal > 0) else None
        M.append(metric("recovery_pe", "Price ÷ normal earnings (10-year median)", cat, rpe,
                        band(rpe, 10, RECOVERY_PE, higher_is_better=False) if rpe is not None else POOR,
                        f"{rpe:.1f}×" if rpe is not None else "No normal earnings",
                        f"Ideal <10× · OK 10–{RECOVERY_PE}× · Poor >{RECOVERY_PE}× (what you pay if earnings get back to normal)"))
        fair = normal * RECOVERY_PE if (normal and normal > 0) else None
        fair_rule = f"10-year median net income × {RECOVERY_PE}"
    elif category == ASSET:
        tb = tangible_book(last)
        ptb = mcap / tb if (mcap and tb and tb > 0) else None
        M.append(metric("price_to_tangible_book", "Price ÷ tangible book value", cat, ptb,
                        band(ptb, 1.0, 1.5, higher_is_better=False) if ptb is not None else NA,
                        f"{ptb:.2f}×" if ptb is not None else None,
                        "Ideal <1× · OK 1–1.5× · Poor >1.5× (tangible book = equity minus goodwill and intangibles)"))
        fair = max(tb or 0, net_cash(last)) or None
        fair_rule = "The larger of tangible book value and net cash"
    else:
        f = FIN_PE_FACTOR if fin_sector else 1.0
        under, fair_peg = UNDER_PEG * f, FAIR_PEG * f
        rating = band(pegy, under, fair_peg, higher_is_better=False) if pegy is not None else POOR
        disp = f"{pegy:.2f}" if pegy is not None else ("Earnings not growing" if pe else "n/a")
        rule = (f"Ideal <{under:.2g} · OK {under:.2g}–{fair_peg:.2g} · Poor >{fair_peg:.2g} (Lynch: a P/E of half the growth rate is very positive, "
                "equal is fair, twice is very negative)")
        peg_note = "Growth is the 10-year rate, so a whole cycle is counted" if category == CYCLICAL else None
        if fin_sector:
            rule += ". Stricter for financial companies, which always trade at lower P/Es"
            peg_note = ("Financial company: the bands are two-thirds of the usual ones, because lenders, insurers and "
                        "asset managers always trade at lower P/Es than other businesses (their profits ride on borrowed "
                        "money and the credit cycle).")
        M.append(metric("peg", "PEG, dividend-adjusted: P/E ÷ (growth + yield)", cat, pegy, rating, disp, rule, peg_note))
        fair_pe = min(max(total * 100, 0), (GROWTH_CAP + 0.05) * 100) * f
        if category == CYCLICAL:
            normal = median([r.get("net_income") for r in ten])
            base = min(earnings, normal) if (normal and normal > 0) else earnings
            fair = base * fair_pe if fair_pe else None
            fair_rule = f"Lower of recent and 10-year median net income × fair P/E ({fair_pe:.0f} = growth + yield)"
        else:
            fair = earnings * fair_pe if fair_pe else None
            fair_rule = f"Last-12-months net income × fair P/E ({fair_pe:.0f} = growth + yield, in %)"
        if fin_sector:
            fair_rule += ", × 2/3 for a financial company"
    if category in (TURNAROUND, ASSET):
        M.append(metric("peg_plain", "PEG (for reference)", cat, peg, NA, f"{peg:.2f}" if peg is not None else None,
                        "Not used for this category: growth from a loss year or a cash pile says little"))
    ratio = pe / hist_pe if (pe and hist_pe) else None
    M.append(metric("pe_vs_history", "P/E against its own 10-year median", cat, ratio,
                    band(ratio, 0.9, 1.25, higher_is_better=False) if ratio is not None else NA,
                    f"{pe:.1f} vs {hist_pe:.1f}" if ratio is not None else (f"P/E {pe:.1f}" if pe else None),
                    "Ideal below 0.9× its usual P/E · OK 0.9–1.25× · Poor above 1.25×"))

    # ---------------- balance sheet ----------------
    cat = "Balance sheet"
    if financial:
        M += financial_metrics(inp, rows, earnings)
    else:
        eq, debt = last.get("equity"), last.get("total_debt") or 0
        de = debt / eq if (eq and eq > 0) else None
        if eq is not None and eq <= 0:
            de_rating, de_disp = (OK, "Negative equity, net cash") if net_cash(last) > 0 else (POOR, "Negative equity")
        else:
            de_rating, de_disp = band(de, 0.35, 0.8, higher_is_better=False), (f"{de:.2f}" if de is not None else None)
        M.append(metric("debt_to_equity", "Debt ÷ equity", cat, de, de_rating, de_disp,
                        "Ideal <0.35 · OK 0.35–0.8 · Poor >0.8 (Lynch's normal balance sheet: 75% equity, 25% debt)"))
        nc = net_cash(last)
        ncr = nc / mcap if mcap else None
        M.append(metric("net_cash", "Net cash ÷ market value", cat, ncr,
                        band(ncr, 0.10, -0.25) if ncr is not None else NA,
                        (f"Net cash {money(nc)} ({ncr:.0%})" if nc >= 0 else f"Net debt {money(-nc)} ({-ncr:.0%})") if ncr is not None else None,
                        "Ideal net cash ≥10% of the price · OK up to net debt of 25% · Poor net debt >25%"))
        M.append(inventory_metric(rows))

    # ---------------- growth and the story ----------------
    cat = "Growth & story"
    trend = recent_change(inp, last)
    M.append(metric("recent_earnings", "Recent earnings (last 12 months vs last annual)", cat, trend,
                    band(trend, 0.0, -0.10) if trend is not None else NA, pct(trend),
                    "Ideal not down · OK down up to 10% · Poor down more than 10% (is the story still working?)",
                    None if inp.ttm else "No 10-Q since the last annual report"))

    if category in (STALWART, FAST):
        pairs = [(a, b) for a, b in zip(eps[-6:-1], eps[-5:]) if a is not None and b is not None]
        up = sum(1 for a, b in pairs if b > a)
        M.append(metric("steady_growth", "Years earnings grew (last 5)", cat, up if pairs else None,
                        (IDEAL if up >= 4 else OK if up == 3 else POOR) if pairs else NA,
                        f"{up} of {len(pairs)}" if pairs else None, "Ideal 4–5 of 5 · OK 3 · Poor 2 or fewer"))
    if category == FAST:
        M.append(metric("growth_pace", "Growth pace", cat, g5,
                        IDEAL if g5 is not None and g5 <= 0.30 else OK if g5 is not None and g5 <= 0.50 else POOR,
                        pct(g5), "Ideal 15–30% a year · OK 30–50% · Poor >50% (too fast to last)"))
        rev = [r.get("revenue") for r in rows]
        rg = growth_rate(rev, 3)
        M.append(metric("sales_growth", "Sales growth (3 years)", cat, rg, band(rg, 0.12, 0.06), pct(rg),
                        "Ideal ≥12% a year · OK 6–12% · Poor <6% (growth should come from sales, not cost cuts)"))
    dil = dilution(rows)
    M.append(metric("buybacks", "Share count change (3 years)", cat, dil,
                    (IDEAL if dil <= -0.005 else OK if dil <= 0.02 else POOR) if dil is not None else NA,
                    f"{dil * 100:+.1f}%/yr" if dil is not None else None,
                    "Ideal shrinking ≥0.5% a year (buybacks) · OK up to +2% · Poor more than +2% (Lynch liked companies "
                    "buying back their own shares and disliked dilution)"))
    M.append(insider_metric(inp))
    if category in (SLOW, STALWART):
        M.append(dividend_record(rows))
        M.append(payout_metric(rows))
    if category == CYCLICAL:
        normal = median([r.get("net_income") for r in ten])
        pos = earnings / normal if (normal and normal > 0) else None
        M.append(metric("cycle_position", "Earnings against their 10-year median", cat, pos,
                        band(pos, 1.25, 1.6, higher_is_better=False) if pos is not None else NA,
                        f"{pos:.2f}×" if pos is not None else None,
                        "Ideal <1.25× · OK 1.25–1.6× · Poor >1.6× (near a peak, a low P/E is a trap)"))
    if category == TURNAROUND and not financial:
        cash = (last.get("cash") or 0) + (last.get("short_investments") or 0)
        debt = last.get("total_debt") or 0
        cover = cash / debt if debt else None
        M.append(metric("survival", "Cash ÷ debt", cat, cover,
                        IDEAL if not debt else band(cover, 1.0, 0.5), "No debt" if not debt else f"{cover:.2f}×",
                        "Ideal cash covers all debt · OK covers half · Poor less (can it survive while it recovers?)"))
    if category == ASSET:
        ocf = [r.get("operating_cash_flow") for r in rows[-3:]]
        burn = sum(_clean(ocf)) if _clean(ocf) else None
        M.append(metric("cash_burn", "Operating cash flow (3 years)", cat, burn,
                        (IDEAL if burn > 0 else POOR) if burn is not None else NA, money(burn),
                        "Ideal positive · Poor negative (a business burning cash eats the assets)"))

    # ---------------- scores ----------------
    story = [m for m in M if m["category"] != "Price" and m["rating"] in POINTS]
    score = 100 * sum(POINTS[m["rating"]] for m in story) / len(story) if story else 0.0
    if len(rows) < 7:
        notes.append(f"Only {len(rows)} years of annual data; growth rates are less reliable.")
    strength = STRONG if score >= STRONG_SCORE else MIXED if score >= MIXED_SCORE else WEAK

    manual, downgraded = [], False
    ov = inp.overrides or {}
    for key, question in MANUAL_CHECKS.items():
        ans = ov.get(key)
        manual.append({"key": key, "question": question, "answer": ans})
        if ans is False or (isinstance(ans, str) and ans.strip().lower() == "no"):
            downgraded = True
    if downgraded:
        strength = {STRONG: MIXED, MIXED: WEAK, WEAK: WEAK}[strength]
        notes.append("Story grade lowered one step by a 'no' on the manual checklist.")

    main = M[0]
    price_rating = {IDEAL: UNDER, OK: FAIRLY, POOR: OVER}.get(main["rating"])
    if price_rating == UNDER and trend is not None and trend < -0.20:
        price_rating = FAIRLY
        warnings.append(f"Recent earnings falling: last-12-months net income is {pct(trend)} against fiscal {last['fy']}. "
                        "The PEG looks cheap on earnings that are shrinking, so the price is capped at Fairly priced.")
    cyc = next((m for m in M if m["key"] == "cycle_position"), None)
    if category == CYCLICAL and cyc and cyc["rating"] == POOR and price_rating == UNDER:
        price_rating = FAIRLY
        warnings.append("Earnings are well above their 10-year median. For a cyclical that can be a peak, when a low P/E "
                        "is a trap (Lynch), so the price is capped at Fairly priced.")
    peak = next((m for m in M if m["key"] == "peak_earnings"), None)
    if financial and peak and peak["rating"] == POOR and price_rating == UNDER:
        price_rating = FAIRLY
        warnings.append("Earnings are far above their 10-year median. Lenders and insurers have good and bad years "
                        "(credit losses, catastrophes), and a low P/E on peak earnings can mislead, so the price is "
                        "capped at Fairly priced.")
    too_cheap = bool(pe and pe < TOO_CHEAP_PE and category not in (TURNAROUND, ASSET))
    if too_cheap:
        warnings.append(f"Too cheap? The P/E is {pe:.1f}. Lynch warned that a very low P/E usually means the market "
                        "expects earnings to fall. Find out why before treating it as a bargain. It is listed after "
                        "stocks with the same verdict and left out of the leaderboard top 10.")
    if inp.restatements:
        warnings.append("8-K item 4.02 (financials can no longer be relied on) filed " + ", ".join(inp.restatements) + ".")
    if category == TURNAROUND:
        warnings.append("Turnaround: the company lost money recently. Lynch judged these on survival and recovery, "
                        "not on PEG. Read the latest 10-Q.")

    verdict, rank = MATRIX[(strength, price_rating)] if price_rating else (None, 99)
    upside = (fair / mcap - 1) if (fair and mcap) else None

    return {
        "ticker": inp.ticker, "name": inp.name, "exchange": inp.exchange, "sector": inp.sector, "kind": inp.kind,
        "price": inp.price, "price_as_of": inp.price_as_of, "market_cap": mcap,
        "latest_fiscal_year": last.get("fy"), "years_of_data": len(ten),
        "category": category, "category_reason": why, "category_blurb": CATEGORY_BLURB[category],
        "pe": pe, "peg": peg, "peg_dividend_adjusted": pegy, "dividend_yield": yld,
        "growth_5y": g5, "growth_3y": g3, "growth_10y": g10, "growth_used": g_capped, "eps_basis": eps_label,
        "earnings_ttm": earnings, "ttm": inp.ttm,
        "fair_value": fair, "fair_value_rule": fair_rule, "upside": upside,
        "story_score": round(score, 1), "story_grade": strength, "price_rating": price_rating,
        "verdict": verdict, "verdict_rank": rank,
        "metrics": M, "manual_checklist": manual, "notes": notes, "warnings": warnings,
        "recent_earnings_falling": bool(trend is not None and trend < -0.20),
        "too_cheap": too_cheap,
        "insider_buying": bool(inp.insiders and insider_metric(inp)["rating"] == IDEAL),
        "history": history_table(ten, eps[-len(ten):]),
    }


# ---------------------------------------------------------------------------
# individual checks

def recent_change(inp, last):
    if not inp.ttm or not last.get("net_income") or last["net_income"] <= 0:
        return None
    return inp.ttm["net_income"] / last["net_income"] - 1


def inventory_metric(rows):
    """Lynch: inventories growing faster than sales is a red flag (unsold goods pile up)."""
    if len(rows) < 2:
        return metric("inventory", "Inventory growth vs sales growth", "Balance sheet", None, NA, None, "")
    a, b = rows[-2], rows[-1]
    rule = "Ideal inventory grows slower than sales · OK up to 5 points faster · Poor more than 5 points faster"
    if not (a.get("inventory") and b.get("inventory") and a.get("revenue") and b.get("revenue")):
        return metric("inventory", "Inventory growth vs sales growth", "Balance sheet", None, NA, None, rule,
                      "No inventory reported (common for software, services and financial firms)")
    ig = b["inventory"] / a["inventory"] - 1
    sg = b["revenue"] / a["revenue"] - 1
    gap = ig - sg
    rating = IDEAL if gap <= 0 else OK if gap <= 0.05 else POOR
    return metric("inventory", "Inventory growth vs sales growth", "Balance sheet", gap, rating,
                  f"Inventory {pct(ig, 0)}, sales {pct(sg, 0)}", rule, f"Fiscal {b['fy']} against fiscal {a['fy']}")


def financial_metrics(inp, rows, earnings):
    """Lynch's checks for banks, savings & loans and insurers (One Up on Wall Street, ch. 13:
    capital, profitability, and how much goes bad)."""
    cat = "Balance sheet"
    ten = rows[-10:]
    last = rows[-1]
    M = []
    ea = (last["equity"] / last["total_assets"]) if (last.get("equity") and last.get("total_assets")) else None
    M.append(metric("equity_to_assets", "Equity ÷ assets", cat, ea, band(ea, 0.08, 0.055), pct(ea),
                    "Ideal ≥8% · OK 5.5–8% · Poor <5.5% (Lynch's test for banks and savings & loans)"))
    roas = []
    for a, b in zip(rows[-4:-1], rows[-3:]):
        if b.get("net_income") is not None and a.get("total_assets") and b.get("total_assets"):
            roas.append(b["net_income"] / ((a["total_assets"] + b["total_assets"]) / 2))
    roa = sum(roas) / len(roas) if roas else None
    M.append(metric("roa", "Return on assets (3-year average)", cat, roa, band(roa, 0.012, 0.008), pct(roa, 2),
                    "Ideal ≥1.2% · OK 0.8–1.2% · Poor <0.8% (a lender earning little on its assets has no room for bad loans)"))
    if inp.kind == "bank":
        pairs = [(r.get("credit_provision"), r.get("loans")) for r in rows[-3:]]
        pairs = [(p, l) for p, l in pairs if p is not None and l]
        loss = sum(p for p, _ in pairs) / sum(l for _, l in pairs) if pairs else None
        M.append(metric("credit_losses", "Credit losses ÷ loans (3 years)", cat, loss,
                        band(loss, 0.004, 0.010, higher_is_better=False) if loss is not None else NA, pct(loss, 2),
                        "Ideal <0.4% a year · OK 0.4–1.0% · Poor >1.0% (Lynch avoided lenders making risky loans)",
                        None if pairs else "Loan-loss provision or loan balance not reported in a standard way"))
    else:
        crs = []
        for r in rows[-5:]:
            prem, claims = r.get("premiums_earned"), r.get("claims")
            if prem and claims is not None:
                crs.append((claims + (r.get("acquisition_costs") or 0) + (r.get("other_underwriting") or 0)) / prem)
        cr = sum(crs) / len(crs) if crs else None
        M.append(metric("combined_ratio", "Combined ratio (5-year average)", cat, cr,
                        band(cr, 0.95, 1.0, higher_is_better=False) if cr is not None else NA, pct(cr, 0),
                        "Ideal <95% · OK 95–100% · Poor >100% (above 100% the insurer loses money on its policies)",
                        None if crs else "Premiums or claims not reported in a standard way (common for life insurers)"))
    ni = [r.get("net_income") for r in ten]
    known = [x for x in ni if x is not None]
    ups = sum(1 for x in known if x > 0)
    M.append(metric("steady_profits", "Profitable years (last 10)", "Growth & story", ups if known else None,
                    (IDEAL if ups == len(known) else OK if ups >= len(known) - 1 else POOR) if len(known) >= 5 else NA,
                    f"{ups} of {len(known)}" if known else None, "Ideal every year · OK one loss year · Poor more"))
    normal = median(ni)
    pos = earnings / normal if (normal and normal > 0 and earnings) else None
    M.append(metric("peak_earnings", "Earnings against their 10-year median", "Growth & story", pos,
                    band(pos, 1.5, 2.0, higher_is_better=False) if pos is not None else NA,
                    f"{pos:.2f}×" if pos is not None else None,
                    "Ideal <1.5× · OK 1.5–2× · Poor >2× (record earnings at a lender or insurer often don't last)"))
    return M


def sustainable_growth(rows):
    """How fast a bank or insurer can grow without raising capital: return on equity times the
    share of profit it keeps (3-year averages). None if it can't be measured."""
    tail = rows[-4:]
    roes = []
    for a, b in zip(tail[:-1], tail[1:]):
        if b.get("net_income") is not None and a.get("equity") and b.get("equity") and a["equity"] > 0 and b["equity"] > 0:
            roes.append(b["net_income"] / ((a["equity"] + b["equity"]) / 2))
    ni = sum(r.get("net_income") or 0 for r in tail[1:])
    div = sum(r.get("dividends") or 0 for r in tail[1:])
    if not roes or ni <= 0:
        return None
    return sum(roes) / len(roes) * max(0.0, 1 - div / ni)


def insider_metric(inp):
    """Open-market buying by officers and directors in the last 12 months. Only buying counts:
    Lynch said insiders sell for many reasons but buy for one. No buying is not held against a
    company (n/a, left out of the score)."""
    rule = (f"Ideal: insiders bought shares on the open market in the last 12 months (≥{money(INSIDER_MIN_BUY)} or "
            "2+ insiders). Not scored otherwise: selling is common and usually means little")
    if not inp.insider_data:
        return metric("insiders", "Insider buying (last 12 months)", "Growth & story", None, NA, None, rule,
                      "SEC insider data was not available this run")
    s = inp.insiders or {}
    bought, sold, buyers = s.get("bought", 0.0), s.get("sold", 0.0), s.get("buyers", 0)
    signal = bought >= INSIDER_MIN_BUY or buyers >= 2
    if bought:
        disp = f"{buyers} bought {money(bought)}" + (f"; sold {money(sold)}" if sold else "")
    else:
        disp = "No open-market buying" + (f"; {money(sold)} sold" if sold else "")
    return metric("insiders", "Insider buying (last 12 months)", "Growth & story", bought, IDEAL if signal else NA, disp,
                  rule, f"Latest purchase {s['last_buy']}" if s.get("last_buy") else None)


def dilution(rows):
    sh = [r.get("shares_diluted") for r in rows[-4:]]
    if len(_clean(sh)) < 2 or not sh[0] or not sh[-1]:
        return None
    return cagr(sh[0], sh[-1], len(sh) - 1)


def dividend_record(rows):
    d = [r.get("dividends") or 0 for r in rows[-6:]]
    paid = sum(1 for x in d[-5:] if x > 0)
    raised = len(d) >= 6 and d[-1] > d[0] > 0
    rating = IDEAL if paid == 5 and raised else OK if paid >= 4 else POOR
    disp = f"Paid {paid} of last 5 years" + (", higher than 5 years ago" if raised else "")
    return metric("dividend_record", "Dividend record", "Growth & story", paid, rating, disp,
                  "Ideal paid every year and raised · OK paid in 4–5 years · Poor (Lynch: slow growers are owned for the dividend)")


def payout_metric(rows):
    pairs = [(r.get("dividends") or 0, r.get("net_income")) for r in rows[-3:] if r.get("net_income")]
    ni = sum(p[1] for p in pairs)
    ratio = sum(p[0] for p in pairs) / ni if pairs and ni > 0 else None
    return metric("payout", "Dividend payout (3 years)", "Growth & story", ratio,
                  band(ratio, 0.60, 0.80, higher_is_better=False) if ratio is not None else NA, pct(ratio, 0),
                  "Ideal ≤60% of earnings · OK 60–80% · Poor >80% (a high payout leaves no cushion in a bad year)")


def history_table(ten, eps):
    out = []
    prev = None
    for r, e in zip(ten, eps):
        eq, debt = r.get("equity"), r.get("total_debt")
        out.append({
            "fy": r["fy"], "fy_end": r["fy_end"], "revenue": r.get("revenue"), "net_income": r.get("net_income"),
            "eps": r.get("eps_diluted"),
            "eps_growth": (e / prev - 1) if (e is not None and prev and prev > 0) else None,
            "inventory": r.get("inventory"), "dividends": r.get("dividends"),
            "debt_to_equity": (debt / eq) if (debt is not None and eq and eq > 0) else None,
            "net_cash": net_cash(r),
        })
        prev = e
    return out


# ---------------------------------------------------------------------------
# leaderboard ordering

def sort_key(row: dict):
    """Verdict first; within a verdict, suspiciously cheap stocks last, then the best story
    first, with the lowest PEG breaking ties. A great company at a fair price ranks above a
    weaker one at a lower price, as on the Buffett list."""
    main = row.get("peg_dividend_adjusted")
    if row.get("category") == TURNAROUND or row.get("category") == ASSET:
        main = None
    return (row.get("verdict_rank", 99), bool(row.get("too_cheap")), -row.get("story_score", 0),
            main if main is not None else 9)


def summary_row(res: dict) -> dict:
    keys = ("ticker", "name", "exchange", "sector", "kind", "price", "market_cap", "category", "pe", "peg",
            "peg_dividend_adjusted", "dividend_yield", "growth_5y", "growth_used", "story_score", "story_grade",
            "price_rating", "verdict", "verdict_rank", "fair_value", "upside", "recent_earnings_falling",
            "too_cheap", "insider_buying")
    row = {k: res.get(k) for k in keys}
    row["sector_group"] = res.get("sector_group", "Other")
    row["ratings"] = {m["key"]: m["rating"] for m in res["metrics"]}
    row["share_count_changed"] = any(w.startswith("Share count changed") for w in res.get("warnings", []))
    return row


def category_counts(rows) -> dict:
    out = {c: 0 for c in CATEGORIES}
    for r in rows:
        out[r["category"]] = out.get(r["category"], 0) + 1
    return out

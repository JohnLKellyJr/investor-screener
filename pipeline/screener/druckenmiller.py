"""Stanley Druckenmiller module (with George Soros's reflexivity flag).

A top-down model, not a stock screen. It asks: is liquidity helping or hurting markets, and which
asset classes (US stocks and sectors, foreign stocks, Treasuries, T-bills, gold, commodities,
currencies, credit, bitcoin) have both the macro tailwind and a price trend that confirms it?

1. Macro signals from FRED's keyless CSV download: net liquidity (Fed balance sheet minus the
   Treasury's cash account minus reverse repos), the Fed's direction, real rates, the yield curve,
   junk-bond spreads, the dollar and inflation. Each is a direction: +1, 0 or -1.
2. Macro fit per asset: each asset class reacts to those signals differently (a falling dollar
   helps gold and emerging markets, a cutting Fed helps bonds and stocks). Fit = weighted sum.
3. Trend per asset from monthly prices (dividends included): above the 10-month average, and
   3-, 6- and 12-month returns. Druckenmiller wants price to confirm the macro view.
4. Verdict = macro fit x trend, in a 3 x 3 matrix like the other modules.
5. Soros flag: price stretched far above (or below) its 3-year average by its own history's
   standards, with the move still speeding up: a self-reinforcing boom (or bust) that can overshoot.
6. What he actually owns: Duquesne Family Office's latest 13F filing with the SEC.

Everything here is pure functions on plain lists so it can be tested without a network.
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, timedelta

from .macro import FRED_CSV, parse_fred_csv

log = logging.getLogger(__name__)

# ------------------------------------------------------------------ the asset list
# Signals: L net liquidity rising, F Fed cutting, R real rates falling, C credit calm,
# Y yield curve normal, D dollar falling, I inflation heating up. Each is +1 / 0 / -1.
# Weights say how an asset reacts when the signal is +1 (negative = it suffers).
SIGNAL_KEYS = ("L", "F", "R", "C", "Y", "D", "I")

_TECH = {"L": 3, "F": 2, "R": 2, "C": 1.5, "Y": 0.5, "D": 0.5, "I": -1}
_CYCLICAL = {"L": 2, "F": 1, "C": 2, "Y": 1.5, "D": 1, "I": 0.5}

ASSETS: dict[str, dict] = {
    "SPY": {"name": "S&P 500", "cls": "US stocks", "w": {"L": 3, "F": 2, "R": 1, "C": 2, "Y": 1, "D": 0.5, "I": -1}},
    "QQQ": {"name": "Nasdaq 100", "cls": "US stocks", "w": {"L": 3, "F": 2, "R": 2, "C": 1.5, "Y": 0.5, "D": 0.5, "I": -1}},
    "IWM": {"name": "Russell 2000 small caps", "cls": "US stocks", "w": {"L": 3, "F": 2, "R": 1, "C": 3, "Y": 1.5, "I": -0.5}},
    "XLK": {"name": "Technology sector", "cls": "US sectors", "w": _TECH},
    "XLC": {"name": "Communication services sector", "cls": "US sectors", "w": _TECH},
    "XLY": {"name": "Consumer discretionary sector", "cls": "US sectors", "w": {"L": 2, "F": 2, "R": 1, "C": 2, "Y": 1.5, "I": -1}},
    "XLF": {"name": "Financials sector", "cls": "US sectors", "w": {"L": 1.5, "F": 0.5, "C": 2, "Y": 2.5}},
    "XLE": {"name": "Energy sector", "cls": "US sectors", "w": {"I": 2.5, "D": 1, "L": 1, "C": 1, "Y": 1}},
    "XLI": {"name": "Industrials sector", "cls": "US sectors", "w": _CYCLICAL},
    "XLB": {"name": "Materials sector", "cls": "US sectors", "w": _CYCLICAL},
    "XLV": {"name": "Health care sector", "cls": "US sectors", "w": {"L": 1, "F": 1, "R": 0.5, "C": -0.5, "Y": -0.5}},
    "XLP": {"name": "Consumer staples sector", "cls": "US sectors", "w": {"L": 0.5, "F": 0.5, "R": 1, "C": -1.5, "Y": -1, "I": -0.5}},
    "XLU": {"name": "Utilities sector", "cls": "US sectors", "w": {"L": 0.5, "F": 1.5, "R": 2, "C": -1, "Y": -1, "I": -0.5}},
    "XLRE": {"name": "Real estate sector", "cls": "US sectors", "w": {"L": 1.5, "F": 2, "R": 2.5, "C": 1, "I": -0.5}},
    "EFA": {"name": "Developed markets outside the US", "cls": "Foreign stocks", "w": {"D": 2.5, "L": 2, "C": 1, "F": 1}},
    "EEM": {"name": "Emerging markets", "cls": "Foreign stocks", "w": {"D": 3, "L": 2.5, "C": 1.5, "F": 1, "I": 0.5}},
    "BIL": {"name": "1–3 month T-bills (cash)", "cls": "T-bills (cash)", "w": {"L": -2, "F": -2, "C": -2, "Y": -1, "R": -1}},
    "SHY": {"name": "1–3 year Treasuries", "cls": "Treasuries", "w": {"F": 2.5, "I": -1, "C": -1, "Y": -0.5}},
    "IEF": {"name": "7–10 year Treasuries", "cls": "Treasuries", "w": {"R": 2, "F": 2, "I": -2, "C": -1, "Y": -1}},
    "TLT": {"name": "20+ year Treasuries", "cls": "Treasuries", "w": {"R": 2.5, "F": 2, "I": -2.5, "C": -1.5, "Y": -1, "L": 0.5}},
    "TIP": {"name": "Inflation-protected Treasuries (TIPS)", "cls": "Treasuries", "w": {"I": 2.5, "R": 1.5, "F": 1}},
    "LQD": {"name": "Investment-grade corporate bonds", "cls": "Credit", "w": {"R": 2, "F": 1.5, "I": -1.5, "C": 1.5}},
    "HYG": {"name": "High-yield (junk) bonds", "cls": "Credit", "w": {"C": 3, "L": 1.5, "F": 1, "I": -0.5}},
    "GLD": {"name": "Gold", "cls": "Gold and metals", "w": {"R": 3, "D": 2.5, "F": 1.5, "L": 1, "I": 1, "C": -0.5}},
    "SLV": {"name": "Silver", "cls": "Gold and metals", "w": {"R": 2, "D": 2, "L": 1.5, "I": 1.5, "C": 1, "Y": 0.5}},
    "CPER": {"name": "Copper", "cls": "Commodities", "w": {"Y": 2, "D": 2, "L": 1.5, "C": 1.5, "I": 1.5}},
    "DBC": {"name": "Broad commodities", "cls": "Commodities", "w": {"I": 3, "D": 2, "L": 1, "Y": 1, "C": 1}},
    "USO": {"name": "Crude oil", "cls": "Commodities", "w": {"I": 3, "D": 1.5, "Y": 1.5, "C": 1, "L": 0.5}},
    "UUP": {"name": "US dollar", "cls": "Currencies", "w": {"D": -3, "C": -1, "L": -1, "F": -1}},
    "FXE": {"name": "Euro", "cls": "Currencies", "w": {"D": 3}},
    "FXY": {"name": "Japanese yen", "cls": "Currencies", "w": {"D": 1.5, "C": -1.5, "R": 1, "F": 0.5, "Y": -0.5}},
    "BTC-USD": {"name": "Bitcoin", "cls": "Crypto", "w": {"L": 4, "F": 2, "D": 1.5, "R": 1, "C": 1},
                "how_to_buy": "Spot bitcoin ETFs such as IBIT or FBTC track this price."},
}

PLAYBOOK = {
    "US stocks": "Druckenmiller owns stocks when liquidity is rising and the Fed is easing, and gets out fast when the Fed starts draining money. He has said earnings don't move the overall market; the Fed and liquidity do.",
    "US sectors": "He rotates into the sectors the macro picture favours: technology and growth when money is easy, banks when the yield curve steepens, energy and materials when inflation and growth run hot, staples and utilities when trouble is coming.",
    "Foreign stocks": "A falling dollar and rising global liquidity lift foreign markets, emerging markets most of all. He has made some of his biggest gains outside the US.",
    "T-bills (cash)": "Cash is a position. When the picture is unclear he sits in T-bills and waits for a fat pitch, and when T-bills pay well above inflation, waiting costs nothing.",
    "Treasuries": "He buys bonds when he expects the Fed to cut or growth to slow, and he has shorted them hard when inflation was rising, as in 2021–22.",
    "Credit": "Junk-bond spreads are an early-warning system: they usually widen before stocks fall.",
    "Gold and metals": "Gold does best when real interest rates fall and the dollar weakens. He has owned it as insurance against central banks printing money.",
    "Commodities": "Rising inflation, a weak dollar and strong growth (a steep yield curve) are the tailwinds. They are the most cyclical assets on the list.",
    "Currencies": "His most famous trade, with Soros in 1992, was a currency: betting against the British pound. Currencies move with interest-rate gaps and the dollar's trend.",
    "Crypto": "He has said he owns bitcoin as an alternative store of value in a world of money printing. It is the most liquidity-sensitive asset here, so it swings hardest both ways.",
}

CHECKLIST = [
    "What could make the Fed change course in the next 12–18 months? He looks that far ahead, not at today's news.",
    "Is the price confirming the macro view? He cuts a position when price moves against him, even if the story still looks right.",
    "Is this a fat pitch? When everything lines up he bets big; when it doesn't, he bets small or not at all.",
    "Where would you get out? Decide before you buy, especially if the Soros flag says the move is stretched.",
]

# ------------------------------------------------------------------ FRED series
SERIES = {
    "WALCL": "Fed balance sheet (total assets, $M, weekly)",
    "WTREGEN": "Treasury General Account ($M, weekly)",
    "RRPONTSYD": "Overnight reverse repos ($B, daily)",
    "DFF": "Fed funds rate (%)",
    "DFII10": "10-year real yield (TIPS, %)",
    "T10Y2Y": "10-year minus 2-year Treasury (%)",
    "T10Y3M": "10-year minus 3-month Treasury (%)",
    "BAMLH0A0HYM2": "High-yield bond spread (%)",
    "DTWEXBGS": "Broad trade-weighted dollar index",
    "CPIAUCSL": "Consumer prices (CPI)",
    "DTB3": "3-month T-bill yield (%)",
}
DAILY_SERIES = {"RRPONTSYD", "DFF", "DFII10", "T10Y2Y", "T10Y3M", "BAMLH0A0HYM2", "DTWEXBGS", "DTB3"}

Series = list[tuple[str, float]]


def _days_before(d: str, days: int) -> str:
    return (date.fromisoformat(d) - timedelta(days=days)).isoformat()


def value_on_or_before(series: Series, d: str) -> float | None:
    best = None
    for day, v in series:
        if day <= d:
            best = v
        else:
            break
    return best


def change_over(series: Series, days: int) -> tuple[float, float, str] | None:
    """(latest, value `days` earlier, latest date)."""
    if not series:
        return None
    d, v = series[-1]
    then = value_on_or_before(series, _days_before(d, days))
    if then is None:
        return None
    return v, then, d


def downsample(series: Series, days: int = 3 * 365, points: int = 60) -> Series:
    if not series:
        return []
    start = _days_before(series[-1][0], days)
    s = [(d, v) for d, v in series if d >= start]
    step = max(1, len(s) // points)
    out = s[::step]
    if out[-1] != s[-1]:
        out.append(s[-1])
    return [(d, round(v, 4)) for d, v in out]


def net_liquidity(walcl: Series, tga: Series, rrp: Series) -> Series:
    """Fed balance sheet minus the Treasury's cash account minus reverse repos, in $ billions.
    Money parked at the Treasury or in reverse repos is not out in markets."""
    out = []
    for d, total in walcl:
        t = value_on_or_before(tga, d)
        r = value_on_or_before(rrp, d)
        if t is None:
            continue
        out.append((d, total / 1000.0 - t / 1000.0 - (r or 0.0)))
    return out


def _signal(key, label, direction, value, display, change_display, rule, detail, history, good_when="up"):
    # Rating is from the point of view of risk assets (stocks): Ideal = tailwind.
    goodness = -direction if key == "I" else direction
    return {"key": key, "label": label, "direction": direction, "value": value, "display": display,
            "change": change_display, "rating": {1: "Ideal", 0: "OK", -1: "Poor"}[goodness], "rule": rule,
            "detail": detail, "history": history}


def liquidity_signal(net: Series) -> dict | None:
    ch = change_over(net, 91)
    if not ch:
        return None
    now, then, d = ch
    pct = now / then - 1 if then else 0.0
    direction = 1 if pct >= 0.015 else -1 if pct <= -0.015 else 0
    state = {1: "Rising", 0: "Flat", -1: "Falling"}[direction]
    return _signal("L", "Net liquidity", direction, now, f"${now / 1000:.2f}T", f"{pct:+.1%} in 3 months",
                   "Ideal: up 1.5%+ in 3 months · Poor: down 1.5%+",
                   f"{state}. Fed balance sheet minus the Treasury's cash account minus reverse repos: the money actually out in markets.",
                   downsample(net))


def fed_signal(dff: Series) -> dict | None:
    ch = change_over(dff, 182)
    if not ch:
        return None
    now, then, _ = ch
    delta = now - then
    direction = 1 if delta <= -0.25 else -1 if delta >= 0.25 else 0
    state = {1: "Cutting", 0: "On hold", -1: "Hiking"}[direction]
    return _signal("F", "Fed policy", direction, now, f"{now:.2f}%", f"{delta * 100:+.0f} bp in 6 months",
                   "Ideal: cut 0.25%+ in 6 months · Poor: raised 0.25%+",
                   f"{state}. Never fight the Fed: cuts add fuel to markets, hikes take it away.", downsample(dff))


def real_rate_signal(dfii10: Series) -> dict | None:
    ch = change_over(dfii10, 182)
    if not ch:
        return None
    now, then, _ = ch
    delta = now - then
    direction = 1 if delta <= -0.25 else -1 if delta >= 0.25 else 0
    state = {1: "Falling", 0: "Steady", -1: "Rising"}[direction]
    return _signal("R", "Real interest rates", direction, now, f"{now:.2f}%", f"{delta * 100:+.0f} bp in 6 months",
                   "Ideal: down 0.25%+ in 6 months · Poor: up 0.25%+",
                   f"{state}. The 10-year yield after inflation. Falling real rates help gold, long bonds and growth stocks.",
                   downsample(dfii10))


def curve_signal(t10y2y: Series, t10y3m: Series | None = None) -> dict | None:
    if not t10y2y:
        return None
    d, now = t10y2y[-1]
    start = _days_before(d, 365)
    recent_min = min(v for day, v in t10y2y if day >= start)
    short = t10y3m[-1][1] if t10y3m else None
    inverted_now = now < 0 or (short is not None and short < 0)
    if inverted_now:
        direction, state = -1, "Inverted: the bond market expects a slowdown"
    elif recent_min < 0:
        direction, state = 0, "Recently un-inverted: recessions often start after this, not during the inversion"
    else:
        direction, state = 1, "Normal: no recession warning"
    extra = f" · 10y–3m {short:+.2f}%" if short is not None else ""
    return _signal("Y", "Yield curve (10y – 2y)", direction, now, f"{now:+.2f}%", f"low of {recent_min:+.2f}% in 12 months{extra}",
                   "Ideal: positive and not inverted in the last year · Poor: inverted now",
                   state + ".", downsample(t10y2y))


def credit_signal(hy: Series) -> dict | None:
    ch = change_over(hy, 91)
    if not ch:
        return None
    now, then, _ = ch
    delta = now - then
    if delta >= 0.75 or now >= 6.0:
        direction, state = -1, "Widening or high: lenders are getting nervous"
    elif now <= 4.5 and delta <= 0.25:
        direction, state = 1, "Calm"
    else:
        direction, state = 0, "In between"
    return _signal("C", "Junk-bond spreads", direction, now, f"{now:.2f}%", f"{delta * 100:+.0f} bp in 3 months",
                   "Ideal: under 4.5% and not rising · Poor: up 0.75%+ in 3 months, or over 6%",
                   f"{state}. Extra yield on junk bonds over Treasuries; it usually widens before stocks fall.", downsample(hy))


def dollar_signal(dxy: Series) -> dict | None:
    ch = change_over(dxy, 182)
    if not ch:
        return None
    now, then, _ = ch
    pct = now / then - 1
    direction = 1 if pct <= -0.02 else -1 if pct >= 0.02 else 0
    state = {1: "Falling", 0: "Steady", -1: "Rising"}[direction]
    return _signal("D", "US dollar", direction, now, f"{now:.1f}", f"{pct:+.1%} in 6 months",
                   "Ideal: down 2%+ in 6 months · Poor: up 2%+",
                   f"{state}. A falling dollar eases money conditions worldwide and lifts gold, commodities and foreign stocks.",
                   downsample(dxy))


def inflation_signal(cpi: Series) -> dict | None:
    if len(cpi) < 13:
        return None
    d, now = cpi[-1]
    yoy = now / cpi[-13][1] - 1
    ann3 = (now / cpi[-4][1]) ** 4 - 1
    if ann3 > yoy + 0.005 and yoy > 0.025:
        direction, state = 1, "Heating up"
    elif ann3 < yoy - 0.005:
        direction, state = -1, "Cooling"
    else:
        direction, state = 0, "Steady"
    hist = [(cpi[i][0], round(cpi[i][1] / cpi[i - 12][1] - 1, 4)) for i in range(max(12, len(cpi) - 36), len(cpi))]
    return _signal("I", "Inflation", direction, yoy, f"{yoy:.1%} a year", f"{ann3:.1%} annualised over 3 months",
                   "Ideal (for stocks): cooling · Poor: last 3 months running hotter than the last year, above 2.5%",
                   f"{state}. Hot inflation keeps the Fed tight and hurts bonds; it helps commodities, energy and TIPS.", hist)


REGIME_WEIGHTS = {"L": 25, "F": 15, "R": 15, "C": 20, "Y": 10, "D": 10, "I": 5}


def regime(signals: dict[str, dict]) -> dict:
    total = score = 0.0
    for k, w in REGIME_WEIGHTS.items():
        s = signals.get(k)
        if not s:
            continue
        good = -s["direction"] if k == "I" else s["direction"]
        score += w * (good + 1) / 2
        total += w
    value = 100 * score / total if total else None
    if value is None:
        label, blurb = "Unknown", "Macro data unavailable this run."
    elif value >= 65:
        label, blurb = "Risk-on", "Liquidity is a tailwind. Druckenmiller leans into stocks and risk assets here."
    elif value >= 40:
        label, blurb = "Mixed", "Signals disagree. Druckenmiller bets small and lets price trends decide."
    else:
        label, blurb = "Risk-off", "Liquidity is draining. Defence first: T-bills, and bonds or gold if rates are falling."
    return {"score": value, "label": label, "blurb": blurb}


# ------------------------------------------------------------------ assets
def macro_fit(weights: dict[str, float], signals: dict[str, dict]) -> tuple[float | None, list[dict]]:
    num = den = 0.0
    reasons = []
    for k, w in weights.items():
        s = signals.get(k)
        if not s or not w:
            continue
        effect = w * s["direction"]
        num += effect
        den += abs(w)
        reasons.append({"signal": s["label"], "state": s["detail"].split(".")[0], "weight": w,
                        "effect": "helps" if effect > 0 else "hurts" if effect < 0 else "neutral",
                        "impact": effect})
    reasons.sort(key=lambda r: -abs(r["weight"]))
    if not den:
        return None, reasons
    return num / den, reasons


def fit_grade(fit: float | None) -> str:
    if fit is None:
        return "Neutral"
    return "Tailwind" if fit >= 0.25 else "Headwind" if fit <= -0.25 else "Neutral"


def _ret(closes: list[float], months: int) -> float | None:
    if len(closes) <= months or not closes[-1 - months]:
        return None
    return closes[-1] / closes[-1 - months] - 1


def trend(monthly: Series) -> dict | None:
    closes = [v for _, v in monthly]
    if len(closes) < 13:
        return None
    ma10 = sum(closes[-10:]) / 10
    r = {m: _ret(closes, m) for m in (1, 3, 6, 12)}
    above = closes[-1] > ma10
    pts = int(above) + sum(1 for m in (3, 6, 12) if (r[m] or 0) > 0)
    grade = "Uptrend" if pts >= 3 and above else "Downtrend" if pts <= 1 else "Flat"
    return {"grade": grade, "points": pts, "above_ma10": above, "ma10": ma10, "price": closes[-1],
            "r1": r[1], "r3": r[3], "r6": r[6], "r12": r[12],
            "momentum": sum(x for x in (r[3], r[6], r[12]) if x is not None) / 3}


def cash_trend(tbill_yield: float | None, inflation_yoy: float | None) -> dict | None:
    """T-bills don't trend; what matters is whether they pay more than inflation."""
    if tbill_yield is None or inflation_yoy is None:
        return None
    real = tbill_yield / 100 - inflation_yoy
    grade = "Uptrend" if real >= 0.005 else "Downtrend" if real < 0 else "Flat"
    return {"grade": grade, "points": {"Uptrend": 4, "Flat": 2, "Downtrend": 0}[grade], "real_yield": real,
            "tbill_yield": tbill_yield / 100}


def soros_flag(monthly: Series) -> dict | None:
    """Reflexivity: price far from its 3-year average by this asset's own standards, with the move
    still speeding up. Booms and busts feed on themselves and overshoot."""
    closes = [v for _, v in monthly]
    if len(closes) < 48:
        return None
    devs = []
    for i in range(35, len(closes)):
        ma = sum(closes[i - 35:i + 1]) / 36
        devs.append(closes[i] / ma - 1)
    dev = devs[-1]
    pct = sum(1 for x in devs if x <= dev) / len(devs) * 100
    r3, r6, r12 = _ret(closes, 3), _ret(closes, 6), _ret(closes, 12)
    # The last 6 months are rising at least as fast as the last 12 (annual pace, small tolerance).
    accelerating = r6 is not None and r12 is not None and r6 > 0 and (1 + r6) ** 2 >= (1 + r12) * 0.98
    out = {"deviation": dev, "percentile": pct, "accelerating": accelerating, "stage": None, "text": None}
    if dev >= 0.25 and pct >= 90:
        if accelerating and (r3 or 0) > 0:
            out["stage"] = "Boom"
            out["text"] = (f"{dev:.0%} above its 3-year average, higher than {pct:.0f}% of its history, and still climbing at full speed. "
                           "Soros would say a self-reinforcing boom: it can run further than seems sensible, then reverse hard. "
                           "Ride it with a stop, not with conviction.")
        else:
            out["stage"] = "Boom fading"
            out["text"] = (f"{dev:.0%} above its 3-year average, near the top of its history, but the climb has slowed. "
                           "Soros's 'moment of truth': the boom may be running out of believers.")
    elif dev <= -0.2 and pct <= 10:
        if (r3 or 0) < 0:
            out["stage"] = "Bust"
            out["text"] = (f"{abs(dev):.0%} below its 3-year average, lower than {100 - pct:.0f}% of its history, and still falling. "
                           "A self-reinforcing bust: selling begets selling and it can overshoot on the way down too.")
        else:
            out["stage"] = "Bust easing"
            out["text"] = (f"{abs(dev):.0%} below its 3-year average but the fall has paused. "
                           "Busts often end when the selling exhausts itself; watch for the trend to turn.")
    return out


MATRIX = {
    ("Tailwind", "Uptrend"): "Overweight",
    ("Neutral", "Uptrend"): "Trend only",
    ("Tailwind", "Flat"): "Early: wait for price",
    ("Headwind", "Uptrend"): "Fragile rally",
    ("Neutral", "Flat"): "Neutral",
    ("Tailwind", "Downtrend"): "Price disagrees",
    ("Neutral", "Downtrend"): "Underweight",
    ("Headwind", "Flat"): "Underweight",
    ("Headwind", "Downtrend"): "Avoid",
}
VERDICT_RANK = {"Overweight": 1, "Trend only": 2, "Early: wait for price": 3, "Fragile rally": 4, "Neutral": 5,
                "Price disagrees": 6, "Underweight": 7, "Avoid": 8}
VERDICT_BLURB = {
    "Overweight": "Macro tailwind and the price is confirming it. This is where Druckenmiller bets big.",
    "Trend only": "Price is rising but the macro picture is neutral. Hold a smaller position and follow the trend.",
    "Early: wait for price": "The macro case is there but price hasn't turned yet. He'd wait for confirmation.",
    "Fragile rally": "Rising against a macro headwind. Rallies like this can end suddenly; tighten your exit.",
    "Neutral": "Nothing to do here right now.",
    "Price disagrees": "The macro case says yes but price keeps falling. He respects the price: stay out until it turns.",
    "Underweight": "Weak trend or macro headwind. Own little or none.",
    "Avoid": "Macro headwind and a falling price. A short candidate for a macro fund; for most people, simply avoid.",
}


CASH_BLURB = {
    "Overweight": "Liquidity is draining and T-bills pay more than inflation. Cash is the position: you are paid to wait for a fat pitch.",
    "Trend only": "T-bills pay more than inflation, so cash is a fine place to wait, but the macro picture isn't calling for defence.",
    "Fragile rally": "T-bills pay more than inflation, but the macro signals favour risk assets. Keep only the cash you need to wait for your setups.",
}


def verdict(fit_g: str, trend_g: str) -> str:
    return MATRIX[(fit_g, trend_g)]


def conviction(fit: float | None, trend_points: int, rs_pct: float) -> float:
    return 45 * ((fit or 0) + 1) / 2 + 35 * trend_points / 4 + 20 * rs_pct


def evaluate_assets(prices: dict[str, Series], signals: dict[str, dict], tbill_yield: float | None,
                    inflation_yoy: float | None, as_of: dict[str, str] | None = None) -> list[dict]:
    rows = []
    for ticker, meta in ASSETS.items():
        monthly = prices.get(ticker)
        if not monthly:
            continue
        tr = trend(monthly)
        if tr is None:
            continue
        if meta["cls"] == "T-bills (cash)":
            ct = cash_trend(tbill_yield, inflation_yoy)
            if ct:
                tr = {**tr, **{k: v for k, v in ct.items()}}
        fit, reasons = macro_fit(meta["w"], signals)
        rows.append({"ticker": ticker, "name": meta["name"], "asset_class": meta["cls"], "fit": fit,
                     "fit_grade": fit_grade(fit), "trend": tr, "reasons": reasons, "soros": soros_flag(monthly),
                     "price": monthly[-1][1], "price_as_of": (as_of or {}).get(ticker, monthly[-1][0]),
                     "how_to_buy": meta.get("how_to_buy"),
                     "history": [(d, round(v, 4)) for d, v in monthly[-120:]]})
    moms = sorted(r["trend"]["momentum"] for r in rows)
    for r in rows:
        m = r["trend"]["momentum"]
        rs = (sum(1 for x in moms if x <= m) - 1) / max(1, len(moms) - 1)
        r["relative_strength"] = rs
        r["verdict"] = verdict(r["fit_grade"], r["trend"]["grade"])
        r["verdict_rank"] = VERDICT_RANK[r["verdict"]]
        r["verdict_blurb"] = (CASH_BLURB.get(r["verdict"]) if r["asset_class"] == "T-bills (cash)" else None) or VERDICT_BLURB[r["verdict"]]
        r["score"] = conviction(r["fit"], r["trend"]["points"], rs)
        r["playbook"] = PLAYBOOK.get(r["asset_class"])
        r["manual_checklist"] = CHECKLIST
    rows.sort(key=sort_key)
    # "Put all your eggs in one basket and watch the basket": only the strongest few overweights
    # are his kind of concentrated bet.
    for r in [r for r in rows if r["verdict"] == "Overweight"][:BEST_BETS]:
        r["best_bet"] = True
    return rows


BEST_BETS = 5


def sort_key(r: dict):
    return (r["verdict_rank"], -r["score"], r["ticker"])


def summary_row(r: dict) -> dict:
    t = r["trend"]
    s = r.get("soros") or {}
    return {"ticker": r["ticker"], "name": r["name"], "asset_class": r["asset_class"], "verdict": r["verdict"],
            "verdict_rank": r["verdict_rank"], "fit": r["fit"], "fit_grade": r["fit_grade"], "trend_grade": t["grade"],
            "score": r["score"], "r3": t.get("r3"), "r6": t.get("r6"), "r12": t.get("r12"), "above_ma10": t.get("above_ma10"),
            "soros": s.get("stage"), "price": r["price"], "best_bet": bool(r.get("best_bet"))}


# ------------------------------------------------------------------ 13F holdings
DUQUESNE_CIK = 1536411


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_13f_xml(text: str) -> list[dict]:
    """Information table of a 13F-HR. Values are in dollars (filings since 2023)."""
    try:
        root = ET.fromstring(text.encode() if isinstance(text, str) else text)
    except ET.ParseError:
        return []
    out = []
    for el in root.iter():
        if _local(el.tag) != "infoTable":
            continue
        rec = {}
        for child in el.iter():
            name = _local(child.tag)
            if name in ("nameOfIssuer", "titleOfClass", "cusip", "value", "sshPrnamt", "sshPrnamtType", "putCall"):
                rec[name] = (child.text or "").strip()
        try:
            out.append({"issuer": rec.get("nameOfIssuer", ""), "title": rec.get("titleOfClass", ""),
                        "cusip": rec.get("cusip", "").upper(), "value": float(rec.get("value") or 0),
                        "shares": float(rec.get("sshPrnamt") or 0), "share_type": rec.get("sshPrnamtType", "SH"),
                        "put_call": rec.get("putCall") or None})
        except ValueError:
            continue
    return out


def aggregate(rows: list[dict]) -> dict[tuple, dict]:
    agg: dict[tuple, dict] = {}
    for r in rows:
        k = (r["cusip"], r["put_call"])
        if k in agg:
            agg[k]["value"] += r["value"]
            agg[k]["shares"] += r["shares"]
        else:
            agg[k] = dict(r)
    return agg


def compare_holdings(now: list[dict], before: list[dict] | None) -> tuple[list[dict], list[dict]]:
    """Latest holdings with weight and change vs the previous filing, plus positions sold out."""
    cur, prev = aggregate(now), aggregate(before or [])
    total = sum(r["value"] for r in cur.values() if not r["put_call"]) or 1.0
    out = []
    for k, r in cur.items():
        p = prev.get(k)
        if before is None:
            change = None
        elif not p:
            change = "New"
        elif p["shares"] and abs(r["shares"] / p["shares"] - 1) >= 0.05:
            change = f"{'Added' if r['shares'] > p['shares'] else 'Trimmed'} {abs(r['shares'] / p['shares'] - 1):.0%}"
        else:
            change = "Unchanged"
        out.append({**r, "weight": None if r["put_call"] else r["value"] / total, "change": change})
    out.sort(key=lambda r: -r["value"])
    sold = sorted(({"issuer": p["issuer"], "cusip": p["cusip"], "put_call": p["put_call"], "value_before": p["value"]}
                   for k, p in prev.items() if k not in cur), key=lambda r: -r["value_before"])
    return out, sold


_SUFFIX = re.compile(r"\b(INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LLC|LP|NV|SA|AG|HOLDINGS?|GROUP|"
                     r"CLASS [A-Z]|CL [A-Z]|COM|NEW|THE|DEL|/DE/?|ORD|SHS)\b")


def normalize_name(name: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", (name or "").upper().replace("&", " AND "))
    s = _SUFFIX.sub(" ", s)
    return " ".join(s.split())


def match_by_name(holdings: list[dict], listings) -> None:
    """Fallback ticker match: exact match on the normalized company name in SEC's ticker list."""
    index: dict[str, str] = {}
    for l in listings or []:
        index.setdefault(normalize_name(l.name), l.ticker)
    for h in holdings:
        if not h.get("ticker"):
            t = index.get(normalize_name(h["issuer"]))
            if t:
                h["ticker"] = t


@dataclass
class Filing:
    accession: str
    filed: str
    period: str


def latest_13f_filings(submissions: dict, n: int = 2) -> list[Filing]:
    rec = (submissions or {}).get("filings", {}).get("recent", {})
    out = []
    for form, acc, filed, period in zip(rec.get("form", []), rec.get("accessionNumber", []),
                                         rec.get("filingDate", []), rec.get("reportDate", [])):
        if form in ("13F-HR", "13F-HR/A"):
            if form == "13F-HR/A" or any(f.period == period for f in out):
                continue  # amendments can be partial; keep the original report per quarter
            out.append(Filing(acc, filed, period))
        if len(out) >= n:
            break
    return out


# ------------------------------------------------------------------ fetching
FIGI_URL = "https://api.openfigi.com/v3/mapping"
OPENFIGI_HOSTS = {"api.openfigi.com": 2.5}


class Druckenmiller:
    def __init__(self, fetcher, prices=None):
        self.f = fetcher
        self.prices = prices

    def fred(self, series_id: str, years: int = 6) -> Series:
        start = (date.today() - timedelta(days=365 * years)).isoformat()
        text = self.f.get_text(FRED_CSV, params={"id": series_id, "cosd": start})
        return parse_fred_csv(text or "")

    def signals(self) -> tuple[dict[str, dict], dict]:
        raw = {k: self.fred(k, 20 if k == "CPIAUCSL" else 6) for k in SERIES}
        missing = [k for k, v in raw.items() if not v]
        if missing:
            log.warning("Druckenmiller: FRED series unavailable: %s", ", ".join(missing))
        net = net_liquidity(raw["WALCL"], raw["WTREGEN"], raw["RRPONTSYD"])
        sigs = [liquidity_signal(net), fed_signal(raw["DFF"]), real_rate_signal(raw["DFII10"]),
                curve_signal(raw["T10Y2Y"], raw["T10Y3M"]), credit_signal(raw["BAMLH0A0HYM2"]),
                dollar_signal(raw["DTWEXBGS"]), inflation_signal(raw["CPIAUCSL"])]
        out = {s["key"]: s for s in sigs if s}
        for k, sid in (("L", "WALCL"), ("F", "DFF"), ("R", "DFII10"), ("Y", "T10Y2Y"), ("C", "BAMLH0A0HYM2"),
                       ("D", "DTWEXBGS"), ("I", "CPIAUCSL")):
            if k in out:
                out[k]["as_of"] = raw[sid][-1][0] if raw[sid] else None
                out[k]["series"] = sid
        extra = {"tbill_yield": raw["DTB3"][-1][1] if raw["DTB3"] else None,
                 "tbill_as_of": raw["DTB3"][-1][0] if raw["DTB3"] else None,
                 "inflation_yoy": out["I"]["value"] if "I" in out else None, "missing_series": missing}
        return out, extra

    def monthly(self, symbol: str, years: int = 15) -> Series:
        """Monthly closes with dividends reinvested (total return), oldest first."""
        try:
            import yfinance as yf
            df = yf.Ticker(symbol).history(period=f"{years}y", interval="1mo", auto_adjust=True)
            out = []
            for idx, row in df.iterrows():
                c = row.get("Close")
                if c is not None and c == c:
                    out.append((idx.date().isoformat(), float(c)))
            if out:
                return out
        except Exception as exc:  # yfinance raises many error types
            log.debug("yfinance %s failed: %s", symbol, exc)
        if self.prices is not None:
            ph = self.prices.history(symbol, years)
            if ph:
                return list(ph.monthly)
        return []

    def holdings(self, listings=None, cache_dir=None, cik: int = DUQUESNE_CIK,
                 filer: str = "Duquesne Family Office LLC") -> dict | None:
        """A manager's latest 13F positions (and what changed since the one before). Used for
        Duquesne here and for Fundsmith by the Terry Smith module."""
        from .sec import SUBMISSIONS_URL
        subs = self.f.get_json(SUBMISSIONS_URL.format(cik=cik), ttl=12 * 3600)
        filings = latest_13f_filings(subs, 2)
        if not filings:
            log.warning("No 13F filings found for %s", filer)
            return None
        tables = []
        for fl in filings:
            tables.append(self._info_table(fl, cik))
        if not tables[0]:
            return None
        rows, sold = compare_holdings(tables[0], tables[1] if len(tables) > 1 and tables[1] else None)
        self._map_tickers(rows + sold, cache_dir)
        match_by_name(rows + sold, listings)
        fl = filings[0]
        acc = fl.accession.replace("-", "")
        return {"filer": filer, "cik": cik, "period": fl.period, "filed": fl.filed,
                "previous_period": filings[1].period if len(filings) > 1 else None,
                "url": f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{fl.accession}-index.html",
                "total_value": sum(r["value"] for r in rows if not r["put_call"]), "positions": rows, "sold": sold}

    def _info_table(self, fl: Filing, cik: int = DUQUESNE_CIK) -> list[dict]:
        acc = fl.accession.replace("-", "")
        base = f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/"
        idx = self.f.get_json(base + "index.json", ttl=30 * 24 * 3600)
        names = [i.get("name", "") for i in ((idx or {}).get("directory", {}).get("item", []))]
        xmls = [n for n in names if n.lower().endswith(".xml") and n.lower() != "primary_doc.xml"]
        for n in xmls:
            text = self.f.get_text(base + n)
            rows = parse_13f_xml(text or "")
            if rows:
                return rows
        log.warning("No 13F information table in %s", fl.accession)
        return []

    def _map_tickers(self, rows: list[dict], cache_dir=None) -> None:
        """CUSIP -> ticker via OpenFIGI's free mapping API (no key: 10 per request). Cached."""
        import json
        from pathlib import Path
        path = Path(cache_dir) / "figi.json" if cache_dir else None
        known: dict[str, str | None] = {}
        if path and path.exists():
            try:
                known = json.loads(path.read_text())
            except (OSError, ValueError):
                known = {}
        todo = sorted({r["cusip"] for r in rows if r.get("cusip") and r["cusip"] not in known})
        for i in range(0, len(todo), 10):
            batch = todo[i:i + 10]
            try:
                self.f._wait_turn("api.openfigi.com")
                resp = self.f.session.post(FIGI_URL, json=[{"idType": "ID_CUSIP", "idValue": c, "exchCode": "US"} for c in batch],
                                           timeout=20, headers={"Content-Type": "application/json"})
                if resp.status_code != 200:
                    log.info("OpenFIGI returned %s; using name matching for the rest", resp.status_code)
                    break
                for c, res in zip(batch, resp.json()):
                    data = (res or {}).get("data") or []
                    known[c] = data[0].get("ticker") if data else None
            except Exception as exc:
                log.info("OpenFIGI unavailable (%s); using name matching", exc)
                break
        for r in rows:
            t = known.get(r.get("cusip"))
            if t:
                r["ticker"] = t.replace("/", ".")
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(known))


def build(fetcher, prices=None, listings=None, cache_dir=None, tickers: list[str] | None = None) -> dict:
    d = Druckenmiller(fetcher, prices)
    signals, extra = d.signals()
    reg = regime(signals)
    universe = tickers or list(ASSETS)
    series = {}
    for t in universe:
        if t in ASSETS:
            s = d.monthly(t)
            if s:
                series[t] = s
            else:
                log.warning("Druckenmiller: no prices for %s", t)
    assets = evaluate_assets(series, signals, extra["tbill_yield"], extra["inflation_yoy"])
    try:
        holdings = d.holdings(listings, cache_dir)
    except Exception as exc:  # holdings are a bonus; never fail the module for them
        log.warning("Druckenmiller holdings failed: %s", exc)
        holdings = None
    return {"signals": signals, "regime": reg, "extra": extra, "assets": assets, "holdings": holdings,
            "missing_assets": [t for t in universe if t in ASSETS and t not in series]}

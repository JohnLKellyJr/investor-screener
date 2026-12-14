"""Plain-English summary box for stocks that at least one investor rates good or close to good.

It reads the finished Buffett, Lynch and Young Buffett results for one company and says, in a few
sentences, what kind of business it is, why it scores well, and what the catch is. Each investor's own
verdict is listed; nothing is averaged or blended."""
from __future__ import annotations

import re

from .buffett import pct

# verdict_rank -> tone, per module. "good" = a buy verdict, "near" = close to one.
TONES = {
    "buffett": {1: "good", 2: "good", 3: "near", 4: "near"},
    "lynch": {1: "good", 2: "near", 3: "near"},
    "young": {1: "good", 2: "good", 3: "near", 4: "near"},
    "compounders": {1: "good", 2: "good", 3: "near"},
    "smith": {1: "good", 2: "near", 3: "near"},
    "sleep": {1: "good", 2: "near", 3: "near"},
    "akre": {1: "good", 2: "near", 3: "near"},
}
NAMES = {"buffett": "Buffett", "lynch": "Lynch", "young": "Young Buffett", "compounders": "Compounders", "smith": "Terry Smith",
         "sleep": "Nick Sleep", "akre": "Chuck Akre"}
ORDER = ("buffett", "lynch", "young", "compounders", "smith", "sleep", "akre")
MAX_POINTS = 4

# Poor ratings worth turning into a plain-English catch: key -> sentence (display value filled in).
POOR_TEXT = {
    "roe_median": "Returns on shareholders' money are low ({d} median ROE).",
    "eps_growth": "Earnings have grown slowly ({d} a year over 10 years).",
    "eps_years_up": "Earnings went up in only {d} years: an uneven record.",
    "share_change_5y": "The share count is rising ({d} over 5 years), so each share owns less.",
    "share_change_10y": "The share count rose {d} over 10 years (dilution).",
    "one_dollar_test": "Profits kept in the business have added little market value ({d}).",
    "sbc_to_earnings": "A large share of profit is paid out as stock to staff ({d}).",
    "recent_trend": "Earnings over the last 12 months are down {d} on the last annual report.",
    "recent_earnings": "Earnings over the last 12 months are down {d} on the last annual report.",
    "debt_to_equity": "Debt is high for Lynch's taste ({d} debt to equity).",
    "net_cash": "Cash covers little of the debt.",
    "pe_vs_history": "The P/E is above its own usual level ({d}).",
    "peak_earnings": "Earnings are far above their 10-year median ({d}): good years for lenders and insurers don't last.",
    "roa": "Return on assets is thin ({d}), leaving little room for bad loans.",
    "combined_ratio": "The insurer has lost money on its policies in some years ({d}).",
    "steady_growth": "Earnings grew in only {d} of the last 5 years.",
    "buybacks": "The share count is rising ({d}).",
    "payout": "The dividend takes most of the profit ({d}).",
    "current_ratio": "Current assets barely cover short-term bills ({d}).",
    "debt_vs_working_capital": "Long-term debt is large next to working capital ({d}).",
    "earnings_record": "Profitable in only {d}.",
}

CATEGORY_WORD = {"Fast grower": "fast-growing", "Stalwart": "stalwart", "Slow grower": "slow-growing",
                 "Cyclical": "cyclical", "Turnaround": "turnaround", "Asset play": "asset-rich"}
DOWN_KEYS = {"recent_trend", "recent_earnings"}   # "down {d}": show the drop without a minus sign

FINANCIAL_CATCH = ("Financial company: profits ride on borrowed money and the credit cycle, which is why the "
                   "whole sector trades at low P/Es. One bad year (loan losses, a housing slump, a catastrophe) "
                   "can undo several good ones, so a low P/E here is normal, not a sure bargain.")
ASSET_MANAGER_CATCH = ("Fund manager: revenue is a fee on clients' money, which can be withdrawn at any time. It rises and "
                       "falls with markets and fund flows, and the industry is losing ground to low-fee index funds.")
MORTGAGE_CATCH = ("Mortgage and surety insurers were hit hard in the 2008 housing crash. The 10 years of data here "
                  "cover only good years for housing, so this record has not been tested by a downturn.")


def _tone(module: str, res: dict | None) -> str | None:
    if not res:
        return None
    if module == "buffett" and not res.get("passed_knockouts"):
        return None
    return TONES[module].get(res.get("verdict_rank"))


def _first_sentence(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def _metric(res: dict | None, key: str) -> dict | None:
    if not res:
        return None
    for m in res.get("metrics", []) + ((res.get("valuation") or {}).get("lines") or []):
        if m.get("key") == key:
            return m
    return None


def _noun(res: dict) -> str:
    kind = res.get("kind")
    if kind == "bank":
        return "bank or lender"
    if kind == "insurer":
        return "insurer"
    return "financial company" if res.get("sector_group") == "Financials" else "company"


def _headline(b: dict | None, l: dict | None, y: dict | None, c: dict | None = None, s: dict | None = None,
              sl: dict | None = None, ak: dict | None = None) -> str:
    base = b or l or y or c or s or sl or ak
    noun = _noun(base)
    cat = CATEGORY_WORD.get((l or {}).get("category"))
    lead = f"A {cat} {noun}" if cat else f"A {noun}"
    lead = ("An" + lead[1:]) if lead[2:3].lower() in "aeiou" else lead
    bits = []
    roe = _metric(b, "roe_median")
    if roe and roe.get("value") is not None:
        bits.append(f"earning {roe['display']} a year on shareholders' money (10-year median)")
    elif s and s.get("roce") is not None:
        bits.append(f"earning {pct(s['roce'], 0)} a year on the capital it uses")
    elif ak and ak.get("roic") is not None:
        bits.append(f"earning {pct(ak['roic'], 0)} a year after tax on the capital it uses")
    g = (l or {}).get("growth_used")
    if g is not None and g > 0:
        bits.append(f"with earnings up about {pct(g)} a year")
    pe = (l or {}).get("pe") or (y or {}).get("pe")
    if pe:
        bits.append(f"priced at {pe:.1f}× earnings")
    if (y or {}).get("net_net"):
        bits.append("selling below its net current assets")
    if not bits:
        return lead + "."
    body = ", ".join(bits[:-1]) + (" and " if len(bits) > 1 else "") + bits[-1]
    return f"{lead} {body}."


def _strengths(b: dict | None, l: dict | None, y: dict | None, c: dict | None = None, s: dict | None = None,
               sl: dict | None = None, ak: dict | None = None) -> list[str]:
    out: list[str] = []
    if s and _tone("smith", s):
        bits = [f"{pct(s[k], 0)} {w}" for k, w in (("roce", "return on capital"), ("gross_margin", "gross margin"),
                                                   ("cash_conversion", "of profit turned into cash")) if s.get(k) is not None]
        if bits:
            lead = "Terry Smith quality" + (" at a fair price" if s.get("price_ok") else "")
            out.append(f"{lead}: " + ", ".join(bits) + ".")
    if c and _tone("compounders", c):
        bits = []
        if c.get("roic") is not None:
            bits.append(f"{pct(c['roic'])} return on capital")
        if c.get("revenue_growth") is not None:
            bits.append(f"sales up {pct(c['revenue_growth'])} a year")
        if bits:
            out.append("Compounder traits: " + " and ".join(bits) + ("; both growth engines running." if c.get("twin_engines") else "."))
    if b and b.get("passed_knockouts"):
        v = b.get("valuation") or {}
        if b.get("quality_grade") == "Wonderful":
            out.append(f"Buffett quality: passes every knockout test and scores {b['quality_score']:.0f}/100 "
                       "(steady high returns, sound balance sheet).")
        mos = v.get("margin_of_safety")
        if mos is not None and mos >= 0.15:
            out.append(f"Buffett value: the price is about {mos:.0%} below the estimated value of the business.")
    if l:
        pm = _metric(l, "peg")
        if pm and pm.get("rating") == "Ideal" and pm.get("value") is not None:
            out.append(f"Lynch price: PEG {pm['value']:.2f}, so the P/E is low next to its growth plus dividend.")
        if (l.get("story_score") or 0) >= 80:
            out.append(f"Lynch story: {l['story_score']:.0f}/100 on his checks (steady growth, balance sheet, buybacks).")
        ins = _metric(l, "insiders")
        if ins and ins.get("rating") == "Ideal":
            out.append(f"Insiders have been buying shares: {ins['display']}.")
    if y:
        if y.get("net_net"):
            out.append("Graham net-net: the price is below cash, receivables and inventory minus every debt.")
        ptb = y.get("price_to_tangible_book")
        if ptb is not None and ptb <= 1.0 and not y.get("net_net"):
            out.append(f"Trades at {ptb:.2f}× tangible book value (what the assets are worth on paper).")
        rec = _metric(y, "earnings_record")
        if rec and rec.get("rating") == "Ideal" and not b:
            out.append(f"Profitable in {rec['display']} years.")
    if ak and _tone("akre", ak):
        bits = [f"{pct(ak[k], 0)} {w}" for k, w in (("roic", "return on capital"), ("incremental_roic", "on new capital"),
                                                    ("eps_growth", "EPS growth a year")) if ak.get(k) is not None]
        legs = len(ak.get("legs_up") or [])
        if bits:
            out.append(f"Chuck Akre: {legs} of 3 legs standing, " + ", ".join(bits) + ".")
    if sl and _tone("sleep", sl):
        bits = []
        if sl.get("revenue_growth") is not None:
            bits.append(f"sales up {pct(sl['revenue_growth'], 0)} a year")
        if sl.get("margin_change") is not None and sl["margin_change"] <= 0.01:
            bits.append("margins held flat or lower while growing")
        if bits:
            out.append("Nick Sleep's scale economies: " + " with ".join(bits[:2]) + ".")
    up = _metric(b, "eps_years_up")
    if up and up.get("rating") == "Ideal":
        out.append(f"Earnings grew in {up['display']} years.")
    return out[:MAX_POINTS]


def _catches(b: dict | None, l: dict | None, y: dict | None, c: dict | None = None, s: dict | None = None,
             sl: dict | None = None, ak: dict | None = None) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()

    def add(text: str):
        key = text.split(":")[0].strip().lower()[:40]
        if key not in seen:
            seen.add(key)
            out.append(text)

    base = b or l or y or c or s or sl or ak
    if base.get("sic") == 6282:   # investment advice: a fee business, not a lender
        add(ASSET_MANAGER_CATCH)
    elif base.get("sector_group") == "Financials":
        add(FINANCIAL_CATCH)
        if base.get("sic") == 6351:
            add(MORTGAGE_CATCH)
    if b and not b.get("passed_knockouts"):
        failed = [k["label"] for k in b.get("knockouts", []) if not k.get("passed")]
        if failed:
            add(f"Fails Buffett's knockout test: {failed[0].rstrip('.')}.")
    for flag in ((y or {}).get("flags") or []) + ((c or {}).get("flags") or []) + ((s or {}).get("flags") or []) \
            + ((sl or {}).get("flags") or []) + ((ak or {}).get("flags") or []):
        add(_first_sentence(flag))
    if s and _tone("smith", s) and not s.get("price_ok"):
        fy = s.get("fcf_yield")
        add("Terry Smith would wait for a better price: the free cash flow yield is "
            + (f"{pct(fy, 1)}." if fy is not None else "not meaningful."))
    if ak and ak.get("missing_leg") and _tone("akre", ak):
        add(f"Akre's missing leg: {ak['missing_leg'].lower()}.")
    for res in (b, l, y, c, s, sl, ak):
        for w in (res or {}).get("warnings", []):
            add(_first_sentence(w))
    for res in (b, l, y):
        for m in (res or {}).get("metrics", []):
            key = m.get("key")
            if m.get("rating") != "Poor" or key not in POOR_TEXT:
                continue
            if key in DOWN_KEYS and any(c.startswith(("Recent earnings falling", "Earnings collapsing")) for c in out):
                continue   # already said by a warning
            d = m.get("display") or "n/a"
            add(POOR_TEXT[key].format(d=d.lstrip("-") if key in DOWN_KEYS else d))
    return out[:MAX_POINTS]


def build(b: dict | None, l: dict | None, y: dict | None, c: dict | None = None, s: dict | None = None,
          sl: dict | None = None, ak: dict | None = None) -> dict | None:
    """The summary for one company, or None when no investor rates it good or close to good."""
    res = {"buffett": b, "lynch": l, "young": y, "compounders": c, "smith": s, "sleep": sl, "akre": ak}
    tones = {k: _tone(k, r) for k, r in res.items()}
    if not any(tones.values()):
        return None
    views = []
    for key in ORDER:
        r = res[key]
        if not r:
            continue
        verdict = r.get("verdict") if (key != "buffett" or r.get("passed_knockouts")) else "Knocked out"
        views.append({"module": key, "name": NAMES[key], "verdict": verdict, "tone": tones[key] or "other"})
    good = [NAMES[k] for k in ORDER if tones[k] == "good"]
    near = [NAMES[k] for k in ORDER if tones[k] == "near"]
    catches = _catches(b, l, y, c, s, sl, ak)
    if good:
        verdict_line = f"Rated a buy by {_names(good)} rules" + (f", and close to one by {_names(near)}" if near else "") + "."
    else:
        verdict_line = f"Close to a buy by {_names(near)} rules, but not there yet."
    return {
        "headline": _headline(b, l, y, c, s, sl, ak),
        "verdict_line": verdict_line,
        "views": views,
        "good": _strengths(b, l, y, c, s, sl, ak) or ["Passes the screen's main tests; see each investor's page for the numbers."],
        "catch": catches or ["No major red flags in the numbers. Still read the latest annual report before buying."],
    }


def _names(names: list[str]) -> str:
    """'Buffett's', 'Buffett and Lynch's', 'Buffett, Lynch and the Compounders'."""
    shown = [("the Compounders" if n == "Compounders" else n) for n in names]
    joined = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
    return joined if joined.endswith("Compounders") else joined + "'s"


def attach(results: dict[str, list[dict]]) -> int:
    """Add a "summary" to every module's result for each company that earns one. Returns how many."""
    by = {m: {r["ticker"]: r for r in results.get(m, [])} for m in ORDER}
    tickers = set().union(*(set(v) for v in by.values()))
    n = 0
    for t in tickers:
        rs = [by[m].get(t) for m in ORDER]
        s = build(*rs)
        if s:
            n += 1
        for r in rs:
            if r is not None:
                r["summary"] = s
    return n

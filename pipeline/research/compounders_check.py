"""Which traits came before strong earnings growth? The check behind the Compounders cutoffs.

Uses only the annual history already published in data/ (no network):

    python pipeline/research/compounders_check.py

For each start year it looks at what a company's record showed at the time (from 2016 up to that
year), then at what its earnings per share did up to 2025. "Kept compounding" = EPS grew 15%+ a
year. "Went backwards" = EPS lower than at the start, or a loss.

Limits: this measures the business, not the share price, because data/ holds no old prices. It
only sees companies still listed today, so failures that were delisted are missing. The three start
years overlap, so they are not three independent tests, and the best group is small.
"""
from __future__ import annotations

import json
from pathlib import Path
from statistics import median

DATA = Path(__file__).resolve().parents[2] / "data"
FIRST, END, STARTS = 2016, 2025, (2019, 2020, 2021)


def load() -> dict:
    out: dict = {}
    for module in ("young_buffett", "terry_smith", "compounders", "buffett"):
        for f in (DATA / module).glob("*.json"):
            d = json.loads(f.read_text())
            sic = d.get("sic")
            if d.get("kind") != "company" or sic is None or 6000 <= sic <= 6799 or 4900 <= sic <= 4991:
                continue
            years = out.setdefault(d["ticker"], {})
            for r in d.get("history") or []:
                years.setdefault(r["fy"], {}).update({k: v for k, v in r.items() if v is not None})
    return out


def growth(a, b, n):
    return (b / a) ** (1 / n) - 1 if a and b and a > 0 and b > 0 else None


def panel(companies: dict, start: int) -> list[dict]:
    rows = []
    for ticker, y in companies.items():
        if not all(k in y for k in (FIRST, start, END)):
            continue
        first, now, end = y[FIRST], y[start], y[END]
        if (now.get("revenue") or 0) < 20e6 or not first.get("revenue"):
            continue
        if now.get("eps") is None or end.get("eps") is None or (now.get("net_income") or 0) <= 0 or now["eps"] <= 0:
            continue
        roic = [y[k]["roic"] for k in range(FIRST, start + 1) if y.get(k, {}).get("roic") is not None]
        later = growth(now["eps"], end["eps"], END - start)
        rows.append({
            "ticker": ticker, "roic": median(roic) if roic else -9,
            "sales": growth(first["revenue"], now["revenue"], start - FIRST),
            "eps": growth(first.get("eps"), now["eps"], start - FIRST),
            "capital": growth(first.get("invested_capital"), now.get("invested_capital"), start - FIRST),
            "gm": now.get("gross_margin"),
            "won": later is not None and later >= 0.15, "lost": end["eps"] < now["eps"],
        })
    return rows


def between(key, lo, hi=9e9):
    return lambda r: r[key] is not None and lo <= r[key] < hi


def engines(r):
    return r["roic"] >= 0.15 and (r["sales"] or 0) >= 0.12 and (r["eps"] or 0) >= 0.10


GROUPS = [
    ("All profitable companies", lambda r: True),
    ("ROIC under 12%", between("roic", -9, 0.12)),
    ("ROIC 15%+", between("roic", 0.15)),
    ("Sales growth 8-12%", between("sales", 0.08, 0.12)),
    ("Sales growth 12-20%", between("sales", 0.12, 0.20)),
    ("Sales growth 20-30%", between("sales", 0.20, 0.30)),
    ("Past EPS growth 10-40%", between("eps", 0.10, 0.40)),
    ("Past EPS growth above 40%", between("eps", 0.40)),
    ("Capital grew 12%+ a year", between("capital", 0.12)),
    ("Gross margin 50%+", between("gm", 0.50)),
    ("Old 'making' rule: ROIC 12%+, sales 8%+", lambda r: r["roic"] >= 0.12 and (r["sales"] or 0) >= 0.08),
    ("New 'making' rule: ROIC 12%+, sales 12%+", lambda r: r["roic"] >= 0.12 and (r["sales"] or 0) >= 0.12),
    ("Engines: ROIC 15%+, sales 12%+, EPS 10%+", engines),
    ("Engines, gross margin under 50%", lambda r: engines(r) and r["gm"] is not None and r["gm"] < 0.50),
    ("Engines, gross margin 50%+", lambda r: engines(r) and (r["gm"] or 0) >= 0.50),
]


def main() -> None:
    companies = load()
    panels = {s: panel(companies, s) for s in STARTS}
    print(f"{'Kept compounding / went backwards (n)':44s}" + "".join(f"{f'{s} to {END}':>20s}" for s in STARTS))
    for name, test in GROUPS:
        cells = []
        for s in STARTS:
            g = [r for r in panels[s] if test(r)]
            cells.append(f"{sum(r['won'] for r in g) / len(g):.0%} / {sum(r['lost'] for r in g) / len(g):.0%} ({len(g)})" if g else "-")
        print(f"{name:44s}" + "".join(f"{c:>20s}" for c in cells))
    best = {s: {r["ticker"]: r["won"] for r in panels[s] if engines(r) and (r["gm"] or 0) >= 0.50} for s in STARTS}
    print("\nDistinct companies in the last group:", len(set().union(*best.values())))
    for s in STARTS:
        print(f"  {s}: kept compounding {sorted(t for t, w in best[s].items() if w)}; did not {sorted(t for t, w in best[s].items() if not w)}")


if __name__ == "__main__":
    main()

"""Macro inputs for the Buffett module: the 10-year Treasury yield and the Buffett Indicator.

Both come from FRED's public CSV download, which needs no API key.

The Buffett Indicator is total US stock market value divided by GDP. FRED no longer carries the
Wilshire 5000, so this uses the Federal Reserve's quarterly Z.1 market value of corporate
equities (see MARKET_VALUE_SERIES) as the market value. That series runs from 1945,
so the reading is shown against its own history (a percentile) rather than against fixed lines.
"""
from __future__ import annotations

import csv
import io
import logging

from .http import Fetcher

log = logging.getLogger(__name__)

# Market value of US nonfinancial corporate equities, millions of dollars, quarterly. Tried in order.
# Not the all-sector series (BOGZ1LM893064105Q): it also counts financial firms and closely held
# companies, which puts the ratio near 380% instead of the ~200% people usually quote.
MARKET_VALUE_SERIES = [
    "NCBEILQ027S",        # nonfinancial corporate business; corporate equities; liability (the usual proxy)
    "BOGZ1LM103164103Q",  # same series under its Z.1 code
]

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRED_HOSTS = {"fred.stlouisfed.org": 0.5}


def parse_fred_csv(text: str) -> list[tuple[str, float]]:
    out = []
    reader = csv.reader(io.StringIO(text or ""))
    header = next(reader, None)
    if not header:
        return out
    for row in reader:
        if len(row) < 2 or row[1] in (".", ""):
            continue
        try:
            out.append((row[0], float(row[1])))
        except ValueError:
            continue
    return out


def buffett_indicator(market_value_millions: list[tuple[str, float]], gdp_billions: list[tuple[str, float]]) -> dict | None:
    gdp = dict(gdp_billions)
    ratios = [(d, mv / 1000.0 / gdp[d]) for d, mv in market_value_millions if gdp.get(d)]
    if len(ratios) < 8:
        return None
    as_of, latest = ratios[-1]
    history = sorted(r for _, r in ratios)
    pct = sum(1 for r in history if r <= latest) / len(history) * 100
    avg = sum(history) / len(history)
    if pct >= 90:
        zone = "Very expensive"
    elif pct >= 75:
        zone = "Expensive"
    elif pct >= 25:
        zone = "Normal"
    else:
        zone = "Cheap"
    return {
        "value": round(latest, 4),
        "as_of": as_of,
        "historical_average": round(avg, 4),
        "percentile": round(pct, 1),
        "zone": zone,
        "series_start": ratios[0][0],
        "history": [(d, round(r, 4)) for d, r in ratios[-80:]],  # last 20 years for the sparkline
        "source": "FRED Z.1 corporate equities market value / GDP",
    }


class Macro:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher

    def series(self, series_id: str) -> list[tuple[str, float]]:
        return parse_fred_csv(self.f.get_text(FRED_CSV, params={"id": series_id}) or "")

    def treasury_10y(self) -> tuple[float, str] | None:
        rows = self.series("DGS10")
        if not rows:
            return None
        d, v = rows[-1]
        return v / 100.0, d

    def buffett_indicator(self) -> dict | None:
        mv = []
        for series_id in MARKET_VALUE_SERIES:
            mv = self.series(series_id)
            if mv:
                break
        gdp = self.series("GDP")
        result = buffett_indicator(mv, gdp)
        if result is None:
            log.warning("Buffett Indicator unavailable: %d market value rows (last %s), %d GDP rows (last %s)",
                        len(mv), mv[-1] if mv else None, len(gdp), gdp[-1] if gdp else None)
        return result

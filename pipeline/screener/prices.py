"""Free end-of-day prices: monthly history, latest close and stock splits.

Primary source is Yahoo Finance's public chart endpoint (no key). Stooq's CSV download is a
fallback that has prices but no split list. Both are unofficial, so failures are expected
for a few tickers on any given day; those tickers are simply skipped for valuation.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from .http import Fetcher

YAHOO_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
STOOQ_URL = "https://stooq.com/q/d/l/"

BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
PRICE_HOSTS = {"query2.finance.yahoo.com": 0.35, "stooq.com": 0.5}
PRICE_RETRIES = {"query2.finance.yahoo.com": 1, "stooq.com": 1}
PRICE_TIMEOUTS = {"query2.finance.yahoo.com": 10.0, "stooq.com": 10.0}


@dataclass
class PriceHistory:
    symbol: str
    price: float
    as_of: str
    monthly: list[tuple[str, float]]               # (yyyy-mm-dd, split-adjusted close), oldest first
    splits: list[tuple[str, float]] = field(default_factory=list)  # (yyyy-mm-dd, new shares per old share)
    source: str = ""

    def close_on_or_before(self, day: str) -> float | None:
        best = None
        for d, px in self.monthly:
            if d <= day:
                best = px
            else:
                break
        return best


def parse_yahoo(symbol: str, payload: dict) -> PriceHistory | None:
    try:
        res = payload["chart"]["result"][0]
    except (KeyError, IndexError, TypeError):
        return None
    meta = res.get("meta", {})
    if meta.get("currency") not in (None, "USD"):
        return None
    stamps = res.get("timestamp") or []
    closes = (res.get("indicators", {}).get("quote") or [{}])[0].get("close") or []
    monthly = []
    for ts, px in zip(stamps, closes):
        if px is None:
            continue
        monthly.append((datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat(), float(px)))
    price = meta.get("regularMarketPrice") or (monthly[-1][1] if monthly else None)
    if not price:
        return None
    as_of_ts = meta.get("regularMarketTime")
    as_of = datetime.fromtimestamp(as_of_ts, tz=timezone.utc).date().isoformat() if as_of_ts else (monthly[-1][0] if monthly else "")
    splits = []
    for s in (res.get("events", {}) or {}).get("splits", {}).values():
        num, den = s.get("numerator"), s.get("denominator")
        if num and den:
            splits.append((datetime.fromtimestamp(s["date"], tz=timezone.utc).date().isoformat(), float(num) / float(den)))
    splits.sort()
    return PriceHistory(symbol, float(price), as_of, monthly, splits, "Yahoo Finance")


def parse_stooq(symbol: str, text: str) -> PriceHistory | None:
    if not text or not text.startswith("Date"):
        return None
    monthly = []
    for row in csv.DictReader(io.StringIO(text)):
        try:
            monthly.append((row["Date"], float(row["Close"])))
        except (KeyError, ValueError):
            continue
    if not monthly:
        return None
    return PriceHistory(symbol, monthly[-1][1], monthly[-1][0], monthly, [], "Stooq")


class Prices:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher

    def probe(self, ticker: str = "AAPL") -> dict:
        """Try each source once for one ticker and report what happened, for the run log."""
        out = {}
        symbol = ticker.upper()
        resp = self.f.get(YAHOO_URL.format(symbol=symbol), params={"range": "1mo", "interval": "1mo"},
                          headers={"User-Agent": BROWSER_UA}, retries=0)
        out["yahoo"] = "ok" if resp is not None and parse_yahoo(symbol, resp.json() if resp.text.startswith("{") else {}) else "failed"
        text = self.f.get_text(STOOQ_URL, params={"s": f"{symbol.lower()}.us", "i": "m"})
        out["stooq"] = "ok" if parse_stooq(symbol, text or "") else f"failed ({(text or 'no response')[:60]!r})"
        return out

    def history(self, ticker: str, years: int = 11) -> PriceHistory | None:
        symbol = ticker.replace(".", "-").upper()
        payload = self.f.get_json(
            YAHOO_URL.format(symbol=symbol),
            params={"range": f"{years}y", "interval": "1mo", "events": "split", "includeAdjustedClose": "false"},
            headers={"User-Agent": BROWSER_UA},
            ttl=12 * 3600,
        )
        hist = parse_yahoo(symbol, payload) if payload else None
        if hist:
            return hist
        start = date(date.today().year - years, 1, 1).strftime("%Y%m%d")
        text = self.f.get_text(STOOQ_URL, params={"s": f"{symbol.lower()}.us", "i": "m", "d1": start})
        return parse_stooq(symbol, text or "")

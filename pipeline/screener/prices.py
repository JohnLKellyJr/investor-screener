"""Free end-of-day prices: monthly history, latest close and stock splits.

Primary source is Yahoo Finance through the `yfinance` library, which handles Yahoo's cookies
and browser-like connections (plain `requests` calls are refused from GitHub's runners).
Yahoo's raw chart endpoint and Stooq's CSV are kept as fallbacks. All are unofficial, so a few
tickers fail on any given day; those are simply skipped for valuation.

When Yahoo blocks a run (it rate-limits GitHub's servers), Massive (formerly Polygon.io) is the
backup, if a free API key is set in MASSIVE_API_KEY. Its free plan allows 5 calls a minute and 2
years of history, so instead of one call per company it downloads the whole market's closing prices
for one day per call: the last 24 month-ends plus the latest day (about 26 calls, ~5 minutes, done
once a run and cached), and the last 2 years of stock splits.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .http import Fetcher

YAHOO_URL = "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}"
STOOQ_URL = "https://stooq.com/q/d/l/"

BROWSER_UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
MASSIVE_HOST = "api.massive.com"
MASSIVE_GROUPED = f"https://{MASSIVE_HOST}/v2/aggs/grouped/locale/us/market/stocks/{{day}}"
MASSIVE_SPLITS = f"https://{MASSIVE_HOST}/stocks/v1/splits"
MASSIVE_MONTHS = 24          # free plan: 2 years of history
PRICE_HOSTS = {"query2.finance.yahoo.com": 0.35, "stooq.com": 0.5, MASSIVE_HOST: 12.5}   # Massive free: 5 calls/min
PRICE_RETRIES = {"query2.finance.yahoo.com": 1, "stooq.com": 1, MASSIVE_HOST: 3}
PRICE_TIMEOUTS = {"query2.finance.yahoo.com": 10.0, "stooq.com": 10.0, MASSIVE_HOST: 60.0}
YF_FAIL_LIMIT = 40           # after this many yfinance failures in a row, Yahoo is blocking us...
YF_RETRY_EVERY = 25          # ...so only try it again on every 25th company (and the backup does the rest)

log = logging.getLogger(__name__)


@dataclass
class PriceHistory:
    symbol: str
    price: float
    as_of: str
    monthly: list[tuple[str, float]]               # (yyyy-mm-dd, split-adjusted close), oldest first
    splits: list[tuple[str, float]] = field(default_factory=list)  # (yyyy-mm-dd, new shares per old share)
    source: str = ""
    market_cap: float | None = None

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


def from_dataframe(symbol: str, df, as_of: str | None = None) -> PriceHistory | None:
    """Convert a yfinance history DataFrame (monthly bars, auto_adjust=False, actions=True)."""
    if df is None or getattr(df, "empty", True) or "Close" not in df:
        return None
    monthly = []
    splits = []
    for idx, row in df.iterrows():
        day = idx.date().isoformat() if hasattr(idx, "date") else str(idx)[:10]
        close = row.get("Close")
        if close is not None and close == close:  # skip NaN
            monthly.append((day, float(close)))
        ratio = row.get("Stock Splits", 0) or 0
        if ratio == ratio and ratio > 0:
            splits.append((day, float(ratio)))
    if not monthly:
        return None
    return PriceHistory(symbol, monthly[-1][1], as_of or monthly[-1][0], monthly, splits, "Yahoo Finance (yfinance)")


def parse_grouped(payload: dict | None) -> dict[str, float]:
    """Massive daily market summary -> {ticker: close}. Empty on a holiday or weekend."""
    out = {}
    for r in (payload or {}).get("results") or []:
        t, c = r.get("T"), r.get("c")
        if t and c:
            out[str(t).upper()] = float(c)
    return out


def parse_splits(payload: dict | None) -> list[tuple[str, str, float]]:
    """Massive splits -> [(ticker, yyyy-mm-dd, new shares per old share)]. Stock dividends count too."""
    out = []
    for r in (payload or {}).get("results") or []:
        t, d, a, b = r.get("ticker"), r.get("execution_date"), r.get("split_to"), r.get("split_from")
        if t and d and a and b:
            out.append((str(t).upper(), str(d)[:10], float(a) / float(b)))
    return out


def month_ends(today: date, months: int) -> list[date]:
    """The last weekday of each of the past `months` full months, oldest first."""
    out = []
    first = today.replace(day=1)
    for _ in range(months):
        last = first - timedelta(days=1)
        while last.weekday() >= 5:
            last -= timedelta(days=1)
        out.append(last)
        first = last.replace(day=1)
    return out[::-1]


class Massive:
    """Whole-market closing prices from Massive's free plan, fetched once per run and cached."""

    def __init__(self, fetcher: Fetcher, key: str, cache_dir: Path | None = None, today: date | None = None):
        self.f, self.key = fetcher, key
        self.cache_dir = Path(cache_dir) / "massive" if cache_dir else None
        self.today = today or datetime.now(timezone.utc).date()
        self._lock = threading.Lock()
        self.loaded = False
        self.days: list[tuple[str, dict[str, float]]] = []   # (yyyy-mm-dd, closes), oldest first
        self.splits: dict[str, list[tuple[str, float]]] = {}

    def _day(self, day: date, cache: bool) -> dict[str, float] | None:
        path = self.cache_dir / f"{day.isoformat()}.json" if self.cache_dir else None
        if cache and path and path.exists():
            return json.loads(path.read_text())
        resp = self.f.get(MASSIVE_GROUPED.format(day=day.isoformat()), params={"adjusted": "true", "apiKey": self.key})
        if resp is None:
            return None
        try:
            closes = parse_grouped(resp.json())
        except ValueError:
            return None
        if cache and path and closes:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(closes, separators=(",", ":")))
        return closes

    def _trading_day(self, day: date, cache: bool, tries: int = 4) -> tuple[str, dict[str, float]] | None:
        """The closes for `day`, or the nearest earlier trading day (holidays return nothing)."""
        for _ in range(tries):
            closes = self._day(day, cache)
            if closes:
                return day.isoformat(), closes
            day -= timedelta(days=1)
            while day.weekday() >= 5:
                day -= timedelta(days=1)
        return None

    def load(self) -> bool:
        with self._lock:
            if self.loaded:
                return bool(self.days)
            self.loaded = True
            started = time.time()
            log.info("Yahoo is blocking prices; loading backup prices from Massive (about 5 minutes)")
            for d in month_ends(self.today, MASSIVE_MONTHS):
                got = self._trading_day(d, cache=True)   # month-end closes never change
                if got:
                    self.days.append(got)
            # Latest close: the free plan publishes a day after the close, so start from yesterday.
            start = self.today - timedelta(days=1)
            while start.weekday() >= 5:
                start -= timedelta(days=1)
            latest = self._trading_day(start, cache=False, tries=5)
            if latest and (not self.days or latest[0] > self.days[-1][0]):
                self.days.append(latest)
            resp = self.f.get(MASSIVE_SPLITS, params={"execution_date.gte": (self.today - timedelta(days=730)).isoformat(),
                                                       "limit": 5000, "apiKey": self.key})
            for t, d, ratio in parse_splits(resp.json() if resp is not None else None):
                self.splits.setdefault(t, []).append((d, ratio))
            for v in self.splits.values():
                v.sort()
            log.info("Massive backup: %d days of closes (latest %s), %d tickers with splits, %ds",
                     len(self.days), self.days[-1][0] if self.days else "none", len(self.splits), time.time() - started)
            return bool(self.days)

    def history(self, ticker: str) -> PriceHistory | None:
        if not self.load():
            return None
        t = ticker.replace("-", ".").upper()
        monthly = [(d, closes[t]) for d, closes in self.days if t in closes]
        if not monthly or monthly[-1][0] != self.days[-1][0]:
            return None   # no price on the latest day: delisted or renamed
        return PriceHistory(ticker.upper(), monthly[-1][1], monthly[-1][0], monthly, self.splits.get(t, []),
                            "Massive (backup; 2 years of prices, splits)")


class Prices:
    def __init__(self, fetcher: Fetcher, massive_key: str | None = None, cache_dir: Path | None = None):
        self.f = fetcher
        self.massive = Massive(fetcher, massive_key, cache_dir) if massive_key else None
        self._yf_lock = threading.Lock()
        self._yf_fails = 0     # yfinance failures in a row
        self._yf_skipped = 0

    def _yahoo_blocked(self) -> bool:
        """True when yfinance has failed many times in a row; then only every YF_RETRY_EVERY-th call tries it."""
        with self._yf_lock:
            if self._yf_fails < YF_FAIL_LIMIT:
                return False
            self._yf_skipped += 1
            return self._yf_skipped % YF_RETRY_EVERY != 0

    def _yf_result(self, ok: bool) -> None:
        with self._yf_lock:
            self._yf_fails = 0 if ok else self._yf_fails + 1

    def _yfinance(self, symbol: str, years: int) -> PriceHistory | None:
        try:
            import yfinance as yf
        except ImportError:
            return None
        try:
            df = yf.Ticker(symbol).history(period=f"{years}y", interval="1mo", auto_adjust=False, actions=True)
        except Exception:  # yfinance raises many error types for missing or throttled tickers
            return None
        hist = from_dataframe(symbol, df, date.today().isoformat())
        if hist is not None:
            try:
                mc = yf.Ticker(symbol).fast_info["marketCap"]
                if mc and mc > 0:
                    hist.market_cap = float(mc)
            except Exception:
                pass
        return hist

    def probe(self, ticker: str = "AAPL") -> dict:
        """Try each source once for one ticker and report what happened, for the run log."""
        out = {}
        symbol = ticker.upper()
        out["yfinance"] = "ok" if self._yfinance(symbol, 1) else "failed"
        resp = self.f.get(YAHOO_URL.format(symbol=symbol), params={"range": "1mo", "interval": "1mo"},
                          headers={"User-Agent": BROWSER_UA}, retries=0)
        out["yahoo"] = "ok" if resp is not None and parse_yahoo(symbol, resp.json() if resp.text.startswith("{") else {}) else "failed"
        text = self.f.get_text(STOOQ_URL, params={"s": f"{symbol.lower()}.us", "i": "m"})
        out["stooq"] = "ok" if parse_stooq(symbol, text or "") else f"failed ({(text or 'no response')[:60]!r})"
        out["massive"] = "ok (backup, loaded only if Yahoo blocks)" if self.massive else "no key (set MASSIVE_API_KEY)"
        return out

    def history(self, ticker: str, years: int = 11) -> PriceHistory | None:
        symbol = ticker.replace(".", "-").upper()
        if not self._yahoo_blocked():
            hist = self._yfinance(symbol, years)
            self._yf_result(hist is not None)
            if hist:
                return hist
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
        hist = parse_stooq(symbol, text or "")
        if hist:
            return hist
        return self.massive.history(symbol) if self.massive else None

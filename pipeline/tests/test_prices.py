from datetime import date

from screener import prices
from screener.prices import Massive, PriceHistory, Prices, month_ends, parse_grouped, parse_splits


class Resp:
    def __init__(self, payload):
        self.payload = payload
        self.text = "{}"

    def json(self):
        return self.payload


class FakeFetcher:
    """Answers Massive calls from a dict of {yyyy-mm-dd: {ticker: close}}; counts calls."""

    def __init__(self, days, splits=()):
        self.days, self.splits, self.calls = days, list(splits), []

    def get(self, url, params=None, headers=None, retries=None):
        self.calls.append(url)
        if "splits" in url:
            return Resp({"results": [{"ticker": t, "execution_date": d, "split_from": 1, "split_to": r} for t, d, r in self.splits]})
        if "grouped" in url:
            day = url.rsplit("/", 1)[1]
            return Resp({"results": [{"T": t, "c": c} for t, c in self.days.get(day, {}).items()]})
        return None

    def get_json(self, *a, **k):
        return None

    def get_text(self, *a, **k):
        return None


def test_parsers():
    assert parse_grouped({"results": [{"T": "aapl", "c": 190.5}, {"T": "X"}]}) == {"AAPL": 190.5}
    assert parse_grouped(None) == {}
    assert parse_splits({"results": [{"ticker": "NVDA", "execution_date": "2024-06-10", "split_from": 1, "split_to": 10}]}) \
        == [("NVDA", "2024-06-10", 10.0)]


def test_month_ends_are_weekdays_oldest_first():
    ends = month_ends(date(2026, 12, 14), 3)
    assert ends == [date(2026, 9, 30), date(2026, 10, 30), date(2026, 11, 30)]   # Oct 31 2026 is a Saturday
    assert all(d.weekday() < 5 for d in month_ends(date(2026, 12, 14), 24))


def test_massive_history_and_cache(tmp_path):
    today = date(2026, 12, 14)
    days = {d.isoformat(): {"BRK.B": 400.0 + i, "OLD": 5.0} for i, d in enumerate(month_ends(today, 24))}
    days["2026-12-11"] = {"BRK.B": 450.0}     # Friday; Sunday 13th and Saturday 12th have nothing
    f = FakeFetcher(days, [("BRK.B", "2025-06-01", 2)])
    m = Massive(f, "key", tmp_path, today)
    h = m.history("BRK-B")
    assert isinstance(h, PriceHistory) and h.price == 450.0 and h.as_of == "2026-12-11"
    assert len(h.monthly) == 25 and h.monthly[0][0] < h.monthly[-1][0]
    assert h.splits == [("2025-06-01", 2.0)] and "Massive" in h.source
    assert m.history("OLD") is None           # no price on the latest day
    n = len(f.calls)
    assert m.history("BRK-B") and len(f.calls) == n   # loaded once per run
    # month-end files are cached on disk, so the next run only asks for the latest day and splits
    f2 = FakeFetcher(days)
    Massive(f2, "key", tmp_path, today).load()
    assert len(f2.calls) == 2   # the latest weekday (Friday) and the splits


def test_backup_used_when_yahoo_blocked(tmp_path, monkeypatch):
    today = date(2026, 12, 14)
    days = {d.isoformat(): {"AAA": 10.0} for d in month_ends(today, 24)}
    days["2026-12-11"] = {"AAA": 12.0}
    p = Prices(FakeFetcher(days), None)
    p.massive = Massive(p.f, "key", tmp_path, today)
    tries = []
    monkeypatch.setattr(Prices, "_yfinance", lambda self, s, y: tries.append(s))   # Yahoo always fails
    for _ in range(prices.YF_FAIL_LIMIT + 50):
        h = p.history("AAA")
        assert h.price == 12.0 and "Massive" in h.source
    # after YF_FAIL_LIMIT failures in a row, yfinance is only tried on every 25th company
    assert len(tries) == prices.YF_FAIL_LIMIT + 2


def test_no_key_no_backup():
    p = Prices(FakeFetcher({}), None)
    assert p.massive is None

from datetime import date, timedelta

import pytest

from screener import druckenmiller as dm


def daily(values, start="2024-01-01", step=1):
    d0 = date.fromisoformat(start)
    return [((d0 + timedelta(days=i * step)).isoformat(), v) for i, v in enumerate(values)]


def monthly(values, start_year=2012):
    out = []
    for i, v in enumerate(values):
        y, m = start_year + i // 12, i % 12 + 1
        out.append((f"{y}-{m:02d}-01", v))
    return out


def test_net_liquidity_subtracts_tga_and_rrp():
    walcl = daily([7_000_000, 7_100_000], step=7)      # $M
    tga = daily([700_000, 600_000], step=7)            # $M
    rrp = daily([500.0] * 14)                           # $B
    net = dm.net_liquidity(walcl, tga, rrp)
    assert net[-1][1] == pytest.approx(7100 - 600 - 500)


def test_liquidity_signal_directions():
    rising = daily([5000 + i for i in range(200)])
    assert dm.liquidity_signal(rising)["direction"] == 1
    falling = daily([5000 - 2 * i for i in range(200)])
    assert dm.liquidity_signal(falling)["direction"] == -1


def test_fed_and_inflation_ratings_point_of_view():
    cutting = daily([5.0] * 100 + [4.5] * 120)
    s = dm.fed_signal(cutting)
    assert s["direction"] == 1 and s["rating"] == "Ideal"
    cpi = monthly([100 * 1.002 ** i for i in range(20)] + [100 * 1.002 ** 19 * 1.006 ** i for i in range(1, 5)])
    infl = dm.inflation_signal(cpi)
    assert infl["direction"] == 1 and infl["rating"] == "Poor"   # heating up is bad for stocks


def test_curve_recently_uninverted_is_ok_not_ideal():
    s = dm.curve_signal(daily([-0.5] * 100 + [0.3] * 100))
    assert s["direction"] == 0
    assert dm.curve_signal(daily([0.5] * 400))["direction"] == 1
    assert dm.curve_signal(daily([0.5] * 400), daily([-0.2]))["direction"] == -1


def test_trend_grades():
    up = monthly([100 * 1.01 ** i for i in range(24)])
    assert dm.trend(up)["grade"] == "Uptrend"
    down = monthly([100 * 0.99 ** i for i in range(24)])
    assert dm.trend(down)["grade"] == "Downtrend"
    assert dm.trend(monthly([100] * 10)) is None


def test_soros_boom_and_bust():
    calm = [100 * 1.003 ** i for i in range(100)]
    boom = calm + [calm[-1] * 1.06 ** i for i in range(1, 13)]
    f = dm.soros_flag(monthly(boom))
    assert f["stage"] == "Boom" and f["deviation"] > 0.25
    bust = calm + [calm[-1] * 0.95 ** i for i in range(1, 13)]
    assert dm.soros_flag(monthly(bust))["stage"] == "Bust"
    assert dm.soros_flag(monthly(calm))["stage"] is None


def sig(key, direction):
    return {"key": key, "label": key, "direction": direction, "detail": "x. y", "value": 0}


def test_macro_fit_and_matrix():
    risk_on = {k: sig(k, 1) for k in ("L", "F", "R", "C", "Y", "D")} | {"I": sig("I", -1)}
    fit, reasons = dm.macro_fit(dm.ASSETS["SPY"]["w"], risk_on)
    assert fit == pytest.approx(1.0) and dm.fit_grade(fit) == "Tailwind"
    fit_cash, _ = dm.macro_fit(dm.ASSETS["BIL"]["w"], risk_on)
    assert dm.fit_grade(fit_cash) == "Headwind"
    assert dm.verdict("Tailwind", "Uptrend") == "Overweight"
    assert dm.verdict("Headwind", "Downtrend") == "Avoid"
    assert dm.regime(risk_on)["label"] == "Risk-on"
    assert dm.regime({k: sig(k, -1) for k in ("L", "F", "R", "C", "Y", "D")} | {"I": sig("I", 1)})["label"] == "Risk-off"


def test_evaluate_assets_ranks_overweight_first_and_cash_uses_real_yield():
    risk_off = {k: sig(k, -1) for k in ("L", "F", "C", "Y")}
    prices = {"SPY": monthly([100 * 0.99 ** i for i in range(60)]),
              "BIL": monthly([100.0 + 0.3 * i for i in range(60)]),
              "GLD": monthly([100 * 1.01 ** i for i in range(60)])}
    rows = dm.evaluate_assets(prices, risk_off, tbill_yield=5.0, inflation_yoy=0.03)
    by = {r["ticker"]: r for r in rows}
    assert by["BIL"]["trend"]["real_yield"] == pytest.approx(0.02)
    assert by["BIL"]["verdict"] == "Overweight"
    assert by["SPY"]["verdict"] == "Avoid"
    assert rows[0]["ticker"] == "BIL" and rows[0]["best_bet"] and not by["SPY"].get("best_bet")


XML = """<?xml version="1.0"?>
<informationTable xmlns="http://www.sec.gov/edgar/document/thirteenf/informationtable">
<infoTable><nameOfIssuer>NATERA INC</nameOfIssuer><titleOfClass>COM</titleOfClass><cusip>632307104</cusip>
<value>500000000</value><shrsOrPrnAmt><sshPrnamt>3000000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>
<infoTable><nameOfIssuer>TECK RESOURCES LTD</nameOfIssuer><titleOfClass>CL B SUB VTG</titleOfClass><cusip>878742204</cusip>
<value>250000000</value><shrsOrPrnAmt><sshPrnamt>5000000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt></infoTable>
<infoTable><nameOfIssuer>ISHARES TR</nameOfIssuer><titleOfClass>RUSSELL 2000 ETF</titleOfClass><cusip>464287655</cusip>
<value>100000000</value><shrsOrPrnAmt><sshPrnamt>400000</sshPrnamt><sshPrnamtType>SH</sshPrnamtType></shrsOrPrnAmt><putCall>Put</putCall></infoTable>
</informationTable>"""


def test_13f_parse_and_compare():
    now = dm.parse_13f_xml(XML)
    assert len(now) == 3 and now[0]["value"] == 500_000_000
    before = [dict(now[0], shares=2_000_000), {"issuer": "OLD CO", "cusip": "000000000", "value": 9.0, "shares": 1.0,
                                                "put_call": None, "title": "COM", "share_type": "SH"}]
    rows, sold = dm.compare_holdings(now, before)
    by = {r["issuer"]: r for r in rows}
    assert by["NATERA INC"]["change"] == "Added 50%"
    assert by["TECK RESOURCES LTD"]["change"] == "New"
    assert by["NATERA INC"]["weight"] == pytest.approx(500 / 750)     # puts excluded from weights
    assert by["ISHARES TR"]["weight"] is None
    assert sold[0]["issuer"] == "OLD CO"


def test_latest_13f_filings_skips_amendments():
    subs = {"filings": {"recent": {"form": ["4", "13F-HR/A", "13F-HR", "13F-HR"],
                                   "accessionNumber": ["a", "b", "c", "d"],
                                   "filingDate": ["2026-11-20", "2026-11-18", "2026-11-14", "2026-08-14"],
                                   "reportDate": ["", "2026-09-30", "2026-09-30", "2026-06-30"]}}}
    f = dm.latest_13f_filings(subs)
    assert [x.accession for x in f] == ["c", "d"]


def test_name_matching():
    class L:
        def __init__(self, t, n):
            self.ticker, self.name = t, n
    h = [{"issuer": "NATERA INC", "cusip": "x"}, {"issuer": "COUPANG INC CL A", "cusip": "y"}]
    dm.match_by_name(h, [L("NTRA", "Natera, Inc."), L("CPNG", "Coupang, Inc.")])
    assert h[0]["ticker"] == "NTRA" and h[1]["ticker"] == "CPNG"

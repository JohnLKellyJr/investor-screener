import json
from datetime import date

import pytest

from screener import buffett
from screener.financials import annual_table, apply_splits, latest_shares_outstanding
from screener.macro import buffett_indicator, parse_fred_csv
from screener.prices import PriceHistory, parse_stooq, parse_yahoo
from screener.run import summary_row, write_output
from screener.sec import parse_profile
from synth import company, facts_from


def flat_prices(price, start=2014, end=2025):
    return PriceHistory("TEST", price, f"{end}-12-01",
                        [(f"{y}-{m:02d}-01", price) for y in range(start, end + 1) for m in range(1, 13)], [], "test")


def inputs(rows, price=None, shares=None, ph=None, kind="company", t=0.04, **kw):
    shares = shares or rows[-1]["shares_diluted"]
    return buffett.Inputs(ticker="TEST", name="Test Co", kind=kind, rows=rows, price=price, price_as_of="2025-12-01",
                          shares_outstanding=shares, price_history=ph, treasury_10y=t, restatements=kw.get("restatements", []),
                          auditor_changes=[], amended_10k=[], overrides=kw.get("overrides"))


# ---------------------------------------------------------------- financials

def test_annual_table_picks_ten_years_and_latest_filing():
    data = company(start_year=2014, years=12)
    rows = annual_table(facts_from(data))
    assert len(rows) == 11
    assert rows[-1]["fy"] == 2025 and rows[0]["fy"] == 2015
    assert rows[-1]["net_income"] == pytest.approx(data[2025]["net_income"])
    assert rows[-1]["gross_profit"] / rows[-1]["revenue"] == pytest.approx(0.55)
    assert rows[-1]["long_term_debt"] == pytest.approx(5e9)
    assert rows[-1]["free_cash_flow"] == pytest.approx(data[2025]["operating_cash_flow"] - data[2025]["capex"])


def test_restated_value_wins():
    data = company(start_year=2016, years=10)
    facts = facts_from(data)
    # A later filing restates 2023 net income.
    facts["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"].append(
        {"start": "2023-01-01", "end": "2023-12-31", "val": 1.0, "form": "10-K/A", "filed": "2026-06-01"})
    rows = annual_table(facts)
    assert [r for r in rows if r["fy"] == 2023][0]["net_income"] == 1.0


def test_gross_profit_derived_from_cost_of_revenue():
    data = company(start_year=2016, years=10)
    facts = facts_from(data)
    gp = facts["facts"]["us-gaap"].pop("GrossProfit")
    cost = json.loads(json.dumps(gp))
    for item, rev in zip(cost["units"]["USD"], facts["facts"]["us-gaap"]["Revenues"]["units"]["USD"]):
        item["val"] = rev["val"] - item["val"]
    facts["facts"]["us-gaap"]["CostOfRevenue"] = cost
    rows = annual_table(facts)
    assert rows[-1]["gross_profit"] / rows[-1]["revenue"] == pytest.approx(0.55)


def test_retail_fiscal_year_label():
    rows = annual_table(facts_from(company(start_year=2016, years=10), fy_month=1))
    assert rows[-1]["fy_end"].startswith("2025-01") and rows[-1]["fy"] == 2024


def test_split_adjustment_only_for_values_filed_before_split():
    rows = annual_table(facts_from(company(start_year=2016, years=10)))
    old = rows[0]["shares_diluted"], rows[0]["eps_diluted"]
    last = rows[-1]["shares_diluted"]
    # 4-for-1 split in mid-2024: values filed before it get adjusted, values for FY2024+ do not
    apply_splits(rows, [("2024-06-15", 4.0)])
    assert rows[0]["shares_diluted"] == pytest.approx(old[0] * 4)
    assert rows[0]["eps_diluted"] == pytest.approx(old[1] / 4)
    assert rows[-1]["shares_diluted"] == pytest.approx(last)


def test_latest_shares_sums_share_classes():
    facts = {"facts": {"dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        {"end": "2025-01-31", "val": 100, "filed": "2025-02-10"},
        {"end": "2025-01-31", "val": 50, "filed": "2025-02-10"},
        {"end": "2024-01-31", "val": 999, "filed": "2024-02-10"},
    ]}}}}}
    assert latest_shares_outstanding(facts) == (150.0, "2025-02-10")


# ---------------------------------------------------------------- scoring

def test_wonderful_company_scores_high_and_passes():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    res = buffett.evaluate(inputs(rows, price=60, ph=flat_prices(60)))
    assert res["passed_knockouts"], [k for k in res["knockouts"] if not k["passed"]]
    assert res["quality_grade"] == buffett.WONDERFUL
    ratings = {m["key"]: m["rating"] for m in res["metrics"]}
    assert ratings["roic_median"] == "Ideal"
    assert ratings["gross_margin"] == "Ideal"
    assert ratings["gross_margin_stability"] == "Ideal"
    assert ratings["share_change_5y"] == "Ideal"


def test_price_drives_the_matrix():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    eps = rows[-1]["eps_diluted"]
    cheap = buffett.evaluate(inputs(rows, price=eps * 8, ph=flat_prices(eps * 8)))
    dear = buffett.evaluate(inputs(rows, price=eps * 60, ph=flat_prices(eps * 60)))
    assert cheap["valuation"]["rating"] == buffett.AMAZING
    assert cheap["verdict"] == "Strong buy candidate"
    assert dear["valuation"]["rating"] == buffett.FULL
    assert dear["verdict"] == "Watchlist"
    assert len(cheap["valuation"]["methods"]) == 3


def test_recent_loss_knocks_out():
    rows = annual_table(facts_from(company(start_year=2015, years=11, losses=(2023,))))
    res = buffett.evaluate(inputs(rows, price=50))
    assert not res["passed_knockouts"]
    assert res["verdict"] is None
    assert [k for k in res["knockouts"] if not k["passed"]][0]["key"] == "profitable"


def test_heavy_debt_and_interest_knock_out():
    rows = annual_table(facts_from(company(start_year=2015, years=11, debt=200e9, interest=1.5e9)))
    res = buffett.evaluate(inputs(rows, price=50))
    failed = {k["key"] for k in res["knockouts"] if not k["passed"]}
    assert {"debt", "interest"} <= failed


def test_low_margin_business_fails_quality():
    rows = annual_table(facts_from(company(start_year=2015, years=11, gross_margin=0.15, op_margin=0.03,
                                           growth=0.01, share_drift=0.03, debt=0.2e9, interest=5e6, capex_pct=0.03)))
    res = buffett.evaluate(inputs(rows, price=5))
    assert res["quality_score"] < 60
    assert res["quality_grade"] == buffett.FAILS


def test_restatement_knocks_out():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    res = buffett.evaluate(inputs(rows, price=50, restatements=["2025-03-01"]))
    assert not res["passed_knockouts"]


def test_short_history_penalty(monkeypatch):
    short = annual_table(facts_from(company(start_year=2018, years=8)))
    b = buffett.evaluate(inputs(short, price=50))
    monkeypatch.setattr(buffett, "SHORT_HISTORY_PENALTY", 0)
    raw = buffett.evaluate(inputs(short, price=50))
    assert b["years_of_data"] == 8 and b["passed_knockouts"]
    assert b["quality_score"] == pytest.approx(raw["quality_score"] - 6)


def test_manual_no_downgrades_grade():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    res = buffett.evaluate(inputs(rows, price=50, overrides={"ten_year_test": "no"}))
    assert res["quality_grade"] == buffett.GOOD


def test_bank_uses_roe_rules():
    data = company(start_year=2015, years=11, gross_margin=None or 0.55)
    rows = annual_table(facts_from(data))
    for r in rows:
        r["net_interest_income"], r["noninterest_income"], r["noninterest_expense"] = 8e9, 2e9, 5.5e9
    res = buffett.evaluate(inputs(rows, price=50, kind="bank"))
    keys = {m["key"] for m in res["metrics"]}
    assert {"roe_median", "roa_median", "efficiency"} <= keys
    assert "roic_median" not in keys
    assert {k["key"] for k in res["knockouts"]} == {"profitable", "min_quality", "track_record", "integrity"}
    assert res["valuation"]["methods"][0]["key"] == "justified_pb"


# ---------------------------------------------------------------- valuation math

def test_dcf_matches_hand_calculation():
    v = buffett.dcf_value(100, 0.0)
    expected = sum(100 / 1.1 ** t for t in range(1, 11)) + 100 * 1.03 / 0.07 / 1.1 ** 10
    assert v == pytest.approx(expected)


def test_buffettology_formula():
    assert buffett.buffettology_value_per_share(2.0, 0.10, 20) == pytest.approx(2 * 1.1 ** 10 * 20 / 1.15 ** 10)


@pytest.mark.parametrize("mos,oey,expected", [
    (0.40, 0.09, buffett.AMAZING), (0.40, 0.065, buffett.FAIR), (0.10, 0.07, buffett.FAIR),
    (0.10, 0.05, buffett.FULL), (-0.1, 0.20, buffett.FULL), (None, 0.1, None),
])
def test_price_rating(mos, oey, expected):
    assert buffett.price_rating(mos, oey, 0.04) == expected


def test_matrix_complete():
    for q in (buffett.WONDERFUL, buffett.GOOD, buffett.FAILS):
        for p in (buffett.AMAZING, buffett.FAIR, buffett.FULL):
            assert (q, p) in buffett.MATRIX


# ---------------------------------------------------------------- parsers

def test_parse_profile_flags():
    data = {"cik": 5, "name": "X", "sic": "6022", "sicDescription": "State commercial banks", "tickers": ["X"],
            "filings": {"recent": {"form": ["8-K", "10-K", "8-K", "10-K/A", "8-K"],
                                   "filingDate": ["2025-05-01", "2025-02-20", "2024-03-01", "2024-04-01", "2015-01-01"],
                                   "items": ["4.02,9.01", "", "4.01", "", "4.02"]}}}
    p = parse_profile(data, today=date(2025, 12, 1))
    assert p.kind == "bank" and p.files_10k and p.latest_10k_filed == "2025-02-20"
    assert p.restatement_8k == ["2025-05-01"]          # the 2015 notice is too old to count
    assert p.auditor_change_8k == ["2024-03-01"]
    assert p.amended_10k == ["2024-04-01"]


def test_parse_yahoo_and_stooq():
    payload = {"chart": {"result": [{
        "meta": {"currency": "USD", "regularMarketPrice": 101.5, "regularMarketTime": 1764547200},
        "timestamp": [1704067200, 1706745600], "indicators": {"quote": [{"close": [90.0, None]}]},
        "events": {"splits": {"1717977600": {"date": 1717977600, "numerator": 10, "denominator": 1}}}}]}}
    ph = parse_yahoo("ABC", payload)
    assert ph.price == 101.5 and ph.monthly == [("2024-01-01", 90.0)] and ph.splits == [("2024-06-10", 10.0)]
    assert ph.close_on_or_before("2024-06-30") == 90.0 and ph.close_on_or_before("2023-01-01") is None
    assert parse_yahoo("ABC", {"chart": {"result": None}}) is None
    st = parse_stooq("ABC", "Date,Open,High,Low,Close,Volume\n2024-01-31,1,2,1,1.5,100\n2024-02-29,1,2,1,1.7,100\n")
    assert st.price == 1.7 and len(st.monthly) == 2
    assert parse_stooq("ABC", "No data") is None


def test_fred_and_indicator():
    rows = parse_fred_csv("observation_date,DGS10\n2025-01-02,4.5\n2025-01-03,.\n2025-01-06,4.6\n")
    assert rows == [("2025-01-02", 4.5), ("2025-01-06", 4.6)]
    mv = [(f"{y}-01-01", 1000.0 * (y - 1990)) for y in range(1991, 2026)]
    gdp = [(f"{y}-01-01", 10.0 * (y - 1990)) for y in range(1991, 2025)] + [("2025-01-01", 5.0)]
    bi = buffett_indicator(mv, gdp)
    assert bi["value"] == pytest.approx(35000 / 1000 / 5.0)
    assert bi["percentile"] == 100.0 and bi["zone"] == "Very expensive"


# ---------------------------------------------------------------- output

def test_write_output(tmp_path):
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    good = buffett.evaluate(inputs(rows, price=30, ph=flat_prices(30)))
    bad_rows = annual_table(facts_from(company(start_year=2015, years=11, losses=(2024,))))
    bad = buffett.evaluate(inputs(bad_rows, price=30))
    bad["ticker"] = "BAD"
    payload = write_output(tmp_path, [good, bad], {"counts": {"listed": 2}})
    assert payload["counts"]["passed_knockouts"] == 1 and payload["counts"]["knocked_out"] == 1
    assert payload["top10"] == ["TEST"]
    assert (tmp_path / "buffett" / "TEST.json").exists() and (tmp_path / "buffett" / "BAD.json").exists()
    detail = json.loads((tmp_path / "buffett" / "TEST.json").read_text())
    assert "_filed" not in json.dumps(detail)
    assert summary_row(good)["ratings"]["roic_median"] == "Ideal"


def test_from_yfinance_dataframe():
    pd = pytest.importorskip("pandas")
    from screener.prices import from_dataframe
    idx = pd.to_datetime(["2024-05-01", "2024-06-01", "2024-07-01"]).tz_localize("America/New_York")
    df = pd.DataFrame({"Close": [100.0, float("nan"), 110.0], "Stock Splits": [0.0, 10.0, 0.0]}, index=idx)
    ph = from_dataframe("ABC", df, "2024-07-15")
    assert ph.price == 110.0 and ph.as_of == "2024-07-15"
    assert ph.monthly == [("2024-05-01", 100.0), ("2024-07-01", 110.0)]
    assert ph.splits == [("2024-06-01", 10.0)]
    assert from_dataframe("ABC", pd.DataFrame()) is None


def test_choose_shares_prefers_yahoo_then_sane_cover_count():
    from screener.run import choose_shares
    rows = [{"shares_diluted": 900e6}]
    ph = flat_prices(100)
    ph.market_cap = 95e9
    assert choose_shares(120e6, rows, ph) == (950e6, None)
    ph.market_cap = None
    assert choose_shares(890e6, rows, ph) == (890e6, None)
    shares, note = choose_shares(120e6, rows, ph)       # cover page lists one share class only
    assert shares == 900e6 and note


def test_eps_derived_when_only_per_class_eps_reported():
    data = company(start_year=2015, years=11)
    facts = facts_from(data)
    del facts["facts"]["us-gaap"]["EarningsPerShareDiluted"]
    rows = annual_table(facts)
    assert rows[-1]["eps_diluted"] == pytest.approx(data[2025]["net_income"] / data[2025]["shares_diluted"])


def test_listings_prefer_common_stock():
    from screener.sec import parse_listings
    payload = {"fields": ["cik", "name", "ticker", "exchange"], "data": [
        [1, "Pref Co", "ANG-PD", "NYSE"], [1, "Pref Co", "ANG", "NYSE"],
        [2, "Berkshire", "BRK-B", "NYSE"], [2, "Berkshire", "BRK-A", "NYSE"],
        [3, "Only Pref", "XYZ-PB", "NYSE"], [4, "OTC Co", "OTCX", "OTC"]]}
    got = {l.cik: l.ticker for l in parse_listings(payload)}
    assert got == {1: "ANG", 2: "BRK-B"}


def test_return_trend_flags_decline():
    assert buffett.return_trend([0.20] * 7 + [0.13, 0.12, 0.14])[2] is True
    assert buffett.return_trend([0.20] * 7 + [0.18, 0.19, 0.18])[2] is False   # small dip
    assert buffett.return_trend([0.04] * 7 + [0.02, 0.02, 0.02])[2] is False   # under 3 points


def test_financial_value_range_and_warning():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    for r in rows[-3:]:
        r["net_income"] *= 0.4        # profits fall in the last 3 years
    res = buffett.evaluate(inputs(rows, price=30, kind="insurer"))
    lo, hi = res["valuation"]["value_range"]
    assert lo < hi and hi == pytest.approx(res["valuation"]["intrinsic_value"])
    assert res["warnings"] and "Returns declining" in res["warnings"][0]


def test_company_value_range_spans_methods():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    res = buffett.evaluate(inputs(rows, price=50, ph=flat_prices(50)))
    vals = [m["value"] for m in res["valuation"]["methods"]]
    assert res["valuation"]["value_range"] == [min(vals), max(vals)]
    assert res["warnings"] == []


@pytest.mark.parametrize("sic,group", [
    (7372, "Technology"), (3674, "Technology"), (2834, "Health Care"), (8062, "Health Care"),
    (6022, "Financials"), (6331, "Financials"), (2911, "Energy"), (1311, "Energy"), (2080, "Consumer Staples"),
    (5411, "Consumer Staples"), (5331, "Consumer Discretionary"), (3711, "Consumer Discretionary"),
    (3720, "Industrials"), (4011, "Industrials"), (4813, "Communication"), (4911, "Utilities"),
    (6798, "Real Estate"), (2800, "Materials"), (None, "Other"),
])
def test_sector_group(sic, group):
    from screener.sectors import sector_group
    assert sector_group(sic) == group


def test_buyback_timing():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    eps = {r["fy_end"][:4]: r["eps_diluted"] for r in rows}
    # P/E of 10 in odd years, 30 in even years; buy back only in the cheap years
    hist = [(f"{y}-12-01", eps.get(str(y), 1) * (10 if y % 2 else 30)) for y in range(2015, 2026)]
    for r in rows:
        r["buybacks"] = 1e9 if int(r["fy_end"][:4]) % 2 else 0
    ph = PriceHistory("T", 1, "2025-12-31", hist, [], "t")
    ratio, disp, _ = buffett.buyback_timing(rows, ph)
    assert ratio < 0.95
    for r in rows:
        r["buybacks"] = 0 if int(r["fy_end"][:4]) % 2 else 1e9
    assert buffett.buyback_timing(rows, ph)[0] > 1.05
    for r in rows:
        r["buybacks"] = 0
    assert buffett.buyback_timing(rows, ph)[0] is None


def test_quality_first_ranking():
    from screener.run import sort_key
    cheap_meh = {"quality_grade": "Good/Fair", "price_rating": "Amazing price", "quality_score": 75, "margin_of_safety": 0.5}
    great_full = {"quality_grade": "Wonderful", "price_rating": "Full price", "quality_score": 85, "margin_of_safety": -0.2}
    great_fair = {"quality_grade": "Wonderful", "price_rating": "Fair price", "quality_score": 81, "margin_of_safety": 0.1}
    assert sorted([cheap_meh, great_full, great_fair], key=sort_key) == [great_fair, great_full, cheap_meh]


def test_profile_latest_10k_url():
    data = {"cik": 320193, "filings": {"recent": {"form": ["8-K", "10-K", "10-K"], "filingDate": ["2025-12-01", "2025-11-01", "2024-11-01"],
            "accessionNumber": ["x", "0000320193-25-000079", "old"], "primaryDocument": ["a.htm", "aapl-20250927.htm", "b.htm"]}}}
    assert parse_profile(data, today=date(2025, 12, 5)).latest_10k_url == \
        "https://www.sec.gov/Archives/edgar/data/320193/000032019325000079/aapl-20250927.htm"


def test_share_change_warning():
    from screener.run import share_change_warning
    rows = [{"shares_diluted": 100e6}]
    assert share_change_warning(110e6, rows) is None
    assert "+80%" in share_change_warning(180e6, rows)
    assert share_change_warning(15e6, rows).startswith("Share count changed -85%")


def test_merge_predecessor_joins_old_history_and_new_years_win():
    from screener.run import merge_predecessor
    old = [{"fy_end": f"{y}-12-31", "net_income": 1} for y in range(2015, 2026)]
    new = [{"fy_end": "2025-12-31", "net_income": 2}, {"fy_end": "2026-12-31", "net_income": 3}]
    rows = merge_predecessor(old, new)
    assert [r["fy_end"][:4] for r in rows] == [str(y) for y in range(2015, 2027)]
    assert rows[-2]["net_income"] == 2 and rows[-1]["net_income"] == 3
    assert merge_predecessor(old, None) == old


def test_predecessor_config_loads():
    import yaml
    from pathlib import Path
    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "config" / "predecessors.yaml").read_text())
    assert cfg["XOM"] == 34088


def test_insurer_may_have_one_paper_loss_year():
    from screener.buffett import insurer_paper_loss_ok
    from screener.run import quick_profit_check
    ni = [5, 6, 7, 8, 9, 10, -3, 12, 13, 14]
    assert insurer_paper_loss_ok("insurer", ni)
    assert not insurer_paper_loss_ok("company", ni)
    assert not insurer_paper_loss_ok("insurer", [5, -1, 7, 8, 9, 10, -3, 12, 13, 14])
    rows = [{"net_income": x} for x in ni]
    assert quick_profit_check(rows, "insurer") and not quick_profit_check(rows, "company")


def test_stable_cash_flow_allows_more_debt():
    from screener.buffett import stable_cash_flow
    steady = [{"operating_cash_flow": x} for x in [9, 10, 11, 10, 9, 12, 10, 8, 11, 10]]
    shaky = [{"operating_cash_flow": x} for x in [9, 10, 2, 10, 9, 12, 10, 8, 11, 10]]
    assert stable_cash_flow(steady) and not stable_cash_flow(shaky)
    assert not stable_cash_flow(steady[:5])


def test_operating_income_falls_back_to_pretax_plus_interest():
    from screener.financials import _derive
    keys = ["eps_diluted", "net_income", "shares_diluted", "gross_profit", "revenue", "cost_of_revenue",
            "lt_debt_total", "lt_debt_noncurrent", "lt_debt_current", "short_debt", "operating_cash_flow", "capex"]
    r = {k: None for k in keys}
    r.update({"operating_income": None, "pretax_income": 100.0, "interest_expense": 5.0, "_filed": {}})
    _derive([r])
    assert r["operating_income"] == 105.0


def test_roa_by_year():
    from screener.buffett import roa_by_year
    rows = [{"net_income": 10, "total_assets": 1000}, {"net_income": 12, "total_assets": 1000}]
    assert roa_by_year(rows) == [0.01, 0.012]


def _ttm_facts(ni_ytd_cur, ni_ytd_prev):
    q = lambda s, e, v, filed: {"start": s, "end": e, "val": v, "form": "10-Q", "filed": filed}
    return {"facts": {"us-gaap": {"NetIncomeLoss": {"units": {"USD": [
        {"start": "2025-01-01", "end": "2025-12-31", "val": 1000, "form": "10-K", "filed": "2026-02-20"},
        q("2025-01-01", "2025-09-30", ni_ytd_prev, "2025-10-25"),
        q("2026-01-01", "2026-06-30", 999, "2026-07-25"),          # older YTD, ignored
        q("2026-01-01", "2026-09-30", ni_ytd_cur, "2026-10-25"),
        q("2025-01-01", "2025-09-30", ni_ytd_prev, "2026-10-25"),  # comparative in the new 10-Q
        q("2026-07-01", "2026-09-30", 100, "2026-10-25"),          # quarter-only, ignored
    ]}}}}}


def test_trailing_twelve_months_from_10q():
    from screener.financials import trailing_twelve_months
    rows = [{"fy_end": "2025-12-31", "fy": 2025, "net_income": 1000.0, "dna": 50.0}]
    ttm = trailing_twelve_months(_ttm_facts(400.0, 750.0), rows)
    assert ttm["net_income"] == 1000 + 400 - 750 and ttm["end"] == "2026-09-30" and ttm["months"] == 9
    assert trailing_twelve_months({"facts": {}}, rows) is None


def test_recent_earnings_warning_and_lower_owner_earnings():
    from types import SimpleNamespace
    from screener.buffett import recent_earnings_warning, ttm_owner_earnings
    last = {"fy": 2025, "net_income": 1000.0, "dna": 50.0, "capex": 40.0, "sbc": 10.0}
    inp = SimpleNamespace(ttm={"net_income": 650.0, "end": "2026-09-30"})
    w = recent_earnings_warning(inp, last)
    assert w and w.startswith("Recent earnings falling") and "-35.0%" in w
    assert ttm_owner_earnings(inp, last) == 650 + 50 - 40 - 10
    assert recent_earnings_warning(SimpleNamespace(ttm={"net_income": 900.0, "end": "x"}), last) is None
    assert recent_earnings_warning(SimpleNamespace(ttm=None), last) is None


def test_evaluate_uses_lower_recent_earnings():
    rows = annual_table(facts_from(company(start_year=2014, years=12)))
    last = rows[-1]
    mcap_price = 10.0
    base = buffett.evaluate(inputs(rows, price=mcap_price))
    inp = inputs(rows, price=mcap_price)
    inp.ttm = {"net_income": last["net_income"] * 0.5, "end": "2026-09-30", "months": 9}
    slumped = buffett.evaluate(inp)
    assert slumped["recent_earnings_falling"] and not base["recent_earnings_falling"]
    assert any(w.startswith("Recent earnings falling") for w in slumped["warnings"])
    assert slumped["valuation"]["owner_earnings_yield"] < base["valuation"]["owner_earnings_yield"]
    assert slumped["quality_score"] < base["quality_score"]
    assert slumped["valuation"]["rating"] != "Amazing price"


def test_loss_from_below_operating_line_is_forgiven_once():
    from screener.buffett import paper_loss_reason
    rows = [{"fy": 2015 + i, "net_income": 5.0, "operating_income": 8.0} for i in range(10)]
    rows[7] = {"fy": 2022, "net_income": -2.7, "operating_income": 12.2}   # Amazon 2022
    assert paper_loss_reason("company", rows) == "operating"
    rows[7]["operating_income"] = -1.0
    assert paper_loss_reason("company", rows) is None
    rows[7]["operating_income"] = 12.2
    rows[3] = {"fy": 2018, "net_income": -1.0, "operating_income": 3.0}
    assert paper_loss_reason("company", rows) is None   # two loss years


def test_amazing_needs_steady_recent_earnings():
    rows = annual_table(facts_from(company(start_year=2014, years=12)))
    eps = rows[-1]["eps_diluted"]
    inp = inputs(rows, price=eps * 6, ph=flat_prices(eps * 6))
    assert buffett.evaluate(inp)["valuation"]["rating"] == "Amazing price"
    inp.ttm = {"net_income": rows[-1]["net_income"] * 0.88, "end": "2026-09-30", "months": 9}
    res = buffett.evaluate(inp)
    assert res["valuation"]["rating"] == "Fair price" and not res["recent_earnings_falling"]


def test_median_pe_with_two_years_of_backup_prices():
    rows = annual_table(facts_from(company(start_year=2015, years=11)))
    eps = {r["fy_end"][:4]: r["eps_diluted"] for r in rows}
    # Massive's free plan: only the last 2 year-ends have prices, at a P/E of 40
    hist = [(f"{y}-12-01", eps[str(y)] * 40) for y in (2024, 2025)]
    ph = PriceHistory("T", 1, "2025-12-31", hist, [], "Massive (backup)")
    assert buffett.median_pe(rows, ph) is None                       # 10-year checks still need 3+ points
    assert buffett.median_pe(rows, ph, min_points=2) == pytest.approx(40)

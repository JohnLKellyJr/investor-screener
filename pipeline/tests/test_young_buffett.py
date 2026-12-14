import pytest

from screener import young_buffett as yb
from screener.financials import _derive


def row(fy, ni=10.0, rev=100.0, ca=200.0, cl=50.0, tl=80.0, eq=300.0, ltd=0.0, fcf=8.0, shares=10.0):
    return {"fy": fy, "fy_end": f"{fy}-12-31", "net_income": ni, "revenue": rev, "current_assets": ca,
            "current_liabilities": cl, "total_liabilities": tl, "equity": eq, "long_term_debt": ltd,
            "free_cash_flow": fcf, "shares_diluted": shares, "goodwill": 0, "intangibles": 0}


def inputs(rows, mcap, ttm=None, **kw):
    return yb.Inputs(ticker="TINY", name="Tiny Co", kind="company", rows=rows, price=1.0, price_as_of="2026-12-10",
                     market_cap=mcap, ttm=ttm, **kw)


def test_net_net_bargain():
    rows = [row(2016 + i) for i in range(10)]          # NCAV = 200 - 80 = 120
    res = yb.evaluate(inputs(rows, mcap=70))           # 0.58× NCAV, P/E 7
    assert res["net_net"] and res["verdict"] == "Net-net bargain"
    assert res["price_to_ncav"] == pytest.approx(70 / 120)
    assert not res["flags"]


def test_graham_bargain_without_net_net():
    rows = [row(2016 + i) for i in range(10)]
    res = yb.evaluate(inputs(rows, mcap=200))          # 1.67× NCAV, P/E 20 -> not cheap on earnings
    assert res["verdict"] in ("Cheap enough to watch", "Not a bargain")
    rows = [row(2016 + i, ni=30.0) for i in range(10)]
    res = yb.evaluate(inputs(rows, mcap=200))          # P/E 6.7, P/TB 0.67
    assert res["verdict"] == "Graham bargain"


def test_traps_are_flagged_and_demote():
    rows = [row(2016 + i) for i in range(10)]
    rows[-3:] = [row(2023, rev=80, fcf=-5), row(2024, rev=60, fcf=-5, shares=12), row(2025, ni=-5, rev=50, fcf=-5, shares=13)]
    res = yb.evaluate(inputs(rows, mcap=60))
    names = [f.split(":")[0] for f in res["flags"]]
    assert {"Shrinking sales", "Losing money", "Burning cash", "Diluting shareholders"} <= set(names)
    assert res["verdict"] == "Likely value trap"


def test_eligibility():
    assert yb.eligibility([1] * 5, "bank") == "excluded_type"
    assert yb.eligibility([1] * 4, "company") == "too_short"
    assert yb.eligibility([1] * 5, "company") is None
    assert yb.eligibility([1] * 5, "company", None) == "excluded_type"     # BDCs and funds have no SIC
    assert yb.eligibility([1] * 5, "company", 6162) == "excluded_type"     # mortgage lender
    assert yb.eligibility([1] * 5, "company", 6282) is None                # asset manager
    assert yb.eligibility([1] * 5, "company", 2834) is None


def test_one_flag_is_check_the_traps_and_high_pe_is_not_cheap():
    rows = [row(2016 + i) for i in range(10)]
    rows[-1] = row(2025, fcf=-5)
    rows[-2] = row(2024, fcf=-5)
    res = yb.evaluate(inputs(rows, mcap=100))          # P/E 10, one flag (burning cash), not a net-net
    assert [f.split(":")[0] for f in res["flags"]] == ["Burning cash"]
    assert res["verdict"] == "Cheap, check the traps"
    rich = [row(2016 + i, ni=1.0) for i in range(10)]   # P/E 100 at a 0.33x book price
    assert yb.evaluate(inputs(rich, mcap=100))["verdict"] == "Not a bargain"


def test_total_liabilities_derived_from_assets_minus_equity():
    keys = ["eps_diluted", "net_income", "shares_diluted", "gross_profit", "revenue", "cost_of_revenue",
            "lt_debt_total", "lt_debt_noncurrent", "lt_debt_current", "short_debt", "operating_cash_flow", "capex"]
    r = {k: None for k in keys}
    r.update({"_filed": {}, "total_assets": 500.0, "equity_incl_nci": 320.0, "liabilities_reported": None})
    _derive([r])
    assert r["total_liabilities"] == 180.0


def test_summary_and_sort():
    a = yb.summary_row({**yb.evaluate(inputs([row(2016 + i) for i in range(10)], mcap=70)), "sector_group": "Industrials"})
    b = yb.summary_row(yb.evaluate(inputs([row(2016 + i) for i in range(10)], mcap=300)))
    assert sorted([b, a], key=yb.sort_key)[0]["ticker"] == a["ticker"] and a["flag_count"] == 0


def test_big_losses_eat_the_net_net():
    rows = [row(2016 + i) for i in range(10)]          # NCAV 120
    res = yb.evaluate(inputs(rows, mcap=50, ttm={"net_income": -40.0, "end": "2026-09-30"}))
    names = [f.split(":")[0] for f in res["flags"]]
    assert names == ["Losing money", "Eating its assets"] and res["verdict"] == "Likely value trap"
    small = yb.evaluate(inputs(rows, mcap=50, ttm={"net_income": -5.0, "end": "2026-09-30"}))
    assert small["verdict"] == "Net-net bargain"     # Graham bought small losers below liquidation value


def test_collapsing_earnings_flag():
    rows = [row(2016 + i, ni=30.0) for i in range(10)]
    rows[-1] = row(2025, ni=10.0)
    res = yb.evaluate(inputs(rows, mcap=200))
    assert any(f.startswith("Earnings collapsing") for f in res["flags"]) and res["verdict"] != "Graham bargain"


def test_price_failure_share_blocks_rate_limited_runs():
    from screener.run import MAX_PRICE_FAILURES, price_failure_share
    healthy = {"no_price": 46, "scored": 2283, "below_min_cap": 479}
    limited = {"no_price": 1437, "scored": 965, "below_min_cap": 286}
    assert price_failure_share(healthy) < MAX_PRICE_FAILURES < price_failure_share(limited)
    assert price_failure_share({}) == 0.0


def test_asset_manager_tangible_book_counts_only_current_assets():
    from screener.young_buffett import tangible_book
    r = {"equity": 100.0, "goodwill": 0, "intangibles": None, "total_assets": 110.0, "current_assets": 25.0}
    assert tangible_book(r) == 100.0                 # ordinary company: unchanged
    assert tangible_book(r, sic=6282) == 15.0        # fund manager: purchased contracts don't count


def test_split_intangibles_are_summed():
    from screener.financials import _derive
    keys = ["eps_diluted", "net_income", "shares_diluted", "gross_profit", "revenue", "cost_of_revenue", "lt_debt_total",
            "lt_debt_noncurrent", "lt_debt_current", "short_debt", "operating_cash_flow", "capex"]
    r = {k: None for k in keys} | {"_filed": {}, "intangibles": None, "intangibles_finite": 5.0, "intangibles_indefinite": 80.0}
    _derive([r])
    assert r["intangibles"] == 85.0

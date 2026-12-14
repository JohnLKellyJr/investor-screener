import pytest

from screener import summary
from screener import terry_smith as ts


def business(years=10, rev0=1000.0, g=0.09, gm=0.65, om=0.30, capital0=900.0, shares=100.0, capex=0.03, sbc=0.01,
             interest=5.0, debt=200.0, cash=150.0, conv=1.0, om_by_year=None):
    """A steady company. Capital grows with sales, so returns stay where they start."""
    rows = []
    for i in range(years):
        rev = rev0 * (1 + g) ** i
        m = om_by_year[i] if om_by_year else om
        oi = rev * m
        ni = (oi - interest) * 0.79
        fcf = ni * conv
        cap = rev * capex
        rows.append({"fy": 2016 + i, "fy_end": f"{2016 + i}-12-31", "revenue": rev, "gross_profit": rev * gm,
                     "operating_income": oi, "pretax_income": oi - interest, "income_tax": (oi - interest) * 0.21,
                     "net_income": ni, "interest_expense": interest, "eps_diluted": ni / shares, "shares_diluted": shares,
                     "operating_cash_flow": fcf + cap, "capex": cap, "sbc": rev * sbc, "free_cash_flow": fcf,
                     "equity": capital0 * (1 + g) ** i - debt + cash, "total_debt": debt, "cash": cash, "short_investments": 0})
    return rows


def inputs(rows, fcf_yield=0.04, **kw):
    last = rows[-1]
    fcf_after = last["operating_cash_flow"] - last["capex"] - last["sbc"]
    return ts.Inputs(ticker=kw.pop("ticker", "GOOD"), name="Good Co", kind="company", rows=rows, price=10.0,
                     price_as_of="2026-12-10", market_cap=fcf_after / fcf_yield, sic=kw.pop("sic", 2844),
                     treasury_10y=0.045, **kw)


def test_fundsmith_style_company_at_a_fair_price():
    res = ts.evaluate(inputs(business()))
    assert res["roce"] == pytest.approx(0.30 * 1000 / 900, rel=0.05)
    assert res["cash_conversion"] == pytest.approx(1.0)
    assert res["verdict"] == "Good company, fair price", (res["quality_score"], res["flags"])
    assert res["implied_return"] == pytest.approx(res["fcf_yield"] + 0.09, abs=0.005)


def test_same_company_at_a_high_price_is_pricey():
    res = ts.evaluate(inputs(business(), fcf_yield=0.015))
    assert res["verdict"] == "Good company, pricey"
    assert not res["price_ok"]


def test_low_margin_capital_heavy_company_is_not_quality():
    res = ts.evaluate(inputs(business(gm=0.22, om=0.06, capex=0.12, conv=0.6, g=0.02, interest=40.0, debt=2000.0)))
    assert res["verdict"] == "Not Fundsmith quality"


def test_cyclicals_are_outside_his_circle():
    res = ts.evaluate(inputs(business(), sic=4512))   # airline
    assert res["verdict"] == "Outside his circle"
    assert res["notes"][0].startswith("Outside his circle")
    assert ts.outside_circle(3674) is None             # semiconductors judged on the numbers
    assert ts.outside_circle(1531) == "Mining, oil, construction and housing"


def test_financials_are_excluded():
    assert ts.eligibility([{}] * 10, "bank", 6022) == "excluded_type"
    assert ts.eligibility([{}] * 10, "company", 6211) == "excluded_type"
    assert ts.eligibility([{}] * 3, "company", 2844) == "too_short"
    assert ts.eligibility([{}] * 10, "company", 2844) is None


def test_fading_returns_flag():
    oms = [0.30] * 8 + [0.12, 0.12]
    res = ts.evaluate(inputs(business(om_by_year=oms)))
    assert any(f.startswith("Returns fading") for f in res["flags"])
    assert res["verdict"] != "Good company, fair price"


def test_stock_pay_counts_against_free_cash_flow_yield():
    rows = business(sbc=0.0)
    base = ts.evaluate(inputs(rows))
    rows2 = business(sbc=0.05)
    inp = inputs(rows2)
    inp.market_cap = base["market_cap"]
    res = ts.evaluate(inp)
    assert res["fcf_yield"] < base["fcf_yield"]


def test_peers_reward_the_best_in_the_industry():
    results = []
    for i, om in enumerate([0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.35]):
        r = ts.evaluate(inputs(business(om=om, rev0=1000.0 * (1 + i)), ticker=f"P{i}", sic=3841))
        results.append(r)
    ts.apply_peers(results)
    best, worst = results[-1], results[0]
    m = {x["key"]: x for x in best["metrics"]}
    assert m["margin_vs_peers"]["rating"] == "Ideal"
    assert m["industry_leader"]["rating"] == "Ideal"
    assert best["industry_rank"] == 1
    assert {x["key"]: x for x in worst["metrics"]}["margin_vs_peers"]["rating"] == "Poor"
    # Re-running is safe: metrics are replaced, not duplicated.
    ts.apply_peers(results)
    assert sum(1 for x in best["metrics"] if x["key"] == "margin_vs_peers") == 1


def test_too_few_peers_is_not_scored():
    results = [ts.evaluate(inputs(business(), ticker="SOLO", sic=2844))]
    ts.apply_peers(results)
    m = {x["key"]: x for x in results[0]["metrics"]}
    assert m["roce_vs_peers"]["rating"] == "n/a"
    assert results[0]["verdict"] == "Good company, fair price"


def test_summary_mentions_smith():
    res = ts.evaluate(inputs(business()))
    res["sector_group"] = "Consumer Staples"
    s = summary.build(None, None, None, None, res)
    assert s["verdict_line"] == "Rated a buy by Terry Smith's rules."
    assert any(x.startswith("Terry Smith quality at a fair price") for x in s["good"])
    pricey = ts.evaluate(inputs(business(), fcf_yield=0.015))
    pricey["sector_group"] = "Consumer Staples"
    s2 = summary.build(None, None, None, None, pricey)
    assert any("wait for a better price" in c for c in s2["catch"])


def test_short_record_is_capped_below_a_buy():
    res = ts.evaluate(inputs(business(years=7)))
    assert res["verdict"] == "Nearly Fundsmith quality"
    assert res["short_record"]
    assert any(w.startswith("Short record") for w in res["warnings"])

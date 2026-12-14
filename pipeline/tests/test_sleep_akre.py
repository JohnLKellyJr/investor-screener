import pytest

from screener import chuck_akre as ak
from screener import nick_sleep as ns
from screener import summary


def rows_for(years=10, rev0=1000.0, g=0.15, gm=0.13, gm_end=None, om=0.04, capital0=250.0, cap_g=None, shares=100.0,
             share_g=0.0, sbc=0.005, div_payout=0.1, debt=50.0, cash=100.0, capex=0.02):
    """Synthetic company. Capital grows at cap_g (default: with sales). Gross margin moves linearly
    from gm to gm_end."""
    cap_g = g if cap_g is None else cap_g
    gm_end = gm if gm_end is None else gm_end
    out = []
    for i in range(years):
        rev = rev0 * (1 + g) ** i
        gmi = gm + (gm_end - gm) * i / (years - 1)
        oi = rev * om
        ni = oi * 0.79
        sh = shares * (1 + share_g) ** i
        out.append({"fy": 2016 + i, "fy_end": f"{2016 + i}-12-31", "revenue": rev, "gross_profit": rev * gmi,
                    "operating_income": oi, "pretax_income": oi, "income_tax": oi * 0.21, "net_income": ni,
                    "eps_diluted": ni / sh, "shares_diluted": sh, "operating_cash_flow": ni + rev * capex, "capex": rev * capex,
                    "free_cash_flow": ni, "sbc": rev * sbc, "dividends": ni * div_payout,
                    "equity": capital0 * (1 + cap_g) ** i - debt + cash, "total_debt": debt, "cash": cash})
    return out


# ------------------------------------------------------------------ Nick Sleep

def sleep_inputs(rows, p_gp=3.0, **kw):
    return ns.Inputs(ticker=kw.pop("ticker", "COSTLY"), name="Warehouse Co", kind="company", rows=rows, price=10.0,
                     price_as_of="2026-12-10", market_cap=rows[-1]["gross_profit"] * p_gp, sic=5331, **kw)


def test_costco_like_company_shares_scale_economies():
    res = ns.evaluate(sleep_inputs(rows_for(gm_end=0.12)))
    m = {x["key"]: x for x in res["metrics"]}
    assert m["margin_shared"]["rating"] == "Ideal"
    assert m["capital_turnover"]["rating"] == "Ideal"
    assert res["verdict"] == "Scale economies shared", (res["quality_score"], res["flags"])


def test_rising_margins_mean_savings_kept():
    res = ns.evaluate(sleep_inputs(rows_for(gm_end=0.25)))
    assert {x["key"]: x for x in res["metrics"]}["margin_shared"]["rating"] == "Poor"


def test_expensive_scale_story_is_pricey():
    res = ns.evaluate(sleep_inputs(rows_for(), p_gp=20))
    assert res["verdict"] == "Scale story, pricey"


def test_shrinking_company_is_not_a_scale_business():
    res = ns.evaluate(sleep_inputs(rows_for(g=-0.02, cap_g=0.05)))
    assert res["verdict"] == "Not a scale-economies business"


# ------------------------------------------------------------------ Chuck Akre

def akre_inputs(rows, fcf_yield=0.05, **kw):
    last = rows[-1]
    f = last["operating_cash_flow"] - last["capex"] - last["sbc"]
    return ak.Inputs(ticker=kw.pop("ticker", "STOOL"), name="Stool Co", kind="company", rows=rows, price=10.0,
                     price_as_of="2026-12-10", market_cap=f / fcf_yield, shares_now=rows[-1]["shares_diluted"],
                     sic=7389, **kw)


def compounder(**kw):
    base = dict(g=0.12, gm=0.6, om=0.35, capital0=1200.0, cap_g=0.10, share_g=-0.015, debt=200.0, cash=100.0)
    base.update(kw)
    return rows_for(**base)


def test_three_legged_stool_at_fair_price():
    res = ak.evaluate(akre_inputs(compounder(), insider_data=True, insiders={"insider_shares": 6.0}))
    assert res["legs_up"] == ["Extraordinary business", "Talented management", "Reinvestment runway"], res["legs"]
    assert res["verdict"] == "Three legs, fair price"
    assert res["incremental_roic"] == pytest.approx(0.27, abs=0.05)


def test_pricey_stool():
    res = ak.evaluate(akre_inputs(compounder(), fcf_yield=0.02))
    assert res["verdict"] == "Three legs, pricey"


def test_cash_cow_without_runway_has_two_legs():
    res = ak.evaluate(akre_inputs(compounder(g=0.01, cap_g=0.0)))
    assert res["verdict"] == "Two legs standing"
    assert res["missing_leg"] == "Reinvestment runway"


def test_low_return_business_is_not_akre():
    res = ak.evaluate(akre_inputs(compounder(om=0.05, capital0=3000.0)))
    assert res["verdict"] == "Not an Akre business"


def test_summary_mentions_akre_and_sleep():
    a = ak.evaluate(akre_inputs(compounder()))
    a["sector_group"] = "Technology"
    s = summary.build(None, None, None, None, None, None, a)
    assert s["verdict_line"] == "Rated a buy by Chuck Akre's rules."
    assert any(x.startswith("Chuck Akre: 3 of 3 legs") for x in s["good"])
    sl = ns.evaluate(sleep_inputs(rows_for(gm_end=0.12)))
    sl["sector_group"] = "Consumer Staples"
    s2 = summary.build(None, None, None, None, None, sl, None)
    assert any(x.startswith("Nick Sleep's scale economies") for x in s2["good"])


# ------------------------------------------------------------------ record length and Sleep's model (Chris, 2026-12-14)

def test_short_record_caps_akre_and_sleep():
    a = ak.evaluate(akre_inputs(compounder(years=7)))
    assert a["verdict"] == "Two legs standing" and a["short_record"]
    assert any(w.startswith("Short record") for w in a["warnings"])
    s = ns.evaluate(sleep_inputs(rows_for(years=7, gm_end=0.12)))
    assert s["verdict"] == "Early scale story"


def test_sleep_rejects_premium_margins_and_drugmakers():
    hi = ns.evaluate(sleep_inputs(rows_for(gm=0.83, gm_end=0.77, om=0.3)))
    assert hi["verdict"] == "Not a scale-economies business"
    assert hi["outside_model"] == "Premium pricing"
    inp = sleep_inputs(rows_for(gm_end=0.12))
    inp.sic = 2834
    drug = ns.evaluate(inp)
    assert drug["verdict"] == "Not a scale-economies business" and drug["outside_model"] == "Drugmaker"

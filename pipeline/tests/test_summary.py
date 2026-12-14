from screener import summary
from screener.run import featured


def buffett(rank=1, passed=True, **kw):
    return {"ticker": "T", "kind": "company", "sector_group": "Industrials", "sic": 3500, "verdict": "Strong buy candidate",
            "verdict_rank": rank, "passed_knockouts": passed, "quality_grade": "Wonderful", "quality_score": 88,
            "knockouts": [{"label": "Minimum quality (ROIC)", "passed": passed}],
            "valuation": {"margin_of_safety": 0.4, "lines": []}, "warnings": [],
            "metrics": [{"key": "roe_median", "rating": "Ideal", "value": 0.2, "display": "20.0%"},
                        {"key": "share_change_10y", "rating": "Poor", "value": 0.09, "display": "9.0%"}], **kw}


def lynch(rank=1, **kw):
    return {"ticker": "T", "kind": "company", "sector_group": "Industrials", "sic": 3500, "verdict": "Lynch buy candidate",
            "verdict_rank": rank, "category": "Stalwart", "growth_used": 0.11, "pe": 9.0, "story_score": 90, "warnings": [],
            "metrics": [{"key": "peg", "rating": "Ideal", "value": 0.6, "display": "0.60"},
                        {"key": "recent_earnings", "rating": "Poor", "value": -0.15, "display": "-15.0%"}], **kw}


def test_no_summary_unless_someone_rates_it_well():
    assert summary.build(buffett(rank=7), lynch(rank=5), None) is None
    assert summary.build(buffett(rank=1, passed=False), None, None) is None


def test_summary_text():
    s = summary.build(buffett(), lynch(rank=2), None)
    assert s["headline"].startswith("A stalwart company earning 20.0%")
    assert "9.0× earnings" in s["headline"]
    assert s["verdict_line"] == "Rated a buy by Buffett's rules, and close to one by Lynch's."
    assert [v["tone"] for v in s["views"]] == ["good", "near"]
    assert any("PEG 0.60" in g for g in s["good"])
    assert any("down 15.0%" in c for c in s["catch"])           # minus sign dropped
    assert any("dilution" in c for c in s["catch"])
    assert len(s["good"]) <= summary.MAX_POINTS and len(s["catch"]) <= summary.MAX_POINTS


def test_financial_and_mortgage_insurer_catches():
    b = buffett(kind="insurer", sector_group="Financials", sic=6351)
    s = summary.build(b, lynch(kind="insurer", sector_group="Financials", sic=6351), None)
    assert s["headline"].startswith("A stalwart insurer")
    assert s["catch"][0].startswith("Financial company") and s["catch"][1].startswith("Mortgage and surety")


def test_attach_sets_same_summary_on_every_module():
    b, l, y = buffett(), lynch(), {"ticker": "T", "verdict_rank": 6, "verdict": "Not a bargain", "metrics": [], "warnings": [],
                                   "sector_group": "Industrials", "kind": "company"}
    other = {**lynch(rank=7), "ticker": "U"}
    assert summary.attach({"buffett": [b], "lynch": [l, other], "young": [y]}) == 1
    assert b["summary"] is l["summary"] is y["summary"] and other["summary"] is None


def test_featured_caps_each_sector_at_three():
    rows = [{"ticker": f"F{i}", "sector_group": "Financials", "verdict_rank": 1} for i in range(6)] + \
           [{"ticker": f"T{i}", "sector_group": "Technology", "verdict_rank": 2} for i in range(2)] + \
           [{"ticker": "X", "sector_group": "Energy", "verdict_rank": 9}]
    assert featured(rows, lambda r: r["verdict_rank"] <= 3) == ["F0", "F1", "F2", "T0", "T1"]


def test_compounders_view_and_wording():
    c = {"ticker": "T", "kind": "company", "sector_group": "Industrials", "verdict": "Compounder in the making",
         "verdict_rank": 2, "roic": 0.40, "revenue_growth": 0.12, "twin_engines": True, "metrics": [], "warnings": [],
         "flags": ["Sales slipping: revenue is 5% below the last annual report."]}
    s = summary.build(buffett(rank=3), lynch(rank=2), None, c)
    assert [v["module"] for v in s["views"]] == ["buffett", "lynch", "compounders"]
    assert s["verdict_line"] == "Rated a buy by the Compounders rules, and close to one by Buffett and Lynch's."
    assert s["good"][0].startswith("Compounder traits: 40.0% return on capital and sales up 12.0% a year; both growth engines")
    assert any(x.startswith("Sales slipping") for x in s["catch"])
    # a compounder alone earns a box
    assert summary.build(None, None, None, c)["verdict_line"] == "Rated a buy by the Compounders rules."


def test_fund_manager_gets_fee_business_catch_not_lender_catch():
    from screener import summary
    y = {"ticker": "HN", "verdict_rank": 1, "verdict": "Bargain", "sector_group": "Financials", "sic": 6282, "metrics": []}
    out = summary._catches(None, None, y)
    assert out[0].startswith("Fund manager") and not any(c.startswith("Financial company") for c in out)

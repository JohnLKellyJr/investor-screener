import pytest

from screener import compounders as hb


def grower(years=10, rev0=100.0, g=0.20, margin=0.20, gm=0.55, equity0=60.0, shares=10.0, share_g=0.0, debt=0.0, cash=10.0):
    rows = []
    for i in range(years):
        rev = rev0 * (1 + g) ** i
        oi = rev * margin
        ni = oi * 0.79
        sh = shares * (1 + share_g) ** i
        rows.append({"fy": 2016 + i, "fy_end": f"{2016 + i}-12-31", "revenue": rev, "gross_profit": rev * gm,
                     "operating_income": oi, "pretax_income": oi, "income_tax": oi * 0.21, "net_income": ni,
                     "eps_diluted": ni / sh, "shares_diluted": sh, "equity": equity0 * (1 + g) ** i,
                     "total_debt": debt, "cash": cash, "short_investments": 0})
    return rows


def inputs(rows, mcap, **kw):
    kw.setdefault("shares_now", rows[-1]["shares_diluted"])
    return hb.Inputs(ticker="ACORN", name="Acorn Co", kind="company", rows=rows, price=10.0,
                     price_as_of="2026-12-10", market_cap=mcap, sic=kw.pop("sic", 7372), **kw)


def test_small_fast_high_return_company_is_a_candidate():
    rows = grower()
    ni = rows[-1]["net_income"]
    res = hb.evaluate(inputs(rows, mcap=ni * 18, insider_data=True,
                             insiders={"insider_shares": 2.5, "insider_holders": 2}))
    assert res["twin_engines"]
    assert res["verdict"] == "Compounder candidate", (res["score"], res["flags"])
    assert res["revenue_growth"] == pytest.approx(0.20)
    assert res["insider_pct"] == pytest.approx(0.25)
    assert res["years_to_10x"] == pytest.approx(12.6, abs=0.2)


def test_expensive_engine_waits_for_price():
    rows = grower()
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 80))
    assert res["verdict"] == "Great engine, wait for price"


def test_candidate_needs_pricing_power():
    rows = grower(gm=0.35)
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 15))
    assert res["twin_engines"] and res["verdict"] == "Compounder in the making"
    for r in rows:
        r["gross_profit"] = r["revenue"]      # cost of sales not tagged: not a real 100% margin
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 15))
    assert res["gross_margin"] is None and res["verdict"] == "Compounder in the making"


def test_ten_percent_sales_growth_is_too_slow():
    rows = grower(g=0.10)
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 12))
    assert res["verdict"] == "Not a compounder setup"


def test_rebound_eps_growth_is_not_ideal_and_fcf_prefers_ttm():
    rows = grower(g=0.45)
    res = hb.evaluate(inputs(rows, mcap=1000.0, ttm={"net_income": 80.0, "operating_cash_flow": 90.0, "capex": 30.0}))
    m = {x["key"]: x for x in res["metrics"]}
    assert m["eps_growth"]["rating"] == "OK"
    assert m["fcf_yield"]["value"] == pytest.approx(0.06) and m["fcf_yield"]["rating"] == "Ideal"


def test_slow_low_return_company_is_not_a_setup():
    rows = grower(g=0.02, margin=0.04, gm=0.20)
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 15))
    assert res["verdict"] == "Not a compounder setup"


def test_users_filters_set_industries_aside():
    rows = grower()
    for sic, why in ((2330, "Fashion and clothing"), (1531, "Housing"), (1311, "Cyclical industry")):
        res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 18, sic=sic))
        assert res["verdict"] == "Off your list" and res["off_list"] == why
    assert hb.off_list_reason(3674) is None        # semiconductors kept


def test_red_flags_block_candidate():
    rows = grower(share_g=0.12)
    res = hb.evaluate(inputs(rows, mcap=rows[-1]["net_income"] * 18))
    assert any(f.startswith("Heavy dilution") for f in res["flags"])
    assert res["verdict"] != "Compounder candidate"


def test_eligibility():
    assert hb.eligibility([1] * 6, "bank") == "excluded_type"
    assert hb.eligibility([1] * 6, "company", 6162) == "excluded_type"
    assert hb.eligibility([1] * 5, "company", 7372) == "too_short"
    assert hb.eligibility([1] * 6, "company", 7372) is None


def test_insider_holdings_from_zip():
    import io
    import zipfile
    from datetime import date
    from screener.insiders import insider_shares, parse_zip
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("SUBMISSION.tsv", "ACCESSION_NUMBER\tDOCUMENT_TYPE\tISSUERCIK\tPERIOD_OF_REPORT\n"
                    "a1\t4\t555\t10-MAR-2026\na2\t4\t555\t20-JUN-2026\na3\t3\t555\t01-FEB-2026\na4\t4\t555\t01-JUN-2026\n")
        zf.writestr("REPORTINGOWNER.tsv", "ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNER_RELATIONSHIP\n"
                    "a1\t1\tDirector,Officer\na2\t1\tDirector,Officer\na3\t2\tOfficer\na4\t3\tTenPercentOwner\n")
        zf.writestr("NONDERIV_TRANS.tsv", "ACCESSION_NUMBER\tSECURITY_TITLE\tTRANS_DATE\tTRANS_CODE\tTRANS_SHARES\t"
                    "TRANS_PRICEPERSHARE\tSHRS_OWND_FOLWNG_TRANS\tDIRECT_INDIRECT_OWNERSHIP\tNATURE_OF_OWNERSHIP\n"
                    "a1\tCommon Stock\t10-MAR-2026\tS\t100\t10\t1000\tD\t\n"
                    "a2\tCommon Stock\t20-JUN-2026\tS\t100\t10\t900\tD\t\n"
                    "a4\tCommon Stock\t01-JUN-2026\tP\t100\t10\t50000\tD\t\n")
        zf.writestr("NONDERIV_HOLDING.tsv", "ACCESSION_NUMBER\tSECURITY_TITLE\tSHRS_OWND_FOLWNG_TRANS\t"
                    "DIRECT_INDIRECT_OWNERSHIP\tNATURE_OF_OWNERSHIP\n"
                    "a2\tCommon Stock\t500\tI\tBy family trust\n"
                    "a3\tClass A Common Stock\t300\tD\t\n")
    out = {}
    parse_zip(buf.getvalue(), date(2025, 12, 11), out)
    # latest direct holding (900) + trust (500) for owner 1, plus owner 2's 300; the 10% holder is left out
    assert insider_shares(out[555]) == (1700, 2)

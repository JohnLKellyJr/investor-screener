import json

import pytest

from screener import lynch
from screener.financials import annual_table
from screener.prices import PriceHistory
from synth import company, facts_from


def flat_prices(price, start=2014, end=2025):
    return PriceHistory("TEST", price, f"{end}-12-01",
                        [(f"{y}-{m:02d}-01", price) for y in range(start, end + 1) for m in range(1, 13)], [], "test")


def rows_for(**kw):
    kw.setdefault("start_year", 2014)
    kw.setdefault("years", 12)
    return annual_table(facts_from(company(**kw)))


def run(rows, pe=15.0, kind="company", sic=3571, ttm=None, mcap=None, **kw):
    earnings = (ttm or {}).get("net_income") or rows[-1]["net_income"]
    mcap = mcap or earnings * pe
    shares = rows[-1]["shares_diluted"]
    ph = flat_prices(mcap / shares)
    return lynch.evaluate(lynch.Inputs(ticker="TEST", name="Test Co", kind=kind, rows=rows, price=mcap / shares,
                                       price_as_of="2025-12-01", market_cap=mcap, price_history=ph, sic=sic,
                                       ttm=ttm, sector="Test", **kw))


# ---------------------------------------------------------------- categories

@pytest.mark.parametrize("growth,category", [(0.02, lynch.SLOW), (0.09, lynch.STALWART), (0.22, lynch.FAST)])
def test_growth_categories(growth, category):
    res = run(rows_for(growth=growth, debt=1e9, cash=0.5e9), pe=12)
    assert res["category"] == category
    assert res["growth_5y"] == pytest.approx(growth, abs=0.03)  # buybacks lift EPS a little


def test_turnaround_when_recent_loss_and_profitable_now():
    rows = rows_for(growth=0.05, losses=(2024,))
    res = run(rows, ttm={"net_income": rows[-1]["net_income"], "end": "2026-09-30", "months": 9})
    assert res["category"] == lynch.TURNAROUND
    assert res["metrics"][0]["key"] == "recovery_pe"
    assert any(m["key"] == "survival" for m in res["metrics"])


def test_write_down_loss_is_not_a_turnaround():
    rows = rows_for(growth=0.10)
    rows[-2]["net_income"] = -1e8          # loss year, but the business made an operating profit
    assert rows[-2]["operating_income"] > 0
    assert run(rows)["category"] != lynch.TURNAROUND


def test_cyclical_needs_industry_and_swings():
    rows = rows_for(growth=0.06, losses=())
    for r, f in zip(rows[-10:], [1, 0.6, 1, 1.3, 0.7, 1, 1.4, 1, 1.2, 1.1]):
        r["eps_diluted"] *= f
        r["net_income"] *= f
    assert run(rows, sic=3312)["category"] == lynch.CYCLICAL
    assert run(rows, sic=7372)["category"] != lynch.CYCLICAL       # software is not a cyclical industry


def test_asset_play_on_net_cash():
    rows = rows_for(growth=0.03, debt=0, cash=40e9)
    res = run(rows, pe=8)
    assert res["category"] == lynch.ASSET
    assert res["metrics"][0]["key"] == "price_to_tangible_book"


def test_banks_are_not_asset_plays_and_use_equity_to_assets():
    rows = rows_for(growth=0.08, debt=0, cash=40e9)
    res = run(rows, kind="bank", sic=6022)
    assert res["category"] != lynch.ASSET
    keys = {m["key"] for m in res["metrics"]}
    assert "equity_to_assets" in keys and "debt_to_equity" not in keys and "inventory" not in keys


# ---------------------------------------------------------------- price

def test_peg_and_dividend_adjustment():
    rows = rows_for(growth=0.12, payout=0.5, debt=1e9)
    res = run(rows, pe=12)
    g = res["growth_used"]
    assert res["pe"] == pytest.approx(12)
    assert res["peg"] == pytest.approx(12 / (g * 100))
    assert res["peg_dividend_adjusted"] == pytest.approx(12 / ((g + res["dividend_yield"]) * 100))
    assert res["peg_dividend_adjusted"] < res["peg"]


def test_price_rating_follows_peg():
    rows = rows_for(growth=0.20, payout=0, debt=1e9)
    assert run(rows, pe=12)["price_rating"] == lynch.UNDER       # PEG ~0.6
    assert run(rows, pe=25)["price_rating"] == lynch.FAIRLY      # ~1.25
    assert run(rows, pe=45)["price_rating"] == lynch.OVER        # ~2.25


def test_growth_capped_at_25_percent():
    rows = rows_for(growth=0.45, payout=0, debt=1e9)
    res = run(rows, pe=20)
    assert res["growth_used"] == lynch.GROWTH_CAP
    assert res["peg"] == pytest.approx(20 / 25)
    growth_pace = next(m for m in res["metrics"] if m["key"] == "growth_pace")
    assert growth_pace["rating"] == "OK"


def test_shrinking_earnings_is_poor_price():
    rows = rows_for(growth=-0.04, debt=1e9)
    rows[-1]["equity"] = 6e9   # keep the price above tangible book so it is not an asset play
    res = run(rows, pe=6, mcap=None)
    assert res["category"] == lynch.SLOW and res["metrics"][0]["rating"] == "Ideal"  # the dividend yield carries it
    rows = rows_for(growth=-0.04, payout=0, debt=1e9)
    rows[-1]["equity"] = 6e9
    res = run(rows, pe=6)
    assert res["metrics"][0]["rating"] == "Poor" and res["price_rating"] == lynch.OVER


def test_recent_earnings_slump_caps_price():
    rows = rows_for(growth=0.20, payout=0, debt=1e9)
    ttm = {"net_income": rows[-1]["net_income"] * 0.7, "end": "2026-09-30", "months": 9}
    res = run(rows, pe=8, ttm=ttm)
    assert res["price_rating"] == lynch.FAIRLY and res["recent_earnings_falling"]
    assert any(w.startswith("Recent earnings falling") for w in res["warnings"])


def test_pe_uses_last_twelve_months():
    rows = rows_for(growth=0.10, debt=1e9)
    ttm = {"net_income": rows[-1]["net_income"] * 1.1, "end": "2026-09-30", "months": 9}
    res = run(rows, ttm=ttm, mcap=rows[-1]["net_income"] * 1.1 * 14)
    assert res["pe"] == pytest.approx(14)


# ---------------------------------------------------------------- balance sheet

def test_inventory_faster_than_sales_is_poor():
    good = run(rows_for(growth=0.10, inventory_growth=0.05))
    bad = run(rows_for(growth=0.10, inventory_growth=0.25))
    rating = lambda res: next(m for m in res["metrics"] if m["key"] == "inventory")["rating"]
    assert rating(good) == "Ideal" and rating(bad) == "Poor"


def test_no_inventory_is_not_rated():
    res = run(rows_for(growth=0.10, inventory_pct=0))
    assert next(m for m in res["metrics"] if m["key"] == "inventory")["rating"] == "n/a"


def test_debt_to_equity_bands():
    low = run(rows_for(growth=0.10, debt=0.5e9, equity0=20e9))
    high = run(rows_for(growth=0.10, debt=60e9, equity0=8e9))
    de = lambda res: next(m for m in res["metrics"] if m["key"] == "debt_to_equity")["rating"]
    assert de(low) == "Ideal" and de(high) == "Poor"


# ---------------------------------------------------------------- verdict and eligibility

def test_verdict_matrix_and_manual_downgrade():
    rows = rows_for(growth=0.20, payout=0, debt=0.2e9, equity0=20e9, inventory_growth=0.1)
    res = run(rows, pe=12)
    assert res["story_grade"] == lynch.STRONG and res["verdict"] == "Lynch buy candidate"
    res = run(rows, pe=12, overrides={"two_minute_story": "no"})
    assert res["story_grade"] == lynch.MIXED and res["verdict"] == "Cheap, check the story"


def test_eligibility():
    rows = rows_for(growth=0.1)
    assert lynch.eligibility(rows, None, "company") is None
    assert lynch.eligibility(rows, None, "reit") == "excluded_type"
    assert lynch.eligibility(rows[:4], None, "company") == "too_short"
    assert lynch.eligibility(rows, {"net_income": -5.0}, "company") == "losing_money"
    assert lynch.eligibility(rows, None, "utility") is None     # Lynch owned utilities as slow growers


def test_sort_key_orders_by_verdict_then_story_then_peg():
    rows = [
        {"t": "a", "verdict_rank": 2, "peg_dividend_adjusted": 0.5, "story_score": 95, "category": lynch.FAST},
        {"t": "b", "verdict_rank": 1, "peg_dividend_adjusted": 0.9, "story_score": 70, "category": lynch.FAST},
        {"t": "c", "verdict_rank": 1, "peg_dividend_adjusted": 0.4, "story_score": 70, "category": lynch.STALWART},
        {"t": "d", "verdict_rank": 1, "peg_dividend_adjusted": 0.8, "story_score": 90, "category": lynch.FAST},
        {"t": "e", "verdict_rank": 1, "peg_dividend_adjusted": 0.2, "story_score": 100, "category": lynch.FAST, "too_cheap": True},
    ]
    assert [r["t"] for r in sorted(rows, key=lynch.sort_key)] == ["d", "c", "b", "e", "a"]


# ---------------------------------------------------------------- end to end (no network)

def test_run_main_writes_both_modules(tmp_path, monkeypatch):
    from screener import run as runmod
    from screener.sec import Listing, Profile

    steady = facts_from(company(start_year=2014, years=12, growth=0.12))
    loser = company(start_year=2014, years=12, growth=0.12, losses=(2024,))
    loser_facts = facts_from(loser)
    listings = [Listing(1, "Steady Co", "STDY", "NYSE"), Listing(2, "Comeback Co", "BACK", "Nasdaq"),
                Listing(3, "Landlord REIT", "RENT", "NYSE")]
    profiles = {1: Profile(1, "Steady Co", 3571, "Computers", ["STDY"], True, "2026-02-15"),
                2: Profile(2, "Comeback Co", 3571, "Computers", ["BACK"], True, "2026-02-15"),
                3: Profile(3, "Landlord REIT", 6798, "REIT", ["RENT"], True, "2026-02-15")}
    facts = {1: steady, 2: loser_facts, 3: steady}

    class FakeSEC:
        def __init__(self, f): pass
        def listings(self): return listings
        def profile(self, cik): return profiles.get(cik)
        def company_facts(self, cik): return facts.get(cik)

    class FakePrices:
        def __init__(self, f, *a): pass
        def probe(self): return {"yfinance": "ok"}
        def history(self, t):
            ph = flat_prices(50.0)
            ph.market_cap = 50e9
            return ph

    class FakeMacro:
        def __init__(self, f): pass
        def treasury_10y(self): return (0.045, "2026-12-01")
        def buffett_indicator(self): return None

    monkeypatch.setattr(runmod, "SEC", FakeSEC)
    monkeypatch.setattr(runmod, "Prices", FakePrices)
    monkeypatch.setattr(runmod, "Macro", FakeMacro)

    class FakeInsiders:
        def __init__(self, f, c): pass
        def summary(self): return {1: {"bought": 250_000.0, "sold": 0.0, "buyers": 2, "sellers": 0, "last_buy": "2026-11-02"}}

    monkeypatch.setattr(runmod, "Insiders", FakeInsiders)
    monkeypatch.setenv("SEC_USER_AGENT", "test test@example.com")
    assert runmod.main(["--out", str(tmp_path / "data"), "--cache", str(tmp_path / "cache"), "--workers", "1"]) == 0

    data = tmp_path / "data"
    b = json.loads((data / "buffett.json").read_text())
    l = json.loads((data / "lynch.json").read_text())
    assert [c["ticker"] for c in b["companies"] + b["knocked_out"]] == ["STDY"]
    assert {c["ticker"] for c in l["companies"]} == {"STDY", "BACK"}
    assert next(c for c in l["companies"] if c["ticker"] == "BACK")["category"] == lynch.TURNAROUND
    assert (data / "lynch" / "BACK.json").exists() and (data / "buffett" / "STDY.json").exists()
    bx = {c["ticker"]: c["reason"] for c in json.loads((data / "buffett_excluded.json").read_text())["companies"]}
    lx = {c["ticker"]: c["reason"] for c in json.loads((data / "lynch_excluded.json").read_text())["companies"]}
    assert bx == {"BACK": "too_short_or_losses", "RENT": "excluded_type"}
    assert lx == {"RENT": "excluded_type"}
    assert l["counts"]["scored"] == 2 and b["counts"]["scored"] == 1
    assert next(c for c in l["companies"] if c["ticker"] == "STDY")["insider_buying"]
    y = json.loads((data / "young_buffett.json").read_text())
    assert {c["ticker"] for c in y["companies"]} == {"STDY", "BACK"} and (data / "young_buffett" / "BACK.json").exists()
    yx = {c["ticker"]: c["reason"] for c in json.loads((data / "young_buffett_excluded.json").read_text())["companies"]}
    assert yx == {"RENT": "excluded_type"}
    h = json.loads((data / "compounders.json").read_text())   # $50B companies are over the $10B limit
    hx = {c["ticker"]: c["reason"] for c in json.loads((data / "compounders_excluded.json").read_text())["companies"]}
    assert h["companies"] == [] and hx == {"STDY": "too_big", "BACK": "too_big", "RENT": "excluded_type"}


def test_growth_uses_lower_of_5_and_10_years():
    rows = rows_for(growth=0.05, payout=0, debt=1e9)
    for r in rows[-6:-5]:                   # a slump year five years back (2020)
        r["eps_diluted"] *= 0.4
        r["net_income"] *= 0.4
    res = run(rows, pe=10)
    assert res["growth_5y"] > 0.15 and res["growth_used"] == pytest.approx(res["growth_10y"])
    assert res["category"] == lynch.STALWART


def test_one_off_gain_below_operating_line():
    rows = rows_for(growth=0.10, debt=1e9)
    last = rows[-1]
    ttm = {"net_income": last["net_income"] * 1.8, "operating_income": last["operating_income"] * 1.1,
           "end": "2026-09-30", "months": 9}
    res = run(rows, ttm=ttm, mcap=last["net_income"] * 20)
    assert res["earnings_ttm"] == pytest.approx(last["net_income"] * 1.1)
    assert res["pe"] == pytest.approx(20 / 1.1)
    assert any(w.startswith("One-off gain") for w in res["warnings"])
    ttm["operating_income"] = last["operating_income"] * 1.7   # the business itself grew: no adjustment
    assert run(rows, ttm=ttm)["earnings_ttm"] == pytest.approx(last["net_income"] * 1.8)


def test_fast_compounder_in_cyclical_industry_is_not_cyclical():
    rows = rows_for(growth=0.30)
    for r, f in zip(rows[-10:], [1, 0.7, 1, 1, 0.7, 1, 1, 1, 1, 1]):
        r["eps_diluted"] *= f
        r["net_income"] *= f
    assert run(rows, sic=3674)["category"] != lynch.CYCLICAL


def test_too_cheap_flag():
    rows = rows_for(growth=0.20, payout=0, debt=1e9)
    rows[-1]["equity"] = rows[-1]["net_income"] * 2      # keep it from being an asset play
    res = run(rows, pe=4)
    assert res["category"] == lynch.FAST and res["too_cheap"] and any(w.startswith("Too cheap?") for w in res["warnings"])
    assert not run(rows, pe=12)["too_cheap"]


def test_bank_checks():
    rows = rows_for(growth=0.08)
    for r in rows:
        r["loans"] = r["total_assets"] * 0.6
        r["credit_provision"] = r["loans"] * 0.03          # a consumer lender's losses
    res = run(rows, kind="bank", sic=6141)
    m = {x["key"]: x for x in res["metrics"]}
    assert m["credit_losses"]["rating"] == "Poor"
    assert m["roa"]["rating"] in ("Ideal", "OK", "Poor") and m["steady_profits"]["rating"] == "Ideal"
    assert "peak_earnings" in m and "combined_ratio" not in m
    ins = {x["key"] for x in run(rows, kind="insurer", sic=6331)["metrics"]}
    assert "combined_ratio" in ins and "credit_losses" not in ins


def test_financial_at_peak_earnings_is_capped():
    rows = rows_for(growth=0.02, payout=0)
    ttm = {"net_income": rows[-1]["net_income"] * 2.5, "end": "2026-09-30", "months": 9}
    res = run(rows, kind="insurer", sic=6331, ttm=ttm, pe=3)
    assert res["price_rating"] != lynch.UNDER


def test_insider_metric():
    rows = rows_for(growth=0.10)
    m = lambda res: next(x for x in res["metrics"] if x["key"] == "insiders")
    assert m(run(rows))["rating"] == "n/a"
    buy = {"bought": 300_000.0, "sold": 0.0, "buyers": 1, "sellers": 0, "last_buy": "2026-10-01"}
    assert m(run(rows, insiders=buy, insider_data=True))["rating"] == "Ideal"
    sell = {"bought": 0.0, "sold": 9e6, "buyers": 0, "sellers": 3, "last_buy": None}
    res = run(rows, insiders=sell, insider_data=True)
    assert m(res)["rating"] == "n/a" and "sold" in m(res)["display"]


def test_insider_zip_parsing():
    import io
    import zipfile
    from datetime import date
    from screener.insiders import parse_zip, zip_links
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("SUBMISSION.tsv", "ACCESSION_NUMBER\tDOCUMENT_TYPE\tISSUERCIK\n"
                    "a1\t4\t320193\na2\t4\t320193\na3\t4\t789\na4\t3\t320193\n")
        zf.writestr("REPORTINGOWNER.tsv", "ACCESSION_NUMBER\tRPTOWNERCIK\tRPTOWNER_RELATIONSHIP\n"
                    "a1\t11\tDirector\na2\t12\tOfficer\na3\t13\tTenPercentOwner\n")
        zf.writestr("NONDERIV_TRANS.tsv", "ACCESSION_NUMBER\tTRANS_DATE\tTRANS_CODE\tTRANS_SHARES\tTRANS_PRICEPERSHARE\n"
                    "a1\t15-MAR-2026\tP\t1000\t50\n"
                    "a2\t01-APR-2026\tS\t200\t60\n"
                    "a2\t01-APR-2026\tM\t999\t1\n"
                    "a1\t15-MAR-2024\tP\t1000\t50\n"
                    "a3\t02-MAY-2026\tP\t1000\t10\n")
    out = {}
    parse_zip(buf.getvalue(), date(2025, 12, 11), out)
    assert out[320193]["bought"] == 50_000 and out[320193]["sold"] == 12_000
    assert out[320193]["buyers"] == {"11"} and out[320193]["last_buy"] == "2026-03-15"
    assert 789 not in out                     # 10% holder buying is not an insider signal
    html = '<a href="/files/structureddata/data/insider-transactions-data-sets/2025q4_form345.zip">' \
           '<a href="https://www.sec.gov/files/x/2026q3_form345.zip">'
    assert zip_links(html) == ["https://www.sec.gov/files/x/2026q3_form345.zip",
                               "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/2025q4_form345.zip"]


def test_bank_growth_capped_at_sustainable_rate():
    rows = rows_for(growth=0.20, payout=0.5)
    for r in rows:
        r["equity"] = r["net_income"] / 0.10          # ROE 10%, keeps half: sustainable growth ~5%
    bank = run(rows, kind="bank", sic=6022, pe=10)
    assert bank["growth_used"] == pytest.approx(0.05, abs=0.01)
    assert any("sustainable" in n or "own profits" in n for n in bank["notes"])
    assert run(rows, pe=10)["growth_used"] > 0.15     # an ordinary company is not capped


def test_financial_sector_has_stricter_peg_bands():
    # An asset manager (SIC 6282, kind "company") with a PEG of ~0.6: Undervalued for a normal
    # company, only Fairly priced for a financial, whose P/Es always run lower.
    rows = rows_for(growth=0.20, payout=0, debt=1e9)
    assert run(rows, pe=12)["price_rating"] == lynch.UNDER
    fin = run(rows, pe=12, sic=6282)
    assert fin["price_rating"] == lynch.FAIRLY
    peg = next(m for m in fin["metrics"] if m["key"] == "peg")
    assert "financial" in peg["rule"].lower() and peg["note"]
    assert run(rows, pe=8, sic=6282)["price_rating"] == lynch.UNDER   # PEG ~0.4 < 0.5
    # fair value uses two-thirds of the usual fair P/E
    assert fin["fair_value"] == pytest.approx(run(rows, pe=12)["fair_value"] * 2 / 3)

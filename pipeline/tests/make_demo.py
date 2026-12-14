"""Write a demo dataset of FICTIONAL companies so the web page can be previewed offline.

    python pipeline/tests/make_demo.py /tmp/demo/data

The payload is marked "demo": true and the page shows a banner saying so. Real data comes only
from `python -m screener.run`.
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from screener import buffett, chuck_akre, druckenmiller as dm, compounders, lynch, nick_sleep, terry_smith, young_buffett  # noqa: E402
from screener.financials import annual_table  # noqa: E402
from screener.prices import PriceHistory  # noqa: E402
from screener import summary  # noqa: E402
from screener.run import write_druckenmiller_output, write_compounders_output, write_lynch_output, write_output, write_smith_output, write_young_output  # noqa: E402
from screener.run import write_akre_output, write_sleep_output  # noqa: E402
from screener.sectors import SECTORS  # noqa: E402
from synth import company, facts_from  # noqa: E402

NAMES = ["Alder Brands", "Beacon Payments", "Cedar Rail", "Delta Tools", "Ember Foods", "Fjord Software",
         "Granite Insurance", "Harbor Bank", "Iris Medical", "Juniper Retail", "Kestrel Chips", "Lumen Media",
         "Maple Chemicals", "Nimbus Cloud", "Orchid Apparel", "Pioneer Freight", "Quarry Materials",
         "Ridge Energy", "Summit Staffing", "Tidal Airlines"]


def main(out: str) -> None:
    rnd = random.Random(7)
    results, lynch_results, young_results, compounders_results, smith_results = [], [], [], [], []
    sleep_results, akre_results = [], []
    for i, name in enumerate(NAMES):
        kw = dict(growth=rnd.uniform(0.0, 0.14), gross_margin=rnd.uniform(0.2, 0.7), op_margin=rnd.uniform(0.05, 0.35),
                  debt=rnd.uniform(0.5e9, 12e9), interest=rnd.uniform(20e6, 400e6), share_drift=rnd.uniform(-0.03, 0.02),
                  capex_pct=rnd.uniform(0.02, 0.12), revenue=rnd.uniform(2e9, 40e9))
        if i in (17, 19):
            kw["losses"] = (2021,)
        if i in (5, 10, 13):
            kw["growth"] = rnd.uniform(0.18, 0.30)
        if i == 15:
            kw["losses"] = (2024,)
        rows = annual_table(facts_from(company(start_year=2015, years=11, **kw)))
        eps = rows[-1]["eps_diluted"]
        pe = rnd.uniform(7, 38)
        hist = [(f"{y}-{m:02d}-01", eps * pe * (0.6 + 0.04 * (y - 2014))) for y in range(2014, 2026) for m in range(1, 13)]
        ph = PriceHistory("DEMO", eps * pe, "2025-12-01", hist, [], "demo")
        kind = "bank" if "Bank" in name else "insurer" if "Insurance" in name else "company"
        res = buffett.evaluate(buffett.Inputs(
            ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
            shares_outstanding=rows[-1]["shares_diluted"], price_history=ph, treasury_10y=0.043,
            restatements=[], auditor_changes=[], amended_10k=[], exchange="NYSE", sector="Demo sector"))
        group = ["Technology", "Financials", "Industrials", "Consumer Staples", "Health Care"][i % 5]
        res["sector_group"] = group
        results.append(res)
        sic = {"Ridge Energy": 1311, "Quarry Materials": 3241, "Tidal Airlines": 4512, "Maple Chemicals": 2821}.get(name, 7372)
        lres = lynch.evaluate(lynch.Inputs(
            ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=rows, price=ph.price,
            price_as_of=ph.as_of, market_cap=ph.price * rows[-1]["shares_diluted"], price_history=ph, sic=sic,
            exchange="NYSE", sector="Demo sector"))
        lres["sector_group"] = group
        lynch_results.append(lres)
        if kind == "company":
            # Young Buffett looks at small companies: scale each one down to $60M–$2.5B.
            small = rnd.uniform(0.003, 0.08)
            srows = [{k: (v * small if isinstance(v, float) and k not in ("eps_diluted",) else v) for k, v in r.items()} for r in rows]
            if i in (3, 8, 12):  # a few cash-rich net-nets
                srows[-1]["current_assets"] = (srows[-1].get("total_liabilities") or 0) + srows[-1]["equity"] * 1.2
            yres = young_buffett.evaluate(young_buffett.Inputs(
                ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=srows, price=ph.price,
                price_as_of=ph.as_of, market_cap=ph.price * rows[-1]["shares_diluted"] * small * rnd.uniform(0.25, 1.1),
                exchange="NYSE", sector="Demo sector"))
            yres["sector_group"] = group
            young_results.append(yres)
            hres = compounders.evaluate(compounders.Inputs(
                ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=srows, price=ph.price,
                price_as_of=ph.as_of, market_cap=ph.price * rows[-1]["shares_diluted"] * small, sic=2330 if "Apparel" in name else sic,
                shares_now=srows[-1]["shares_diluted"], insider_data=True,
                insiders={"insider_shares": srows[-1]["shares_diluted"] * rnd.uniform(0, 0.3), "insider_holders": 3},
                exchange="NYSE", sector="Demo sector"))
            hres["sector_group"] = group
            compounders_results.append(hres)
            last = rows[-1]
            fcf = last["operating_cash_flow"] - last["capex"] - last["sbc"]
            sres = terry_smith.evaluate(terry_smith.Inputs(
                ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=rows, price=ph.price,
                price_as_of=ph.as_of, market_cap=fcf / rnd.uniform(0.02, 0.06) if fcf > 0 else ph.price * last["shares_diluted"],
                sic=[7372, 3841, 2844, 7374][i % 4] if sic == 7372 else sic, treasury_10y=0.043,
                exchange="NYSE", sector="Demo sector"))
            sres["sector_group"] = group
            sres.update({"sic": [7372, 3841, 2844, 7374][i % 4] if sic == 7372 else sic})
            smith_results.append(sres)
            common = dict(ticker=f"DEM{chr(65 + i)}", name=f"{name} (fictional)", kind=kind, rows=rows, price=ph.price,
                          price_as_of=ph.as_of, sic=sres["sic"], exchange="NYSE", sector="Demo sector")
            slres = nick_sleep.evaluate(nick_sleep.Inputs(market_cap=(last["gross_profit"] or 1) * rnd.uniform(2, 12), **common))
            slres["sector_group"] = group
            sleep_results.append(slres)
            akres = chuck_akre.evaluate(chuck_akre.Inputs(
                market_cap=fcf / rnd.uniform(0.02, 0.07) if fcf > 0 else ph.price * last["shares_diluted"],
                shares_now=last["shares_diluted"], insider_data=True,
                insiders={"insider_shares": last["shares_diluted"] * rnd.uniform(0, 0.08)}, **common))
            akres["sector_group"] = group
            akre_results.append(akres)
    terry_smith.apply_peers(smith_results)
    summary.attach({"buffett": results, "lynch": lynch_results, "young": young_results, "smith": smith_results,
                    "sleep": sleep_results, "akre": akre_results})
    write_output(Path(out), results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: 20 fictional companies", "min_market_cap_usd": 3e8},
        "treasury_10y": {"value": 0.043, "as_of": "2025-12-01", "source": "demo"},
        "buffett_indicator": {"value": 1.9, "as_of": "2025-07-01", "historical_average": 0.85, "percentile": 97.0,
                              "zone": "Very expensive", "history": [(f"{2006 + i // 4}-{(i % 4) * 3 + 1:02d}-01", 0.7 + i * 0.015) for i in range(80)],
                              "source": "demo"},
        "counts": {"listed": 20},
    })
    write_young_output(Path(out), young_results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: fictional companies", "min_market_cap_usd": 5e7},
        "counts": {"listed": 20},
    })
    write_compounders_output(Path(out), compounders_results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: fictional companies", "min_market_cap_usd": 5e7},
        "counts": {"listed": 20},
    })
    fs_rows = [{"issuer": f"{n} (fictional)", "cusip": f"FSM{i:05d}", "value": v, "shares": v / 80, "put_call": None,
                "title": "COM", "share_type": "SH", "ticker": t}
               for i, (n, t, v) in enumerate([("Alder Brands", "DEMA", 2.1e9), ("Beacon Payments", "DEMB", 1.6e9),
                                              ("Iris Medical", "DEMI", 1.2e9), ("Fjord Software", "DEMF", 9e8),
                                              ("Ember Foods", "DEME", 6e8)])]
    fs_pos, fs_sold = dm.compare_holdings(fs_rows, [dict(r, shares=r["shares"] * 1.05) for r in fs_rows])
    write_smith_output(Path(out), smith_results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: fictional companies", "min_market_cap_usd": 3e8},
        "counts": {"listed": 20},
    }, {"filer": "Fundsmith LLP (demo)", "cik": 1569205, "period": "2025-09-30", "filed": "2025-11-14", "previous_period": "2025-06-30",
        "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1569205&type=13F-HR",
        "total_value": sum(r["value"] for r in fs_rows), "positions": fs_pos, "sold": fs_sold})
    qmeta = {"demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
             "universe": {"description": "Demo: fictional companies", "min_market_cap_usd": 3e8}, "counts": {"listed": 20}}
    write_sleep_output(Path(out), sleep_results, qmeta)
    ak_rows = [dict(r, issuer=r["issuer"], cusip="AK" + r["cusip"]) for r in fs_rows[:3]]
    ak_pos, ak_sold = dm.compare_holdings(ak_rows, ak_rows)
    write_akre_output(Path(out), akre_results, qmeta, {
        "filer": "Akre Capital Management (demo)", "cik": 1112520, "period": "2025-09-30", "filed": "2025-11-14",
        "previous_period": "2025-06-30", "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1112520&type=13F-HR",
        "total_value": sum(r["value"] for r in ak_rows), "positions": ak_pos, "sold": ak_sold})
    write_lynch_output(Path(out), lynch_results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: 20 fictional companies", "min_market_cap_usd": 3e8},
        "counts": {"listed": 20},
    })
    write_druckenmiller_output(Path(out), demo_druckenmiller(rnd), {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: made-up prices for the real asset list"}})


def demo_druckenmiller(rnd):
    """Made-up macro series and prices run through the real Druckenmiller rules."""
    from datetime import date, timedelta
    d0 = date(2020, 1, 1)

    def daily(f, n=2160, step=1):
        return [((d0 + timedelta(days=i * step)).isoformat(), f(i)) for i in range(n // step)]
    walcl = daily(lambda i: 7.0e6 - 300 * max(0, i - 1500) + 900 * max(0, i - 2000), step=7)
    tga = daily(lambda i: 750_000.0, step=7)
    rrp = daily(lambda i: 400.0 - min(390, i * 0.5))
    cpi = [(f"{2006 + i // 12}-{i % 12 + 1:02d}-01", 200 * 1.0025 ** i) for i in range(240)]
    signals = {s["key"]: s for s in [
        dm.liquidity_signal(dm.net_liquidity(walcl, tga, rrp)),
        dm.fed_signal(daily(lambda i: 5.3 if i < 1900 else 4.4)),
        dm.real_rate_signal(daily(lambda i: 2.2 - max(0, i - 1950) * 0.003)),
        dm.curve_signal(daily(lambda i: -0.4 + i * 0.0004), daily(lambda i: 0.2)),
        dm.credit_signal(daily(lambda i: 3.4 + 0.1 * ((i % 90) / 90))),
        dm.dollar_signal(daily(lambda i: 125 - max(0, i - 1900) * 0.02)),
        dm.inflation_signal(cpi)] if s}
    for s in signals.values():
        s["as_of"] = "2025-11-28"
    prices = {}
    for t in dm.ASSETS:
        drift = rnd.uniform(-0.006, 0.014) * (2.5 if t == "BTC-USD" else 1)
        vol = 0.08 if t == "BTC-USD" else 0.002 if t == "BIL" else 0.035
        px, series = 100.0, []
        for i in range(156):
            px *= 1 + drift + rnd.gauss(0, vol) + (0.05 if t in ("GLD", "SLV") and i > 140 else 0)
            series.append((f"{2013 + i // 12}-{i % 12 + 1:02d}-01", px))
        prices[t] = series
    assets = dm.evaluate_assets(prices, signals, tbill_yield=4.2, inflation_yoy=signals["I"]["value"])
    rows = [{"issuer": f"{n} (fictional)", "cusip": f"DEMO{i:05d}", "value": v, "shares": v / 50, "put_call": None,
             "title": "COM", "share_type": "SH", "ticker": f"DEM{chr(65 + i)}"}
            for i, (n, v) in enumerate([("Alder Brands", 6.1e8), ("Beacon Payments", 4.2e8), ("Cedar Rail", 2.6e8),
                                        ("Fjord Software", 2.2e8), ("Kestrel Chips", 1.5e8)])]
    before = [dict(r, shares=r["shares"] * 0.7) for r in rows[1:]] + [{"issuer": "Old Holding (fictional)", "cusip": "OLD", "value": 1e8,
                                                                        "shares": 1, "put_call": None, "title": "COM", "share_type": "SH"}]
    positions, sold = dm.compare_holdings(rows, before)
    holdings = {"filer": "Duquesne Family Office LLC (demo)", "cik": dm.DUQUESNE_CIK, "period": "2025-09-30", "filed": "2025-11-14",
                "previous_period": "2025-06-30", "url": "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=1536411&type=13F-HR",
                "total_value": sum(r["value"] for r in rows), "positions": positions, "sold": sold}
    return {"signals": signals, "regime": dm.regime(signals), "assets": assets, "holdings": holdings,
            "extra": {"tbill_yield": 4.2, "tbill_as_of": "2025-11-28", "missing_series": []}, "missing_assets": []}


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo/data")

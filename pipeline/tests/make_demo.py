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

from screener import buffett, lynch, young_buffett  # noqa: E402
from screener.financials import annual_table  # noqa: E402
from screener.prices import PriceHistory  # noqa: E402
from screener.run import write_lynch_output, write_output, write_young_output  # noqa: E402
from screener.sectors import SECTORS  # noqa: E402
from synth import company, facts_from  # noqa: E402

NAMES = ["Alder Brands", "Beacon Payments", "Cedar Rail", "Delta Tools", "Ember Foods", "Fjord Software",
         "Granite Insurance", "Harbor Bank", "Iris Medical", "Juniper Retail", "Kestrel Chips", "Lumen Media",
         "Maple Chemicals", "Nimbus Cloud", "Orchid Apparel", "Pioneer Freight", "Quarry Materials",
         "Ridge Energy", "Summit Staffing", "Tidal Airlines"]


def main(out: str) -> None:
    rnd = random.Random(7)
    results, lynch_results, young_results = [], [], []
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
    write_lynch_output(Path(out), lynch_results, {
        "demo": True, "generated_at": "2025-12-01T12:00:00+00:00",
        "universe": {"description": "Demo: 20 fictional companies", "min_market_cap_usd": 3e8},
        "counts": {"listed": 20},
    })


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo/data")

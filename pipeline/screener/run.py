"""Run the stock modules (Buffett, Lynch) end to end. Each company's SEC data and price are fetched
once and scored by every module it qualifies for. Writes data/<module>.json plus one detail file
per company in data/<module>/.

    SEC_USER_AGENT="investor-screener you@example.com" python -m screener.run

Options: --tickers AAPL,KO to run a few names, --limit N to stop after N companies.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import ai_take, buffett, chuck_akre, druckenmiller, compounders, lynch, nick_sleep, terry_smith, young_buffett
from .financials import annual_table, apply_splits, latest_shares_outstanding, trailing_twelve_months
from .http import Fetcher
from .macro import FRED_HOSTS, Macro
from .prices import PRICE_HOSTS, PRICE_RETRIES, PRICE_TIMEOUTS, Prices
from .insiders import Insiders
from .sec import SEC, SEC_HOSTS
from . import summary
from .sectors import SECTORS, sector_group

log = logging.getLogger("screener")

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TREASURY = 0.045
TABLE_VERSION = 10
MODULES = ("buffett", "lynch", "young", "compounders", "smith", "sleep", "akre")
_COMMON = ("listed", "skipped_time_budget", "no_10k", "excluded_type", "no_price", "below_min_cap", "scored", "error")
STATUSES = {"buffett": _COMMON + ("too_short_or_losses",), "lynch": _COMMON + ("too_short", "losing_money"),
            "young": _COMMON + ("too_short",), "compounders": _COMMON + ("too_short", "too_big"), "smith": _COMMON + ("too_short",), "sleep": _COMMON + ("too_short",), "akre": _COMMON + ("too_short",)}


def load_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text()) or {}


def cached_table(cache_dir: Path, sec: SEC, cik: int, latest_10k: str | None):
    """Extracted annual tables (plus last-12-months figures) are cached and only rebuilt when
    the company files a new 10-K or 10-Q. latest_10k is the key: both filing dates joined."""
    path = cache_dir / "tables" / f"{cik}.json"
    if path.exists():
        try:
            cached = json.loads(path.read_text())
            if cached.get("latest_10k_filed") == latest_10k and cached.get("version") == TABLE_VERSION:
                return cached["rows"], cached.get("shares_outstanding"), cached.get("ttm")
        except (OSError, ValueError, KeyError):
            pass
    facts = sec.company_facts(cik)
    if not facts:
        return None, None, None
    rows = annual_table(facts)
    shares = latest_shares_outstanding(facts)
    ttm = trailing_twelve_months(facts, rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": TABLE_VERSION, "latest_10k_filed": latest_10k, "rows": rows,
                                "shares_outstanding": shares, "ttm": ttm}))
    return rows, shares, ttm


def filing_key(prof) -> str:
    return f"{prof.latest_10k_filed}|{prof.latest_10q_filed}"


def merge_predecessor(old_rows, new_rows):
    """Join an old filer's annual rows in front of a new filer's. Years the new filer
    reports win; old rows whose year end is within 300 days of a new row are dropped."""
    from datetime import date
    new_rows = new_rows or []
    new_ends = [date.fromisoformat(r["fy_end"]) for r in new_rows]
    kept = [r for r in old_rows or []
            if all(abs((date.fromisoformat(r["fy_end"]) - e).days) > 300 for e in new_ends)]
    return sorted(kept + list(new_rows), key=lambda r: r["fy_end"])


def quick_profit_check(rows, kind=None) -> bool:
    """Cheap version of the first knockout, so prices are only fetched for plausible names."""
    ni = [r.get("net_income") for r in rows[-10:]]
    if len(ni) < 7:
        return False
    if buffett.paper_loss_reason(kind, rows):
        return True
    last5 = ni[-5:]
    return all(x is not None and x > 0 for x in last5)


def adjust_shares(shares: tuple | list | None, splits) -> float | None:
    if not shares:
        return None
    val, filed = shares
    for d, ratio in splits or []:
        if d > filed and ratio > 0:
            val *= ratio
    return val


def choose_shares(cover_shares, rows, ph):
    """Shares for market cap. Yahoo's market cap is preferred (it handles share classes);
    otherwise the 10-K cover-page count, unless it disagrees with the annual diluted count by
    more than 25%, which happens with multi-class companies."""
    if getattr(ph, "market_cap", None) and ph.price:
        return ph.market_cap / ph.price, None
    diluted = next((r.get("shares_diluted") for r in reversed(rows) if r.get("shares_diluted")), None)
    if cover_shares and (not diluted or 0.75 <= cover_shares / diluted <= 1.33):
        return cover_shares, None
    if diluted:
        return diluted, "Market cap uses the latest annual diluted share count (cover-page count looked incomplete)."
    return cover_shares, None


def share_change_warning(shares_now, rows):
    """Flag when today's share count is far from the last annual report's (mergers, spin-offs,
    big issues or buybacks): per-share history then mixes the old and new company."""
    diluted = next((r.get("shares_diluted") for r in reversed(rows) if r.get("shares_diluted")), None)
    if not shares_now or not diluted:
        return None
    ratio = shares_now / diluted
    if 0.67 <= ratio <= 1.5:
        return None
    return (f"Share count changed {ratio - 1:+.0%} since the last annual report (often a merger, spin-off or large "
            "share issue). Ten-year history describes the company before that change, so check the latest 10-Q.")


def summary_row(res: dict) -> dict:
    v = res.get("valuation") or {}
    return {
        "ticker": res["ticker"], "name": res["name"], "exchange": res["exchange"], "sector": res["sector"],
        "kind": res["kind"], "price": res["price"], "market_cap": res["market_cap"],
        "quality_score": res["quality_score"], "quality_grade": res["quality_grade"],
        "price_rating": v.get("rating"), "margin_of_safety": v.get("margin_of_safety"),
        "owner_earnings_yield": v.get("owner_earnings_yield"), "intrinsic_value": v.get("intrinsic_value"),
        "verdict": res["verdict"], "verdict_rank": res["verdict_rank"],
        "passed_knockouts": res["passed_knockouts"],
        "failed_knockouts": [k["label"] for k in res["knockouts"] if not k["passed"]],
        "ratings": {m["key"]: m["rating"] for m in res["metrics"]},
        "value_range": v.get("value_range"),
        "returns_declining": any(w.startswith("Returns declining") for w in res.get("warnings", [])),
        "share_count_changed": any(w.startswith("Share count changed") for w in res.get("warnings", [])),
        "recent_earnings_falling": bool(res.get("recent_earnings_falling")),
        "sector_group": res.get("sector_group", "Other"),
    }


TOP_N = 10
TOP_PER_SECTOR = 3   # the featured top 10 holds at most this many from one sector; the full table keeps all


def featured(rows: list[dict], ok) -> list[str]:
    """Top-10 tickers in sort order, at most TOP_PER_SECTOR from one sector, so one cheap sector
    (often banks and insurers) cannot fill the whole list."""
    out, per = [], {}
    for r in rows:
        if not ok(r):
            continue
        g = r.get("sector_group") or "Other"
        if per.get(g, 0) >= TOP_PER_SECTOR:
            continue
        per[g] = per.get(g, 0) + 1
        out.append(r["ticker"])
        if len(out) == TOP_N:
            break
    return out


QUALITY_ORDER = {"Wonderful": 0, "Good/Fair": 1, "Fails": 2}
PRICE_ORDER = {"Amazing price": 0, "Fair price": 1, "Full price": 2}


def sort_key(row: dict):
    """Quality first, price second: a wonderful company at a full price ranks above a
    mediocre one at a bargain price."""
    mos = row.get("margin_of_safety")
    return (QUALITY_ORDER.get(row["quality_grade"], 3), PRICE_ORDER.get(row.get("price_rating"), 3),
            bool(row.get("recent_earnings_falling")), -row["quality_score"], -(mos if mos is not None else -9))


def write_output(out_dir: Path, results: list[dict], meta: dict) -> dict:
    """Write the leaderboard file and per-company detail files. Returns the leaderboard payload."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / "buffett"
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()

    passed = [r for r in results if r["passed_knockouts"]]
    failed = [r for r in results if not r["passed_knockouts"]]
    rows = sorted((summary_row(r) for r in passed), key=sort_key)
    knocked = sorted((summary_row(r) for r in failed), key=lambda r: -(r["market_cap"] or 0))
    for r in results:
        (detail_dir / f"{r['ticker']}.json").write_text(json.dumps(_round(r), separators=(",", ":")))

    verdict_counts: dict[str, int] = {}
    for r in rows:
        verdict_counts[r["verdict"] or "Not priced"] = verdict_counts.get(r["verdict"] or "Not priced", 0) + 1

    payload = {
        "module": "buffett",
        "title": "Warren Buffett",
        "question": "Is this a wonderful company, and is it at a fair price?",
        **meta,
        "counts": {**meta.get("counts", {}), "passed_knockouts": len(passed), "knocked_out": len(failed), "verdicts": verdict_counts},
        "top10": featured(rows, lambda r: r["verdict_rank"] <= 3),
        "sectors": SECTORS,
        "companies": rows,
        "knocked_out": knocked,
    }
    (out_dir / "buffett.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


def write_lynch_output(out_dir: Path, results: list[dict], meta: dict) -> dict:
    """Write data/lynch.json (leaderboard) and data/lynch/<TICKER>.json (detail)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / "lynch"
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    for r in results:
        (detail_dir / f"{r['ticker']}.json").write_text(json.dumps(_round(r), separators=(",", ":")))
    rows = sorted((lynch.summary_row(r) for r in results), key=lynch.sort_key)
    verdicts: dict[str, int] = {}
    for r in rows:
        verdicts[r["verdict"] or "Not priced"] = verdicts.get(r["verdict"] or "Not priced", 0) + 1
    payload = {
        "module": "lynch",
        "title": "Peter Lynch",
        "question": "What kind of stock is this, is the story still working, and is the price reasonable for its growth?",
        **meta,
        "counts": {**meta.get("counts", {}), "verdicts": verdicts, "categories": lynch.category_counts(rows)},
        "categories": lynch.CATEGORIES,
        "category_blurbs": lynch.CATEGORY_BLURB,
        "top10": featured(rows, lambda r: r["verdict_rank"] <= 2 and not r.get("too_cheap")),
        "sectors": SECTORS,
        "companies": rows,
    }
    (out_dir / "lynch.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


MAX_PRICE_FAILURES = 0.15   # above this share of priced-or-failed companies, the run is not published


def price_failure_share(counts: dict) -> float:
    """Share of companies that got as far as pricing but had no price. A healthy run is ~2%;
    a high share means the price source was rate-limiting us, and the results would be missing
    compounderss of companies, so they should not replace yesterday's."""
    failed = counts.get("no_price", 0)
    reached = failed + counts.get("scored", 0) + counts.get("below_min_cap", 0) + counts.get("too_big", 0)
    return failed / reached if reached else 0.0


def money_short(x: float) -> str:
    return f"${x / 1e9:g}B" if x >= 1e9 else f"${x / 1e6:g}M"


def write_young_output(out_dir: Path, results: list[dict], meta: dict) -> dict:
    """Write data/young_buffett.json (leaderboard) and data/young_buffett/<TICKER>.json (detail)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / "young_buffett"
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    for r in results:
        (detail_dir / f"{r['ticker']}.json").write_text(json.dumps(_round(r), separators=(",", ":")))
    rows = sorted((young_buffett.summary_row(r) for r in results), key=young_buffett.sort_key)
    verdicts = {v: 0 for v in young_buffett.VERDICTS}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    payload = {
        "module": "young_buffett",
        "title": "Young Buffett (1956–69)",
        "question": "Is this stock so cheap that even an ordinary business pays off?",
        **meta,
        "counts": {**meta.get("counts", {}), "verdicts": verdicts, "net_nets": sum(1 for r in rows if r.get("net_net"))},
        "verdict_order": list(young_buffett.VERDICTS),
        "top10": featured(rows, lambda r: r["verdict_rank"] <= 3),
        "sectors": SECTORS,
        "companies": rows,
    }
    (out_dir / "young_buffett.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


def write_compounders_output(out_dir: Path, results: list[dict], meta: dict) -> dict:
    """Write data/compounders.json (leaderboard) and data/compounders/<TICKER>.json (detail)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / "compounders"
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    for r in results:
        (detail_dir / f"{r['ticker']}.json").write_text(json.dumps(_round(r), separators=(",", ":")))
    rows = sorted((compounders.summary_row(r) for r in results), key=compounders.sort_key)
    verdicts = {v: 0 for v in compounders.VERDICTS}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    payload = {
        "module": "compounders",
        "title": "Compounders",
        "question": "Could this small company grow 10-fold in 10–15 years: high returns on capital, fast sales growth and pricing power, at a sensible price?",
        **meta,
        "counts": {**meta.get("counts", {}), "verdicts": verdicts, "twin_engines": sum(1 for r in rows if r.get("twin_engines"))},
        "verdict_order": list(compounders.VERDICTS),
        "top10": featured(rows, lambda r: r["verdict_rank"] <= 2),
        "sectors": SECTORS,
        "companies": rows,
    }
    (out_dir / "compounders.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


FUNDSMITH_CIK = 1569205
AKRE_CIK = 1112520


def fund_holdings(fetcher, prices, listings, cache: Path, cik: int, filer: str) -> dict | None:
    """A fund's latest 13F (its US-listed holdings). A bonus: never fails the run."""
    try:
        return druckenmiller.Druckenmiller(fetcher, prices).holdings(listings, cache, cik=cik, filer=filer)
    except Exception as exc:
        log.warning("%s 13F failed: %s", filer, exc)
        return None


def fundsmith_holdings(fetcher, prices, listings, cache: Path) -> dict | None:
    return fund_holdings(fetcher, prices, listings, cache, FUNDSMITH_CIK, "Fundsmith LLP")


def write_quality_output(out_dir: Path, slug: str, mod, title: str, question: str, results: list[dict], meta: dict,
                         holdings: dict | None = None, extra_counts=None) -> dict:
    """Write data/<slug>.json (leaderboard) and data/<slug>/<TICKER>.json (detail) for the
    Terry Smith, Nick Sleep and Chuck Akre modules. holdings: the manager's latest 13F, if any."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / slug
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    owned = {}
    for h in (holdings or {}).get("positions", []):
        if h.get("ticker") and not h.get("put_call"):
            owned[h["ticker"]] = {"value": h["value"], "weight": h["weight"], "change": h["change"]}
    for r in results:
        r["fund_owns"] = owned.get(r["ticker"])
        (detail_dir / f"{r['ticker']}.json").write_text(json.dumps(_round(r), separators=(",", ":")))
    rows = sorted((mod.summary_row(r) for r in results), key=mod.sort_key)
    for row in rows:
        row["fund_owns"] = row["ticker"] in owned
    verdicts = {v: 0 for v in mod.VERDICTS}
    for r in rows:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    payload = {
        "module": slug, "title": title, "question": question,
        **meta,
        "counts": {**meta.get("counts", {}), "verdicts": verdicts, "fund_owned": sum(1 for r in rows if r["fund_owns"]),
                   **(extra_counts(rows) if extra_counts else {})},
        "verdict_order": list(mod.VERDICTS),
        "top10": featured(rows, lambda r: r["verdict_rank"] <= 2),
        "sectors": SECTORS,
        "companies": rows,
        "holdings": holdings,
        "owned": owned,
    }
    (out_dir / f"{slug}.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


def write_smith_output(out_dir: Path, results: list[dict], meta: dict, holdings: dict | None = None) -> dict:
    return write_quality_output(out_dir, "terry_smith", terry_smith, "Terry Smith",
                                "Is this a good company (high returns, high margins, real cash, little debt, still growing, "
                                "better than its rivals), and is the price fair?", results, meta, holdings)


def write_sleep_output(out_dir: Path, results: list[dict], meta: dict) -> dict:
    return write_quality_output(out_dir, "nick_sleep", nick_sleep, "Nick Sleep",
                                "Is this company growing its scale and sharing the savings with customers, so they keep coming back?",
                                results, meta)


def write_akre_output(out_dir: Path, results: list[dict], meta: dict, holdings: dict | None = None) -> dict:
    return write_quality_output(out_dir, "chuck_akre", chuck_akre, "Chuck Akre",
                                "Does it stand on all three legs: an extraordinary business, talented management, "
                                "and room to reinvest at high returns?", results, meta, holdings,
                                lambda rows: {"three_legs": sum(1 for r in rows if len(r.get("legs_up") or []) == 3)})


def write_druckenmiller_output(out_dir: Path, built: dict, meta: dict) -> dict:
    """Write data/druckenmiller.json (dashboard + asset list) and data/druckenmiller/<TICKER>.json."""
    out_dir.mkdir(parents=True, exist_ok=True)
    detail_dir = out_dir / "druckenmiller"
    detail_dir.mkdir(exist_ok=True)
    for old in detail_dir.glob("*.json"):
        old.unlink()
    assets = built["assets"]
    for a in assets:
        (detail_dir / f"{a['ticker']}.json").write_text(json.dumps(_round({**a, "regime": built["regime"]}), separators=(",", ":")))
    rows = [druckenmiller.summary_row(a) for a in assets]
    verdicts = {v: 0 for v in druckenmiller.VERDICT_RANK}
    for r in rows:
        verdicts[r["verdict"]] += 1
    holdings = built.get("holdings")
    owned = {}
    if holdings:
        for h in holdings["positions"]:
            if h.get("ticker") and not h.get("put_call"):
                owned[h["ticker"]] = {"value": h["value"], "weight": h["weight"], "change": h["change"]}
    order = ["L", "F", "R", "Y", "C", "D", "I"]
    payload = {
        "module": "druckenmiller",
        "title": "Stanley Druckenmiller",
        "question": "Is liquidity helping or hurting markets, and which assets have the macro wind and the price trend behind them?",
        **meta,
        "regime": built["regime"],
        "signals": [built["signals"][k] for k in order if k in built["signals"]],
        "tbill": {"yield": built["extra"].get("tbill_yield"), "as_of": built["extra"].get("tbill_as_of")},
        "missing_series": built["extra"].get("missing_series", []),
        "missing_assets": built.get("missing_assets", []),
        "counts": {"assets": len(rows), "verdicts": verdicts,
                   "soros_flags": sum(1 for r in rows if r.get("soros"))},
        "verdict_order": list(druckenmiller.VERDICT_RANK),
        "verdict_blurbs": druckenmiller.VERDICT_BLURB,
        "top10": [r["ticker"] for r in rows if r["verdict_rank"] <= 2][:10],
        "assets": rows,
        "holdings": holdings,
        "owned": owned,
    }
    (out_dir / "druckenmiller.json").write_text(json.dumps(_round(payload), separators=(",", ":")))
    return payload


def run_druckenmiller(fetcher, prices, listings, cache: Path, out_dir: Path, base_meta: dict) -> dict | None:
    """The macro module. Its own failure never stops the stock modules."""
    started = time.time()
    try:
        macro_cfg = load_yaml(ROOT / "config" / "universe.yaml").get("macro_assets", {}) or {}
        tickers = [t for group in macro_cfg.values() for t in (group or [])] or None
        built = druckenmiller.build(fetcher, prices, listings, cache, tickers)
        if not built["assets"]:
            log.error("Druckenmiller: no asset prices; not writing the module")
            return None
        payload = write_druckenmiller_output(out_dir, built, {
            **base_meta, "runtime_seconds": round(time.time() - started),
            "universe": {"description": f"{len(built['assets'])} ETFs and markets: US stocks and sectors, foreign stocks, "
                                        "Treasuries, T-bills, credit, gold, commodities, currencies and bitcoin"},
            "sources": ["FRED (net liquidity, Fed funds, real rates, yield curve, junk spreads, dollar, CPI, T-bills)",
                        "Yahoo Finance monthly prices with dividends", "SEC EDGAR 13F (Duquesne Family Office)",
                        "OpenFIGI (CUSIP to ticker)"],
        })
        log.info("Druckenmiller: regime %s (%.0f), %d assets, %d holdings, %ds", payload["regime"]["label"],
                 payload["regime"]["score"] or 0, len(payload["assets"]),
                 len((payload.get("holdings") or {}).get("positions", [])), round(time.time() - started))
        return payload
    except Exception as exc:
        log.exception("Druckenmiller module failed: %s", exc)
        return None


def _round(obj):
    if isinstance(obj, float):
        return round(obj, 6) if abs(obj) < 1e4 else round(obj)
    if isinstance(obj, dict):
        return {k: _round(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, (list, tuple)):
        return [_round(v) for v in obj]
    return obj


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tickers", help="comma-separated tickers to run instead of the whole universe")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "data"))
    ap.add_argument("--cache", default=str(ROOT / ".cache"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--time-budget", type=float, default=95,
                    help="minutes; companies not reached by then are skipped so results are still written")
    ap.add_argument("--only", choices=["stocks", "druckenmiller"], help="run just the stock modules or just Druckenmiller")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(message)s")

    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in ua:
        log.error("Set SEC_USER_AGENT to a name and contact email, e.g. 'investor-screener you@example.com' (SEC requires it).")
        return 2

    universe = load_yaml(ROOT / "config" / "universe.yaml").get("stocks", {})
    min_cap = float(universe.get("min_market_cap_usd", 300_000_000))
    young_min_cap = float(universe.get("young_buffett_min_market_cap_usd", 50_000_000))
    predecessors = {str(k).upper(): int(v) for k, v in (load_yaml(ROOT / "config" / "predecessors.yaml") or {}).items()}
    overrides = {k.upper(): v for k, v in (load_yaml(ROOT / "config" / "buffett_overrides.yaml") or {}).items()}
    lynch_overrides = {k.upper(): v for k, v in (load_yaml(ROOT / "config" / "lynch_overrides.yaml") or {}).items()}

    cache = Path(args.cache)
    fetcher = Fetcher(ua, cache_dir=cache, min_interval={**SEC_HOSTS, **PRICE_HOSTS, **FRED_HOSTS, **druckenmiller.OPENFIGI_HOSTS}, retries=PRICE_RETRIES, timeouts=PRICE_TIMEOUTS)
    massive_key = os.environ.get("MASSIVE_API_KEY", "").strip() or None
    sec, prices, macro = SEC(fetcher), Prices(fetcher, massive_key, cache), Macro(fetcher)

    started = time.time()
    t10 = macro.treasury_10y()
    treasury, treasury_date, treasury_note = (t10[0], t10[1], None) if t10 else (DEFAULT_TREASURY, None, "FRED unavailable; default 4.5% used")
    indicator = macro.buffett_indicator()
    log.info("10-year Treasury %.2f%% (%s); Buffett Indicator %s", treasury * 100, treasury_date, indicator and indicator["zone"])

    probe = prices.probe()
    log.info("Price source check (AAPL): %s", probe)
    if not any(v.startswith("ok") for v in probe.values()):
        log.error("No price source is reachable from this machine; stocks can't be valued. Stopping early.")
        return 1

    listings = sec.listings()
    sec_listings = listings
    if args.only != "stocks":
        run_druckenmiller(fetcher, prices, listings, cache, Path(args.out), {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "http_stats": fetcher.stats})
        if args.only == "druckenmiller":
            return 0
    insider_data = Insiders(fetcher, cache).summary()
    if args.tickers:
        wanted = {t.strip().upper() for t in args.tickers.split(",")}
        listings = [l for l in listings if l.ticker.upper() in wanted]
    log.info("%d listed companies", len(listings))

    if args.limit:
        listings = listings[: args.limit]

    deadline = time.time() + args.time_budget * 60

    def work(listing):
        """Fetch one company's data once and score it for every module it qualifies for.
        Returns {module: (status, result)}."""
        if time.time() > deadline:
            return {m: ("skipped_time_budget", None) for m in MODULES}
        prof = sec.profile(listing.cik)
        old_cik = predecessors.get(listing.ticker.upper())
        old_prof = None
        if prof is None and old_cik:
            prof = sec.profile(old_cik)
        if prof is None:
            return {m: ("no_10k", None) for m in MODULES}
        status: dict[str, tuple] = {}
        if prof.kind in ("reit", "utility", "spac"):
            status["buffett"] = ("excluded_type", prof.kind)
        if prof.kind in ("reit", "spac"):
            status["lynch"] = ("excluded_type", prof.kind)
        if young_buffett.eligibility([None] * young_buffett.MIN_YEARS, prof.kind, prof.sic):
            status["young"] = ("excluded_type", prof.kind)
        if compounders.eligibility([None] * compounders.MIN_YEARS, prof.kind, prof.sic):
            status["compounders"] = ("excluded_type", prof.kind)
        if terry_smith.eligibility([None] * terry_smith.MIN_YEARS, prof.kind, prof.sic):
            for m in ("smith", "sleep", "akre"):   # same universe for all three quality modules
                status[m] = ("excluded_type", prof.kind)
        if len(status) == len(MODULES):
            return status
        # SEC's "recent filings" list can miss the last 10-K for busy filers (lots of Form 4s),
        # so the company facts decide whether 10-K data exists.
        rows, shares, ttm = cached_table(cache, sec, listing.cik, filing_key(prof))
        if old_cik:
            old_prof = sec.profile(old_cik)
            old_rows, old_shares, old_ttm = cached_table(cache, sec, old_cik, filing_key(old_prof) if old_prof else None)
            if not rows:
                ttm = ttm or old_ttm
            rows = merge_predecessor(old_rows, rows)
            shares = shares or old_shares
        if not rows:
            return {m: status.get(m, ("no_10k", None)) for m in MODULES}
        if "buffett" not in status and not quick_profit_check(rows, prof.kind):
            status["buffett"] = ("too_short_or_losses", None)
        if "lynch" not in status:
            reason = lynch.eligibility(rows, ttm, prof.kind)
            if reason:
                status["lynch"] = (reason, None)
        if "young" not in status:
            reason = young_buffett.eligibility(rows, prof.kind, prof.sic)
            if reason:
                status["young"] = (reason, None)
        if "compounders" not in status:
            reason = compounders.eligibility(rows, prof.kind, prof.sic)
            if reason:
                status["compounders"] = (reason, None)
        reason = terry_smith.eligibility(rows, prof.kind, prof.sic)
        for m in ("smith", "sleep", "akre"):
            if m not in status and reason:
                status[m] = (reason, None)
        if len(status) == len(MODULES):
            return status
        ph = prices.history(listing.ticker)
        if ph is None:
            return {m: status.get(m, ("no_price", None)) for m in MODULES}
        apply_splits(rows, ph.splits)
        shares_now, shares_note = choose_shares(adjust_shares(shares, ph.splits), rows, ph)
        mcap = ph.price * shares_now if shares_now else None
        if not mcap or mcap < min(min_cap, young_min_cap):
            return {m: status.get(m, ("below_min_cap", None)) for m in MODULES}
        if mcap < min_cap:  # small companies: only the Young Buffett module looks at them
            for m in ("buffett", "lynch", "smith", "sleep", "akre"):
                status.setdefault(m, ("below_min_cap", None))
        if mcap < young_min_cap:
            status.setdefault("young", ("below_min_cap", None))
            status.setdefault("compounders", ("below_min_cap", None))
        if mcap > compounders.MAX_CAP:
            status.setdefault("compounders", ("too_big", None))
        changed = share_change_warning(shares_now, rows)
        latest_10k_url = prof.latest_10k_url or (old_prof.latest_10k_url if old_cik and old_prof else None)
        common = {"sic": prof.sic, "sector_group": sector_group(prof.sic), "latest_10k_url": latest_10k_url,
                  "price_source": ph.source, "cik": listing.cik}
        name = prof.name or listing.name
        if "buffett" not in status:
            res = buffett.evaluate(buffett.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows,
                price=ph.price, price_as_of=ph.as_of, shares_outstanding=shares_now, price_history=ph,
                treasury_10y=treasury, restatements=prof.restatement_8k, auditor_changes=prof.auditor_change_8k,
                amended_10k=prof.amended_10k, overrides=overrides.get(listing.ticker.upper()),
                exchange=listing.exchange, sector=prof.sic_description, ttm=ttm,
            ))
            if shares_note:
                res["notes"].append(shares_note)
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            if old_cik:
                res["notes"].append(f"History before the new SEC filer is joined from the old filer (CIK {old_cik}).")
            status["buffett"] = ("scored", res)
        if "lynch" not in status:
            res = lynch.evaluate(lynch.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, price_history=ph, sic=prof.sic, ttm=ttm, exchange=listing.exchange,
                sector=prof.sic_description, overrides=lynch_overrides.get(listing.ticker.upper()),
                restatements=prof.restatement_8k, insiders=insider_data.get(listing.cik),
                insider_data=bool(insider_data),
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["lynch"] = ("scored", res)
        if "young" not in status:
            res = young_buffett.evaluate(young_buffett.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, ttm=ttm, exchange=listing.exchange, sector=prof.sic_description,
                restatements=prof.restatement_8k, sic=prof.sic,
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["young"] = ("scored", res)
        if "compounders" not in status:
            res = compounders.evaluate(compounders.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, shares_now=shares_now, ttm=ttm, sic=prof.sic, exchange=listing.exchange,
                sector=prof.sic_description, restatements=prof.restatement_8k,
                insiders=insider_data.get(listing.cik), insider_data=bool(insider_data),
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["compounders"] = ("scored", res)
        if "smith" not in status:
            res = terry_smith.evaluate(terry_smith.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, ttm=ttm, sic=prof.sic, exchange=listing.exchange, sector=prof.sic_description,
                restatements=prof.restatement_8k, treasury_10y=treasury,
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["smith"] = ("scored", res)
        if "sleep" not in status:
            res = nick_sleep.evaluate(nick_sleep.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, ttm=ttm, sic=prof.sic, exchange=listing.exchange, sector=prof.sic_description,
                restatements=prof.restatement_8k,
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["sleep"] = ("scored", res)
        if "akre" not in status:
            res = chuck_akre.evaluate(chuck_akre.Inputs(
                ticker=listing.ticker, name=name, kind=prof.kind, rows=rows, price=ph.price, price_as_of=ph.as_of,
                market_cap=mcap, shares_now=shares_now, ttm=ttm, sic=prof.sic, exchange=listing.exchange,
                sector=prof.sic_description, restatements=prof.restatement_8k,
                insiders=insider_data.get(listing.cik), insider_data=bool(insider_data),
            ))
            if changed:
                res["warnings"].append(changed)
            res.update(common)
            status["akre"] = ("scored", res)
        return status

    counts = {m: dict.fromkeys(STATUSES[m], 0) for m in MODULES}
    excluded_by_type = {m: {} for m in MODULES}
    dropped = {m: [] for m in MODULES}
    results = {m: [] for m in MODULES}
    done = 0
    last_log = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(work, l): l for l in listings}
        for fut in as_completed(futures):
            listing = futures[fut]
            try:
                out = fut.result()
            except Exception as exc:  # one bad filing should never stop the run
                log.warning("%s failed: %s", listing.ticker, exc)
                out = {m: ("error", None) for m in MODULES}
            for m in MODULES:
                st, payload = out.get(m, ("error", None))
                counts[m]["listed"] += 1
                counts[m][st] = counts[m].get(st, 0) + 1
                if st == "scored":
                    results[m].append(payload)
                    continue
                dropped[m].append({"ticker": listing.ticker, "name": listing.name, "reason": st,
                                   **({"type": payload} if st == "excluded_type" else {})})
                if st == "excluded_type":
                    excluded_by_type[m][payload] = excluded_by_type[m].get(payload, 0) + 1
            done += 1
            if time.time() - last_log > 60:
                last_log = time.time()
                log.info("%d/%d done, scored: Buffett %d, Lynch %d, Young Buffett %d, Compounders %d, Smith %d", done, len(listings),
                         len(results["buffett"]), len(results["lynch"]), len(results["young"]), len(results["compounders"]),
                         len(results["smith"]))
                log.info("Scored: Sleep %d, Akre %d", len(results["sleep"]), len(results["akre"]))
                log.info("HTTP: %s", fetcher.stats)

    base_meta = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runtime_seconds": round(time.time() - started),
        "universe": {"description": "US-listed stocks (NYSE, Nasdaq) with market cap ≥ $300M", "min_market_cap_usd": min_cap},
        "treasury_10y": {"value": treasury, "as_of": treasury_date, "note": treasury_note, "source": "FRED DGS10"},
        "http_stats": fetcher.stats,
    }
    worst = max(price_failure_share(counts[m]) for m in MODULES)
    if worst > MAX_PRICE_FAILURES:
        log.error("%.0f%% of companies got no price (the price source was likely rate-limiting this run). "
                  "Not writing results, so the last good data stays on the site. Try again later.", worst * 100)
        log.info("HTTP: %s", fetcher.stats)
        return 1
    terry_smith.apply_peers(results["smith"])
    log.info("Summary boxes for %d companies", summary.attach(results))
    out_dir = Path(args.out)
    skipped = counts["buffett"].get("skipped_time_budget", 0)
    payload = write_output(out_dir, results["buffett"], {
        **base_meta, "buffett_indicator": indicator,
        "counts": {**counts["buffett"], "excluded_by_type": excluded_by_type["buffett"]},
        "partial": skipped > 0,
        "sources": ["SEC EDGAR XBRL company facts and submissions", "Yahoo Finance / Stooq end-of-day prices", "FRED (DGS10, GDP, NCBEILQ027S)"],
    })
    # Why each listed company is not in the results, so a missing name can be looked up.
    (out_dir / "buffett_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["buffett"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    lynch_payload = write_lynch_output(out_dir, results["lynch"], {
        **base_meta,
        "counts": {**counts["lynch"], "excluded_by_type": excluded_by_type["lynch"]},
        "partial": skipped > 0,
        "sources": ["SEC EDGAR XBRL company facts and submissions", "Yahoo Finance / Stooq end-of-day prices"],
    })
    (out_dir / "lynch_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["lynch"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    young_payload = write_young_output(out_dir, results["young"], {
        **base_meta,
        "universe": {"description": f"US-listed stocks (NYSE, Nasdaq) with market cap ≥ {money_short(young_min_cap)}, "
                                    "excluding banks, insurers, REITs and utilities", "min_market_cap_usd": young_min_cap},
        "counts": {**counts["young"], "excluded_by_type": excluded_by_type["young"]},
        "partial": skipped > 0,
        "sources": ["SEC EDGAR XBRL company facts and submissions", "Yahoo Finance / Stooq end-of-day prices"],
    })
    (out_dir / "young_buffett_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["young"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    compounders_payload = write_compounders_output(out_dir, results["compounders"], {
        **base_meta,
        "universe": {"description": f"US-listed stocks (NYSE, Nasdaq) from {money_short(young_min_cap)} to "
                                    f"{money_short(compounders.MAX_CAP)} market cap, excluding banks, insurers, REITs and utilities",
                     "min_market_cap_usd": young_min_cap, "max_market_cap_usd": compounders.MAX_CAP},
        "counts": {**counts["compounders"], "excluded_by_type": excluded_by_type["compounders"]},
        "partial": skipped > 0,
        "insider_data": bool(insider_data),
        "sources": ["SEC EDGAR XBRL company facts and submissions", "SEC insider transactions data sets (Forms 3, 4, 5)",
                    "Yahoo Finance / Stooq end-of-day prices"],
    })
    (out_dir / "compounders_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["compounders"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    log.info("Compounders: %d companies, %d candidates", len(compounders_payload["companies"]),
             compounders_payload["counts"]["verdicts"].get("Compounder candidate", 0))
    smith_payload = write_smith_output(out_dir, results["smith"], {
        **base_meta,
        "universe": {"description": "US-listed stocks (NYSE, Nasdaq) with market cap ≥ $300M, excluding banks, insurers, "
                                    "REITs and utilities", "min_market_cap_usd": min_cap},
        "counts": {**counts["smith"], "excluded_by_type": excluded_by_type["smith"]},
        "partial": skipped > 0,
        "sources": ["SEC EDGAR XBRL company facts and submissions", "SEC EDGAR 13F (Fundsmith LLP)",
                    "Yahoo Finance / Stooq end-of-day prices", "FRED (DGS10)"],
    }, fundsmith_holdings(fetcher, prices, sec_listings, cache))
    (out_dir / "terry_smith_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["smith"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    log.info("Terry Smith: %d companies, %d good companies at a fair price", len(smith_payload["companies"]),
             smith_payload["counts"]["verdicts"].get("Good company, fair price", 0))
    quality_meta = {
        **base_meta,
        "universe": {"description": "US-listed stocks (NYSE, Nasdaq) with market cap ≥ $300M, excluding banks, insurers, "
                                    "REITs and utilities", "min_market_cap_usd": min_cap},
        "partial": skipped > 0,
    }
    sleep_payload = write_sleep_output(out_dir, results["sleep"], {
        **quality_meta, "counts": {**counts["sleep"], "excluded_by_type": excluded_by_type["sleep"]},
        "sources": ["SEC EDGAR XBRL company facts and submissions", "Yahoo Finance / Stooq end-of-day prices"],
    })
    (out_dir / "nick_sleep_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["sleep"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    akre_payload = write_akre_output(out_dir, results["akre"], {
        **quality_meta, "counts": {**counts["akre"], "excluded_by_type": excluded_by_type["akre"]},
        "insider_data": bool(insider_data),
        "sources": ["SEC EDGAR XBRL company facts and submissions", "SEC insider transactions data sets (Forms 3, 4, 5)",
                    "SEC EDGAR 13F (Akre Capital Management)", "Yahoo Finance / Stooq end-of-day prices"],
    }, fund_holdings(fetcher, prices, sec_listings, cache, AKRE_CIK, "Akre Capital Management LLC"))
    (out_dir / "chuck_akre_excluded.json").write_text(json.dumps(
        {"companies": sorted(dropped["akre"], key=lambda d: d["ticker"])}, separators=(",", ":")))
    log.info("Nick Sleep: %d companies, %d buys. Chuck Akre: %d companies, %d buys",
             len(sleep_payload["companies"]), sleep_payload["counts"]["verdicts"].get("Scale economies shared", 0),
             len(akre_payload["companies"]), akre_payload["counts"]["verdicts"].get("Three legs, fair price", 0))
    # Claude's "investor's take" on each module's top picks (needs ANTHROPIC_API_KEY; skipped without it).
    ai_take.run(fetcher, results, {
        "buffett": payload["top10"], "lynch": lynch_payload["top10"], "young": young_payload["top10"],
        "compounders": compounders_payload["top10"], "smith": smith_payload["top10"],
        "sleep": sleep_payload["top10"], "akre": akre_payload["top10"],
    }, out_dir, cache)
    log.info("HTTP: %s", fetcher.stats)
    if skipped:
        log.warning("Time budget reached: %d companies skipped this run", skipped)
    log.info("Buffett: wrote %d companies (%d passed knockouts). Lynch: wrote %d companies. Young Buffett: %d. %ds",
             len(results["buffett"]), payload["counts"]["passed_knockouts"], len(lynch_payload["companies"]),
             len(young_payload["companies"]), round(time.time() - started))
    if not results["buffett"] and not results["lynch"]:
        log.error("No companies were scored; check network access to SEC and price sources.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

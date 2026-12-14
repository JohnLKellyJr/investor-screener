# Pipeline

Python job that pulls free data, scores each module and writes JSON to `data/`.

## Run it

```bash
pip install -r pipeline/requirements.txt
cd pipeline
export SEC_USER_AGENT="investor-screener you@example.com"   # SEC requires a contact email
python -m screener.run                     # whole universe (about 30–60 minutes the first time)
python -m screener.run --tickers KO,AAPL   # a few names, for a quick check
python -m pytest -q                        # unit tests (offline)
```

In GitHub Actions the workflow `.github/workflows/buffett.yml` runs this on weekdays after the close.
It needs one repository secret, `SEC_USER_AGENT`, set to a name plus a contact email.

## Steps (Buffett module)

1. **Macro:** 10-year Treasury yield (FRED `DGS10`) and the Buffett Indicator (FRED `NCBEILQ027S` nonfinancial corporate equities ÷ `GDP`), from FRED's keyless CSV download.
2. **Listings:** SEC `company_tickers_exchange.json`, NYSE and Nasdaq only, one ticker per company.
3. **Pre-filter:** SEC XBRL frames for last calendar year's net income. A loss fails the "no loss in 5 years" knockout, so those are skipped early.
4. **Profile:** SEC submissions give the SIC code (banks, insurers, REITs, utilities, SPACs) and filing history (8-K item 4.02 non-reliance notices, 8-K item 4.01 auditor changes, 10-K/A amendments).
5. **Financials:** SEC XBRL company facts turned into a 10–11 year table of 10-K figures (`screener/financials.py`). The table is cached in `.cache/tables/` and rebuilt only after a new 10-K.
6. **Prices:** monthly price history, latest price and stock splits from Yahoo Finance via the `yfinance` library, with Yahoo's raw chart endpoint and Stooq as fallbacks. Splits put old share counts and EPS on today's basis.
7. **Universe:** market cap (price × cover-page shares) must be ≥ $300M (`config/universe.yaml`).
8. **Scoring:** `screener/buffett.py` follows `docs/modules/buffett.md`.
9. **Output:** `data/buffett.json` (leaderboard and table) and `data/buffett/<TICKER>.json` (detail view).

## Layout

```
screener/http.py        rate-limited fetching with retries and a disk cache
screener/sec.py         SEC listings, submissions, company facts, frames
screener/financials.py  XBRL tag mapping and the annual table
screener/prices.py      Yahoo / Stooq price history and splits
screener/macro.py       FRED Treasury yield and Buffett Indicator
screener/buffett.py     knockouts, quality score, valuation, matrix
screener/run.py         command line entry point
tests/                  unit tests, synthetic SEC data, demo generator
```

`tests/make_demo.py` writes a dataset of fictional companies for previewing the page offline. It is marked as demo data and the page says so.

## AI "investor's take" (optional)

`screener/ai_take.py` adds the judgment the numbers miss. For each module's top 10 (not Druckenmiller),
Claude (`claude-opus-5-5`) reads Item 1 (Business) and Item 1A (Risk Factors) of the company's latest 10-K
plus the screen's metrics, and writes a short take in that investor's spirit: moat, product/customer
concentration, disruption risk, management, what the numbers miss, and a would buy / watch / pass stance.
Results go to `data/ai_takes.json` and show on each stock's detail page.

- Needs the `ANTHROPIC_API_KEY` repository secret. Without it the step is skipped and the run carries on.
- A take is reused until the company files a new 10-K or the screen's verdict for it changes, so most days
  make no API calls. At most 40 new takes per run (`AI_TAKE_MAX_NEW`), within 25 minutes (`AI_TAKE_MINUTES`).
- The run log prints how many takes were written and roughly what they cost.

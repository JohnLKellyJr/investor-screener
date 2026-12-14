# Investor Screener

A free-data screener for the US market that ranks stocks, ETFs, T-bills and gold the way legendary investors would. Each investor gets a **module**: a set of written, repeatable rules taken from their books, letters and interviews. The modules sit side by side on one leaderboard, and you can click into any module to see why each pick scored the way it did.

> Status: **Buffett (classic and young), Lynch, Compounders, Terry Smith, Chuck Akre, Nick Sleep and Druckenmiller modules built** (data pipeline, scoring and web pages). Dalio and Camillo are outlined. The daily run needs one GitHub secret, `SEC_USER_AGENT` (see [pipeline/README.md](pipeline/README.md)).

## What it will look like

- **Leaderboard:** one column per investor, each showing that module's top 10. A **consensus badge** marks anything that shows up in 3 or more modules.
- **Detail view:** click a module, then a ticker, to see every metric rated **Ideal / OK / Poor** (green / amber / red), the raw numbers behind it, and the module's final verdict.
- **"What they actually own":** where public 13F holdings exist (Berkshire Hathaway, Duquesne Family Office), the module shows the real portfolio next to the rules-based picks.
- **Design goals:** clear, seamless, simple, professional. Fast because the page only reads a pre-computed data file.

## Starting lineup (5 modules)

| Module | Style | Ranks | Spec |
|---|---|---|---|
| **Warren Buffett** | Quality value: wonderful company at a fair price. Includes the "Buffett Indicator" market temperature gauge | US stocks | [docs/modules/buffett.md](docs/modules/buffett.md) |
| **Peter Lynch** | Growth at a reasonable price, with his 6 stock categories | US stocks | [docs/modules/lynch.md](docs/modules/lynch.md) |
| **Compounders** (10× in 10–15 years; traits from Christopher Mayer's *100 Baggers*) | Small companies with high, lasting returns on capital, reinvested to grow sales and EPS, at a sensible P/E: the "twin engines" | US stocks $50M–$10B | [docs/modules/compounders.md](docs/modules/compounders.md) |
| **Terry Smith** (Fundsmith) | Quality growth: "buy good companies, don't overpay, do nothing". High returns on capital, high margins, real cash, little debt, better than the rest of its industry, at a fair free cash flow yield | US stocks ≥ $300M | [docs/modules/terry_smith.md](docs/modules/terry_smith.md) |
| **Chuck Akre** | The three-legged stool: extraordinary business, talented management, reinvestment runway | US stocks ≥ $300M | [docs/modules/chuck_akre.md](docs/modules/chuck_akre.md) |
| **Nick Sleep** (Nomad) | "Scale economies shared": growing companies that pass cost savings to customers; doesn't need high margins | US stocks ≥ $300M | [docs/modules/nick_sleep.md](docs/modules/nick_sleep.md) |
| **Stan Druckenmiller** (+ Soros flag) | Top-down macro: liquidity, Fed policy, momentum. Soros "reflexivity" is a boom/bust overextension flag | ETFs, T-bills, gold, bonds, dollar, sectors | [docs/modules/druckenmiller.md](docs/modules/druckenmiller.md) |
| **Ray Dalio** | All Weather: 4 economic regimes (growth × inflation) | Stocks, Treasuries, TIPS, gold, commodities, T-bills | [docs/modules/dalio.md](docs/modules/dalio.md) |
| **Chris Camillo** *(experimental)* | Social arbitrage: consumer trend spikes before Wall Street notices | US consumer stocks | [docs/modules/camillo.md](docs/modules/camillo.md) |

Possible later additions: Benjamin Graham, Joel Greenblatt (Magic Formula), William O'Neil (CAN SLIM).

Modules are shown **side by side, never blended** into one score. Buffett and Camillo look for opposite things, so a combined score would cancel signals out.

## Universe

US-listed stocks with **market cap of at least $300 million** (see [config/universe.yaml](config/universe.yaml)), which drops micro-caps with thin, noisy free data while keeping far more names than the S&P 1500. Macro modules use a fixed list of ETFs, Treasury yields and gold.

## Free data sources

| Data | Source |
|---|---|
| Company financials (10+ years) | SEC EDGAR XBRL "company facts" API |
| Insider trades | SEC Form 4 filings |
| Investor holdings | SEC 13F filings |
| Macro (Fed balance sheet, real rates, yield curve, credit spreads, dollar, inflation, GDP) | FRED (free API key, stored as a GitHub Actions secret) |
| Treasury yields / T-bills | Treasury.gov |
| Prices and market caps | Yahoo Finance via `yfinance`, Stooq as fallback (no key) |
| Consumer trend signal | Wikipedia page views API (Google Trends as an optional, flaky extra) |

## How it works

Free sources can't be called directly from a browser (the SEC blocks browser requests and FRED needs a key), so the project has two parts:

1. **Data pipeline** (`pipeline/`, Python): runs once a day on GitHub Actions, pulls the sources above, computes every module's scores, and writes one JSON file to `data/`.
2. **Web page** (`web/`): a static site (GitHub Pages) that only reads that JSON file.

```
pipeline/   daily data job and module scoring code
web/        leaderboard and detail pages
data/       generated scores (written by the pipeline)
config/     universe and module settings
docs/       module specs
```

## Roadmap

1. ~~Buffett module end to end: SEC EDGAR pull, scoring, one leaderboard column and detail view~~ (done)
2. ~~Lynch module: six categories, PEG pricing, story checks~~ (done)
3. ~~Druckenmiller + Soros flag~~ (done, keyless FRED), then Dalio
4. Camillo (experimental)
5. Daily GitHub Actions run and GitHub Pages hosting (workflow added with the Buffett module)

## Disclaimer

For education and research only. This is not investment advice. Free data can be late, incomplete or wrong; check anything important against the original filings.

# Warren Buffett module

**Question it answers:** is this a wonderful company, and is it at a fair price?

Quality and price are scored **separately**, then combined into the Buffett matrix. Every metric uses 10-year history (medians and minimums), not a single year, so one good year can't make a cyclical company look wonderful.

Each metric in the detail view is rated **Ideal** (full points), **OK** (partial) or **Poor** (zero).

## Layer 1: Knockout filters (fail any one and the stock is out)

| Rule | Threshold |
|---|---|
| Profitable history | Net income positive in **≥9 of the last 10 years**, with no loss in the last 5 |
| Minimum quality | **10-year median ROIC ≥ 12%** |
| Debt | Long-term debt ≤ **4× average net income** (Buffett-style rule: pay off debt in about 4 years of earnings) |
| Interest burden | Interest expense **< 15% of operating income** (coverage above about 7x) |
| Track record | At least 10 years of public financials. Allow 7 years at most, with a score penalty |
| Integrity flag | No restatements, auditor resignation or active accounting investigation. |

## Layer 2: Quality score (0–100): "Is it a wonderful company?"

| Category (weight) | Metric | Full points | Partial | Zero |
|---|---|---|---|---|
| **Moat & profitability (35)** | 10-year median ROIC | ≥20% | 12–20% | <12% |
| | Lowest ROIC in 10 years (durability) | ≥15% | 10–15% | <10% |
| | Gross margin (pricing power) | ≥40% | 25–40% | <25% |
| | Gross margin variability over 10 years | Very stable (σ <3 pts) | 3–6 pts | >6 pts |
| **Consistency & growth (20)** | Years EPS grew (of last 10) | ≥8 | 6–7 | ≤5 |
| | 10-year EPS growth rate per year | ≥10% | 5–10% | <5% |
| | Book value per share growth | ≥8%/yr | 4–8% | <4% |
| **Financial strength (15)** | Debt ÷ net income | Net cash or <2× | 2–4× | >4× |
| | Current ratio (non-financials) | ≥1.5 | 1–1.5 | <1 |
| **Cash generation (15)** | Free cash flow ÷ net income (10-year average) | ≥90% | 70–90% | <70% |
| | Capex ÷ net income (capital-light test) | <25% | 25–50% | >50% |
| | Stock pay ÷ revenue | <2% | 2–5% | >5% |
| **Capital allocation (15)** | Net change in share count over 5 years | Down >5% | Roughly flat | Rising |
| | **$1 test:** market value gained per $1 of profit kept in the business over 5 years | ≥ $1.50 | $1–1.50 | < $1 |
| | Share count change over 10 years (dilution check) | Down >10% | −10% to +4% | Rising more |
| | Stock pay ÷ net income (3 years) | <5% | 5–15% | >15% |
| | Buyback timing: average P/E paid on buybacks ÷ 10-year median P/E | ≤0.95 (buys when cheap) | 0.95–1.05 | >1.05 (buys when expensive) |

**Grading:** a score of **80+ = Wonderful**, **60–79 = Good/Fair company**, and **under 60 = Fails**.

## Layer 3: Price score: "Is it cheap?"

Run three methods and use the **median** result, so one bad assumption can't skew it:

1. **Owner-earnings yield** = (net income + depreciation − maintenance capex − stock pay) ÷ enterprise value. Compare it with the 10-year Treasury yield.
2. **Two-stage DCF on owner earnings:** 10% discount rate; growth set to the *lower* of the company's own 10-year growth rate and 15%; 3% terminal growth.
3. **The Buffettology method** (Mary Buffett's version of the approach): project EPS 10 years forward at the company's sustainable growth rate, multiply by its 10-year median P/E (capped at 25), and discount back at 15%.

| Rating | Margin of safety (price vs. intrinsic value) | Owner-earnings yield |
|---|---|---|
| **Amazing price** | ≥ 30% below value | ≥ 2× the Treasury yield |
| **Fair price** | 0–30% below value | Treasury yield + 2% or more |
| **Full price** | Above value | Below the Treasury yield |

## Final output: the Buffett matrix

| | **Amazing price** | **Fair price** | **Full price** |
|---|---|---|---|
| **Wonderful (80+)** | 🟢 Rare: strong buy candidate | 🟢 **Buffett buy zone** | 🟡 Watchlist |
| **Good/Fair (60–79)** | 🟠 "Cigar butt" (early Buffett / Graham style) | ⚪ Pass | 🔴 Avoid |
| **Fails (<60)** | 🔴 Value trap risk | 🔴 Avoid | 🔴 Avoid |

## Special rules for financial companies

| Type | Replace with |
|---|---|
| Banks | 10-year median ROE ≥ 12%, ROA ≥ 1%, efficiency ratio < 60%; value on price/tangible book |
| Insurers | Combined ratio < 100% (profitable underwriting) in most years, book value per share growth ≥ 8%/yr; value on price/book |

## Manual checklist (yes/no overrides)

The screener can't automate these. They are override fields to fill in for anything that passes the screen; a "no" on any of them knocks the stock down.

- **Circle of competence:** can I explain how it makes money in two sentences?
- **Moat type:** brand, network effect, switching costs, low cost, or regulatory licence?
- **The 10-year test:** will people still need this, and will this company still lead, in 10 years? Include AI disruption risk.
- **Management:** honest shareholder letters? Insiders owning meaningful stakes? Sensible acquisitions?

## Exclusions

REITs and utilities are excluded from this module. Banks and insurers use the special rules above.

## Market temperature

The **Buffett Indicator** (total US stock market value ÷ GDP, from FRED) is shown as a gauge at the top of the module.

## Data

SEC EDGAR XBRL company facts (10-K annual data), 10-year Treasury yield from FRED / Treasury.gov, end-of-day prices for market cap and enterprise value.

## How the code reads the rules

The spec leaves a few details open. The code (`pipeline/screener/buffett.py`) settles them like this, so they can be changed in one place:

- **Points:** Ideal = full points, OK = half, Poor = zero. Each category's points are split evenly across its metrics. A metric with no data ("n/a") is left out and the rest of its category is rescaled; a category with no data at all is left out of the 100.
- **ROIC:** operating income × (1 − tax rate) ÷ average invested capital (equity + debt − cash). The tax rate is the company's own if between 0 and 50%, otherwise 21%. A negative capital base with positive profit counts as 100%.
- **Debt knockout:** long-term debt (current and non-current) ÷ average net income of the last 5 years. **Interest knockout:** last 3 years of interest ÷ last 3 years of operating income.
- **Short history penalty:** 3 quality points per missing year below 10 (7 years minimum).
- **Integrity flag:** an 8-K item 4.02 ("financials can no longer be relied on") in the last 3 years knocks the stock out. Auditor changes (item 4.01) and 10-K/A amendments are shown as notes, because free data can't tell a resignation from a routine switch.
- **Growth rates:** from first to last year; if either end is a loss, 3-year averages at each end are used instead.
- **Net debt ÷ net income:** (total debt − cash − short-term investments) ÷ average net income of the last 3 years.
- **Share count:** "roughly flat" means between −5% and +2% over 5 years.
- **$1 test:** (market value today − market value 5 fiscal years ago) ÷ (net income − dividends over those 5 years).
- **Owner earnings:** net income + depreciation − maintenance capex − stock pay, where maintenance capex is the smaller of capex and depreciation. Valuation uses the 3-year average.
- **Owner-earnings yield method value:** the price at which owner earnings would yield the Treasury rate + 2%, less net debt.
- **Price rating:** Amazing needs both a ≥30% margin of safety and a yield ≥ 2× Treasury. Fair needs both a margin of safety ≥ 0 and a yield ≥ Treasury + 2%. Everything else is Full price.
- **Banks and insurers:** minimum quality is 10-year median ROE ≥ 12% instead of ROIC; the debt, interest and current-ratio rules are skipped. Value = book (tangible book for banks) × (ROE − 3%) ÷ (10% − 3%), with ROE capped at 25%; the yield test uses the earnings yield. The insurer combined ratio is approximate, built from claims, acquisition cost and underwriting expense tags.
- **Returns declining warning:** when the last 3 years' average ROIC (ROE for banks and insurers) is more than 3 points and more than 20% below the 10-year median, the detail page and table show a "Returns declining" warning. The score still uses the 10-year record.
- **Share count changed warning:** market cap uses Yahoo's current figure. When today's share count is more than 50% above or a third below the last annual report's diluted count (usually a merger or spin-off), the page warns that the 10-year history describes the company before the change.
- **Value range:** shown next to the intrinsic value. For operating companies it spans the three methods (the median is used). For banks and insurers it is the book-value formula run on both the last 3 years' ROE and the 10-year median ROE (the median is used).
- **Manual checklist:** answers live in `config/buffett_overrides.yaml`. A "no" lowers the quality grade one step (Wonderful → Good/Fair → Fails).
- **Buffett Indicator:** FRED no longer carries the Wilshire 5000, so market value is the Fed's quarterly nonfinancial corporate equities series (`NCBEILQ027S`). The gauge shows where today's reading sits in that series' own history since 1945.
- **Ranking:** quality first, price second. The table sorts by quality grade (Wonderful → Good/Fair → Fails), then price rating, then quality score, so a cheap mediocre business never outranks a wonderful one.
- **Sector filter:** each company gets a broad sector from its SEC SIC code. The page lets you hide sectors outside your circle of competence (saved in your browser); the leaderboard and matrix follow it.
- **Buyback timing** needs at least 3 years of buybacks and 5 years with a positive P/E; otherwise it is n/a.
- **Insider ownership** is not scored: it lives in proxy statements and Form 4 filings that free structured data doesn't cover well. The detail page links the latest 10-K for reading the letter yourself.
- **Leaderboard column:** Wonderful companies that passed every knockout, ordered Strong buy candidate → Buffett buy zone → Watchlist, then by quality score.

**Companies that changed SEC filer.** When a company moves its listing to a new holding company (Exxon in 2026, BlackRock in 2024), the new filer has little 10-K history. `config/predecessors.yaml` names the old filer, and the screener joins its annual data in front of the new filer's. Years the new filer reports itself win.

**Banks, lenders and brokers.** Card issuers, consumer lenders and broker-dealers (SIC 6141, 6153, 6159, 6199, 6211, e.g. AmEx, Goldman Sachs, Morgan Stanley) are treated like banks. Debt is their raw material, so debt payoff, interest burden and ROIC are skipped. Their minimum quality test is a 10-year median ROE of at least 10% or ROA of at least 1%.

**Steady franchises can carry more debt.** If operating cash flow was positive every year and never fell below half its median, long-term debt may be up to 6× average net income instead of 4× (Coca-Cola, PepsiCo).

**Missing operating income.** Some companies (J&J, Merck) don't tag operating income in XBRL. The code then uses pre-tax income plus interest expense.

**Recent earnings (last 12 months).** Annual reports can be up to a year old, so the screener also reads the latest 10-Q. Last-12-months figures = last annual + this year-to-date − last year's same year-to-date.
- A quality metric (Consistency & growth) compares last-12-months net income with the last annual report: Ideal if down less than 5%, OK if down 5–20%, Poor if down more than 20%.
- Valuation uses the lower of the 3-year average and the last 12 months for owner earnings (and for earnings at banks and insurers). Buffettology EPS is scaled down the same way.
- If net income is down more than 20%, the company gets a "Recent earnings falling" warning, its price rating is capped at Fair, and it sorts below peers in the same quality and price group.

- "Amazing price" also needs steady recent earnings: if last-12-months net income is down more than 5%, the price rating is capped at Fair.

**One forgivable loss year.** A single loss year in the last ten is allowed if the business still made an operating profit that year, so the loss came from below the operating line, such as an investment write-down (Amazon's Rivian stake in 2022). Insurers get the same allowance for paper losses on their stock portfolios. Either way the company gets a warning.

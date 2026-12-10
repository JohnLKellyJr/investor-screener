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

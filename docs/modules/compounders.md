# Compounders (10× in 10–15 years)

**Question:** Could this small company grow 10-fold in 10–15 years: high returns on capital, fast sales growth and pricing power, at a sensible price?

This is a hunting list, not a buy list. Most stocks on it will not go up 10-fold. The module sits beside the others and is never blended with them.

## Where the cutoffs come from

**1. What real winners looked like at the start.**

| Study | Winners | At the start |
|---|---|---|
| [Yartseva 2025](https://www.open-access.bcu.ac.uk/16180/1/The%20Alchemy%20of%20Multibagger%20Stocks%20-%20Anna%20Yartseva%20-%20CAFE%20Working%20Paper%2033%20%282025%29.pdf) | 464 US stocks up 10× or more, 2009–2024 | Medians: market cap $348M, forward P/E 11, gross margin 35%, return on capital 6.5%. Sales then grew 11% a year and EPS 20%. Within the group, size, free cash flow yield and book-to-market mattered most; past earnings growth didn't. 2009 was a market low, so prices and returns were unusually depressed. |
| [Alta Fox 2020](https://www.altafoxcapital.com/s/Makings-of-a-MultiBagger.pdf) | 104 stocks up 350% or more, 2015–2020 | Medians: forward P/E 17.6, gross margin 46%. 82% were under 30× earnings, 20× EBITDA and 3× sales, or had no forecasts. Sales then grew 21% a year. A higher multiple supplied a large part of the gain. |
| [Jenga, via StableBread](https://stablebread.com/global-10-bagger-lessons/) | 446 stocks worldwide up 10×, 2012–2022 | 85% already profitable, 63% under $50M, 74% under 10× EV/EBIT. 47% came from cyclical industries. |
| [Mayer 2015, via TIP](https://www.theinvestorspodcast.com/articles/100-bagger-stocks/) | 100-baggers, 1962–2014 | Median market cap about $500M, sales about $170M. |

**2. What separated winners from the rest.** The studies above look only at winners, so a trait can be common among them and common among failures too. Two checks help:

- [Bessembinder's comparison](https://klementoninvesting.substack.com/p/finding-the-next-amazon) of the best and worst 200 US stocks of each decade: the worst had been losing money, carried more debt and issued far more new shares. All the traits together explained only about 2% of what happened next.
- Our own check, `python pipeline/research/compounders_check.py`, on the profitable companies in `data/`. Each cell is the share whose EPS then grew 15%+ a year to 2025 / the share whose EPS fell (number of companies):

| Record at the time | From 2019 | From 2020 | From 2021 |
|---|---|---|---|
| All profitable companies | 25% / 39% (795) | 30% / 40% (691) | 22% / 53% (848) |
| Engines: ROIC 15%+, sales 12%+, EPS 10%+ | 36% / 18% (45) | 40% / 30% (43) | 25% / 47% (72) |
| Engines, gross margin under 50% | 17% / 28% (18) | 32% / 36% (22) | 12% / 56% (34) |
| **Engines, gross margin 50%+** | **63% / 5% (19)** | **67% / 13% (15)** | **52% / 20% (25)** |
| Sales growth 8–12% | 21% / 35% (150) | 27% / 37% (94) | 16% / 53% (158) |
| Sales growth 20–30% | 43% / 28% (54) | 40% / 35% (48) | 31% / 54% (72) |
| Past EPS growth above 40% | 24% / 42% (86) | 23% / 55% (56) | 15% / 60% (81) |
| Capital grew 12%+ a year | 24% / 49% (205) | 20% / 56% (151) | 16% / 68% (195) |

**Limits.** The check measures business results, not share prices, because we hold no old prices; the size and price cutoffs rest on the published studies alone. It sees only companies still listed today. The start years overlap, the best group is just 27 different companies, many of them already large (Nvidia, Meta, Fortinet, Wingstop, Arista), and the cutoffs were chosen on the same data, so expect weaker results in future.

**What changed as a result (December 2026):** 50%+ gross margin is needed to be a candidate; sales must grow 12%+ (was 8%+); EPS growth above 40% no longer earns top marks; P/E limits are tighter and free cash flow yield is new; "capital reinvested", "returns holding up" and "latest-year sales growth" were dropped from the score because they didn't reliably point to later winners.

## Universe

US stocks from **$50M to $10B** market cap with at least **6 years** of 10-K data (five years of growth). Above $10B, 10× means a company worth $100B or more. Banks, insurers, lenders, brokers, funds and BDCs (SIC 6000–6231 and 6700–6799, or no SIC code), REITs, utilities and SPACs are left out: return on invested capital doesn't describe a balance sheet made of loans. It uses the same SEC data and prices as the other modules, so it adds no price requests.

## Tests (score, 0–100)

| Category (weight) | Test | Ideal | OK | Poor |
|---|---|---|---|---|
| Start small (15%) | Market cap | ≤ $1B | ≤ $2B | above |
| Return on capital (20%) | ROIC, 5-year median (after-tax operating profit ÷ debt + equity − cash) | ≥ 20% | ≥ 12% | below |
| Pricing power (10%) | Gross margin | ≥ 50% | below | not used (n/a if not reported) |
| Growth engine (20%) | Revenue growth, 5 years per year | ≥ 20% | ≥ 12% | below |
| | EPS growth, 5 years per year (per share, so dilution counts) | 10–40% | 0–10%, or above 40% (often a rebound) | falling, or no steady earnings |
| Price (20%) | P/E on last-12-months earnings | ≤ 18 | ≤ 30 | above, or no earnings |
| | Free cash flow yield, last 12 months | ≥ 5% | ≥ 2% | below |
| Owners and balance sheet (15%) | Net debt ÷ operating profit | ≤ 1× (or net cash) | ≤ 3× | above |
| | Share count change, 3 years per year | ≤ 1% | ≤ 4% | above |
| | Owned by officers and directors | ≥ 10% | ≥ 3% | not scored |

Insider ownership adds up the shares each officer and director reported owning in their latest Form 3, 4 or 5 over the last 12 months (SEC's insider transactions data sets). It is a lower bound, since insiders who filed nothing that year are missed, so a low figure is never held against a company.

**Twin engines** = 5-year median ROIC ≥ 15%, revenue growth ≥ 12% a year and EPS growth ≥ 10% a year.

**Years to 10×** = ln(10) ÷ ln(1 + g), where g is the lower of 5-year revenue and EPS growth (capped at 40%), assuming the P/E stays where it is.

## Red flags

- **Losing money:** net income over the last 12 months is zero or negative.
- **Returns fading:** ROIC over the last 2 years averages under 70% of its 5-year median.
- **Sales slipping:** last-12-months revenue is more than 5% below the last annual report.
- **Heavy dilution:** share count up more than 8% a year over 3 years.
- **Boom-and-bust earnings:** EPS fell more than 20% in 3+ of the last 10 years, or losses in 2+ of the last 6.
- **Integrity flag:** an 8-K said past financials can't be relied on.

## Your filters

Industries on the owner's avoid list are labelled **Off your list** and kept out of the top lists whatever they score:

- Fashion and clothing (SIC 2300–2399, 3020–3021, 3100–3199, 5130–5139, 5600–5699)
- Housing (homebuilders 1520–1531, manufactured homes 2451–2452)
- Cyclical industries (the Lynch module's cyclical list: mining, oil and gas, lumber, paper, chemicals, refining, cement, metals, heavy machinery, autos, shipping, airlines, hotels), except semiconductors, which produced many past compounders. This is your preference, not a finding: cyclical industries supplied 47% of the winners in the Jenga study.

## Verdicts

| Verdict | Rule |
|---|---|
| Compounder candidate | Twin engines, gross margin ≥ 50%, score ≥ 75, P/E ≤ 25, market cap ≤ $2B, no red flags |
| Compounder in the making | Score ≥ 65, ROIC ≥ 12%, revenue growth ≥ 12%, P/E ≤ 30, at most 1 red flag |
| Great engine, wait for price | Twin engines and at most 1 red flag, but too expensive or scoring lower |
| Fast grower, returns unproven | Revenue growing 20%+ a year without the returns or profits yet |
| Off your list | An industry in your filters |
| Not a compounder setup | Everything else |

Within a verdict: fewest red flags, then highest score, then smallest market cap. The leaderboard column shows candidates and compounders, at most 3 per sector. Candidates and compounders count as a buy in "Where the investors agree", and "Great engine, wait for price" counts as rating it highly.

## Before you buy (manual checks)

1. How long is the runway? Can sales grow 10× before the market is saturated?
2. Can it keep reinvesting most of its profits at these returns for 10+ years, or is growth bought with acquisitions?
3. Is there a moat that protects those returns?
4. Is the founder or a big shareholder still running it? Check the proxy statement (DEF 14A).
5. Could I hold through a 50% drop?

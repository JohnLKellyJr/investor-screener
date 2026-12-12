# Peter Lynch module

**Question it answers:** what kind of stock is this, is the story still working, and is the price reasonable for its growth?

Sources: *One Up on Wall Street* (1989) and *Beating the Street* (1993). Code: `pipeline/screener/lynch.py` (every threshold below is a constant there).

## Who is scored

US-listed stocks over $300M (same universe as Buffett) that:

- have at least 5 years of annual (10-K) data, and
- made a profit over the last 12 months (from the latest 10-Q; the last annual report if there is no newer 10-Q). Without earnings there is no P/E or PEG.

REITs and SPACs are left out. Utilities, banks and insurers are included (Lynch owned all three). Why any company is missing is in `data/lynch_excluded.json` and on its page.

## Step 1: the six categories

Checked in this order; the first match wins.

| Category | Rule |
|---|---|
| Turnaround | A net loss in one of the last 3 fiscal years, with an operating loss that year too (a write-down below the operating line is a one-off, not a turnaround), and profitable now |
| Cyclical | Not a 15%+ a year grower over 10 years, in a cyclical industry (mining, oil and gas, chemicals, steel and metals, paper, lumber, building materials, homebuilders, autos, airlines, shipping, heavy machinery, semiconductors, hotels) **and** EPS fell more than 20% in at least 2 of the last 10 years |
| Asset play | Not a bank or insurer, and net cash ≥ 40% of market value, or market value < 0.8× tangible book value |
| Slow grower | EPS growth under 5% a year |
| Stalwart | EPS growth 5–15% a year |
| Fast grower | EPS growth 15% a year or more |

EPS growth is the **lower of the 5-year and 10-year rates**. Five years back is 2020 for most companies, a slump year (Covid, bank and insurer losses), and growth measured from a slump looks far faster than the business really grows.

Lynch described stalwarts as 10–12% growers and fast growers as 20–25%; the bands here close the gaps between his examples.

## Step 2: price (sets Undervalued / Fairly priced / Overpriced)

P/E = market value ÷ last-12-months net income. If that net income rose more than 15% and more than 15 points faster than operating income, the jump came from below the operating line (often a gain on a stake in another company), so the P/E uses last year's net income grown at the operating income's pace, with a warning.

| Category | Main price measure | Ideal (Undervalued) | OK (Fairly priced) | Poor (Overpriced) |
|---|---|---|---|---|
| Slow grower, stalwart, fast grower | PEG, dividend-adjusted: P/E ÷ (EPS growth % + dividend yield %) | < 0.75 | 0.75–1.5 | > 1.5, or earnings not growing and no dividend |
| Cyclical | Same PEG, but growth over 10 years (a whole cycle) | < 0.75 | 0.75–1.5 | > 1.5 |
| Turnaround | Market value ÷ 10-year median net income ("normal" earnings) | < 10× | 10–15× | > 15× |
| Asset play | Market value ÷ tangible book value | < 1× | 1–1.5× | > 1.5× |

- Banks and insurers: growth is also capped at their **sustainable growth rate**, return on equity × share of profit kept (3-year averages). A lender can't grow faster than its capital for long, and past growth often came from the 2020 recovery.
- Undervalued needs a PEG under 0.75, between Lynch's "half the growth rate is very positive" (0.5) and "equal is fair" (1), so only clear bargains count.
- **Financial companies** (banks, insurers, lenders, brokers, asset managers: SIC 6000–6499 and 6700–6799) use bands two-thirds the size: Undervalued under **0.5**, Fairly priced 0.5–1.0, and two-thirds of the usual fair P/E. Their profits ride on borrowed money and the credit cycle, so the market always prices them lower: in December 2026 the median financial P/E in our data was 12, against 24 for everything else. On the normal bands 13 of the 15 Lynch buys were financials.
- Growth is the lower of the 5- and 10-year EPS growth rates (3-year averages at the ends if a year was a loss), capped at **25%** for the PEG: Lynch doubted faster growth could last.
- Price is capped at **Fairly priced** when last-12-months earnings are more than 20% below the last annual report (a cheap PEG on shrinking earnings), and for cyclicals whose earnings are more than 1.6× their 10-year median (a low P/E at the peak is a trap).
- Shown for reference: P/E against the company's own 10-year median P/E (Ideal < 0.9×, OK 0.9–1.25×, Poor > 1.25×), and a **Lynch fair value**: earnings × fair P/E, where fair P/E = growth + yield (in %), capped at 30. Cyclicals use the lower of recent and 10-year median earnings; turnarounds use 10-year median earnings × 15; asset plays use the larger of tangible book and net cash.

## Step 3: the story score (0–100)

Each check is Ideal (1 point), OK (½) or Poor (0); the score is the average of the checks that apply, × 100. Price checks are not part of it.

| Check | Applies to | Ideal | OK | Poor |
|---|---|---|---|---|
| Debt ÷ equity | not banks/insurers | < 0.35 | 0.35–0.8 | > 0.8 |
| Net cash ÷ market value | not banks/insurers | net cash ≥ 10% | down to net debt of 25% | net debt > 25% |
| Inventory growth vs sales growth (last year) | companies that report inventory | slower than sales | up to 5 pts faster | > 5 pts faster |
| Equity ÷ assets | banks, insurers | ≥ 8% | 5.5–8% | < 5.5% |
| Return on assets (3-year average) | banks, insurers | ≥ 1.2% | 0.8–1.2% | < 0.8% |
| Credit losses ÷ loans (3 years) | banks and lenders | < 0.4% a year | 0.4–1.0% | > 1.0% |
| Combined ratio (5-year average) | insurers | < 95% | 95–100% | > 100% |
| Profitable years (last 10) | banks, insurers | all | one loss | more |
| Earnings vs 10-year median | banks, insurers | < 1.5× | 1.5–2× | > 2× (also caps price at Fairly priced) |
| Share count change (3 years) | all | shrinking ≥ 0.5% a year (buybacks) | up to +2% | > +2% |
| Insider buying (last 12 months) | all | officers or directors bought ≥ $100K on the open market, or 2+ of them bought | not scored | not scored |
| Recent earnings (last 12 months vs last annual) | all | not down | down ≤ 10% | down > 10% |
| Years earnings grew (last 5) | stalwarts, fast growers | 4–5 | 3 | ≤ 2 |
| Growth pace | fast growers | 15–30% a year | 30–50% | > 50% |
| Sales growth (3 years) | fast growers | ≥ 12% a year | 6–12% | < 6% |
| Dividend record | slow growers, stalwarts | paid every year of 5 and raised | paid 4–5 years | less |
| Dividend payout (3 years) | slow growers, stalwarts | ≤ 60% | 60–80% | > 80% |
| Earnings vs 10-year median | cyclicals | < 1.25× | 1.25–1.6× | > 1.6× |
| Cash ÷ debt | turnarounds | cash covers debt | covers half | less |
| Operating cash flow (3 years) | asset plays | positive | | negative |

Story grade: **Strong** 80+, **Mixed** 55–79, **Weak** under 55.

## Step 4: verdict

| | Undervalued | Fairly priced | Overpriced |
|---|---|---|---|
| Strong story | Lynch buy candidate | Good stock, fair price | Watchlist |
| Mixed story | Cheap, check the story | Pass | Avoid |
| Weak story | Value trap risk | Avoid | Avoid |

Within a verdict the list is ordered by story score (best first), with the lowest PEG breaking ties, so a great company at a fair price ranks above a weaker one at a lower price.

**Too cheap?** A P/E under 6 (not turnarounds or asset plays) gets a warning: Lynch said a very low P/E usually means the market expects earnings to fall. These stocks are listed after the others with the same verdict and left out of the leaderboard top 10.

The leaderboard column shows the top 10 "Lynch buy candidate" and "Good stock, fair price" stocks.

**Insider data:** SEC's quarterly Insider Transactions Data Sets (Forms 3, 4 and 5), the last four quarters, open-market purchases (code P) and sales (code S). Buying by 10% outside holders is ignored. Sales are shown but never count against a company: "insiders might sell for any number of reasons, but they buy for only one."

## Manual checklist

The screen can't judge these; answer them per ticker in `config/lynch_overrides.yaml`. A "no" lowers the story grade one step.

- The two-minute drill: why do I own it, what has to happen, what could go wrong?
- Do I know the product from my own life or work?
- Is it dull, disagreeable, overlooked or a spin-off?
- Is it avoiding "diworseification"?

## Not done yet

- Institutional ownership and analyst coverage (no free source).

## Data

SEC EDGAR XBRL (10-K and 10-Q), end-of-day prices and market value from Yahoo Finance. The Buffett and Lynch modules share one daily run: each company's data is fetched once and scored by both.

## Featured lists and the summary box

- The leaderboard's top 10 for each stock column holds at most **3 companies from one sector**, and "Where the investors agree" at most 2 of its 5. The full tables on each page keep every company.
- Every stock that at least one investor rates a buy or close to one (Buffett: Strong buy, Buy zone, Watchlist, Cigar butt; Lynch: Lynch buy, Good stock fair price, Cheap check the story; Young Buffett: the top four verdicts) gets an **In short** box on its pages: one line on what the business is, each investor's verdict side by side, up to four reasons it scores well and up to four catches (warnings, trap flags, Poor-rated checks, and a credit-cycle caution for financial companies). Nothing is averaged.

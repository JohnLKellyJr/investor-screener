# Young Buffett (1956–69 partnership years)

**Question:** Is this stock so cheap that even an ordinary business pays off?

With small sums, Buffett ran a different playbook from today's Berkshire. In the partnership years he earned about 30% a year, mostly by buying what Benjamin Graham called bargains:

- **"Generals":** stocks cheap on earnings and book value, often small and ignored.
- **Net-nets:** stocks priced below two-thirds of net current asset value (current assets minus *all* liabilities), bought as a basket because some turn out to be traps.
- **Concentration** in his best ideas (25–40% of the fund in American Express in 1964), and **catalysts** (buybacks, sales, liquidations, his own activism) to close the gap.

"It's a huge structural advantage not to have a lot of money. I think I could make you 50% a year on $1 million." (1999)

This module sits beside the classic Buffett module and is never blended with it. It does not ask whether the business is wonderful. It asks whether the price is low enough, and it flags value traps clearly.

## Universe

US stocks with a market cap of at least **$50M** (`young_buffett_min_market_cap_usd` in `config/universe.yaml`), with at least 5 years of 10-K data. Banks, insurers, lenders, brokers, funds and BDCs (SIC 6000–6231 and 6700–6799, or no SIC code), REITs, utilities and SPACs are left out: Graham's current-asset tests don't fit their balance sheets. Below $50M, data and trading get too thin.

## Tests (bargain score, 0–100)

| Category (weight) | Test | Ideal | OK | Poor |
|---|---|---|---|---|
| Cheapness (50%) | Price ÷ net current asset value | ≤ 0.67× | ≤ 1.0× | above, or NCAV negative |
| | P/E on normal earnings (lower of 3-year average and last 12 months) | ≤ 8 | ≤ 12 | above, or no earnings |
| | Price ÷ tangible book | ≤ 1.0× | ≤ 1.5× | above |
| Safety (30%) | Current ratio | ≥ 2.0 | ≥ 1.5 | below |
| | Long-term debt ÷ working capital | ≤ 0.5× | ≤ 1.0× | above |
| | Profitable years (last 5) | 5 | 4 | 3 or fewer |
| Small and overlooked (20%) | Market cap | ≤ $1B | ≤ $3B | above |

Total liabilities come from the `Liabilities` tag, or total assets minus all equity when a company doesn't report it.

## Value-trap flags

Each flag is a reason a cheap stock may stay cheap:

- **Shrinking sales:** revenue down more than 5% a year over 3 years.
- **Losing money:** net income over the last 12 months is zero or negative.
- **Eating its assets:** the last 12 months' loss is more than 20% of net current assets, so the margin of safety is being spent (Graham's net-nets worked when the assets stayed put).
- **Earnings collapsing:** net income (last year or last 12 months) is still positive but less than half of what it was three years earlier.
- **Burning cash:** free cash flow negative in 2 of the last 3 years.
- **Diluting shareholders:** share count up more than 10% in 3 years.
- **Net current assets shrinking:** down more than 25% in 3 years.
- **Integrity flag:** an 8-K non-reliance (restatement) notice in the last 3 years.

## Verdicts

| Verdict | Rule |
|---|---|
| Net-net bargain | Price ≤ 0.67× NCAV and at most 1 trap flag |
| Graham bargain | Bargain score ≥ 75, no trap flags, P/E ≤ 12 |
| Likely value trap | Cheap, but 2 or more trap flags (for example, a cash-rich biotech that loses money and burns cash) |
| Cheap, check the traps | Cheap, score ≥ 60, 1 trap flag |
| Cheap enough to watch | Cheap, score ≥ 50 |
| Not a bargain | Everything else |

"Cheap" means a net-net, a P/E of 15 or less, or (with no earnings) a price below 0.8× tangible book.

The list sorts by verdict, then fewest trap flags, then highest score, then lowest price ÷ NCAV. The detail page also shows the **Graham number** (√(22.5 × earnings × tangible book), the most Graham's defensive investor would pay) and a checklist of questions the screen can't answer (catalyst, quality of current assets, off-balance-sheet debts, trading volume).

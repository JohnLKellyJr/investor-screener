# Ray Dalio module (All Weather)

**Status:** outline. Rules to be finalized before coding.

**Question it answers:** which of the four economic "seasons" are we in, and which assets tend to do well in it?

## Regimes

| | Inflation rising | Inflation falling |
|---|---|---|
| **Growth rising** | Commodities, gold, TIPS, emerging-market and value equities | Equities, corporate credit |
| **Growth falling** | Gold, TIPS, commodities | Long Treasuries, T-bills (cash) |

## Draft inputs (FRED)

- Growth: real GDP growth trend, industrial production, unemployment rate change
- Inflation: CPI and PCE trend, 5-year breakeven inflation

## Output

The current regime (with a confidence score), a ranked list of the macro asset list, and the classic All Weather portfolio for comparison.

## Data

FRED (free API key), Treasury.gov, end-of-day prices.

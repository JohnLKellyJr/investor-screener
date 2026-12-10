# Stan Druckenmiller module (+ Soros flag)

**Status:** outline. Rules to be finalized before coding.

**Question it answers:** what is liquidity doing, and which asset classes and sectors should lead over the next 18–24 months?

Core idea: "liquidity moves markets." This is a top-down **regime model** combined with price momentum, not a stock-picking screen.

## Draft inputs (FRED unless noted)

| Signal | Measure |
|---|---|
| Liquidity | Fed balance sheet change, net liquidity (balance sheet − Treasury General Account − reverse repo) |
| Real rates | 10-year TIPS yield trend |
| Yield curve | 10-year minus 2-year, 10-year minus 3-month |
| Credit | High-yield credit spreads |
| Dollar | Trade-weighted dollar index trend |
| Momentum | 3/6/12-month price momentum of the macro asset list (see `config/universe.yaml`) |

## Soros flag (reflexivity)

A **boom/bust overextension** flag on each asset: price far above its long-term trend while the trend is accelerating marks a self-reinforcing boom that may overshoot.

## Holdings

Duquesne Family Office 13F holdings shown as "what he actually owns."

## Data

FRED (free API key), Treasury.gov, SEC 13F, end-of-day prices.

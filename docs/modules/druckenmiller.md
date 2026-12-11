# Stanley Druckenmiller module (+ Soros flag)

**Question:** Is liquidity helping or hurting markets, and which assets have the macro wind and the price trend behind them?

Druckenmiller ran George Soros's Quantum Fund and his own Duquesne Capital for about 30 years without a losing year. His method, in his own telling: earnings don't move the overall market, the Fed and liquidity do; look 18–24 months ahead; when the macro picture and the price agree, bet big; when price moves against you, get out, whatever the story says.

This is a **top-down model over a fixed list of markets**, not a stock screen. It never blends with the stock modules. Code: `pipeline/screener/druckenmiller.py`.

## Markets covered

From `config/universe.yaml` (`macro_assets`); names, classes and weights in `ASSETS` in the code.

| Class | Tickers |
|---|---|
| US stocks | SPY, QQQ, IWM |
| US sectors | XLK, XLC, XLY, XLF, XLE, XLI, XLB, XLV, XLP, XLU, XLRE |
| Foreign stocks | EFA, EEM |
| T-bills (cash) | BIL |
| Treasuries | SHY, IEF, TLT, TIP |
| Credit | LQD, HYG |
| Gold and metals | GLD, SLV |
| Commodities | CPER, DBC, USO |
| Currencies | UUP, FXE, FXY |
| Crypto | Bitcoin (BTC-USD price; buy through spot ETFs such as IBIT) |

## 1. Macro signals (FRED, no API key)

Each signal is a direction: +1, 0 or −1. Ratings on the page are from the point of view of stocks (Ideal = tailwind).

| Signal | Series | +1 (Ideal for stocks) | −1 (Poor) |
|---|---|---|---|
| Net liquidity | WALCL − WTREGEN − RRPONTSYD | up 1.5%+ in 3 months | down 1.5%+ |
| Fed policy | DFF | cut 0.25%+ in 6 months | raised 0.25%+ |
| Real rates | DFII10 | down 0.25%+ in 6 months | up 0.25%+ |
| Yield curve | T10Y2Y, T10Y3M | positive, not inverted in the last year (0 if it un-inverted in the last year) | inverted now |
| Junk-bond spreads | BAMLH0A0HYM2 | under 4.5% and not up more than 0.25% in 3 months | up 0.75%+ in 3 months, or over 6% |
| US dollar | DTWEXBGS | down 2%+ in 6 months | up 2%+ |
| Inflation | CPIAUCSL | cooling: 3-month annualised pace 0.5% below the 12-month rate (direction −1) | heating: 3-month pace 0.5% above the 12-month rate and above 2.5% (direction +1) |

**Liquidity regime (0–100):** weighted share of signals that favour risk assets. Weights: liquidity 25, credit 20, Fed 15, real rates 15, curve 10, dollar 10, inflation 5. 65+ Risk-on, 40–64 Mixed, under 40 Risk-off.

## 2. Macro fit per market

Each market has weights for how it reacts to each signal (`ASSETS[...]["w"]`): gold is helped by falling real rates (3) and a falling dollar (2.5); long Treasuries by a cutting Fed and falling real rates, and hurt by heating inflation; T-bills are helped when liquidity drains, the Fed hikes and credit is stressed; the dollar fund moves opposite to the dollar signal; bitcoin is the most liquidity-sensitive (4).

Fit = Σ(weight × direction) ÷ Σ|weight|, from −1 to +1. **Tailwind** ≥ +0.25, **Headwind** ≤ −0.25, otherwise Neutral.

## 3. Price trend (does price confirm?)

Monthly closes with dividends reinvested (Yahoo, `auto_adjust`). Four checks: above the 10-month average; up over 3, 6 and 12 months. **Uptrend** = above the average and at least 3 checks; **Downtrend** = 1 or none; otherwise Flat.

T-bills don't trend, so for BIL the "trend" is the real T-bill yield (DTB3 minus CPI inflation): Uptrend at +0.5% or more, Downtrend below 0.

## 4. Verdict

| | Uptrend | Flat | Downtrend |
|---|---|---|---|
| **Tailwind** | Overweight | Early: wait for price | Price disagrees |
| **Neutral** | Trend only | Neutral | Underweight |
| **Headwind** | Fragile rally | Underweight | Avoid |

**Score (0–100)** ranks markets within a verdict: macro fit 45%, trend checks 35%, momentum vs the rest of the list 20%. The five highest-scoring Overweights are marked **Best bet**: he concentrates in a few ideas rather than owning everything that qualifies.

The leaderboard column lists Overweight then Trend only, best score first.

## 5. Soros flag (reflexivity)

Price vs its 36-month average, compared with the same gap across the market's own history (needs 4+ years of prices).

- **Boom:** 25%+ above the average, in the top 10% of its history, and the last 6 months rising at least as fast as the last 12. A self-reinforcing boom: ride it with a stop.
- **Boom fading:** stretched the same way but slowing. Soros's "moment of truth".
- **Bust:** 20%+ below, in the bottom 10%, and still falling over 3 months.
- **Bust easing:** stretched down but the fall has paused.

The flag doesn't change the verdict; it is a warning about how far and how fast the move has gone.

## 6. What he actually owns

Duquesne Family Office (CIK 1536411) latest 13F-HR and the one before it from SEC EDGAR: positions, value, weight among long stock positions, and change vs the previous quarter (New / Added / Trimmed, 5%+ share change), plus positions sold out. Tickers come from OpenFIGI's free CUSIP mapping, with an exact company-name match against SEC's ticker list as a fallback. Stocks he owns are marked on the Buffett, Lynch and Young Buffett detail pages and count as a supporting view in "Where the investors agree".

13F limits: filed up to 45 days after quarter end; US-listed long positions and listed options only, so his bonds, currencies, futures and foreign holdings (much of his macro betting) are invisible.

## Run it alone

    SEC_USER_AGENT="investor-screener you@example.com" python -m screener.run --only druckenmiller

The full daily run does it first; if it fails, the stock modules still run.

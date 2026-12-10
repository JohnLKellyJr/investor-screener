# Chris Camillo module (experimental)

**Status:** outline. Rules to be finalized before coding. Marked **experimental** in the UI because Camillo's edge is human observation, which can only be approximated.

**Question it answers:** is a consumer trend spiking around a company before Wall Street has priced it in?

Source: *Laughing at Wall Street* and his social-arbitrage approach.

## Draft rules

| Signal | Measure |
|---|---|
| Trend spike | Wikipedia page views for the company and its key products vs. their own 90-day baseline |
| Size fit | The trend is large relative to the company's revenue (a big trend at a too-big company doesn't move the stock) |
| Not yet priced in | Stock price hasn't already moved with the spike |
| Optional | Google Trends (unofficial and unreliable, so used only as a secondary check) |

## Universe

US consumer-facing stocks above the $300M market cap cutoff.

## Data

Wikipedia page views API, end-of-day prices, SEC EDGAR revenue.

# What your trading library teaches, and what happened when I tested it

## Short answer

- **1% a day: no.** None of the 15 rules I built from the books passed, with or without the one fix I tried.
- **On the last 12 months all 15 lost money** on $1,000 (one had no trade it could afford, so $0).
- **The biggest cause of loss I could measure is trading cost.** 9 of the 15 made money before costs over 2012 to May 2022. Only 3 still did after costs, and each of those traded too little or too weakly to trust.

## How these books say you should trade

| Family | What it says | Where |
|---|---|---|
| Breakouts | Wait for a quiet day or a tight range, then follow the break | Crabel articles, Bollinger, Alan Hull notes, inside-bar chapters |
| Candles at a level | A pin bar, engulfing bar or star at support or resistance | Candlestick Trading Bible, price action books, pivot booklet |
| Reversal traps | A break that fails, or a retest of a broken level | Al Brooks article, "supply and demand" and HHLL guides |
| Indicators agreeing | Averages, MACD, RSI, Bollinger all pointing one way | Day-trade guide, RSI notes, your screenshots |
| Chart shapes | Double top, head and shoulders, triangles, flags | Chart pattern books, your screenshots |
| Risk control | Small risk a trade, a stop, about 2 won for 1 lost, accept many losses | 18 Trading Champions, John Piper, money-management notes |

The last row is the advice I would keep. Your agent already works that way, with tighter limits than the books ask for.

## How the authors say they make money, and what proof they give

| Claim | The proof offered | What is missing |
|---|---|---|
| Crabel: 71% winners on 203 trades (SOURCED: the Toby Crabel ORB articles PDF in your Drive) | Old futures tests, one pattern picked from many | The article itself says slippage and commission were not counted |
| Alan Hull: over 60% of breakout trades profitable (SOURCED: the Breakout Trading Explanatory Notes PDF in your Drive) | His own back-test of Australian shares | Not forex; the notes also sell a newsletter |
| Binary-option guides: very high accuracy | Screenshots of winning trades | No count of losers |
| Several guides | None | Some end with a broker referral, an advisory service or a course |

**Binary options (the Binomo screenshots).** Binomo is entry 4 on the Reserve Bank of India's list of unauthorised forex platforms, updated 19 November 2025 ([SOURCED](https://rbi.org.in/scripts/bs_viewcontent.aspx?Id=4235)). The payout is also against you: if a win pays 80% of the stake, you must win more than 56 of every 100 just to break even (NOT TESTED: arithmetic on an example payout). Do not use it.

## Why we lose

1. **Cost against a tiny edge.** Every trade pays spread, commission and slippage. With a 20 to 40 pip stop, that is a large slice of what is risked. The failed-breakout rule shows it best: +$24,741 before costs, -$84,140 after (TESTED, $100,000 test account).
2. **Some patterns lose even before costs.** 4-hour pin bar, retest, HHLL, average cross, RSI pullback, supply and demand zone (TESTED).
3. **$1,000 is small.** The smallest trade size is too big for many daily-chart stops, so the agent has to skip them.

## Results

Every number in the two tables below is TESTED: script `forex-agent/fxlab/library.py`, data `forex-agent/data/h1/*.parquet` (Dukascopy hourly bid and ask). Costs included. $1,000 account, 0.5% risk. "Limit" means it lost about $180 and the account limits left no room to go on.

| Rule | 2012 to May 2022: trades, result | Last 12 months: trades, result | 2012 to May 2022 on $100,000: before costs, after costs |
|---|---|---|---|
| Opening-range breakout after a narrow day | 1240, -$179 (limit) | 149, -$101 | +$24,016, -$35,934 |
| Opening-range breakout every day | 423, -$180 (limit) | 419, -$91 | +$22,248, -$79,798 |
| Inside-day breakout | 555, -$123 | 84, -$40 | +$22,606, -$6,843 |
| Bollinger squeeze, daily | 2, -$9 | 1, -$4 | +$4,309, +$1,920 |
| Bollinger squeeze, 4-hour | 342, -$52 | 39, -$30 | +$5,208, -$10,780 |
| Pin bar, daily | 87, -$23 | 13, -$16 | +$14,497, +$6,620 |
| Pin bar, 4-hour | 374, -$180 (limit) | 56, -$1 | -$26,391, -$51,292 |
| Break and retest | 42, -$53 | 23, -$4 | -$13,594, -$22,818 |
| Failed break of yesterday's high or low | 607, -$180 (limit) | 283, -$180 (limit) | +$24,741, -$84,140 |
| New high then break of last low (HHLL) | 264, -$180 (limit) | 87, -$49 | -$17,854, -$45,567 |
| Pivot point bounce | 582, -$180 (limit) | 245, -$180 (limit) | +$1,083, -$78,062 |
| 10/50 average cross with MACD and RSI | 548, -$179 (limit) | 274, -$130 | -$951, -$79,253 |
| RSI pullback in the daily trend | 424, -$180 (limit) | 119, -$60 | -$3,630, -$44,167 |
| Double top or bottom | 0, $0 (all too big) | 0, $0 | +$4,516, +$3,653 |
| Supply and demand zone | 238, -$180 (limit) | 36, -$56 | -$25,564, -$45,183 |

### The one fix: skip trades whose cost is over 5% of the stop

I set the 5% before running it, and used it on six rules that made money before costs.

| Rule | 2012 to May 2022: trades, result | Last 12 months: trades, result |
|---|---|---|
| Opening-range breakout after a narrow day | 560, **+$99** | 36, -$16 |
| Opening-range breakout every day | 1573, -$178 (limit) | 145, -$39 |
| Inside-day breakout | 283, -$172 | 50, -$7 |
| Bollinger squeeze, 4-hour | 179, -$43 | 18, -$4 |
| Failed break | 912, -$98 | 83, -$17 |
| Pivot point bounce | 392, -$99 | 19, +$10 |

The fix made most losses smaller, partly by trading less. The best one made about $10 a year on $1,000, lost on the last 12 months, and is the best of six tries, so it can easily be luck. The bar set earlier was at least 200 trades, $1.20 won per $1 lost, a worst fall under $100, more than $43 a year, and a luck score (t) of 2.8. It reached $1.11 won per $1 lost and a score of 1.26.

## Checks I ran

- All trade prices compared with the recorded candles (TESTED, `library-test/checks/fills.py`): 31 of 93,538 fell outside their hour. 28 were worse for us; 3 were in our favour by under 1 pip.
- Price history cut off in mid-2019 and re-run (TESTED, `library-test/checks/no_peek.py`): earlier trades did not change, so no rule reads the future.
- Not tested: MetaTrader 5, your broker's prices, June 2022 to 18 December 2025 (kept back for one final check of a rule that passes).

## What I read, and what I did not

- **Read for rules:** the price action, candlestick, chart pattern, Bollinger, pivot, volume, supply and demand, VSA and money-management files, and your 16 PDFs and 20 screenshots. Most short files I read through; long ones I searched for rules and did not read every page.
- **Partly visible:** Drive shows only the first 80 pages of a PDF. Some scanned files gave no text (Trading Chaos, Volume_analysis).
- **Skipped:** stock options and binary-option textbooks, Gann courses, a novel, posters and single-pattern sheets, a few unnamed Drive files, duplicate copies. The Ichimoku file is a 1-minute binary-option recipe, so I did not test it.
- **Seen but not testable as written:** head and shoulders, triangles, flags, wedges, Elliott waves, Fibonacci and harmonic shapes (they need judgement, so there is no exact rule), and volume profile (forex has no true volume).
- **Memory:** I will not remember these books in a new session. This file is the memory.

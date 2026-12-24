# Last 12 months only: can any of our rules make 1% a day?

**No.** Nothing we have reached 1% a day in the last year, at any risk size, alone or combined.

Period: 19 December 2025 to 18 December 2026, 261 trading days, $1,000 start. Six pairs: AUDUSD, EURUSD, GBPUSD, NZDUSD, USDCAD, USDJPY.
Prices: real recorded Dukascopy buy and sell prices, hourly, and one-minute for strategy C (EURUSD). Costs included: recorded spread, $3.50 a lot each side, slippage, overnight interest (a model built on central bank rates).
Target: $10 a day, about $2,610 over the year (CALCULATED: 261 x $10).

## 1. Normal risk (0.5% a trade, your safety limits on)
TESTED: `forex-agent/fxlab/lastyear.py normal`, prices `forex-agent/data/h1/*.parquet`, results `last-year/normal.csv`. Strategy C: `lastyear.py conly`, prices `forex-agent/data/m1_lastyear/EURUSD.parquet`, results `last-year/c_normal.csv`.

65 rules and settings were run. 59 traded, 12 made money, 47 lost. None hit the $820 stop.

| Rule | Trades | Won | Profit in the year | Average a day | Worst fall | Won per $1 lost |
|---|---|---|---|---|---|---|
| B: big-day carry-on (1.5, 0.5, 14) | 90 | 44% | +$35.12 | 13 cents | $50.57 | $1.24 |
| R: fade a stretched day (2.5, calm market, 1.0) | 5 | 40% | +$33.52 | 13 cents | $14.98 | $3.23 |
| T: trend channel (55, 1.5, trail) | 68 | 28% | +$32.37 | 12 cents | $71.23 | $1.19 |
| T: trend channel (240, 2.0, time) | 47 | 53% | +$22.42 | 9 cents | $24.97 | $1.32 |
| B: the setting that failed its final exam (1.5, 0.75, 14) | 73 | 44% | +$21.23 | 8 cents | $40.66 | $1.26 |
| F: fade a big day, evening exit (1.5, 0.5) | 103 | 45% | +$10.98 | 4 cents | $41.66 | $1.06 |
| Australian vs New Zealand dollar | 11 | 46% | +$0.16 | 0 cents | $26.67 | $1.01 |
| Daily reversal candle | 50 | 32% | -$6.22 | -2 cents | $41.96 | $0.96 |
| Japan payday | 64 | 50% | -$13.72 | -5 cents | $21.49 | $0.73 |
| Quick bounce (RSI) | 106 | 59% | -$21.47 | -8 cents | $40.24 | $0.78 |
| Cheap against five years ago | 7 | 0% | -$32.93 | -13 cents | $34.41 | $0.00 |
| C: euro at the London clock, best of its 4 settings (second leg, 30) | 259 | 39% | -$62.71 | -24 cents | $81.88 | $0.71 |
| Momentum turn (MACD) | 107 | 30% | -$63.48 | -24 cents | $81.29 | $0.77 |
| Break of yesterday's high or low | 250 | 36% | -$111.36 | -43 cents | $134.83 | $0.73 |

All four strategy C settings lost, between $62.71 and $95.60. The best one lost $24.99 even before costs, and costs took another $37.72 (commission $18.13, slippage $11.64, spread $7.95). So the idea itself lost money this year, not only the costs. TESTED: `last-year/c_trades.pkl` with the one-minute prices.

The interest rule and the central bank rule made no trades: every signal needed a trade too large for $1,000.

## 2. Bigger risk (1% to 20% a trade, stopping for good at a $200 loss)
TESTED: `lastyear.py bigger`, results `last-year/bigger.csv` and `last-year/c_bigger.csv`. The 3x size cap and the daily loss limit were off here, so this breaks the agent's safety rules on purpose.

| Risk a trade | Runs | Made money | Hit the $200 stop | Reached 1% a day | Best result |
|---|---|---|---|---|---|
| 0.5% | 65 | 12 | 0 | 0 | +$43 |
| 1% | 65 | 11 | 7 | 0 | +$100 |
| 2% | 65 | 13 | 27 | 0 | +$229 |
| 3% | 65 | 12 | 38 | 0 | +$360 |
| 5% | 65 | 8 | 50 | 0 | +$662 |
| 10% | 65 | 5 | 58 | 0 | +$1,364 |
| 20% | 65 | 3 | 59 | 0 | +$2,332 |

Combining two or three rules did not reach it either: 0 of 2,639 mixes averaged 1% a day, and 1,611 hit the $200 stop. TESTED: `lastyear.py mix`, `last-year/mix.csv` (closed trades only, so a little kinder than a full run). Strategy C is not in the mixes.

## 3. The closest one, and why it is not an answer
Rule R (2.5, calm market, 1.0) at 20% risk made +$2,332, an average of 0.89% of $1,000 a day.

- It made only 16 trades, and only 6 of the 261 days gained 1% or more. TESTED: `bigger.csv`.
- One losing trade costs about $200, your whole allowed loss. It survived because its first trade won.
- Without its three best trades it lost $2,261. TESTED: `last-year/bigger_trades.pkl`.
- The same 16 trades in a shuffled order hit the $200 stop 70% of the time. TESTED: 20,000 shuffles of the real trades.
- In 2013 to 2021, the same setting and risk hit the $200 stop in 8 of 9 years. Its one winning year made $259. TESTED: `lastyear.py check`, `last-year/check.csv`.

The ten best rules of the year were each re-run in those nine earlier years: 90 runs, 24 made money, 54 hit the $200 stop, 0 reached 1% a day. TESTED: `check.csv`. Strategy C's best setting, at 0.5% risk, made money in 3 of those 9 years and never reached 1% a day. TESTED: `last-year/c_check.csv`.

## 4. What the evidence supports
Six of the 52 older settings made money both in 2012 to May 2022 and in the last year. At normal risk they made between $1 and $35 last year. TESTED: `normal.csv`, `forex-agent/reports/round1_settings.csv`.
US Treasury bills pay about $43 a year on $1,000. SOURCED: https://www.federalreserve.gov/releases/h15

These are the best of 65 tries on one year, chosen after seeing the result, so expect less in future. One of the six, B (1.5, 0.75, 14), has already failed its final exam on June 2022 to December 2026.

## 5. Checks and limits
- Best row: entry price, exit price and money rechecked against the recorded candles for all 16 trades; signals and stops rebuilt with separate code, 0 differences (`last-year/second_check.py`).
- Strategy C's one-minute prices: 628 files, none missing or empty, 373,068 rows; all 6,248 hours match the hourly prices within 0.1 pip. Gaps over an hour outside weekends: Christmas Day and New Year only. TESTED: `lastyear.py buildc`, `forex-agent/data/data_log_lastyear.csv`.
- NOT TESTED: anything in MetaTrader 5, or your broker's prices.
- December 19 to 24, 2026 is not included.
- The last year is now used up: it can no longer serve as an unseen check.
- No rule or setting was changed. Every run is in `forex-agent/reports/trial_log.csv`.

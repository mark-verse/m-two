# Test results

Made by `python -m fxlab.report` from files written by the test scripts. All numbers are TESTED unless marked otherwise. Swap is modelled from recorded central bank rates.

## Before the exam

**What we found so far**

We tested four strategies on real recorded prices. Three failed. One, called B, passed the first stage. **It is nowhere near 1% a day.**

- **Profit:** B turned $1,000 into $1,074.69 in 7.4 years. That is about $10 a year, before paying for a server.
- **Against your target:** it made 0.0038% on an average day. You asked for 1%. That is about 260 times less. It reached 1% on 7 of 1,933 days.
- **Against doing nothing:** $1,000 in US Treasury bills would earn about $43 a year. B earned less, with more risk.
- **Worst fall:** 3.4%. It stayed far from your 20% limit.
- **FRAGILE:** without one pair, USDJPY, there is no profit. The other five pairs together lost $12.91. Five trades made $71.91 of the $74.69.
- **POOR FIT FOR $1,000:** almost half of its signals (48%) were too big for your account and were skipped. On $100,000, with nothing skipped, it made 2.5% in 7.4 years. That is almost nothing.
- **It may be luck.** We tried 52 settings and one strategy passed. The result is not strong enough to rule out chance.

**What the exam can and cannot do.** B now gets one test on prices it has never seen, from June 2022 to December 2026. If it passes, it may run on a **demo account only**. A pass does not make it a 1% a day strategy. If it fails, we will say so, and we will not try the other strategies on the same prices.

**Do not put real money on B.** Real money needs a stronger proof, a passed demo, a check on your own broker's prices, and at least $163 a year of profit. B made about $10.

**What was not tested.** You asked for tick data. The main test used hourly prices, so we do not know the exact minute a stop was hit, and a sudden jump can cost more than we show. 200 trades were re-checked on real ticks (average correction -0.4666 pips). 27 of 750 pair-months were rebuilt from recorded one-minute prices, because the source's hourly file was wrong. Your own broker's price history: NOT TESTED.

## After the exam

**The exam result: B failed. No strategy passed.**

B got its one test on prices it had never seen, from June 2022 to December 2026.

- **Profit:** $1,000 became $1,033.79 in 4.5 years. That is about $7.50 a year. US Treasury bills would earn about $43 a year.
- **Against your target:** 0.0029% on an average day. You asked for 1%. That is about 350 times less. It reached 1% on 4 of 1,181 days.
- **The bar it missed:** for every $1.00 it lost, it won $1.15. It needed $1.20.
- **2026:** +$17.53 from 72 trades. **2025:** +$3.77 from 39 trades.
- **Worst fall:** 3.8%. Your 20% limit was never close.
- **It may be luck.** A strategy with no skill does this well about 1 time in 4. Without USDJPY it lost $30.59.
- **It did not suit $1,000.** 42% of its signals were too big for your account. It made no trade before 12 May 2023.

A second program, written separately, got the same result to the cent. All 204 trades were also checked on real ticks.

**Why it fails.** Outside USDJPY, prices do not carry on often enough after a big day to pay the costs. Even with no commission and no slippage, it would have made about 0.005% a day.

**Can we fix it and keep going until 1%?** Not honestly, on old prices. If we change it until the test shows 1%, the test is wrong, not the market. You told us never to do that. A changed strategy can now be proven only on new live prices. At B's pace that takes more than four years.

**What you get.** A finished program for MetaTrader 5, locked to a demo account, with all your safety limits. It has not run inside MetaTrader yet. Use it to see how automatic trading works. Do not expect profit, and do not pay for a server for it.

**Our advice: do not trade real money with anything from this project.** We found nothing that earns 1% a day, and nothing that beats Treasury bills. We stop searching here. If you want to go on, tell us, and we will explain what a new idea needs before we start.

**Strategy C:** Tested once on development data. It failed.

## What you lose because the main test uses hourly prices

- You asked for tick data. The main test does not use ticks. Ticks are used for spot checks and for the winner's trades.
- The test sees that a stop was hit within an hour, not at which minute. A sudden jump past a stop inside an hour can cost more than the hourly test shows. The tick re-check looks for this.
- Spread is known at the start of each hour. Inside the hour, only its effect on the high and low is known.
- B looks for its signal once an hour, not every 15 minutes. F's evening exit is 30 minutes later.
- The 2% and $820 limits cannot be timed to the minute.
- Your broker's own MT5 history is still missing. Nothing here replaces it.

## Data log

TESTED: `fxlab/dukascopy.py log`, file `data/data_log.csv`. Source: Dukascopy recorded BID and ASK candles.

| Pair | Candles | First (UTC) | Last (UTC) | Files | Real rows | Downloaded | Gaps outside weekends | Longest gaps | Filler rows thrown away |
|---|---|---|---|---|---|---|---|---|---|
| AUDUSD | H1 | 2012-01-01 22:00 | 2026-12-18 21:00 | 360 | 93,311 | 2026-12-23 | 23 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 34,140 |
| EURUSD | H1 | 2012-01-01 22:00 | 2026-12-18 21:00 | 360 | 93,320 | 2026-12-23 | 21 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 37,536 |
| GBPUSD | H1 | 2012-01-01 22:00 | 2026-12-18 21:00 | 360 | 93,309 | 2026-12-23 | 23 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 37,547 |
| NZDUSD | H1 | 2012-01-01 22:00 | 2026-12-18 21:00 | 360 | 93,290 | 2026-12-23 | 25 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 37,329 |
| USDCAD | H1 | 2012-01-01 22:00 | 2026-12-18 21:00 | 360 | 93,308 | 2026-12-23 | 22 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 37,311 |
| USDJPY | H1 | 2012-01-01 21:00 | 2026-12-18 21:00 | 360 | 93,318 | 2026-12-23 | 21 | 2015-12-31 22:00 -> 2016-01-03 22:00 (72.0 h); 2017-12-29 22:00 -> 2018-01-01 22:00 (72.0 h); 2020-12-31 22:00 -> 2021-01-03 22:00 (72.0 h) | 35,642 |
| AUDUSD | M1 | 2012-01-01 22:00 | 2013-02-04 23:59 | 1,133 | 409,865 | 2026-12-23 | 4 | 2013-01-01 00:01 -> 2013-01-01 22:00 (22.0 h); 2012-12-25 09:13 -> 2012-12-25 12:44 (3.5 h); 2012-12-25 12:46 -> 2012-12-25 16:00 (3.2 h) | 85,495 |

TESTED: `fxlab/dukascopy.py check` and `paircheck`, files `data/tick_check_*.json`, `data/pair_check_*.json`.

| Pair | Hourly candles equal to raw ticks | Result | Missing hours | Missing 4-hour bars | Result |
|---|---|---|---|---|---|
| AUDUSD | 44 of 44 hours, 136,454 ticks | pass | 0 of 64,824 | 0 of 16,206 | pass |
| EURUSD | 44 of 44 hours, 186,738 ticks | pass | 1 of 64,824 | 0 of 16,206 | pass |
| GBPUSD | 44 of 44 hours, 192,221 ticks | pass | 0 of 64,824 | 0 of 16,206 | pass |
| NZDUSD | 44 of 44 hours, 116,427 ticks | pass | 3 of 64,824 | 0 of 16,206 | pass |
| USDCAD | 44 of 44 hours, 142,740 ticks | pass | 0 of 64,824 | 0 of 16,206 | pass |
| USDJPY | 44 of 44 hours, 172,243 ticks | pass | 4 of 64,824 | 0 of 16,206 | pass |

Month check: one fixed day per month against one-minute files. A month with one wrong hour is rebuilt whole. TESTED: `fxlab/monthcheck.py`, `data/month_check.json`.

| Pair | Wrong hours | Faulty months | Months rebuilt | Rebuilt months equal to raw ticks | Used |
|---|---|---|---|---|---|
| EURUSD | 0 of 3,000 | 0 of 125 | 0 | 0 of 0 | in |
| GBPUSD | 0 of 3,000 | 0 of 125 | 0 | 0 of 0 | in |
| USDJPY | 15 of 3,000 | 9 of 125 | 9 | 9 of 9 | in |
| USDCAD | 1 of 3,000 | 1 of 125 | 1 | 1 of 1 | in |
| NZDUSD | 1 of 3,000 | 1 of 125 | 1 | 1 of 1 | in |
| AUDUSD | 134 of 3,000 | 16 of 125 | 16 | 16 of 16 | in |

### Second source: European Central Bank daily rates

TESTED: `fxlab/ecbcheck.py`, files `data/ecb_rates.csv`, `reports/ecb_check.csv`. SOURCED: https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY+AUD+CAD+NZD.EUR.SP00.A. Each day's ECB rate (about 14:15 Frankfurt time) should lie inside our candle for that hour. It checks one hour a day, not the others.

| Pair | Days compared | Days we had no candle | ECB rate inside our candle | More than 5 pips outside | Worst, pips outside |
|---|---|---|---|---|---|
| EURUSD | 2,664 | 0 | 2,663 | 0 | 0.5 |
| GBPUSD | 2,664 | 0 | 2,656 | 0 | 1.3 |
| AUDUSD | 2,664 | 0 | 2,659 | 2 | 89.9 |
| NZDUSD | 2,664 | 0 | 2,661 | 2 | 31.8 |
| USDJPY | 2,664 | 0 | 2,645 | 1 | 8.2 |
| USDCAD | 2,664 | 0 | 2,657 | 0 | 2.6 |

Broker's own MT5 history: NOT TESTED until you export it (SETUP_GUIDE.md, step 4).

**C (EURUSD clock): TESTED ON RECORDED ONE-MINUTE PRICES**

## Contest round 1 (development data, 2015 to 31 May 2022, one $1,000 account)

**TESTED ON RECORDED HOURLY PRICES. 200 trades of Big-day carry-on re-checked on real ticks: average difference -0.4666 pips, so nothing is charged. The other strategies' trades were not re-checked. 27 of 750 pair-months to May 2022 were rebuilt from recorded one-minute prices, because the source's hourly file was wrong.**

Source: `fxlab/contest.py`, file `reports/round1.json`, prices `data/h1/*.parquet`.

| Strategy | Trades | Bets | Profit after costs | Profit factor | Worst drawdown | Profit with stress costs | Good years | Wrong clocks beaten | Skipped, too big | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| Trend channel (H4) | 197 | 195 | -$63.70 | 0.89 | 19.7% | -$180.19 | 3 of 8 | 127 of 200 | 27% | FAIL |
| Band fade (D1/H4) | 0 | 0 | $0.00 | - | 0.0% | $0.00 | 0 of 8 | 0 of 200 | 0% | FAIL |
| Stretched-day fade | 56 | 56 | -$35.64 | 0.35 | 4.1% | -$39.48 | 0 of 8 | 2 of 200 | 10% | FAIL |
| Big-day carry-on | 296 | 294 | $74.69 | 1.21 | 3.4% | $45.11 | 5 of 8 | 199 of 200 | 48% | PASS |

- **Trend channel (H4)** failed: 1 at least 200 bets; 2 net profit above 0; 4 stress profit above 0, 820 not hit; 5 beats 190 of 200 wrong clocks
- **Band fade (D1/H4)** failed: 1 at least 200 bets; 2 net profit above 0; 4 stress profit above 0, 820 not hit; 5 beats 190 of 200 wrong clocks; final setting exists
- **Stretched-day fade** failed: 1 at least 200 bets; 2 net profit above 0; 4 stress profit above 0, 820 not hit; 5 beats 190 of 200 wrong clocks; final setting exists

Ranking of those that passed: Big-day carry-on

| Profit by year | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|
| Trend channel (H4) | -$3.14 | -$49.80 | -$50.60 | $14.24 | -$43.92 | -$12.51 | $7.99 | $74.04 |
| Band fade (D1/H4) | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| Stretched-day fade | $0.00 | $0.00 | -$35.64 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| Big-day carry-on | $6.55 | $0.92 | -$3.36 | $18.95 | -$7.54 | $19.93 | $41.65 | -$2.41 |

### Daily behaviour of the winner

TESTED: `fxlab/contest.py --winner`, file `reports/round1_daily.json`.

| Rule | Profit | Worst drawdown | Score | Replaces the default |
|---|---|---|---|---|
| no daily target | $74.69 | 3.4% | 2.20 | - |
| close all at +1% | $78.14 | 3.4% | 2.30 | - |
| no new trades after +1% | $74.69 | 3.4% | 2.20 | - |

## Strategy C, its one test (development data, 2015 to 31 May 2022, one $1,000 account)

**TESTED ON RECORDED ONE-MINUTE PRICES. NOT YET CHECKED ON TICKS.**

Source: `fxlab/contest.py`, file `reports/clock.json`, prices `data/m1/EURUSD.parquet`.

| Strategy | Trades | Bets | Profit after costs | Profit factor | Worst drawdown | Profit with stress costs | Good years | Wrong clocks beaten | Skipped, too big | Result |
|---|---|---|---|---|---|---|---|---|---|---|
| EURUSD clock | 3848 | 3848 | $50.57 | 1.01 | 19.2% | -$176.55 | 3 of 8 | 179 of 200 | 0% | FAIL |

- **EURUSD clock** failed: 4 stress profit above 0, 820 not hit; 5 beats 198 of 200 wrong clocks

Ranking of those that passed: none

| Profit by year | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 |
|---|---|---|---|---|---|---|---|---|
| EURUSD clock | $100.56 | $77.44 | $48.91 | -$12.41 | -$58.43 | -$8.31 | -$12.47 | -$84.72 |

Settings tried in total: 56. Runs logged, failures included: 247. TESTED: `reports/trial_log.csv`.

## What 1% a day would need

TESTED on the winner's real development trades: `fxlab/onepercent.py`, `reports/onepercent.json`. Information only. The order of real trades is shuffled; nothing is invented. It assumes every trade can be sized exactly and that the limits do not step in.

- At 0.5% risk, reaching 1% a day needs about 27 trades a day as good as the average one. The strategy made 0.15 a day.
- trades of the $1,000 account: the best average day at ANY risk level is 0.0563%, at 10.25% risk per trade.
- same without its 5 best trades: the best average day at ANY risk level is 0.0007%, at 1.25% risk per trade.
- trades of the $100,000 account (auditor's file): the best average day at ANY risk level is 0.0018%, at 1.25% risk per trade.

| Risk per trade | Chance of losing $200 before doubling | Chance of doubling first | Average day if never stopped |
|---|---|---|---|
| 0.5% | 0.0% | 0.0% | 0.0055% |
| 1.0% | 0.0% | 0.0% | 0.0107% |
| 2.0% | 3.1% | 0.6% | 0.0202% |
| 5.0% | 38.1% | 61.9% | 0.0418% |
| 10.0% | 63.6% | 36.4% | 0.0562% |
| 25.0% | 75.2% | 24.8% | -0.0484% |
| 88.3% | 68.8% | 31.2% | -4.6253% |

The table is too kind: it takes the 5 lucky trades as given in every shuffle.

## Locked exam (10 June 2022 to 18 December 2026): FAILED

**TESTED ON RECORDED HOURLY PRICES. 204 TRADES RE-CHECKED ON REAL TICKS (average correction 0.1316 pips). 39 of 1074 pair-months were rebuilt from recorded one-minute prices, because the source's hourly file was wrong.**

Source: `fxlab/exam.py`, files `reports/exam.json` and `reports/exam_trades.csv`. Lock opened once.

Rule: Big-day carry-on {'k': 1.5, 'stop': 0.75, 'last': 14}

**DEMO-WORTHY: NO. PROVEN: NO.**

| Bar | Met |
|---|---|
| profit factor at least 1.20 | no |
| drawdown under 20%, 820 not hit | yes |
| at least 100 locked bets | yes |
| at least 300 bets in total | yes |
| profit with stress costs | yes |
| t at least 2.00 | no |
| at least 200 unseen bets | yes |
| 95th percentile shuffled drawdown under 20% | yes |

| $1,000 account | Dates | Trades | Profit after costs | Profit factor | Average day (target 1.0000%) | Worst day | Worst month | Days that reached 1% |
|---|---|---|---|---|---|---|---|---|
| 2026, exam failed | 2026-01-01 to 2026-12-18 | 72 | $17.53 | 1.21 | 0.0071% | -0.52% (2026-12-04) | -1.36% (2026-12) | 3 of 252 (1.2%) |
| 2025, exam failed | 2025-01-01 to 2025-12-31 | 39 | $3.77 | 1.08 | 0.0016% | -0.45% (2025-12-01) | -1.27% (2025-01) | 1 of 261 (0.4%) |
| all locked, exam failed | 2022-06-10 to 2026-12-18 | 204 | $33.79 | 1.15 | 0.0029% | -0.72% (2024-08-05) | -1.36% (2026-12) | 4 of 1181 (0.3%) |

| Same rule on $100,000 (no lot-size limit) | Trades | Profit | Profit % | Profit factor |
|---|---|---|---|---|
| 2026, exam failed | 90 | $2,645.86 | 2.58% | 1.20 |
| 2025, exam failed | 71 | $2,777.82 | 2.78% | 1.29 |
| all locked, exam failed | 358 | $5,274.75 | 5.27% | 1.11 |

| Where the money went | Before commission, slippage, swap | Commission | Slippage | Swap (MODELLED) | Net |
|---|---|---|---|---|---|
| 2026, exam failed | $26.25 | -$5.04 | -$3.68 | $0.00 | $17.53 |
| 2025, exam failed | $8.50 | -$2.73 | -$2.00 | $0.00 | $3.77 |
| all locked, exam failed | $58.57 | -$14.28 | -$10.50 | $0.00 | $33.79 |

- Profit factor 1.15, worst drawdown 3.8%, t = 0.61, wrong clocks beaten 197 of 200
- Profit by half-year: {'2023H1': 7.68, '2023H2': 2.38, '2024H1': 13.05, '2024H2': -10.61, '2025H1': 9.27, '2025H2': -5.5, '2026H1': 19.29, '2026H2': -1.77}
- Profit by pair: {'AUDUSD': -3.13, 'EURUSD': -30.04, 'GBPUSD': -2.05, 'NZDUSD': 15.32, 'USDCAD': -10.68, 'USDJPY': 64.38}
- Profit factor without the best pair 0.85, without the best 5 trades 0.76. **FRAGILE**
- Signals skipped: {'too_big': 267, 'blocked': 0, 'open_limit': 163, 'room': 0, 'leverage_cut_to_zero': 0, 'rearm': 0, 'spread': 0} out of 634. **POOR FIT FOR $1,000**
- Same trades in 10,000 other orders: worst drawdown 3.8% in the middle case, 5.9% in the worst 5%
- Chance of losing 20% before doubling: **0.2%** (double first 99.8%, neither 0.0%), drawn from the real locked trades
- Monthly return: low -0.69% (1 month in 10 is worse), middle 0.00%, high 0.70% (1 month in 10 is better), from 55 real months

## Lock log

```
{"utc": "2026-12-23T11:21:50+00:00", "event": "frozen", "legs": [{"strategy": "B", "setting": {"k": 1.5, "stop": 0.75, "last": 14}}], "pairs": ["AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"], "target_mode": 0, "round": 1, "label": "exam", "code": "7ebe2fe8ccb0550d7c88f4e0363c7e6cea09ebca6dd4740a579e35e507e040a2"}
{"utc": "2026-12-23T11:22:02+00:00", "event": "opened", "number": 1}
{"utc": "2026-12-23T12:38:20+00:00", "event": "run started"}
{"utc": "2026-12-23T12:38:25+00:00", "event": "provisional result, tick re-check pending", "trades": 204}
{"utc": "2026-12-23T13:04:21+00:00", "event": "result", "sha256": "e62558c97dc89aa78df15317edde1344cb7960b9614c132629a47deb579b692c"}
```

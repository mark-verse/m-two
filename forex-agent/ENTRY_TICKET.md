# Entry ticket for a new trading idea or a bot

23 December 2026. Written by an AI agent. The bars are the judge's, from `../discuss-more-trades/judge/VERDICT.md`, section 7, made clearer in section 11. Nobody may make them easier.

**Use it for two things:** a new idea of your own, or a bot that somebody wants to sell you.

**How it works**
- **You write the idea on one page and sign step 0. Claude fills in the rest:** the number, where it comes from, and met or missed. Several bars need a program.
- **One missed bar ends the idea.** "Not known" counts as missed.
- An idea starts only when you ask for it in your own words (changed 24 December 2026, RULING_2 (d)).
- Passing everything earns a live demo. It does not earn real money.

Words: **R** is the amount risked on one trade. **Fall** is the worst drop of the account from a high point. **Costs** are the spread, commission, slippage (a worse price than expected) and overnight interest.

## Step 0. Your own yes, before anything starts

This ticket allows a fall of 10%, which is $100 on $1,000. That is more than B's 3.4% (TESTED: `reports/round1.json`). You must accept this first.

- [ ] I accept a fall of up to 10%. Name and date: ______________________

## Step 1. On paper, before any test

| # | The bar | What I found, and where | Met? |
|---|---|---|---|
| 1 | One dated page with the rule, the pairs, the costs and at most 20 settings | | |
| 2 | Not a version of B, T, R, F, C or G | | |
| 3 | Nothing from the spoiled list | | |
| 4 | No trend rule and no carry rule | | |
| 5 | No Swiss franc and no pegged currency | | |

- **Bar 1.** A rule that is written down after the test always looks good. The date proves the order. More settings mean more lucky winners.
- **Bar 2.** B follows a big day until the evening. T trades when the price leaves its recent range. R and F bet that a stretched price comes back. C trades EURUSD at fixed clock times. G holds trends or interest for weeks. New numbers in an old rule do not make it new.
- **Bar 3.** We have seen which pairs and years did well, so these changes would pass too easily (`../discuss-forex-agent/judge/RULING_3.md`, section 3):
  - only USDJPY, dropping EURUSD, USDCAD, GBPUSD or AUDUSD, or adding other yen pairs;
  - a filter built around the good or bad years of B's exam;
  - a filter on how much prices move, or a new stop, lot size or risk level, chosen because of the exam trades;
  - trend rules on the yen.
- **Bar 4.** Published records already show how both kinds did before 2010 (SOURCED: [Bloomberg](https://data.bloomberglp.com/professional/sites/10/Currency-Investment-Insights-Alternative-risk-premia-benchmarks.pdf)), so the old prices in step 3 could not surprise us.
  - A **trend rule** trades in the direction of a price move that took more than one trading day to build. It does not matter how long it holds the trade. It is also a trend rule if it keeps a trade overnight because the price has been moving that way.
  - A **carry rule** lets interest rates, or the overnight interest, decide what it buys or sells.
- **Bar 5.** A pegged currency is held at a fixed price by a central bank. When that stops, the price can jump past every stop. It happened to the franc on 15 January 2015: the smallest USDCHF trade (0.01 lot) could lose $376 (CALCULATED from prices SOURCED: [Euromoney](https://www.euromoney.com/article/27bjsstsqxhkmh0ydxfc5/foreign-exchange/snb-abandons-euro-peg-ahead-of-expected-ecb-qe)). Your limit is $200 in total.

## Step 2. On prices we have already seen, 2012 to 18 December 2026

Test it on $1,000, with today's limits and the recorded costs.

- **Today's limits:** 0.5% risk a trade, two open trades, one a pair, one that buys the dollar and one that sells it, at most $3 of trades for each $1 in the account, 2% loss a day, full stop at $820. Every trade has a stop. No doubling after a loss, no grid, no adding to a losing trade.
- **Recorded costs:** the real spread at that moment, $3.50 commission a side for each lot, slippage of 0.2 pips, or 0.5 pips at a stop. A stop in the quiet hours around midnight, server time, costs 3.0 pips. For every night that a trade stays open, overnight interest is added or taken off, worked out from central bank rates, with 0.8% a year kept by the broker. (`../discuss-forex-agent/judge/PROTOCOL.md`, section 4)

| # | The bar | What I found, and where | Met? |
|---|---|---|---|
| 6 | At least 200 trades a year | | |
| 7 | The price move before costs is at least twice all costs | | |
| 8 | The same without the best pair. With one pair only: in each half of the years. The second half starts on 25 June 2019 | | |
| 9 | At least 0.07 R a trade, after costs | | |
| 10 | t of at least 3.0. For the second idea: 3.25 | | |
| 11 | At least $60 a year, after costs | | |
| 12 | Worst fall 10% or less | | |

- **Bar 6.** With few trades, luck and skill look the same for years.
- **Bar 7.** After costs, you must keep at least as much as you paid. Then a somewhat dearer broker does not kill the idea. The test must save the spread of every trade. Our older trade files do not hold it, and without it this bar stays "not known".
- **Bar 8.** One lucky pair can carry a bad rule. Take the best pair out and look again. The best pair is the one with the most profit after costs. With one pair only, a trade belongs to the half in which it opened.
- **Bar 9.** Add up the R of all trades and divide by the number of trades. 0.07 R is 35 cents when you risk $5 (CALCULATED).
- **Bar 10.** t shows how far the average is from zero compared with the noise. Work it out as: average R, divided by how much R usually varies (standard deviation), times the square root of the number of trades. With no skill at all, 1 try in 44 still reaches 2, and 1 in 741 reaches 3. You may try 20 settings, so 2 is too easy: with 20 separate tries and no skill, at least one reaches 2 in 37 of 100 cases. (CALCULATED, normal curve) A second idea is one more chance for luck, so its bar is higher.
- **Bar 11.** US Treasury bills pay about $43 a year on $1,000 (CALCULATED at 4.32%; rate SOURCED: [Federal Reserve](https://www.federalreserve.gov/releases/h15)). A small computer that is always on uses about $17 of electricity (CALCULATED from [10.5 watts](https://plugpenny.com/appliance-costs/computer-electricity-use) and [18.17 cents](https://www.eia.gov/electricity/monthly/epm_table_grapher.php?t=epmt_5_6_a), both SOURCED). Below $60, doing nothing pays more. If you pay for a server, its yearly price takes the place of the $17.
- **Bar 12.** This is the fall that you accepted in step 0.

## Step 3. One look at old prices, August 2003 to December 2011

Only an idea that met all twelve bars gets here. Nobody may ask for or open these prices before that. The look can only reject an idea. The first idea to get it uses it up, from the moment a trade result has been seen.

| # | The bar | What I found, and where | Met? |
|---|---|---|---|
| 13 | First of all, before any trade result is seen: gaps, faulty files and spreads are checked | | |
| 14 | t of at least 2.0 | | |
| 15 | Profit factor of at least 1.20 | | |
| 16 | Worst fall 10% or less | | |
| 17 | Above zero without the best pair. With one pair only: above zero in each half of the old years | | |
| 18 | Above zero in 2003 to 2007 alone | | |

- **Bar 13.** Old recordings can have holes. Nobody here has seen the spreads of those years (NOT TESTED). Claude does this check:
  - *Gaps and faulty files:* the checks in `PROTOCOL.md` 1.5 to 1.7, with `AMENDMENT_1.md` 5.5 to 5.8, and the month check and repair of `AMENDMENT_2.md`. The check against raw ticks uses the same week and hours, for each year from 2004 to 2011. At most 1 hour a pair may fail.
  - *Spreads:* there is no pass number. The middle (median) spread of each pair in each year is published first. The recorded spread is charged, however wide. A wide spread is no reason to drop a pair or to charge less.
  - *Stop and go back to the judge* if a pair's spread is zero or never changes for a whole year, if a pair that the idea needs fails, or if its ticks cannot be had.
- **Bar 14.** Here 2.0 is enough, because only one setting gets one try.
- **Bar 15.** Profit factor is all winning dollars divided by all losing dollars. 1.20 means $1.20 won for each $1.00 lost.
- **Bars 16 and 17.** The same reasons as bars 12 and 8. The two halves for bar 17 go by the day a trade opened: 1 August 2003 to 15 October 2007, and 16 October 2007 to 31 December 2011.
- **Bar 18.** The study behind B used prices from 2008 to 2018 (SOURCED: [Brunel](https://bura.brunel.ac.uk/bitstream/2438/20567/5/FullText.pdf)). The years before that are the fresher part.

## After the ticket

A pass earns a live demo and nothing more. Success is a much higher bar: at least 200 new trades on live prices after the rule is fixed, t of 2.0, profit factor of 1.20 and $60 a year after costs. For your full wish the fall must also be 3.4% or less.

## If somebody wants to sell you a bot

**The seller's list only shows what the seller claims. A list can be invented.** Bars 6 to 12 count only when Claude has run the written rule on our own recorded prices, and the seller's trades match that run (same pair, same direction, same time). No full rule means no test, and the bot has failed. **Pay nothing before every bar on this ticket is met.** Even then, a live demo comes first, because the seller may have seen the old prices too.

Ask for these five things in writing. What you do not get is "not known", and that counts as missed.

1. The full rule, the pairs and the costs on one page, clear enough to run without the seller. Without it, the bot has failed.
2. A list of **every** trade since 2012, losers too, with date, pair, size, stop, prices, costs and result. We only compare it with our own run. Pictures and monthly percentages are not enough.
3. How many settings and versions were tried. This is only the seller's word. Write that beside it.
4. Proof that every trade has a stop, and that the bot never doubles after a loss and never adds to a losing trade.
5. The price of the bot and of any server for a year. Take the price of the bot off the yearly profit before bar 11.

A seller has usually seen all old prices already. So the seller's own results never count for step 3.

## Worked example: today's B

B is measured here as if it were a new idea. Nothing was run for this. The trades come from two saved $1,000 accounts:
- **January 2015 to May 2022:** 296 trades, +$74.69 (TESTED: `reports/round1_trades_B.csv`, the same trades in `audit/trades_B_joined_normal_B.csv`). In 2015 and 2020 the test used another B setting, for 58 of these trades.
- **June 2022 to 18 December 2026:** 204 trades, +$33.79, failed the exam (TESTED: `reports/exam_trades.csv`, `reports/exam.json`).

| # | The bar | B's number | Met? |
|---|---|---|---|
| 1 | One page before any test | Yes: `PROTOCOL.md`, section 6, 12 settings | Met |
| 2 | Not a version of B | It is B | **Missed** |
| 3 | Nothing spoiled | All six pairs, no added filter | Met |
| 4 | No trend or carry rule | It uses only the same day's move and closes that evening. Interest decides nothing | Met |
| 5 | No franc, no peg | None | Met |
| 6 | 200 trades a year | 42 (CALCULATED: 500 trades in 11.9 years) | **Missed** |
| 7 | Move at least twice all costs | Exam alone: 1.8 times, $74 against $40.25 (fact sheet, point 4). All years: not known, because the spreads of 2015 to 2022 are not in the saved files | **Missed** |
| 8 | The same without the best pair | Below 1 time. Without USDJPY, B lost $43.50 (CALCULATED), so its costs were more than its move | **Missed** |
| 9 | 0.07 R a trade | 0.060 R (CALCULATED) | **Missed** |
| 10 | t of 3.0 | 1.5 (CALCULATED) | **Missed** |
| 11 | $60 a year | $9.09 (CALCULATED) | **Missed** |
| 12 | Fall of 10% or less | 3.4% before the exam, 3.8% in the exam that it failed (TESTED: `reports/round1.json`, `reports/exam.json`) | Met |
| 13 to 18 | Old prices | NOT TESTED. B may not have this look | |

**B misses 7 of the first 12 bars, so it ends at step 1.** The numbers marked CALCULATED come from the two trade lists together. The fact sheet is `../discuss-more-trades/02-fact-sheet.md`.

Taken alone, the years 2015 to May 2022 gave 0.074 R a trade. The exam that B failed gave 0.040 R. (CALCULATED) That is why the bar counts all years, not the best part.

## Notes: how unclear points are read here

No bar was changed. Points 4 to 6 were decided by the judge in `VERDICT.md`, section 11. The others are the plain meaning used here where the verdict leaves room.

1. **Trades or bets.** For t, trades opened on the same day in the same dollar direction count as one, with their R added (`PROTOCOL.md`, 7.4 and 9.5). They often win or lose together. For B it makes no real difference: 1.46 this way, 1.47 by single trades (CALCULATED). For trades a year and R a trade, every trade counts.
2. **Which setting.** All bars are checked on one setting over all years together. You may try up to 20, and all are written down.
3. **"Not known".** The verdict says that any missed bar ends the idea. A bar that cannot be checked is not met.
4. **One pair only, bars 8 and 17.** Without its best pair, a one-pair idea has no trades left. So each half of the years must pass alone. Bar 18 stays a separate bar.
5. **B and bar 4.** B is not a trend rule, because it uses only the same day's move and closes that evening. It stays shut out by bar 2, as a version of B.
6. **Bar 13.** It has no pass number for spreads, on purpose. A look counts as used only when a trade result has been seen.
7. **A bot counts as a new idea** once it is tested on our prices. Its page gets our own date before our first run, because nobody can check the seller's date.
8. **The rest of step 3.** The verdict does not repeat the account, limits and costs there. They are read as the same as in step 2.
9. **B's 3.4%.** That is its fall from 2015 to May 2022. From 2012 to May 2022 it was 3.5% (TESTED: `reports/round1_settings.csv`), and in the exam that it failed 3.8%.
10. **Strategy C** does not use this ticket. Its bars were fixed earlier, in `RULING_3.md`, section 4.
11. **No program checks this ticket yet.** The judge allows one only when a written idea exists.

## Ideas checked against this ticket

- Tokyo sale checked on paper, 24 December 2026. Misses bars 6 and 11. Not run, so no place used. (`../discuss-best-strategy/judge/VERDICT.md`, section 7, point 5, as changed by `RULING_2.md`, part d)

# Auditor's questions and the reading used in audit.py

The main code was not opened.

## Settled in INTERPRETATIONS.md 19 to 31 (audit.py follows them)

| My question | Settled by | Change needed in audit.py |
|---|---|---|
| Price of open trades at an hour's open | 19 | none |
| Price for the 3 x equity limit | 20 | none |
| What stress costs widen | 21 | none |
| New entry in the hour of a rule exit | 22 | none |
| Room check and stop slippage | 23 | none |
| Year of an order | 24 | none |
| Equal scores | 25 | none |
| Elapsed years | 26 | final setting (7.9) added, with 10 + 5/12 years |
| Missing hour for T and R exits and trailing updates | 27 | none |
| Cost of the forced close | 28 | none |
| New trailing stop already passed | 29 | none |
| R's wait across years | 30 | none |
| B's first close without a candle | 31 | none |

Setting numbers: 1, 2, 3 ... here; the main code's number is one less.

## Still my own reading, small effect

| # | Unclear | Reading used |
|---|---|---|
| 1 | Real hours on a server Saturday or Sunday | Dropped and counted. Only USDJPY has any: 5, each Sunday 21:00 UTC in January 2012 |
| 2 | True range of the very first bar | Undefined, so ATR(20) starts at the 21st bar |
| 3 | Order of refusals (affects only the "too big" share) | Loss limit, R's wait, pair or dollar slot, spread, too big, notional, room |
| 4 | A 2015-01-01 start and the bar that closed just before it | Its signal may be used |
| 5 | Score for the final setting (7.9) | Final equity after the forced close; drawdown without it (28) |

## Wrong-clock test: my own readings (6, 7 and 10 confirmed by the coordinator on 23 December 2026)

| # | Unclear | Reading used |
|---|---|---|
| 6 | "Both clock times" kept | Server clock hours. A 07:00 London exit keeps its server hour (09 or 10) |
| 7 | "Trading days later" | Counted per pair, on that pair's own trading days |
| 8 | A copy pushed past the end | The day after the last one is the first trading day of 2015, and so on. A copy that begins before the end and finishes after it starts on that first day |
| 9 | Missing hour in a copy | Closing mid of the last real hour before it, for entries and exits |
| 10 | Which endings are "by a stop" | Reason 1 only. A trailing stop already passed (3), limits (4, 5) and end of data (7) use the hour's open |

## AMENDMENT_2 (month check and rebuild): my own readings

| # | Unclear | Reading used |
|---|---|---|
| 11 | 3.5, "hours can be compared" | Hours that at least one source has. An hour only one source has is compared, and wrong. `months` prints a note if this choice ever matters |
| 12 | 3.5, the day one week later also has fewer than 20 hours | The month is not settled: back to the judge |
| 13 | How an empty answer of the server looks | A 0-byte file, or a row in data/manifest.jsonl with 0 bytes or "empty". It is final only after 4 requests, each at least an hour after the last (1.6). Tick files too |
| 14 | 5.6, only one side's file is empty | Only that side is built from ticks |
| 15 | 5.5, the check moved by 3.5 | The tick proof stays on the 3.1 date |
| 16 | Fewer than four pairs left after a failed tick proof, tick check or pair check | No further pair is repaired: stop, back to the judge (A 5.10) |

A file that is not on disk is "not here yet". Its hours are left out, it is listed, and every strategy run is refused.

Rows 11, 13 and 15 are now INTERPRETATIONS 35 to 37. Row 16 was confirmed by the coordinator.

## The locked exam: my readings, written on 23 December 2026 BEFORE the result was known

| # | Unclear | Reading used |
|---|---|---|
| 17 | Three hours, 21:00 to 24:00 UTC on 31 May 2022. They are server day 1 June, but sit in the May file that A 5.1 cuts | In the exam they are warm-up data, like 1 to 9 June (A 5.3). Without them the D1 bar of 1 June starts three hours late, which can move ATR(20) and the 50-day SD, and so the first weeks of B |
| 18 | Tick proof (B 5.5) for December 2026, which is built from minutes because its hourly file is empty | None: 5.5 speaks of repaired months. The month check is waived by B 8.5 |
| 19 | "Misses more than 1% of its hours" (B 8.4) | Server weekdays from 1 June 2022 to 18 December 2026, without 25 December and 1 January |
| 20 | Half-years (9.6) | Calendar halves by server date of entry. 10 to 30 June 2022 is a short one of its own. If the run made no profit, "over half the net profit" does not apply |
| 21 | "Percentage results" of trades (9.5) | Net result / equity just before the entry, open trades included. Compounded from 1.0; the start counts as a peak |
| 22 | The shuffles (9.5) | numpy default_rng(20261223), one permutation of the locked trades per shuffle, 95th percentile with linear interpolation. Another way of drawing gives another figure in the first decimal of a percent |
| 23 | Which trades | Locked trades only, for profit factor, t, shuffles, wrong clocks and both "without" figures. "Without" figures leave trades out of the list; nothing is run again |
| 24 | "Best pair", "best 5 trades" | Highest net dollars |
| 25 | Bar 5 of 9.4 | Net profit under stress above $0, as written. Whether $820 was hit under stress is shown beside it |
| 26 | D (A 6.4) | If above 0, taken off the exit price of every trade, stops, limits and the forced close included, in all four runs. Lot size and room check do not know about it |
| 27 | Average per trading day (9.6) | Mean of daily changes of hourly-close equity, on server weekdays with at least one price in any pair. Round 1 used all weekdays: 1,933 against my 1,930 for 2015 to May 2022 |
| 28 | Year views (9.7) | By server date of entry, percent of the equity at the start of that year |
| 29 | December 2026 if its hourly file appears later | Used only if it reaches the last hour of 18 December on both sides; then it gets the month check |
| 30 | Development month list | Frozen (`months_frozen.csv`, equal to reports/month_check_frozen.json). Files that arrive later change nothing |

## Difference found in contest round 1

Dollar value of an OPEN USDJPY or USDCAD trade inside the hour: audit.py converts at the hour's closing mid (P 4 says "mid at exit"). The main
code's drawdowns are matched to the cent if the hour's opening mid is used instead. Effect: worst drawdown of T $203.44 against $203.57, of B on
$100,000 $9,556.98 against $9,555.13. B on $1,000 is not affected. No trade and no gate changes.

`attack_b.py` holds the auditor's attack on the winner of round 1.

Not covered by this program: 7.8 pairs of strategies, 7.10 daily options, strategy C, and the tick re-check.

# Would more trades help strategies B and T?

23 December 2026. Written by an AI agent. The quoted part below is the judge's text, word for word, from `../../discuss-more-trades/judge/VERDICT.md`, section 10. No strategy was run for this page.

> **No. With B and T, more trades did not bring more profit or less loss.**
>
> - **B today:** 396 trades, +$108, worst fall 3.5%. **A busier B:** 1,076 trades, +$105, worst fall 7.0%. (TESTED: round1_settings.csv, 2012 to May 2022)
> - None of 28 settings beat today's B on trades, profit and worst fall together. (CALCULATED, same file)
> - B failed its final exam. It made about $7.50 a year. (CALCULATED from exam.json)
> - T lost $64. (TESTED: round1.json)
>
> **What to do now**
> 1. Put no real money into B or T. US Treasury bills pay about $43 a year on $1,000. (CALCULATED; rate SOURCED: https://www.federalreserve.gov/releases/h15)
> 2. Use the free demo only to learn, until 30 June 2027 at the latest. Do not pay for a server.
> 3. Wait for strategy C, with up to 500 trades a year. (NOT TESTED) It gets one test by 6 January 2027. We expect it to fail.
>
> **Do you have a new idea?** Tell us in your own words. It needs at least 200 trades a year and $60 a year after costs. (CALCULATED bars) The full list is in ENTRY_TICKET.md. Use the same list before you buy anyone's bot.

## B's settings side by side

"Fall" is the worst drop from a high point.

| Setting on $1,000, 2012 to May 2022 | Trades | Profit | Fall |
|---|---|---|---|
| B today | 396 | +$108.28 | 3.5% |
| B, looser signal (k 1.0) | 1,076 | +$104.70 | 7.0% |
| B, looser and later entries | 1,341 | +$97.11 | 6.6% |

All numbers in this table are TESTED: `round1_settings.csv`. So are the two settings below, which are also worth knowing. The three numbers in their names are how unusual a day must be, the size of the stop, and the last hour to start a trade. Today's B is 1.5 / 0.75 / 14.

| Two more B settings, same account and years | Trades | Profit | Fall |
|---|---|---|---|
| The nearest miss: 1.5 / 0.75 / 16 | 589 | +$90.91 | 3.65% |
| The only one that fell less: 2.0 / 0.75 / 14 | 162 | +$77.97 | 2.2% |

The setting with less loss got there with fewer trades, not more.

**All 28 settings, on $1,000.** One of them is today's B itself, and it cannot beat itself. Of the other 27, 18 traded more and 2 earned more. None did both. (CALCULATED: `more_trades_check.csv`) The 2 that earned more are slow versions of T. They traded less than B and fell 13.3% and 19.6%. (TESTED: `round1_settings.csv`) They were picked afterwards, so they prove nothing.

**On $100,000,** one B setting (1.5 / 0.5 / 14) had more trades and more profit than today's B. But it fell more: 11.9% against 9.7%. So the count is 0 of 28 there too. (CALCULATED from `round1_settings.csv`)

**How strong is "0 of 28"?** For B's own 12 settings it could hardly have come out differently. Today's B was picked because it had the best score (profit divided by worst fall) on these same years and this same $1,000 account, among settings with at least 20 trades a year. So this is a real test only for T's 16 settings. The stronger evidence is the 14 steps on $100,000 below. That account was not used to pick B, but the prices are the same.

**T against T itself.** Two slower versions of T did better than T on trades, profit and fall. They made only $4 to $6 a year and were picked afterwards. The years differ too: T's own record starts in 2015, the settings start in 2012. (CALCULATED from `round1.json` and `round1_settings.csv`)

## Why more trades did not help

More trades only multiply what a rule earns on each trade. B's average cannot be told from luck (t = 0.61 in the exam it failed, TESTED: `exam.json`; 2 is the usual bar). T lost money (TESTED: `round1.json`).

R is the amount risked on one trade. A result of -0.032 R means a loss of about 3 cents for each dollar risked.

- **Looser signals or longer hours.** We compared each B setting with the next looser one, 14 steps in all. All 14 earned less on $100,000, where no signal is too big. On $1,000, 11 of 14 earned less. (CALCULATED from `round1_settings.csv`)
- **More pairs.** B's five pairs without the yen lost 0.032 R a trade over 691 full-size trades. (CALCULATED from `../audit/trades_B_joined_normal_A.csv` and `exam_trades_100k.csv`) Pairs with the Swiss franc are banned. On 15 January 2015, the smallest USDCHF trade (0.01 lot) could lose $376. (CALCULATED from prices SOURCED: [Euromoney](https://www.euromoney.com/article/27bjsstsqxhkmh0ydxfc5/foreign-exchange/snb-abandons-euro-peg-ahead-of-expected-ecb-qe)) Your limit is $200 in total.
- **Smaller lots.** They would let B take the 508 signals that were too big for $1,000. Those lost 0.032 R a trade. (CALCULATED from the same two files)
- **B and slow T on one account, 2018 to May 2022.** With today's limits, and T's trades taken first: 222 trades, about +$58. B alone: 216 trades, +$71. That is about 50 trades a year against 49. (CALCULATED from `../audit/trades_B_joined_normal_B.csv` and `../audit/trades_T_joined_normal_B.csv`, not a new run)

**What would change this answer:** a new rule that passes `../ENTRY_TICKET.md`.

## The best argument against this answer

The judge also wrote down the strongest case for one more test. It would try B on prices from before 2012, which nobody here has opened:

> "The old prices are free, and a pass could matter. The 3.4% fall is the chair's bar, not the user's limit of 20%. At 1% risk, a bare pass would pay about $61 a year, more than bills. If B's true edge is 0.06 R, the test finds it 40 times in 100."

**The judge's reply.** This is fair, and the panel missed the point about risk. The answer is still no. At the average seen so far, B at 1% risk would pay about $14 a year, with a fall near 19%. You asked for less loss. And these old prices work only once, so they are kept for a better idea.

The numbers in this part are the judge's, CALCULATED in the verdict, section 4. B on prices from before 2012 is NOT TESTED.

## Repeat the check

In the folder `forex-agent`, run `python -m fxlab.more_trades_check`. It must end with "0 of 28 settings win all three".

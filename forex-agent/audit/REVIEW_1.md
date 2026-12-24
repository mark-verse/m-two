# Opponent review, round 1

23 December 2026. The reviewer is an AI agent, the same one that wrote the audit program. Nothing outside `audit/` was changed. No strategy was run on the locked dates, C was not run, and nothing was downloaded.

Proof commands are in `audit/review1_checks.py` (run from `forex-agent`): `frozen`, `f7`, `safety`, `lock`, `pips`, `numbers`. TESTED means one of these printed it. Paths are relative to `forex-agent`. "Report" is `../discuss-forex-agent/FINAL_REPORT.md`.

**The verdict stands.** B failed, and no figure in the report's results tables is wrong. The defects are in the agent files, the repeat instructions and the wording around the results.

## Must fix

### 1. The shipped agent does not compile
- **Where:** `mt5/Include/FxAgent/Frozen.mqh`. After `FrozenLegs` ends, a second `{ ArrayResize... }` block stands alone, outside any function.
- **Proof (TESTED, `frozen`):** the file has 2 bodies and 1 function header. As C++, g++ stops with "expected unqualified-id before '{'". MetaEditor was not available, but MQL5 does not allow loose code outside a function either.
- **Cause:** `fxlab/freeze_ea.py` replaces only the line that starts with `void FrozenLegs`. It was run twice, so the first body stayed behind. Every further run adds another.
- **Why no test saw it:** `translate()` in `tests/ea_full/run.py` cuts out everything from `void FrozenLegs` to `#endif` and puts its own function there. The frozen lines were never compiled or run.
- **Effect:** the user stops at step 3 of the setup guide. "The agent trades strategy B exactly as it was examined" (report, section 6) is not true today.
- **Fix:** replace the whole function up to `#endif`, write the file again, and run `freeze_ea` twice to show that nothing changes. In the test, compile the real `FrozenLegs` and check that it returns one leg: B, 1.5, 0.75, 14.

### 2. Changing an input on a running agent does not do what the guide says
- **Cause:** when inputs change, MT5 keeps an Expert Advisor in memory, and global and static variables are not reset ([SOURCED](https://www.mql5.com/en/book/applications/runtime/runtime_lifecycle), MQL5 book). `OnInit` does not reset `ready`, `tested`, `guard`, `broker.test_reject` or `broker.test_lost`. `Ready()` then returns at once, so `guard.Init` and `ResumeNow` are skipped.
- **Proof (TESTED, `f7`, recorded 2012 prices, stand-in server):**

| Guide, section 8, changed with F7 | The guide promises | What happens |
|---|---|---|
| Line 2, wrong account number | It refuses to start | It keeps running |
| Lines 5 and 6, after line 3 | A test trade | No trade is sent |
| Line 4, then "No drill" | Normal limits | The daily limit stays at 0.01% |
| Line 13, then "No drill" | It clears | It stays stopped, and the total stop stays at 1,000,000 |
| `ResumeNow` = true | The pause is lifted | It stays paused |

- **Why no test saw it:** `boot()` in `tests/ea_full/main.cpp` builds every object again. That is a fresh attach, not F7.
- **Safety:** no order can reach a real account this way. `Healthy()` checks the login and the demo mode before every order.
- **Fix:** at the top of `OnInit`, reset all of these, and make `tested` a global. Add an F7 test that calls `OnDeinit(5)` and `OnInit()` without building the objects again.

### 3. The README's repeat commands now break the lock
- **Where:** `README.md`, "Repeat the whole test", line `python -m fxlab.contest --round 1`.
- **Proof (TESTED, `lock`):** since the lock was opened, a load that names no end date reads to 2026-12-18. `contest.py` names none (`Lab(..., end=None)`). With the locked prices on disk, as here, that command would run all 52 settings of T, R, F and B on the locked dates, which RULING_3, 7.2 forbids. It would also overwrite `reports/round1.json` and log the end date as 2022-05-31, because that text is fixed in the code.
- On a new computer with `LOCK_LOG.jsonl` and only the README's downloads (to May 2022), `paircheck` expects hours up to 2026 and would fail, so the contest refuses to start. I read this in the code and did not run it.
- **Fix:** a wrapper like `clocktest.py` for the pair check and the contest (rounds, `--winner`, `--recheck`), with the end date put back to 31 May 2022, and only that wrapper in the README. A wrapper leaves the frozen code hash intact (it still matches: 7ebe2fe8cc).

### 4. Two root-cause sentences are wrong (report, section 5, "Why B failed")
- **"The price moved 0.63 pips a trade the wrong way, before 1.32 pips of costs."** The -0.63 is what was left **after** the spread was paid. `exam_causes.json` names it correctly: `move_after_spread_pips`. TESTED (`pips`), the five pairs other than USDJPY, 178 trades:

| Move before all costs | Spread | Left after the spread | Commission and slippage |
|---|---|---|---|
| +0.26 pips | 0.89 | -0.63 | 1.32 |

  The price moved slightly the **right** way. The costs, 2.21 pips in all, ate it. The T row in the same section counts the spread as a cost, so the two lines cannot be compared now.
- **"On $100,000, with none skipped."** 634 signals gave 358 trades (TESTED, `numbers`). The other 276 were not taken, because of the two-trade and same-dollar limits. Write "with none too big". The judge's first fixed text has the same slip ("with nothing skipped"). Only the judge can change that.
- **Fix:** "Outside USDJPY the price moved 0.26 pips a trade the right way. The spread took 0.89 and commission and slippage 1.32."

### 5. "Chance of losing 20% before doubling: 0.2%" is misleading
- The number matches `exam.json`. But it assumes that B's small profit is real and lasts for decades. The same report says that the profit may be luck.
- With no edge at all, the chance is about 76% (CALCULATED, `numbers`: ln 2 / (ln 2 + ln 1.25)). The panel's own figure for no edge is 83% (`round0/S04.md`).
- "Reshuffling" is also the wrong word. `risk.py` draws trades **with replacement**.
- **Fix:** give both numbers in the same sentence and say which one assumes a real edge.

### 6. Required exam figures are missing from the report
PROTOCOL 9.6 and 9.7 and AMENDMENT_1, sections 2 and 8, demand these. All but the last two are already in `reports/RESULTS.md`.
- The word **FRAGILE** for the exam. It applies three times: one half-year (2026 H1, $19.29) made over half the profit, and the profit factor is 0.85 without USDJPY and 0.76 without the five best trades.
- t = 0.61, and 197 of 200 wrong clocks beaten (information only).
- Profit by half-year and by pair.
- The $100,000 view of 2026 (+$2,645.86) and 2025 (+$2,777.82).
- "What you lose because the main test uses hourly prices", directly below the fixed texts. Section 10 has only part of it.
- The label "TESTED ON RECORDED HOURLY PRICES. 204 TRADES RE-CHECKED ON REAL TICKS (average correction 0.1316 pips)." on the exam tables.
- "56 settings planned, 52 run, C not yet tested."

### 7. The user asked to be shown things that the report only points to
- **Data log:** source, pair, dates, rows, download date and missing periods. The report names two files. The table exists in `RESULTS.md`.
- **All strategies and settings tried:** 25 were proposed, and 13 are named. The 52 settings are only in a CSV file.
- **Fix:** two appendices: the data log table with the list of 25, and the 52 settings with their profit from `reports/round1_settings.csv`.

### 8. Wrong sources, overstated checks and numbers without a label
- **$87.61** (section 7) is not in `reports/round1.json`. It comes from `reports/round1_trades_B.csv`.
- **39.2% for Medallion:** I could not find it on the linked page, which shows 63.3% a year before fees in its free part. It is in [Cornell's paper](https://www.cornell-capital.com/uploads/papers/medallion-fund.pdf), as a plain average, not a compounded rate.
- **"TESTED against ... the European Central Bank's daily rates"** stands beside prices to December 2026. That check ends on 31 May 2022 (`data/ecb_check.json`).
- **"52 of 52 safety checks"** were run with rule T, the first setting in the list, not with the frozen B. I repeated them with B (TESTED, `safety`): 51 pass. The one miss is a bar of more than 20 trades in 2012, where B made 19. Run them with B, lower that bar, and say so.
- **No label or no source:** 14% and 37.5% (add "profit factor 1.05, `round0/S04.md`"), 16 trades a year, 96% of the profit, $163 a year, "about a year", 4.32% (the Federal Reserve page shows only the latest days).

### 9. Before C runs, and before its result is published
- **C cannot see a later price through `clocktest.py`.** TESTED (`lock`): load, file list and other folders refuse dates after 31 May 2022, and the build threw away every later minute. By reading: the 200 wrong clocks, the $100,000 run and the worker processes all use that one loaded table.
- **Empty files:** `missing()` only asks whether a file exists. An empty weekday file counts as complete, although PROTOCOL 1.6 wants it requested three more times. Refuse to run until that is done. There are none so far.
- **Wrong label:** `fxlab/report.py` would print C's table as "Contest round clock", "TESTED ON RECORDED HOURLY PRICES", with the source `reports/roundclock.json`. It needs the one-minute label and `reports/clock.json`.

### 10. The setup guide promises two things that do not happen
- **"Every day: one phone message."** `Guard.mqh` sends one only after a day with a trade or a change of more than half a cent. B trades about 45 times a year, so a silent phone will look like a dead agent. Send it every day, or change the sentence.
- **Drill order:** line 4 blocks new trades until the next server day. Line 5 on the same day is refused, even after a fresh attach (TESTED, `f7`: "blocked until tomorrow"). Tell the user to wait a day, or move line 4 behind line 6.

## Should fix

- `FxAgent.mq5`, lines 4 and 5, tell the reader which line to edit to leave demo mode. RULING_3, 6.3 wants no such hint. Write "It trades demo accounts only."
- `RESULTS.md` gives two average corrections for the same 200 trades: -0.4666 on page one and 0.0 in the contest label. The label also covers T, R and F, whose trades were not re-checked, and it says 39 of 1,074 where development is 27 of 750.
- "About 91 years" to double comes from the average day. Compounding the real result gives 94 (CALCULATED, `numbers`).
- The low, middle and high month include 12 of 55 months without a trade, and the worst month (December 2026) is not a full month. Say so.
- Say that settings were picked each year from earlier data only. The user asked for walk-forward tests, and the report never mentions them.
- "Five trades made $71.91" adds up to $71.90. It is the judge's text, so only the judge can change it.

## Checked and found right

- **Fixed texts:** both match the rulings word for word, and no forbidden word describes B. The $33.79 stands beside "failed".
- **Result files:** `exam.json` matches the hash in the lock log, and the frozen code is unchanged.
- **Report numbers:** the whole exam table, the monthly range, 42%, 5.3%, 0.056%, 64%, 0.13%, $12,274, 17 years and 2,692 hours.
- **`exam_causes.json`:** the pips and the USDJPY split agree with my own exam trades. Only the report's wording is wrong (defect 4).
- **The rule in the agent:** k 1.5, stop 0.75, last hour 14:00 London, exit 22:00 server. In the 2012 comparison this setting shows no difference from the backtest (`reports/ea_compare_2012_after_freeze.txt`).
- **Real accounts:** no input can make it trade one. Only editing and recompiling the code can.
- **Phone messages:** the day message is at most about 150 characters. The start message can lose its last few characters only when it carries the longest pause reason (253 against a cut at 250). MT5 allows 255.
- **CSV files:** the label is in quotes in `daily.csv` (16 columns, 16 titles), and its comma becomes a semicolon in `events.csv`.
- **Guide and README on money:** both say that B failed, demo only, and no paid server. Neither contradicts the ruling.

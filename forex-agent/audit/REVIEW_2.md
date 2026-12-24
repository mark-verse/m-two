# Opponent review, round 2 of 2

23 December 2026. Same reviewer as round 1 (an AI agent). Nothing outside `audit/` was changed. No strategy was run on the locked dates, C was not run, and nothing was downloaded.

Proofs: `audit/review1_checks.py` (`frozen`, `f7`, `safety`) and `audit/review2_checks.py` (`guide`, `days`, `numbers`), run from `forex-agent`. TESTED means one of these printed it, on recorded 2012 prices against the stand-in server. Nothing was tested in MetaTrader.

**Result: the 10 fixes hold. Two new defects must be fixed. The verdict on B does not change.** I missed both in round 1.

## Must fix

### 1. The drill table in the setup guide cannot be followed as written (section 8)
- **Line 4 fails right after line 3.** The test trade of line 3 is still open, so drill 3 answers "test trade refused: already in this pair". The user sees no rejection and no trade (TESTED, `guide`). The new F7 tests did not catch it, because they close the trade between the two drills.
- **Lines 1 and 2 take the agent off the chart** (TESTED, `guide` and `f7`). "Press F7 and set it back" is then impossible.
- **Lines 6, 7, 8 and 10 need an open trade**, but nothing says how to get one.
- **Fix, text only:**
  - Line 4: "Close that trade, `ResumeNow` = true, Drill 3". With this wording it works: two rejections, then one trade (TESTED, `guide`).
  - Lines 1 and 2: "It refuses to start and leaves the chart. Drag it on again as in step 7."
  - Above the table: "Where a line needs an open trade, use drill 5 first. After a pause, also set `ResumeNow` to true."

### 2. A restart across midnight loses a whole day from the daily report
- **Where:** `Guard.mqh`, `Init`. If the saved day is not today, it starts a new day and never closes the old one.
- **Effect:** for that day there is no phone message and no line in `daily.csv`, and the day is missing from the average that is shown beside the 1% goal. The trades themselves are safe: they stay in `trades.csv`, and the $820 stop still counts them.
- **Proof (TESTED, `days`):** always on, 260 days of prices give 259 messages and 259 lines. With the computer off every night from 23:00 to 00:50 server time, they give **0 messages and 0 lines**. One Windows update at night, or a computer switched off from Friday to Monday, loses one day.
- **Fix:** in `Init`, when the saved day is older than today, finish that day first (line, message and average), with its saved start and the closed result up to today. Add a test that restarts across midnight. If you do not want to change the code now, say in the guide that such a day is missing from the report and the average.

## Should fix

- **"If B has no real edge, it is about 83%."** You are right and my 76% was wrong: it assumed zero average growth of the logarithm, not zero dollars. But 83% is the case where B breaks even **after costs**. If its entries have no skill at all, it pays about $0.20 a trade and loses the $200 almost surely (CALCULATED, `numbers`). Write "If B only breaks even after costs".
- **Appendix B says "Tested as R: never traded".** Appendix C shows R settings with up to 640 trades. Write "Tested as R: lost money, so no setting was picked". On $1,000, 1 of its 16 settings made money, 4 never traded and 8 lost more than $170 (TESTED, `numbers`).
- **Appendix B hides what the merging dropped.** The tested rules used the six dollar pairs only (C: EURUSD only). So the crosses of S03-B, S04-B and S08-B, the limit entry of S08-B and the value filter of S10-A were never tested. One sentence is enough.
- **`ResumeNow` left on true** lifts every later pause at the next restart, also the one after a loss above 1.5 times the plan (TESTED, `days`). Warn about it in the guide, or show it on the chart.
- **Guide, section 10:** the message comes after midnight server time, Friday's comes when the market reopens, and there is none for 25 December and 1 January. Otherwise "no message means something is wrong" gives false alarms.
- **Appendix A** leaves out the one-minute AUDUSD file of 2012 to 2013, which is in `data/data_log.csv`.

## One new file that was not on your list

`fxlab/causes_time.py` and its results appeared at 13:32 UTC, during this review. By reading the code, it uses prices to 31 May 2022 only. It measures 20 rule variants at 9 holding times. That is 180 looks: 4 have a t of 2 or more either way, and luck alone would give about 8 (CALCULATED, `numbers`). So it shows nothing that can be traded. RULING_3, section 2, allows no new ideas unless the user asks. If a rule is ever drawn from this table, count all 180 looks and write them in the trial log.

## Your fixes, checked again

| Round 1 defect | Result |
|---|---|
| 1. `Frozen.mqh` | Right. One function, compiles as C++, gives B 1.5, 0.75, 14 (TESTED, `frozen`, `safety`) |
| 2. Inputs changed with F7 | Right. Wrong account number stops it, drills 3 and 4 trade, "No drill" and `ResumeNow` work (TESTED, `f7`). 68 of 68 safety checks repeated |
| 3. Repeat commands | Right. Through `devtest`, the loads and the download, month and tick checks all end on 31 May 2022. The frozen code hash is unchanged (7ebe2fe8cc) |
| 4 and 5. Root cause, chance of a 20% loss | Right, apart from the wording above |
| 6. Exam figures | Right. Half-years, pairs, $100,000 rows, t, wrong clocks and FRAGILE match `exam.json` |
| 7. Appendices | A and C: rebuilt from the saved files, identical. B: the fate of all 25 ideas matches the debate record, apart from the wording above |
| 8. Sources and labels | Right |
| 9. Strategy C | Right by reading: empty weekday files block it, and `retry` keeps the May 2022 end. Its label and file name are right |
| 10. Phone message and drill order | Right while the agent stays on (see defect 2) |

- **Fixed texts:** still word for word the judge's.
- **Agent against backtest:** repeated on 2012 prices after your changes. Same table as before, and the frozen setting shows no difference.
- **Start message:** the longest one is now 245 characters, under the cut at 250.
- **Real accounts:** still refused, by the same two checks.

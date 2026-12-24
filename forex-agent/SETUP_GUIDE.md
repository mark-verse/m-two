# Setup guide: from zero to a running demo

**Read this first: the strategy in this agent failed its exam.** The demo shows whether the program installs, trades like the test and respects your limits. It cannot show that the strategy makes money. **A good month unlocks nothing.** The agent refuses real-money accounts. The demo has a fixed end: see step 10.

No password is ever needed by the agent, by the scripts or by Claude. Type your password only into MetaTrader itself.

**Not tested yet:** every step that needs MetaTrader 5. The code was written where MT5 cannot run. Step 3 is its first real check.

## 1. Open a demo account
1. Install MetaTrader 5 from your broker's website.
2. File > Open an Account > choose the broker > **Demo account**. Currency **USD**, deposit **1000**. If the smallest deposit is larger, the agent still acts as if it held $1,000.
3. Choose the cheapest raw-spread account the broker has. That is a very small spread plus a commission. The sure saving is about **$1 a year**, so it does not make the strategy pay. (CALCULATED: $4.50 a lot instead of the $7 in our test, on 0.01 lot and 45 trades a year. The $4.50 is SOURCED from [one broker's own page](https://fusionmarkets.com/faq/trading-questions).)
4. Write down the account number.

## 2. Copy the files
1. In MetaTrader: File > Open Data Folder > `MQL5`.
2. Copy `mt5/Experts/FxAgent.mq5` into `MQL5/Experts`.
3. Copy the folder `mt5/Include/FxAgent` into `MQL5/Include`.
4. Copy `mt5/Scripts/ExportHistory.mq5` into `MQL5/Scripts`.

## 3. Compile
1. Press F4 to open MetaEditor. Open `FxAgent.mq5`. Press F7.
2. The bottom line must say **0 errors**. If it does not, copy the messages to Claude and stop here.
3. Do the same with `ExportHistory.mq5`.

## 4. Export your broker's history
1. In MetaTrader open the Navigator (Ctrl+N) > Scripts > drag `ExportHistory` onto any chart.
2. If your broker's names have extra letters, such as `EURUSD.r`, add them in the Symbols box.
3. Wait for "Finished" in the Experts tab. It prints the folder: `Common\Files\fxagent_export`.
4. Send those files to Claude. They hold prices only, no account data except the server name.

## 5. Phone alerts
1. Install the MetaTrader 5 app. In the app: Settings > your **MetaQuotes ID**.
2. On the computer: Tools > Options > Notifications > tick Enable > type the ID > Test.

## 6. Check it in the strategy tester
1. Ctrl+R. Expert: `FxAgent`. Symbol EURUSD, timeframe H1.
2. Modelling: **Every tick based on real ticks**. Deposit 1000 USD. Leverage 1:30.
3. After the run, open the Backtest tab and write down **History Quality**. It is the share of real ticks. Ignore any period where the Journal tab says ticks were generated.
4. Send the report to Claude to compare with the Python backtest.

## 7. Start the demo
1. Open one EURUSD chart. Drag `FxAgent` onto it.
2. Inputs: `AccountNumber` = your demo number. Leave `RiskPercent` at 0.5. A higher number makes the agent refuse to start.
3. Common tab: tick **Allow Algo Trading**. Then press **Algo Trading** in the top bar so that it is green.
4. The chart shows "Working". Your phone gets "Started".

## 8. Trigger every safety feature on purpose
Do this in the first week, on the demo only. Change the `Drill` input (F7 on the chart), watch the result, then set it back to "No drill". Tick each line only after you have seen it.

Where a line needs an open trade, use drill 5 first. After a pause, also set `ResumeNow` to true.

| # | Do this | You must see |
|---|---|---|
| 1 | `RiskPercent` = 1.0 | It refuses to start and leaves the chart. Drag it on again as in step 7 |
| 2 | Wrong `AccountNumber` | The same. Drag it on again with the right number |
| 3 | Drill 5, test trade | One 0.01 lot trade with a stop, and a phone alert |
| 4 | Close that trade by hand, `ResumeNow` = true, Drill 3 | Two rejections in the log, then one trade, never two |
| 5 | Close that trade, `ResumeNow` = true, Drill 4 | "No clear reply", then "was filled. No second order is sent" |
| 6 | With a trade open: remove its stop by hand | The trade is closed within seconds |
| 7 | Close a trade by hand from the phone | "PAUSED: you closed a trade by hand" |
| 8 | Press the red STOP button with a trade open | Everything closes and it pauses |
| 9 | From the phone: place any pending order far from the price | Same as the STOP button. Delete the order afterwards |
| 10 | With a trade open: close MetaTrader, start it again | The trade is still managed. No second trade |
| 11 | Switch the internet off for 2 minutes | "Connection lost", then "Connection is back" |
| 12 | Open a test trade (drill 5), then drill 2, total stop | "TOTAL STOP", everything closed. It clears when you go back to "No drill" |
| 13 | Last, because it blocks new trades for the rest of the day: open a test trade (drill 5), then drill 1 | "DAILY LOSS LIMIT", the trade is closed, no new trades until tomorrow |

Closing a trade by hand pauses the agent. That is right, and it is what line 7 tests.

Set `ResumeNow` to true to lift a pause, then back to false. It works once. If you leave it on true, it does not lift the next pause.

## 9. Run it 24 hours a day, 5 days a week
**Do not pay for a server. This strategy failed its exam.** Use a computer at home that stays on, with sleep mode off. That is enough to try the agent on demo. Choices A and B are only for a server that costs you nothing. If they ask for payment, do not use them.

**Choice A, MetaTrader's own server, only if your broker gives it to you free.** Right-click the account in the Navigator > Register a Virtual Server > choose the one nearest your broker > migrate **All**. You can then switch your computer off. The STOP button is not available there: use line 7 or 9 from the phone. After any change on your computer, migrate again.

**Choice B, a Windows server, only if you already have one that costs you nothing.**
1. It needs 2 GB of memory. Do not rent one for this.
2. Connect with Remote Desktop. Install MetaTrader 5 and repeat steps 2, 3, 5 and 7 there.
3. Put a MetaTrader shortcut into the Startup folder (Win+R, `shell:startup`), and switch automatic Windows sign-in on, so that it comes back after a restart.
4. Close the Remote Desktop window with the X. Do **not** choose "Sign out", which would stop MetaTrader.
5. Restart the server once and check that the agent starts by itself.

Never run the agent in two places at once with the same account.

## 10. Every day and every week
- **Every trading day:** one phone message with the day's result, also when there was no trade. It comes just after midnight, server time. Friday's message comes when the market opens again on Sunday night, and there is none for 25 December and 1 January. If it is missing on another day, look at MetaTrader. If the computer was off at midnight, the message comes when the agent starts again. This strategy trades only about 45 times a year (CALCULATED from `reports/exam.json`), so most days show 0 trades.
- **Every weekend:** when the market is closed, run `ExportHistory` again. Send Claude the export folder and `MQL5/Files/FxAgent/trades.csv`. Claude runs `python -m fxlab.demo_check` and sends you its output. It lays your demo trades beside a replay of the tested rule on your broker's prices.

**How to read that output.** You need three numbers:

| Line in the output | What it counts |
|---|---|
| `demo_trades` | Trades that the agent opened on your demo |
| `replay_trades` | Trades that the tested rule would have opened |
| `matched` | Trades found in both: same pair, same direction, opened at most 5 minutes apart |

- **Compared** = the larger of `demo_trades` and `replay_trades`.
- **Mismatches** = compared minus `matched`. A mismatch is a trade that has no partner on the other side. The lines under `differences` name them. Two lines there can be one mismatch: a trade that opened too late is listed once for each side. An extra trade on one side and a missed trade on the other also count as one. So use the sum above, and do not count the lines.

| What you find | What to do |
|---|---|
| 3 mismatches or more, at any time | **Press STOP and send the files to Claude.** The result is "program test not passed" |
| 20 compared or more, at most 2 mismatches, and all 13 drills in step 8 work | The program test is passed. The demo ends |
| Anything else | Carry on until next weekend |

Example: 20 on the demo, 21 in the replay, 18 matched. That is 21 compared and 3 mismatches, so the test is not passed.

- **Leave out the other lines.** `match_share` and `pass_90pct` are not the rule here: with fewer than 20 trades they can say "false" too early. The dollar lines say nothing about whether the strategy works.
- **What is not compared:** size, exit and profit.
- **When counting starts:** on the first trading day after your last drill, because a drill can block a real trade. Tell Claude that date. Test trades from the drills are left out. A trade missed because your computer was off does count as a mismatch, so keep it on.
- **Late trades are skipped.** The agent skips a trade when it is 5 minutes late or more. Example: your computer wakes up 6 minutes after the planned time. The agent does not open that trade, and it does not try it again later. Before 24 December 2026 it could still open a trade up to 61 minutes late, at a price that nobody had tested. If you copied the files before that date, copy the folder `mt5/Include/FxAgent` again (step 2) and compile again (step 3). If you use MetaTrader's own server (step 9, choice A), migrate again too, or the server keeps running the old program.

**When the demo ends**
- **It ends** when the program test is passed, or on **30 June 2027**, whichever comes first. Then remove the agent from the chart.
- **How long 20 trades take:** about 3 to 6 months (CALCULATED from 72 trades in 2026 and 39 in 2025, `reports/exam.json`). The date may well come first.
- **After "program test not passed":** an error in the program may be repaired, if we can show that it is one. The strategy may not change. Then 20 new trades are counted from zero, starting on the first trading day after the repair. The end date does not move. If time runs out, the result stays "not passed".
- **This end date is for strategy B only.** Strategy C was tested once on 24 December 2026 and failed, so nothing replaces B.
- **A good month unlocks nothing.** No demo profit, however large, leads to real money with this strategy. More demo trades cannot prove it either. It failed its exam, and that is final.

## 11. When it stops itself
| Message | Meaning | What to do |
|---|---|---|
| DAILY LOSS LIMIT | 2% lost today | Nothing. It continues tomorrow |
| PAUSED | Something is not as tested | Read the reason, fix it, then `ResumeNow` |
| TOTAL STOP | Equity reached $820 | It is over. Do not restart it. Send the logs to Claude |

A sudden price jump can pass a stop. The limits make a loss above $200 unlikely, not impossible.

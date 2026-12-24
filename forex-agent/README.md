# Forex agent

**Strategy B, the one in this agent, failed its locked exam. No strategy passed.** The agent is locked to demo accounts. Use it to see how automatic trading works, not for profit. Results: `../discuss-forex-agent/FINAL_REPORT.md`.

- `SETUP_GUIDE.md`: start here to run the agent on an MT5 demo account. B's demo ends on 30 June 2027 at the latest, and a good month unlocks nothing.
- `reports/MORE_TRADES.md`: would more trades help strategies B and T? No. One page with the reasons.
- `ENTRY_TICKET.md`: the bars for any new idea, and for a bot that somebody wants to sell you.
- `mt5/`: the MetaTrader 5 agent and the history export script. NOT TESTED in MetaTrader until compiled on your computer.
- `tests/ea_full/`: compiles the whole agent as C++ and runs it on recorded prices against a stand-in trade server. Result: `reports/ea_full_check.txt` and `reports/ea_safety_after_review2.txt`. It shows that the agent trades like the backtest and that each safety feature works in the code. It does not show that MetaTrader or your broker behaves the same.
- `fxlab/`: downloader, backtest, contest, locked exam, root causes, demo check, report. `python -m fxlab.more_trades_check` repeats the check behind `reports/MORE_TRADES.md` from saved results. Strategy C may only be run with `python -m fxlab.clocktest`, never with `contest --clock`: the lock is open now, and C may not read the locked dates.
- `fxlab/devtest.py`: use it for every repeat. The lock is open now, so the plain programs would read the locked dates.
- `data/`: recorded prices (not in the zip: too large; downloaded again by the commands below) and logs.
- `reports/`: results and the log of every run.

Repeat the whole test, in this order:

```
pip install numpy pandas pyarrow numba requests
python -m fxlab.rates
python -m fxlab.dukascopy hours ALL 2012-01-01 2022-06-01     # 1,500 files, about 2 to 10 hours: the server limits speed
python -m fxlab.devtest dukascopy buildhours ALL
python -m fxlab.devtest dukascopy paircheck ALL
python -m fxlab.dukascopy check ALL                            # 264 hours of raw ticks
python -m fxlab.devtest monthcheck all                     # AMENDMENT_2: find faulty hourly files, rebuild them from one-minute files, prove with ticks
python -m fxlab.dukascopy log
python -m tests.verify_trades 2 hours
python -m tests.ea_full.run safety
python -m tests.ea_full.run compare
python -m fxlab.devtest contest --round 1
python -m fxlab.report
```

The rules of the test are in `../discuss-forex-agent/judge/PROTOCOL.md` , `AMENDMENT_1.md`, `AMENDMENT_2.md` and `RULING_3.md`. One rule there is replaced, for strategy B only: the length of the demo (`PROTOCOL.md`, 11.1). B's new rule is in `SETUP_GUIDE.md`, step 10. For strategy C, 11.1 stays. Locked dates (from 2022-06-10) can only be read after `fxlab.exam freeze` and `open`. After `open`, run `python -m fxlab.monthcheck locked` before `fxlab.exam run`.

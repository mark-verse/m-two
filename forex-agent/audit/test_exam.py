#!/usr/bin/env python3
"""Tests of the exam code on DEVELOPMENT data only. Prices and trades are recorded or already run; nothing is invented.

  python test_exam.py
"""
import collections
import datetime as dt
import json
import os
import tempfile

import numpy as np
import pandas as pd

import audit as A
import months as M

REPORTS = os.path.join(M.HERE, "..", "reports")
B_TABLE = {2015: 9, 2016: 7, 2017: 7, 2018: 7, 2019: 7, 2020: 9, 2021: 7, 2022: 7}
WINDOW = ("2016-06-10", "2019-12-18")                    # inside the years in which B used the frozen setting
done = 0


def check(ok, what):
    global done
    done += 1
    if not ok:
        raise SystemExit(f"TEST FAILED: {what}")


def near(a, b, tol, what):
    check(abs(a - b) <= tol, f"{what}: {a} against {b}")


def slow_figures(t, start):
    """The same figures with plain loops over the trade list."""
    win = sum(x for x in t.net_usd if x > 0)
    loss = -sum(x for x in t.net_usd if x < 0)
    groups, half = collections.defaultdict(float), collections.defaultdict(float)
    for r in t.itertuples():
        u = pd.Timestamp(r.entry_utc, tz="UTC").to_pydatetime()
        s = u.astimezone(M.NEW_YORK).replace(tzinfo=None) + dt.timedelta(hours=7)
        dollar = "long" if (r.symbol[:3] == "USD") == (r.dir == 1) else "short"
        groups[s.date(), dollar] += r.net_usd / r.planned_risk
        half[f"{s.year} H{1 if s.month < 7 else 2}"] += r.net_usd
    x = list(groups.values())
    m = sum(x) / len(x)
    sd = (sum((v - m) ** 2 for v in x) / (len(x) - 1)) ** 0.5
    return dict(profit_factor=win / loss, bets=len(x), t=m / sd * len(x) ** 0.5, half=dict(half), net=win - loss)


D = A.load_all()
A.data_gate(D)
acc = A.prepare(D)
C = D.clock

# 1. The figures of the joined development run against those published in RESULTS_ROUND_1.md and RULING_2.md
R = A.joined(D, acc, "B", B_TABLE)[3]
f = A.figures(D, R, A.CONTEST)
for got, want, tol, what in (
        (f["net"], 74.69, 0.005, "net"), (f["bets"], 294, 0, "bets"), (f["profit_factor"], 1.2109, 5e-5, "profit factor"),
        (f["t"], 1.40, 0.005, "t by bets"), (f["dd_usd"], 33.99, 0.005, "drawdown"), (f["dd_pct"], 0.0337, 5e-5, "drawdown %"),
        (f["pf_without_best_pair"], 0.955, 5e-4, "without best pair"), (f["pf_without_best_5"], 1.008, 5e-4, "without best 5"),
        (f["mean_day"], 0.000038, 5e-7, "average day"), (f["days_at_1pct"], 7, 0, "days at 1%"),
        # published: 1,933 = every server weekday but the first; 4 weekdays had no price in any pair (QUESTIONS.md)
        (f["trading_days"], 1930, 0, "trading days"), (f["worst_day"], -0.0091, 5e-5, "worst day"),
        (f["too_big"], 390, 0, "too big"), (f["signals"], 819, 0, "signals")):
    near(got, want, tol, "joined run, " + what)
check(f["best_pair"] == "USDJPY" and len(f["fragile"]) == 1, f"joined run, fragile: {f['fragile']}")
with open(os.path.join(REPORTS, "round1.json")) as h:
    monthly = next(x for x in json.load(h)["strategies"] if x["strategy"] == "B")["monthly"]
for j, (h, v) in enumerate(sorted(f["by_half_year"].items())):
    y = 2 * (int(h[:4]) - 2015) + int(h[-1]) - 1
    near(v, sum(monthly[6 * y:6 * y + 6]), 0.001, h)
for p, v in dict(USDJPY=87.61, EURUSD=30.56, GBPUSD=4.91, USDCAD=-6.34, AUDUSD=-13.78, NZDUSD=-28.27).items():
    near(f["by_pair"][p], v, 0.0051, p)
for y, v in {2015: 6.55, 2016: 0.92, 2017: -3.36, 2018: 18.95, 2019: -7.54, 2020: 19.93, 2021: 41.65, 2022: -2.41}.items():
    near(A.year_view(D, R, y)["net"], v, 0.0051, f"year {y}")
print("1. figures of the joined run equal the published ones")

# 2. The same rule on a pretend window, against slow loops and against the main code's round 1 trades of those dates
strategy, setting, k = A.frozen_rule()
check((strategy, k) == ("B", 7) and setting == dict(k=1.5, stop=0.75, last=14), "frozen rule")
sig = A.make_signals(D, strategy, setting)
W = A.run_signals(D, acc, sig, *WINDOW)
g, slow = A.figures(D, W, WINDOW), slow_figures(W.trades, 1000.0)
for key in ("profit_factor", "bets", "t", "net"):
    near(g[key], slow[key], 1e-9, "slow " + key)
check(all(abs(g["by_half_year"][h] - v) < 1e-9 for h, v in slow["half"].items()), "half-years")
eq = 1000.0 + np.r_[0, W.trades.net_usd.cumsum()]
late = W.trades.entry_utc.to_numpy()[1:] > W.trades.exit_utc.to_numpy()[:-1]      # no other trade open at the entry
near(np.abs(W.trades.equity_before.to_numpy()[1:] - eq[1:-1])[late].max(), 0, 1e-9, "equity before the trade")
t = A.read_theirs(os.path.join(REPORTS, "round1_trades_B.csv"))
t = t[(t.open_utc >= "2016-06-10") & (t.open_utc < "2019-12-18 22:00")]
m = t.merge(W.trades, left_on=["symbol", "dir", "open_utc"], right_on=["symbol", "dir", "entry_utc"], how="outer", indicator=True)
both = m[m._merge == "both"]
near(max((both.px_in - both.entry_px).abs().max(), (both.px_out - both.exit_px).abs().max()), 0, 1e-9, "prices of common trades")
print(f"2. pretend window: {len(both)} trades in both, {len(t) - len(both)} only in the main code's joined run, "
      f"{len(W.trades) - len(both)} only here (the account starts at $1,000 here, so 'too big' cuts differ); common prices equal")

# 3. Shuffled drawdown against a plain loop with the same random orders
r = (W.trades.net_usd / W.trades.equity_before).to_numpy()
rng, worst = np.random.default_rng(A.SEED), []
for _ in range(A.SHUFFLES):
    e = top = 1.0
    w = 0.0
    for x in rng.permutation(r).tolist():
        e *= 1 + x
        top = max(top, e)
        w = max(w, 1 - e / top)
    worst.append(w)
near(g["shuffled_dd"], float(np.percentile(worst, 95)), 1e-12, "shuffled drawdown")
seeds = [float(np.percentile([max(1 - (q := np.r_[1, np.cumprod(1 + z.permutation(r))]) / np.maximum.accumulate(q))
                              for _ in range(2000)], 95)) for z in map(np.random.default_rng, range(5))]
print(f"3. shuffled drawdown equals the plain loop ({g['shuffled_dd']:.3%}); other random orders give {min(seeds):.3%} to {max(seeds):.3%}")

# 4. The exit correction D: every exit is D pips worse, nothing else moves
for cost in A.COSTS:
    a, b = A.run_signals(D, acc, sig, *WINDOW, cost), A.run_signals(D, acc, sig, *WINDOW, cost, "B", 0.7)
    j = a.trades.merge(b.trades, on=["symbol", "dir", "entry_utc"])
    j = j[j.lots_x == j.lots_y]
    pip = j.symbol.map(A.PIP)
    check((j.exit_utc_x == j.exit_utc_y).all() and (j.entry_px_x == j.entry_px_y).all(), "D moves only the exit price")
    near((((j.exit_px_x - j.exit_px_y) * j.dir / pip) - 0.7).abs().max(), 0, 1e-6, "D in pips")
    usd = 0.7 * pip * j.lots_x * 1e5 / np.where(j.symbol.str[:3] == "USD", j.exit_px_y, 1)
    near((j.net_usd_x - j.net_usd_y - usd).abs().max(), 0, 2e-3, "D in dollars")
check((A.run_signals(D, acc, sig, *WINDOW, "normal", "B", 0.0).trades == W.trades).all().all(), "D = 0 changes nothing")
print(f"4. D = 0.7 pips: {len(j)} trades checked under stress, the same under normal costs")

# 5. Nothing after the window's end is used
real = [(P, P.real.copy(), P.bid.copy(), P.ask.copy()) for P in D.pairs]
cut = C.index_of(WINDOW[1], last=True) + 1
for P in D.pairs:
    P.real[cut:], P.bid[:, cut:], P.ask[:, cut:] = False, 0, 0
    A.prepare_pair(D, P)
V = A.run_signals(D, A.prepare(D), A.make_signals(D, strategy, setting), *WINDOW)
check((V.trades == W.trades).all().all() and V.final == W.final and V.dd == W.dd, "a price after the end was used")
tv, tw = (A.clock_trades(D, x.trades, "entry_utc", "exit_utc") for x in (V, W))
after = [A.clock_value(D, tv, s, WINDOW) for s in (0, 11, 100, 210)]
for P, a, b, c in real:
    P.real, P.bid, P.ask = a, b, c
    A.prepare_pair(D, P)
check(after == [A.clock_value(D, tw, s, WINDOW) for s in (0, 11, 100, 210)], "wrong-clock copies leave the window")
print("5. the run and its wrong-clock copies are the same when all later prices are removed")

# 6. A month built from minutes that stops on the 18th (as December 2026), tried on AUDUSD December 2012
full = M.rebuild("AUDUSD", "201212")[0]
keep = M.SCOPE.end
M.SCOPE.end = dt.datetime(2012, 12, 18, 22, tzinfo=M.UTC)
part, need, _ = M.rebuild("AUDUSD", "201212")
check(not need and all((part[s] == full[s][full[s]["t"] < 18 * 86400]).all() for s in M.SIDES), "month up to the 18th")
clock = A.Clock()
check(clock.server[-1] == pd.Timestamp("2012-12-18 23:00"), "last hour")
M.SCOPE.end = keep
check(M.EXAM_END == M.utc_of_server(dt.date(2026, 12, 18), 23) + dt.timedelta(hours=1), "end of the exam")
check(len([d for d in M.month_days("202612") if d.weekday() != 5 and d.day <= 18]) * 2 * 6 == 192, "192 files (A 7.2)")
print("6. month built up to the 18th")

# 7. The lock: scratch logs, no file outside this folder is touched
real_log = M.LOCK_LOG
for events, ask, opens in ((["frozen"], "opened", False), (["frozen", "opened"], "opened", True),
                           (["frozen", "opened"], "result", False), (["result"], "result", False),
                           (["frozen", "opened", "result"], "result", True)):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as tmp:
        tmp.write("\n".join(json.dumps(dict(event=e)) for e in events))
    M.LOCK_LOG, got = tmp.name, True
    try:
        M.open_lock(ask)
    except SystemExit:
        got = False
    check(got == opens and (M.SCOPE.end == M.EXAM_END) == opens, f"lock with {events}, asked for {ask}")
    M.SCOPE.end, M.SCOPE.months = M.DEV_END, M.MONTHS
    os.unlink(tmp.name)
M.LOCK_LOG = real_log
print(f"7. the lock opens only with the right events\n\nall {done} tests passed; development data only")

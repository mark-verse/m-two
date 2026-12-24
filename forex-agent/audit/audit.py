#!/usr/bin/env python3
"""Independent audit backtest (PROTOCOL.md 7.12 and 9.8).

Written only from PROTOCOL.md, AMENDMENT_1.md, AMENDMENT_2.md and INTERPRETATIONS.md. The main
code (fxlab) was not read. "P" = PROTOCOL, "A" = AMENDMENT_1, "B" = AMENDMENT_2,
"I" = INTERPRETATIONS, "Q" = audit/QUESTIONS.md. Raw files and the month check are in months.py. Strategies T, R, F and B on recorded hourly candles.

  python audit.py load                                    data rules, rows kept and dropped
  python audit.py months                                  own month check, rebuild and tick proof; then the
                                                          comparison with the main code's list and hours
  python audit.py months --locked                         the same for June 2022 to December 2026 (needs "opened" in
                                                          LOCK_LOG.jsonl); shows counts only, no prices
  python audit.py exam FILE [--d 0.12 --checked 180]      the locked exam again (needs "result" in LOCK_LOG.jsonl), the
        [--stress FILE] [--big FILE] [--corrected FILE]   figures of 9.4 to 9.7, and 7.12 against the main code's files
  python audit.py exam FILE --pretend 2016-01-01:2019-12-31    the same code on development dates, as a test
  python audit.py selfcheck                               loader, bars, indicators, order timing (no profit)
  python audit.py settings T                              numbered list of settings
  python audit.py run T 5 2015-01-01 2022-05-31 normal    one setting (normal or stress)
  python audit.py joined T                                own yearly table, joined run, stress re-run
  python audit.py joined T --table 2015:5,2016:3          joined run with a given table (missing year = no trades)
  python audit.py compare FILE T                          compare FILE with the joined run
  python audit.py compare FILE T stress                   ... with the joined run at stress costs
  python audit.py compare FILE T 5 2015-01-01 2022-05-31 normal     ... with one setting's run
  python audit.py clocks T                                wrong-clock test (gate 5) on the joined run
  python audit.py clocks T --trades FILE                  the same test on the trades of a given CSV
Options: --ledger A|B   --drop NZDUSD,...   --table year:setting,...

Settings are numbered from 1 here and from 0 in the main code, in the same order.
run, joined, compare and clocks refuse to work until the file audit/GO exists.
"""
import argparse
import itertools
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from numba import njit

import months as M
from months import DATA, HERE, MONTHS, PAIRS

LABEL = "TESTED ON RECORDED HOURLY PRICES. NOT YET CHECKED ON TICKS."

SCALE = {p: (1000 if p == "USDJPY" else 100000) for p in PAIRS}
PIP = {p: (0.01 if p == "USDJPY" else 0.0001) for p in PAIRS}
USD_BASE = {p: p.startswith("USD") for p in PAIRS}

FIRST_HOUR = pd.Timestamp("2012-01-01 00:00", tz="UTC")
YEARS = list(range(2015, 2023))
EPS = 1e-9

# Settled by I 19 and I 21. Both must stay True; they exist only to trace the cause of a difference.
MARK_AT_OPEN = True        # I 19: at an hour's open, value open trades at that hour's open quote
STRESS_TRAIL_SPREAD = True  # I 21: under stress, a sell's trail uses the widened spread

YESNO = {True: "yes", False: "no"}
REASONS = ["stop", "rule", "trail", "daily limit", "total stop", "end"]
STOP, RULE, TRAIL, DAILY, TOTAL, END = range(6)

COSTS = {  # P 4: market slip, stop slip, quiet stop slip (pips), commission per lot per side, swap cut %, widening
    "normal": (0.2, 0.5, 3.0, 3.50, 0.8, 0.0),
    "stress": (0.4, 1.0, 6.0, 5.25, 1.5, 0.25),
}


# ---------------------------------------------------------------- settings (P 6)
def settings(strategy):
    if strategy == "T":
        return [dict(N=n, stop=s, exit=e) for n in (20, 55, 120, 240) for s in (1.5, 2.0) for e in ("trail", "time")]
    if strategy == "R":
        return [dict(tf=tf, k=k, adx=a, stop=s) for tf in ("D1", "H4") for k in (2.0, 2.5)
                for a in (False, True) for s in (1.0, 1.5)]
    if strategy == "F":
        return [dict(k=k, stop=s, exit=e) for k in (1.5, 2.0) for s in (0.35, 0.5) for e in ("07:00 London", "22:00 server")]
    if strategy == "B":
        return [dict(k=k, stop=s, last=h) for k in (1.0, 1.5, 2.0) for s in (0.5, 0.75) for h in (14, 16)]
    raise SystemExit("strategy must be T, R, F or B")


TRAIL_M = {20: 10, 55: 13, 120: 30, 240: 60}
M_LIST = [10, 13, 30, 60]


# ---------------------------------------------------------------- loader (P 1, A 5)
class Clock:
    """One row per UTC hour from 2012-01-01 00:00 to the last hour allowed (A 5.1)."""

    def __init__(self):
        utc = pd.date_range(FIRST_HOUR, pd.Timestamp(M.SCOPE.end), freq="h", inclusive="left")
        self.utc = utc
        self.n = len(utc)
        server = utc.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
        self.server = server
        self.hour = server.hour.to_numpy().astype(np.int64)
        self.day = server.normalize().to_numpy().astype("datetime64[D]").astype(np.int64)   # days since 1970
        self.dow = server.dayofweek.to_numpy()
        self.year = server.year.to_numpy()
        self.weekday = self.dow < 5
        self.quiet = (self.hour >= 22) | (self.hour < 2)                                      # A 3.4
        london = utc.tz_convert("Europe/London").tz_localize(None)
        self.lon_hour = london.hour.to_numpy()
        self.lon_day = london.normalize().to_numpy().astype("datetime64[D]").astype(np.int64)
        self.t0 = int(FIRST_HOUR.timestamp())

    @staticmethod
    def index_day(date):
        return int(np.datetime64(date, "D").astype(np.int64))

    def index_of(self, date, last=False):
        d = self.index_day(date)
        if last:
            return int(np.searchsorted(self.day, d, side="right")) - 1
        return int(np.searchsorted(self.day, d, side="left"))


class Pair:
    pass


def load_pair(pair, clock):
    """Apply P 1.5 and I 5 by the hour. Returns integer prices on the clock and a count of every drop.

    A faulty month (B 3) comes whole from its one-minute files (B 5), every other month from the hourly files."""
    n = clock.n
    exam = M.SCOPE.end > M.DEV_END
    table, locked = M.month_check(pair), M.locked_check(pair) if exam else []
    unsettled = [f"month {r['month']}: {r['status']}" for r in table + locked
                 if r["status"] not in (M.CLEAN, M.FAULTY, M.BUILT)]
    faulty = [r["month"] for r in table + locked if r["status"] == M.FAULTY]
    minutes = faulty + [r["month"] for r in locked if r["status"] == M.BUILT]      # A 7.2: December 2026
    need, from_ticks = [], []
    px = {s: np.zeros((4, n), np.int64) for s in ("BID", "ASK")}     # o, h, l, c
    seen = {s: np.zeros(n, bool) for s in ("BID", "ASK")}
    vol = {s: np.zeros(n, bool) for s in ("BID", "ASK")}
    missing_files, bad_stamp, after_end = [], 0, 0
    for month in M.SCOPE.months:
        base = int(pd.Timestamp(f"{month[:4]}-{month[4:]}-01", tz="UTC").timestamp())
        if month in minutes:
            built, lack, ticks_used = M.rebuild(pair, month)
            need += lack
            from_ticks += ticks_used
        for side in ("BID", "ASK"):
            state, a = (M.HAVE, built[side]) if month in minutes else M.hourly(pair, month, side)
            if a is None:
                missing_files.append(f"{month} {side} hourly: {state}")
                continue
            a = a[a["v"] >= 0]
            t = a["t"].astype(np.int64)
            pos = (base + t - clock.t0) // 3600
            ok = (t % 3600 == 0) & (pos >= 0)
            bad_stamp += int((~ok).sum())
            late = pos >= n                                          # A 5.1, 7.1: cut everything after the last hour allowed
            after_end += int((ok & late).sum())
            ok &= ~late
            pos = pos[ok]
            if seen[side][pos].any() or len(np.unique(pos)) != len(pos):
                raise SystemExit(f"{pair} {month} {side}: the same hour appears twice")
            seen[side][pos] = True
            vol[side][pos] = a["v"][ok] > 0
            for k, f in enumerate("ohlc"):
                px[side][k, pos] = a[f][ok].astype(np.int64)
    both = seen["BID"] & seen["ASK"]
    real = both & vol["BID"] & vol["ASK"]
    bad = np.zeros(n, bool)
    for s in ("BID", "ASK"):
        o, h, l, c = px[s]
        bad |= (h < o) | (h < c) | (l > o) | (l > c) | (np.minimum(np.minimum(o, c), np.minimum(l, h)) <= 0)
    impossible = real & bad
    crossed = real & ~bad & (px["ASK"][0] < px["BID"][0])
    good = real & ~bad & ~crossed
    weekend = good & ~clock.weekday                                  # I 1: no such server day (Q1)
    keep = good & clock.weekday

    P = Pair()
    P.name, P.real = pair, keep
    P.table, P.locked, P.faulty, P.from_ticks = table, locked, faulty, from_ticks
    P.need = need
    P.not_here = missing_files + unsettled + need                    # anything here: no strategy run
    P.bid, P.ask = px["BID"], px["ASK"]
    wd = clock.weekday
    P.counts = dict(
        files_missing=len(missing_files) + len(need), months_rebuilt=len(faulty), hours_read=int((seen["BID"] | seen["ASK"]).sum()),
        bad_stamp=bad_stamp, after_end=after_end,
        one_side_only=int((seen["BID"] ^ seen["ASK"]).sum()),
        filler_weekend=int((both & ~(vol["BID"] & vol["ASK"]) & ~wd).sum()),
        filler_weekday=int((both & ~(vol["BID"] & vol["ASK"]) & wd).sum()),
        filler_one_side=int((both & (vol["BID"] ^ vol["ASK"])).sum()),
        impossible=int(impossible.sum()), crossed=int(crossed.sum()),
        real_on_server_weekend=int(weekend.sum()), kept=int(keep.sum()))
    n_real = max(int(real.sum()), 1)
    P.bad_share = (int(impossible.sum()) + int(crossed.sum())) / n_real  # A 5.5 ceiling 0.1%
    P.weekend_hours = np.flatnonzero(weekend)
    return P


# ---------------------------------------------------------------- bars and indicators (P 1.10, P 2)
class Bars:
    pass


def make_bars(P, clock, hours):
    """Bars from real BID hours. x = clock index of the hour that starts when the bar closes."""
    idx = np.flatnonzero(P.real)
    start = idx - clock.hour[idx] % hours                 # no clock change ever falls inside a server weekday
    first = np.r_[True, start[1:] != start[:-1]] if len(idx) else np.zeros(0, bool)
    at = np.flatnonzero(first)
    o, h, l, c = P.bid
    b = Bars()
    b.n = len(at)
    b.start = start[at]
    b.x = b.start + hours
    b.first_hour = idx[at]
    b.o = o[idx[at]]
    b.h = np.maximum.reduceat(h[idx], at) if b.n else np.zeros(0, np.int64)
    b.l = np.minimum.reduceat(l[idx], at) if b.n else np.zeros(0, np.int64)
    b.c = c[idx[np.r_[at[1:], len(idx)] - 1]] if b.n else np.zeros(0, np.int64)
    b.of_hour = np.full(clock.n, -1, np.int64)            # bar number of each real hour
    b.of_hour[idx] = np.cumsum(first) - 1
    b.day = clock.day[b.start]
    return b


def true_range(b):
    tr = np.full(b.n, np.nan)                             # the first bar has no previous close: no true range (Q12)
    if b.n > 1:
        pc = b.c[:-1]
        tr[1:] = np.maximum(b.h[1:], pc) - np.minimum(b.l[1:], pc)
    return tr


def atr(b, n):
    return pd.Series(true_range(b)).rolling(n).mean().to_numpy()


def sma_sd(b, n):
    """Exact integer sums, so 'at or beyond SMA' is not decided by rounding noise."""
    c = b.c.astype(np.int64)
    s1 = np.full(b.n, np.nan)
    s2 = np.full(b.n, np.nan)
    if b.n >= n:
        k1, k2 = np.r_[0, np.cumsum(c)], np.r_[0, np.cumsum(c * c)]
        s1[n - 1:] = k1[n:] - k1[:-n]
        s2[n - 1:] = n * (k2[n:] - k2[:-n]) - (k1[n:] - k1[:-n]) ** 2     # n^2 x variance, exact
    return s1 / n, np.sqrt(s2) / n, s1


def adx(b, n=14):
    """P 2: Wilder smoothing of true range, both movements and DX; first value = simple average of n."""
    out = np.full(b.n, np.nan)
    if b.n < 2 * n + 1:
        return out
    tr = true_range(b)
    up, dn = np.zeros(b.n), np.zeros(b.n)
    dh, dl = np.diff(b.h), -np.diff(b.l)
    up[1:] = np.where((dh > dl) & (dh > 0), dh, 0)
    dn[1:] = np.where((dl > dh) & (dl > 0), dl, 0)
    a, u, d = tr[1:n + 1].mean(), up[1:n + 1].mean(), dn[1:n + 1].mean()
    dx = np.full(b.n, np.nan)
    for i in range(n, b.n):
        if i > n:
            a += (tr[i] - a) / n
            u += (up[i] - u) / n
            d += (dn[i] - d) / n
        # +DI = 100u/a and -DI = 100d/a, so the true range cancels in DX unless it is zero
        dx[i] = 100.0 * abs(u - d) / (u + d) if (a > 0 and u + d > 0) else 0.0
    v = dx[n:2 * n].mean()
    out[2 * n - 1] = v
    for i in range(2 * n, b.n):
        v += (dx[i] - v) / n
        out[i] = v
    return out


def day_returns(b):
    r = np.full(b.n, np.nan)
    r[1:] = b.c[1:] / b.c[:-1] - 1.0
    return r


def mean_sd_before(r, n=50):
    """Mean and SD of the n daily returns BEFORE each bar (its own return excluded, P 2)."""
    s = pd.Series(r).shift(1).rolling(n)
    return s.mean().to_numpy(), s.std(ddof=0).to_numpy()


class Data:
    pass


def load_all(drop=()):
    """D.pairs = the pairs that stay (B 5.3 to 5.7), D.all = every pair, D.out = {pair: why it is out}."""
    D = Data()
    D.clock = Clock()
    D.all = [load_pair(p, D.clock) for p in PAIRS]
    D.limit = M.pairs_by_limit({P.name: P.table for P in D.all})
    D.out = {p: "--drop" for p in drop}
    for P in D.all:
        prepare_pair(D, P)
        check_pair(D, P)
        if not D.limit[P.name]:
            D.out.setdefault(P.name, f"more than {M.MAX_FAULTY} faulty months")
        elif P.fails:
            D.out.setdefault(P.name, "; ".join(P.fails))
    D.pairs = [P for P in D.all if P.name not in D.out]
    D.names = [P.name for P in D.pairs]
    return D


def prepare_pair(D, P):
    P.h4, P.d1 = make_bars(P, D.clock, 4), make_bars(P, D.clock, 24)
    q = D.clock.quiet
    P.next_real = next_true(P.real)
    P.next_awake = next_true(P.real & ~q)              # real hour outside the quiet window
    P.last_real = np.maximum.accumulate(np.where(P.real, np.arange(D.clock.n), -1))
    P.ind = {}


def final_ticks(D, P, hours):
    """The hours the program really uses against raw ticks, all eight prices. [(hour, True, False or a state)]"""
    out = []
    for u in hours:
        i, rows = int((u.timestamp() - D.clock.t0) // 3600), {}
        for s, px in (("BID", P.bid), ("ASK", P.ask)):
            r = M.blank(1)[0]
            r["o"], r["h"], r["l"], r["c"], r["v"] = *px[:, i], 1
            rows[s] = r if P.real[i] else None
        waiting = not P.real[i] and any(x.startswith(f"{u:%Y-%m-%d}") for x in P.need)
        out.append((u, "minutes not here yet" if waiting else M.ticks_match(P.name, u, rows)))
    return out


def check_pair(D, P):
    """Tick proof (B 5.5), tick check on the final data (B 4) and pair check (B 5.7). Sets P.fails and P.wait."""
    C = D.clock
    P.proof = final_ticks(D, P, [M.proof_hour(m) for m in P.faulty])
    P.final58 = final_ticks(D, P, [u for y in range(2012, 2023) for u in M.tick_check_hours(y)])
    P.fails, P.wait = [], list(P.not_here)
    for name, res in (("tick proof", P.proof), ("tick check on the final data", P.final58)):
        P.wait += [f"{name} {u:%Y-%m-%d %H}h UTC: {ok}" for u, ok in res if ok not in (True, False)]
        bad = [u for u, ok in res if ok is False]
        # an hour whose minutes are still on the way is not a failure yet
        if not P.not_here and len(bad) >= 2:
            P.fails.append(f"{name}: {len(bad)} hours fail")
    date = C.server
    open_day = C.weekday & ~((date.month == 12) & (date.day == 25)) & ~((date.month == 1) & (date.day == 1))
    want = int(open_day.sum())
    P.lost = 1 - int((P.real & open_day).sum()) / want
    P.lost4 = 1 - int(open_day[P.h4.first_hour].sum()) / (want / 4)
    if not P.not_here and max(P.lost, P.lost4) > 0.01:
        P.fails.append(f"pair check: {max(P.lost, P.lost4):.2%} missing")
    if P.locked:                                                     # B 8.4: no pair is dropped now, the judge decides
        since = open_day & (C.day >= C.index_day("2022-06-01"))
        P.locked_lost = 1 - int((P.real & since).sum()) / int(since.sum())
        P.locked_proof = [ok for u, ok in P.proof if u > M.DEV_END]
        P.fails, P.judge = [], []
        if not P.wait:
            if P.locked_proof.count(False) >= 2:
                P.judge.append(f"{P.name}: tick proof fails in {P.locked_proof.count(False)} locked months")
            if P.locked_lost > 0.01:
                P.judge.append(f"{P.name}: {P.locked_lost:.2%} of the locked hours are missing")


def data_gate(D):
    """No strategy run while a file is missing or a check is open (B 6.4)."""
    stop = [f"{P.name}: {x}" for P in D.all if P.name not in D.out for x in P.wait]
    if stop:
        raise SystemExit(f"data not finished, nothing run. {len(stop)} open points, first: {stop[0]}")
    judge = [x for P in D.all if P.locked for x in P.judge]
    if judge:
        raise SystemExit(f"BACK TO JUDGE, no exam (B 8.4): {judge}")
    if len(D.pairs) < 4 or "EURUSD" not in D.names:
        raise SystemExit(f"BACK TO JUDGE: only {D.names} stay. Out: {D.out}")
    if any(P.bad_share > 0.001 for P in D.pairs):
        raise SystemExit("BACK TO JUDGE: crossed or impossible hours over 0.1% (A 5.5)")


def next_true(mask):
    """For each hour, the first hour at or after it where mask is true (n if none). One spare slot at the end."""
    n = len(mask)
    out = np.full(n + 200, n, np.int64)
    pos = np.where(mask, np.arange(n), n)
    out[:n] = np.minimum.accumulate(pos[::-1])[::-1]
    return out


def ind(P, key, fn):
    if key not in P.ind:
        P.ind[key] = fn()
    return P.ind[key]


# ---------------------------------------------------------------- order timing (P 3, A 3.2 to 3.5)
def entry_hour(D, P, target):
    """A 3.3: the target hour, else the next one, else cancel (-1)."""
    for j in (target, target + 1):
        if 0 <= j < D.clock.n and P.real[j]:
            return j
    return -1


def bar_entry(D, P, x):
    """Entry hour for a bar closing at x (A 3.2), waiting for 02:00 of the next trading day if quiet (A 3.4)."""
    if x >= D.clock.n:
        return -1
    if D.clock.quiet[x]:
        k = np.searchsorted(P.d1.start, x)                 # first trading day starting at or after x
        if k == P.d1.n:
            return -1
        x = P.d1.start[k] + 2
    return entry_hour(D, P, int(x))


def rule_exit(D, P, x, waits):
    """A 3.3: exits take the first real hour, however late. T and R also wait out the quiet window."""
    j = (P.next_awake if waits else P.next_real)[min(int(x), D.clock.n)]
    return int(j) if j < D.clock.n else -1


def make_signals(D, strategy, setting):
    """Rows: entry hour, pair, direction, stop distance (price), exit hour or -1, trail index or -1, reset hour, signal hour."""
    rows = []
    C = D.clock
    for p, P in enumerate(D.pairs):
        sc = float(SCALE[P.name])
        if strategy == "T":
            b, N = P.h4, setting["N"]
            hh = pd.Series(b.h).rolling(N).max().shift(1).to_numpy()       # previous N bars, signal bar excluded
            ll = pd.Series(b.l).rolling(N).min().shift(1).to_numpy()
            a = ind(P, "atr20h4", lambda: atr(b, 20))
            up, dn = b.c > hh, b.c < ll
            known = ~np.isnan(hh)
            for t in range(1, b.n):
                if not (known[t] and known[t - 1]) or np.isnan(a[t]):
                    continue
                d = 1 if (up[t] and not up[t - 1]) else -1 if (dn[t] and not dn[t - 1]) else 0
                if d == 0:
                    continue
                e = bar_entry(D, P, b.x[t])
                if e < 0:
                    continue
                if setting["exit"] == "time":              # the entry bar is bar 1, so bar 12 is 11 later
                    last = b.of_hour[e] + 11
                    ex, m = (rule_exit(D, P, b.x[last], True) if last < b.n else -1), -1
                else:
                    ex, m = -1, M_LIST.index(TRAIL_M[N])
                rows.append((e, p, d, setting["stop"] * a[t] / sc, ex, m, NO_WAIT, b.x[t]))
        elif strategy == "R":
            b = P.d1 if setting["tf"] == "D1" else P.h4
            keep = 10 if setting["tf"] == "D1" else 18
            sma, sd, sum20 = ind(P, "sma" + setting["tf"], lambda: sma_sd(b, 20))
            a = ind(P, "atr14" + setting["tf"], lambda: atr(b, 14))
            x14 = ind(P, "adx" + setting["tf"], lambda: adx(b, 14))
            above, below = 20 * b.c >= sum20, 20 * b.c <= sum20             # at or beyond SMA(20), exact
            last_above = last_index(above)
            last_below = last_index(below)
            low, high = b.c < sma - setting["k"] * sd, b.c > sma + setting["k"] * sd
            for t in range(b.n):
                if not (low[t] or high[t]) or np.isnan(a[t]):
                    continue
                if setting["adx"] and not x14[t] < 25:
                    continue
                d = 1 if low[t] else -1
                e = bar_entry(D, P, b.x[t])
                if e < 0:
                    continue
                done = above if d == 1 else below
                ex, first = -1, b.of_hour[e]
                for j in range(first, min(first + keep, b.n)):              # I 10: the entry bar counts
                    if done[j] or j == first + keep - 1:
                        ex = rule_exit(D, P, b.x[j], True)
                        break
                r = (last_above if d == 1 else last_below)[t]
                rows.append((e, p, d, setting["stop"] * a[t] / sc, ex, -1, b.x[r] if r >= 0 else -1, b.x[t]))
        elif strategy == "F":
            b = P.d1
            r = ind(P, "ret", lambda: day_returns(b))
            mean, sd = ind(P, "ret50", lambda: mean_sd_before(r))
            a = ind(P, "atr20d1", lambda: atr(b, 20))
            for t in range(b.n - 1):
                if np.isnan(mean[t]) or np.isnan(a[t]):
                    continue
                d = -1 if r[t] > mean[t] + setting["k"] * sd[t] else 1 if r[t] < mean[t] - setting["k"] * sd[t] else 0
                if d == 0:
                    continue
                day0 = int(b.start[t + 1])                                  # next trading day, 00:00 server
                e = entry_hour(D, P, day0 + 3)
                if e < 0:
                    continue
                if setting["exit"] == "22:00 server":
                    out = day0 + 22
                else:
                    out = london_index(C, b.day[t + 1], 7, day0)
                rows.append((e, p, d, setting["stop"] * a[t] / sc, rule_exit(D, P, out, False), -1, NO_WAIT, b.x[t]))
        elif strategy == "B":
            b = P.d1
            r = ind(P, "ret", lambda: day_returns(b))
            mean, sd = ind(P, "ret50", lambda: mean_sd_before(r))
            a = ind(P, "atr20d1", lambda: atr(b, 20))
            for t in range(1, b.n):                                         # t = the day being traded
                if np.isnan(mean[t]) or np.isnan(a[t - 1]):
                    continue
                day0 = int(b.start[t])
                hi, lo = mean[t] + setting["k"] * sd[t], mean[t] - setting["k"] * sd[t]
                x0, x1 = london_index(C, b.day[t], 7, day0), london_index(C, b.day[t], setting["last"], day0)
                for x in range(x0, x1 + 1):                                 # both ends included
                    if x >= C.n or not P.real[x - 1]:
                        continue                                            # no candle ended here, so no close
                    move = P.bid[3, x - 1] / b.o[t] - 1.0
                    d = 1 if move > hi else -1 if move < lo else 0
                    if d == 0:
                        continue
                    e = entry_hour(D, P, x)
                    if e >= 0:
                        rows.append((e, p, d, setting["stop"] * a[t - 1] / sc,
                                     rule_exit(D, P, day0 + 22, False), -1, NO_WAIT, x))
                    break                                                   # only the first qualifying close (I 12)
    rows.sort(key=lambda z: (z[0], z[1]))
    s = np.array(rows, dtype=np.float64).reshape(-1, 8)
    return s


NO_WAIT = -2


def last_index(flag):
    """Index of the latest true bar at or before each bar, -1 if none."""
    pos = np.where(flag, np.arange(len(flag)), -1)
    return np.maximum.accumulate(pos) if len(flag) else pos


def london_index(C, day, hour, day0):
    """Clock index of a London wall-clock hour on that calendar date."""
    for j in range(day0, min(day0 + 24, C.n)):
        if C.lon_hour[j] == hour and C.lon_day[j] == day:
            return j
    return C.n


# ---------------------------------------------------------------- the account (P 3.9, P 5, A 3.6 to 3.8)
@njit
def to_usd(usd_base, mid):
    return 1.0 / mid if usd_base else 1.0


@njit
def simulate(i0, i1, bo, bl, bc, ao, ah, ac, real, day, quiet, h4_done, LL, HH, usd_base, pip,
             rate_diff, day0, night_weight, sig, start_equity, use_820,
             slip_m, slip_s, slip_q, comm, cut, widen, mark_open, stress_trail, worse):
    """sig columns: see make_signals. Lots are held as whole numbers of 0.01 lot (1,000 units).
    worse = pips taken off the exit price of every trade (A 6.4)."""
    npair, n = bo.shape
    ns = len(sig)
    # open trade per pair
    isopen = np.zeros(npair, np.bool_)
    tdir = np.zeros(npair, np.int64)
    units = np.zeros(npair)
    pin = np.zeros(npair)
    stop = np.zeros(npair)
    due = np.full(npair, -1, np.int64)
    trail = np.full(npair, -1, np.int64)
    bars_seen = np.zeros(npair, np.int64)
    pend = np.full(npair, -1, np.int64)
    rec = np.full(npair, -1, np.int64)
    fresh = np.zeros(npair, np.bool_)
    last_fill = np.full((npair, 2), -1, np.int64)
    lb, la = np.zeros(npair), np.zeros(npair)          # last real bid and ask (hour close)
    last_hour = np.full(npair, -1, np.int64)
    for p in range(npair):                             # last real price before the run, for completeness
        for j in range(i0 - 1, -1, -1):
            if real[p, j]:
                w = widen * (ao[p, j] - bo[p, j])
                lb[p], la[p], last_hour[p] = bc[p, j] - w, ac[p, j] + w, j
                break
    # records: pair, dir, entry hour, exit hour, price in, price out, 0.01 lots, first stop, net, reason, planned risk,
    # swap, equity just before the entry
    trades = np.zeros((ns, 13))
    nt = 0
    refused = np.zeros(8, np.int64)   # found a price, blocked, waiting, pair or slot, spread, too big, notional, room
    bal = start_equity                # closed profit, plus swap and full commission of open trades (I 6)
    peak = start_equity
    dd_usd, dd_pct = 0.0, 0.0
    hit820, ending = False, False
    blocked = False
    cur_day = -1
    day_start = start_equity
    eq_hour = np.full(n, start_equity)
    dd_hour = np.zeros(n)
    nt_hour = np.zeros(n, np.int64)
    s = 0
    while s < ns and sig[s, 0] < i0:
        s += 1
    eq_close = start_equity
    stopped_at = i1
    cand = np.zeros(npair * 2, np.int64)
    ratio = np.zeros(npair * 2)

    for i in range(i0, i1 + 1):
        anyreal = False
        for p in range(npair):
            if real[p, i]:
                anyreal = True
        if not anyreal:
            eq_hour[i], dd_hour[i], nt_hour[i] = eq_close, dd_usd, nt
            continue

        # (1) first real hour of a server day: swap for every night passed, then day-start equity
        if day[i] != cur_day:
            if cur_day >= 0:
                for d in range(cur_day, day[i]):
                    wt = night_weight[d - day0]
                    if wt == 0:
                        continue
                    for p in range(npair):
                        if isopen[p]:
                            notional = units[p] if usd_base[p] else units[p] * 0.5 * (lb[p] + la[p])
                            amount = notional * (tdir[p] * rate_diff[p, d - day0] - cut) / 100.0 / 360.0 * wt
                            bal += amount
                            trades[rec[p], 11] += amount
            cur_day = day[i]
            blocked = False
            day_start = bal
            for p in range(npair):
                if isopen[p]:
                    if mark_open and real[p, i]:
                        w = widen * (ao[p, i] - bo[p, i])
                        px = bo[p, i] - w if tdir[p] > 0 else ao[p, i] + w
                        mid = 0.5 * (bo[p, i] + ao[p, i])
                    else:
                        px = lb[p] if tdir[p] > 0 else la[p]
                        mid = 0.5 * (lb[p] + la[p])
                    day_start += tdir[p] * (px - pin[p]) * units[p] * to_usd(usd_base[p], mid)

        # (2) exits due, at the open. (3) trailing stops, at the open.
        for p in range(npair):
            fresh[p] = False
            if not (isopen[p] and real[p, i]):
                continue
            w = widen * (ao[p, i] - bo[p, i])
            bid, ask = bo[p, i] - w, ao[p, i] + w
            mid = 0.5 * (bo[p, i] + ao[p, i])
            why = -1
            if pend[p] >= 0:
                why = pend[p]
            elif due[p] >= 0 and i >= due[p]:
                why = RULE
            elif trail[p] >= 0 and not quiet[i] and h4_done[p, i] > bars_seen[p]:
                bars_seen[p] = h4_done[p, i]
                k = h4_done[p, i] - 1
                if tdir[p] > 0:
                    new = LL[trail[p], p, k]
                    if new > stop[p] + EPS:
                        stop[p] = new
                        if bid <= new + EPS:
                            why = TRAIL
                else:
                    new = HH[trail[p], p, k] + ((ask - bid) if stress_trail else (ao[p, i] - bo[p, i]))
                    if new < stop[p] - EPS:
                        stop[p] = new
                        if ask >= new - EPS:
                            why = TRAIL
            if why >= 0:
                px = bid - (slip_m + worse) * pip[p] if tdir[p] > 0 else ask + (slip_m + worse) * pip[p]
                gain = tdir[p] * (px - pin[p]) * units[p] * to_usd(usd_base[p], mid)
                bal += gain
                r = rec[p]
                trades[r, 3], trades[r, 5], trades[r, 9] = i, px, why
                trades[r, 8] += gain + trades[r, 11]
                isopen[p] = False

        # (4) entries
        nc = 0
        while s < ns and sig[s, 0] <= i:
            if sig[s, 0] == i:
                p = int(sig[s, 1])
                cand[nc] = s
                ratio[nc] = (ao[p, i] - bo[p, i]) / sig[s, 3]
                nc += 1
            s += 1
        for a in range(nc):                                    # lowest spread / stop distance first (P 3.10)
            best = a
            for b in range(a + 1, nc):
                if ratio[b] < ratio[best] - 1e-12 or (abs(ratio[b] - ratio[best]) <= 1e-12
                                                      and sig[cand[b], 1] < sig[cand[best], 1]):
                    best = b
            cand[a], cand[best] = cand[best], cand[a]
            ratio[a], ratio[best] = ratio[best], ratio[a]
            z = cand[a]
            p, d, dist = int(sig[z, 1]), int(sig[z, 2]), sig[z, 3]
            refused[0] += 1
            if blocked or ending:
                refused[1] += 1
                continue
            side = 0 if d > 0 else 1
            if sig[z, 6] != NO_WAIT and last_fill[p, side] >= 0 and not (sig[z, 6] > last_fill[p, side]):
                refused[2] += 1                                # R waits for a close at or beyond SMA(20)
                continue
            nopen, clash = 0, isopen[p]
            usd_long = (d > 0) == usd_base[p]
            for q in range(npair):
                if isopen[q]:
                    nopen += 1
                    if ((tdir[q] > 0) == usd_base[q]) == usd_long:
                        clash = True
            if clash or nopen >= 2:
                refused[3] += 1
                continue
            spread = ao[p, i] - bo[p, i]
            if spread > 0.10 * dist + 1e-12:                   # recorded prices, also under stress (P 3.8, P 4)
                refused[4] += 1
                continue
            mid = 0.5 * (ao[p, i] + bo[p, i])
            conv = to_usd(usd_base[p], mid)
            equity, at_stops, notional = bal, bal, 0.0
            for q in range(npair):
                if isopen[q]:
                    if real[q, i] and (mark_open or fresh[q]):
                        w = widen * (ao[q, i] - bo[q, i])
                        px = bo[q, i] - w if tdir[q] > 0 else ao[q, i] + w
                        qmid = 0.5 * (bo[q, i] + ao[q, i])
                    else:
                        px = lb[q] if tdir[q] > 0 else la[q]
                        qmid = 0.5 * (lb[q] + la[q])
                    c2 = to_usd(usd_base[q], qmid)
                    equity += tdir[q] * (px - pin[q]) * units[q] * c2
                    at_stops += tdir[q] * (stop[q] - pin[q]) * units[q] * c2
                    notional += units[q] if usd_base[q] else units[q] * qmid
            risk1 = dist * 1000.0 * conv + 0.02 * comm         # planned risk of 0.01 lot (P 5.3)
            lots = np.floor(0.005 * equity / risk1 + EPS)
            if lots < 1:
                refused[5] += 1
                continue
            worth1 = 1000.0 if usd_base[p] else 1000.0 * mid
            lots = min(lots, np.floor((3.0 * equity - notional) / worth1 + EPS))
            if lots < 1:
                refused[6] += 1
                continue
            after = at_stops - lots * risk1                    # P 5.5
            if after < 0.98 * day_start - EPS or (use_820 and after < 820.0 - EPS):
                refused[7] += 1
                continue
            w = widen * spread
            px = ao[p, i] + w + slip_m * pip[p] if d > 0 else bo[p, i] - w - slip_m * pip[p]
            isopen[p], fresh[p] = True, True
            tdir[p], units[p], pin[p] = d, lots * 1000.0, px
            stop[p] = px - d * dist
            due[p], trail[p], pend[p] = int(sig[z, 4]), int(sig[z, 5]), -1
            bars_seen[p] = h4_done[p, i]
            last_fill[p, side] = i
            fee = 0.02 * comm * lots
            bal -= fee
            rec[p] = nt
            trades[nt, 0], trades[nt, 1], trades[nt, 2], trades[nt, 3] = p, d, i, -1
            trades[nt, 4], trades[nt, 6], trades[nt, 7] = px, lots, stop[p]
            trades[nt, 8], trades[nt, 10], trades[nt, 12] = -fee, lots * risk1, equity
            nt += 1

        # (5) stops hit inside the hour, the entry hour included
        for p in range(npair):
            if not (isopen[p] and real[p, i]):
                continue
            w = widen * (ao[p, i] - bo[p, i])
            slip = ((slip_q if quiet[i] else slip_s) + worse) * pip[p]
            if tdir[p] > 0:
                if not bl[p, i] - w <= stop[p] + EPS:
                    continue
                px = min(stop[p], bo[p, i] - w) - slip
            else:
                if not ah[p, i] + w >= stop[p] - EPS:
                    continue
                px = max(stop[p], ao[p, i] + w) + slip
            gain = tdir[p] * (px - pin[p]) * units[p] * to_usd(usd_base[p], 0.5 * (bo[p, i] + ao[p, i]))
            bal += gain
            r = rec[p]
            trades[r, 3], trades[r, 5], trades[r, 9] = i, px, STOP
            trades[r, 8] += gain + trades[r, 11]
            isopen[p] = False

        # (6) value the account: worst inside the hour, then at the close
        worst, eq_close, nopen = bal, bal, 0
        for p in range(npair):
            if real[p, i]:
                w = widen * (ao[p, i] - bo[p, i])
                lb[p], la[p], last_hour[p] = bc[p, i] - w, ac[p, i] + w, i
            if isopen[p]:
                nopen += 1
                conv = to_usd(usd_base[p], 0.5 * (lb[p] + la[p]))
                px = lb[p] if tdir[p] > 0 else la[p]
                bad = px
                if real[p, i]:
                    bad = bl[p, i] - w if tdir[p] > 0 else ah[p, i] + w
                eq_close += tdir[p] * (px - pin[p]) * units[p] * conv
                worst += tdir[p] * (bad - pin[p]) * units[p] * conv
        fall = peak - worst                                    # peak = highest EARLIER hourly close (A 3.8)
        if fall > dd_usd:
            dd_usd = fall
        if fall / peak > dd_pct:
            dd_pct = fall / peak
        if eq_close > peak:
            peak = eq_close
        if worst <= 0.98 * day_start + EPS:
            blocked = True
            for p in range(npair):
                if isopen[p] and pend[p] < 0:
                    pend[p] = DAILY
        if use_820 and worst <= 820.0 + EPS:
            hit820, ending = True, True
            for p in range(npair):
                if isopen[p]:
                    pend[p] = TOTAL
        eq_hour[i], dd_hour[i], nt_hour[i] = eq_close, dd_usd, nt
        if ending and nopen == 0:
            stopped_at = i
            break

    # P 7.1: close what is still open at the last real price, with costs
    for p in range(npair):
        if isopen[p]:
            px = lb[p] - (slip_m + worse) * pip[p] if tdir[p] > 0 else la[p] + (slip_m + worse) * pip[p]
            gain = tdir[p] * (px - pin[p]) * units[p] * to_usd(usd_base[p], 0.5 * (lb[p] + la[p]))
            bal += gain
            r = rec[p]
            trades[r, 3], trades[r, 5], trades[r, 9] = last_hour[p], px, END
            trades[r, 8] += gain + trades[r, 11]
    for i in range(stopped_at + 1, n):
        eq_hour[i], dd_hour[i], nt_hour[i] = eq_close, dd_usd, nt
    return trades[:nt], bal, dd_usd, dd_pct, hit820, stopped_at, eq_hour, dd_hour, nt_hour, refused


def prepare(D):
    """Arrays shared by all runs."""
    C, np_ = D.clock, len(D.pairs)
    A = Data()

    def grid(side, k):
        return np.array([getattr(P, side)[k] / float(SCALE[P.name]) for P in D.pairs])

    A.bo, A.bl, A.bc = grid("bid", 0), grid("bid", 2), grid("bid", 3)
    A.ao, A.ah, A.ac = grid("ask", 0), grid("ask", 1), grid("ask", 3)
    A.real = np.array([P.real for P in D.pairs])
    A.h4_done = np.array([np.searchsorted(P.h4.x, np.arange(C.n), side="right") for P in D.pairs])
    m = max(P.h4.n for P in D.pairs)
    A.LL = np.full((len(M_LIST), np_, m), np.nan)
    A.HH = np.full((len(M_LIST), np_, m), np.nan)
    for j, M in enumerate(M_LIST):
        for p, P in enumerate(D.pairs):
            sc = float(SCALE[P.name])
            A.LL[j, p, :P.h4.n] = pd.Series(P.h4.l).rolling(M).min().to_numpy() / sc
            A.HH[j, p, :P.h4.n] = pd.Series(P.h4.h).rolling(M).max().to_numpy() / sc
    A.usd_base = np.array([USD_BASE[P.name] for P in D.pairs])
    A.pip = np.array([PIP[P.name] for P in D.pairs])
    rates = load_rates()
    days = np.arange(C.day[0], C.day[-1] + 1)
    A.day0 = int(days[0])
    r = rates.reindex(days)
    if r.isna().any().any():
        raise SystemExit("policy_rates.csv has a missing day or value")
    A.rate_diff = np.array([(r[P.name[:3]] - r[P.name[3:]]).to_numpy() for P in D.pairs])
    dow = (days + 3) % 7                                       # 1970-01-01 was a Thursday; 0 = Monday
    A.weight = np.where(dow >= 5, 0, np.where(dow == 2, 3, 1)).astype(np.int64)
    return A


def load_rates():
    """Recorded policy rates, % a year. EUR = ECB deposit rate (P 4). Rows after the last date allowed are not kept."""
    t = pd.read_csv(os.path.join(DATA, "policy_rates.csv"))
    t = t[t["TIME_PERIOD"] <= f"{M.SCOPE.end:%Y-%m-%d}"]
    t.index = t["TIME_PERIOD"].to_numpy().astype("datetime64[D]").astype(np.int64)
    return t[["AUD", "CAD", "GBP", "JPY", "NZD", "USD", "EUR"]].astype(float)


class Run:
    pass


def run_signals(D, A, sig, start, end, cost="normal", ledger="B", worse=0.0):
    C = D.clock
    i0, i1 = C.index_of(start), min(C.index_of(end, last=True), C.n - 1)
    slip_m, slip_s, slip_q, comm, cut, widen = COSTS[cost]
    R = Run()
    R.start_equity = 1000.0 if ledger == "B" else 100000.0
    out = simulate(i0, i1, A.bo, A.bl, A.bc, A.ao, A.ah, A.ac, A.real, C.day, C.quiet, A.h4_done, A.LL, A.HH,
                   A.usd_base, A.pip, A.rate_diff, A.day0, A.weight, sig, R.start_equity, ledger == "B",
                   slip_m, slip_s, slip_q, comm, cut, widen, MARK_AT_OPEN, STRESS_TRAIL_SPREAD, worse)
    t, R.final, R.dd, R.dd_pct, R.hit820, R.stopped, R.eq, R.dd_hour, R.nt_hour, R.refused = out
    fmt = "%Y-%m-%d %H:%M"
    names = np.array(D.names)
    R.trades = pd.DataFrame({
        "symbol": names[t[:, 0].astype(int)], "dir": t[:, 1].astype(int),
        "entry_utc": C.utc[t[:, 2].astype(int)].strftime(fmt), "exit_utc": C.utc[t[:, 3].astype(int)].strftime(fmt),
        "entry_px": t[:, 4], "exit_px": t[:, 5], "lots": np.round(t[:, 6] / 100, 2), "first_stop": t[:, 7],
        "net_usd": t[:, 8], "reason": np.array(REASONS)[t[:, 9].astype(int)],
        "planned_risk": t[:, 10], "swap_usd": t[:, 11], "equity_before": t[:, 12]})
    R.entry_day = C.day[t[:, 2].astype(int)]
    if abs(R.start_equity + R.trades["net_usd"].sum() - R.final) > 0.01:
        raise SystemExit("internal error: trades do not add up to the final equity")
    return R


def bets(R):
    """P 7.4: same server day and same dollar direction = one bet."""
    t = R.trades
    if not len(t):
        return 0
    usd = np.array([USD_BASE[s] for s in t["symbol"]])
    return len(set(zip(R.entry_day, (t["dir"].to_numpy() > 0) == usd)))


def score(profit, dd):
    return profit / max(dd, 10.0)                              # P 7.2


def show(title, R):
    found, big = R.refused[0], R.refused[5]
    print(f"{title}\n  trades {len(R.trades)}, bets {bets(R)}, final equity ${R.final:,.2f}, "
          f"worst drawdown ${R.dd:,.2f} ({R.dd_pct:.2%}), score {score(R.final - R.start_equity, R.dd):.3f}, "
          f"$820 hit: {'yes' if R.hit820 else 'no'}")
    names = ["found a price", "daily or total limit", "R waiting", "pair or dollar slot", "spread", "too big", "notional", "room"]
    print("  signals: " + ", ".join(f"{a} {b}" for a, b in zip(names, R.refused)) +
          (f"; too big share {big / found:.1%}" if found else ""))


def save(R, name):
    path = os.path.join(HERE, name)
    R.trades.to_csv(path, index=False, float_format="%.8f")
    print(f"  saved {path}")


# ---------------------------------------------------------------- walk-forward (P 7.3, I 24 to 26)
def yearly_table(D, A, strategy):
    C = D.clock
    all_set = settings(strategy)
    sigs = [make_signals(D, strategy, s) for s in all_set]
    runs = [run_signals(D, A, s, "2012-01-01", "2022-05-31") for s in sigs]
    table, rows = {}, []
    for y in YEARS:
        i = C.index_of(f"{y}-01-01") - 1                       # last hour of the year before
        best, best_score = None, 0.0
        for k, R in enumerate(runs):
            sc = score(R.eq[i] - 1000.0, R.dd_hour[i])
            dead = R.hit820 and R.stopped <= i
            enough = R.nt_hour[i] >= 20 * (y - 2012)           # I 26: whole years on 1 January
            ok = sc > 0 and enough and not dead
            rows.append((y, k + 1, sc, int(R.nt_hour[i]), dead, ok))
            if ok and sc > best_score:                         # I 25: a tie keeps the first in the list
                best, best_score = k + 1, sc
        table[y] = best
    best, best_score = None, 0.0                               # P 7.9: final setting, all data to 2022-05-31
    for k, R in enumerate(runs):
        sc = score(R.final - 1000.0, R.dd)                     # I 28: the forced close is in equity, not in drawdown
        ok = sc > 0 and len(R.trades) >= 20 * (10 + 5 / 12) and not R.hit820
        rows.append(("final", k + 1, sc, len(R.trades), R.hit820, ok))
        if ok and sc > best_score:
            best, best_score = k + 1, sc
    table["final"] = best
    return table, sigs, runs, pd.DataFrame(rows, columns=["year", "setting", "score", "trades", "hit_820", "eligible"])


def joined_signals(D, sigs, table):
    """Each year's orders come from that year's setting, by the server date of entry (I 24)."""
    parts = [np.zeros((0, 8))]
    for y, k in table.items():
        if k and y != "final":
            s = sigs[k - 1]
            parts.append(s[D.clock.year[s[:, 0].astype(int)] == y])
    s = np.concatenate(parts)
    return s[np.lexsort((s[:, 1], s[:, 0]))]


def parse_table(text):
    out = {y: None for y in YEARS}
    for part in text.split(","):
        y, k = part.split(":")
        out[int(y)] = None if k.strip().lower() in ("", "none", "0", "-") else int(k)
    return out


def joined(D, A, strategy, table=None, cost="normal", ledger="B"):
    if table is None:
        table, sigs, _, detail = yearly_table(D, A, strategy)
    else:
        sigs, detail = [make_signals(D, strategy, s) for s in settings(strategy)], None
    s = joined_signals(D, sigs, table)
    return table, detail, s, run_signals(D, A, s, "2015-01-01", "2022-05-31", cost, ledger)


# ---------------------------------------------------------------- compare (P 7.12, A 7.4)
def read_theirs(path, need=("symbol", "dir", "open_utc", "close_utc", "px_in", "px_out", "lots", "net")):
    t = pd.read_csv(path)
    need = list(need)
    lack = [c for c in need if c not in t.columns]
    if lack:
        raise SystemExit(f"{path} lacks columns {lack}")

    def stamp(c):
        v = t[c]
        if pd.api.types.is_numeric_dtype(v):
            v = pd.to_datetime(v, unit="ms" if v.max() > 1e11 else "s", utc=True)
        else:
            v = pd.to_datetime(v, utc=True)
        return v.dt.floor("h").dt.strftime("%Y-%m-%d %H:%M")

    d = t["dir"]
    if not pd.api.types.is_numeric_dtype(d):
        d = d.astype(str).str.lower().map({"buy": 1, "long": 1, "1": 1, "sell": -1, "short": -1, "-1": -1})
    out = t[need].copy()
    out["dir"], out["open_utc"], out["close_utc"] = d.astype(int), stamp("open_utc"), stamp("close_utc")
    return out


def compare(theirs, R):
    mine = R.trades.rename(columns={"entry_utc": "open_utc"})
    key = ["symbol", "dir", "open_utc"]
    for name, t in (("main", theirs), ("audit", mine)):
        if t.duplicated(key).any():
            print(f"  warning: {name} file has duplicate trades (same pair, direction and entry hour)")
    m = theirs.merge(mine, on=key, how="outer", indicator=True)
    both = m[m["_merge"] == "both"]
    n = max(len(theirs), len(mine), 1)
    same_exit = both["close_utc"] == both["exit_utc"]
    eq_main, eq_mine = R.start_equity + theirs["net"].sum(), R.final
    share, share_exit = len(both) / n, same_exit.sum() / n
    print(f"trades: main {len(theirs)}, audit {len(mine)}")
    print(f"match on pair, direction, entry hour:            {share:.2%}")
    print(f"match on pair, direction, entry and exit hour:   {share_exit:.2%}")
    if len(both):
        pips = both["symbol"].map(PIP)
        gap = np.maximum((both["px_in"] - both["entry_px"]).abs(), (both["px_out"] - both["exit_px"]).abs().where(same_exit, 0))
        w = (gap / pips).idxmax()
        print(f"largest price difference (exits compared only when in the same hour): {gap[w]:.6f} = "
              f"{(gap / pips)[w]:.4f} pips, {both.loc[w, 'symbol']} {both.loc[w, 'open_utc']}")
        print(f"trades with different lots: {(np.abs(both['lots_x'] - both['lots_y']) > 1e-6).sum()}; "
              f"largest difference in net: ${(both['net'] - both['net_usd']).abs().max():.4f}")
    print(f"final equity: main ${eq_main:,.2f}, audit ${eq_mine:,.2f}, difference ${abs(eq_main - eq_mine):,.2f}")
    if not len(theirs) and not len(mine):
        print("no trades in either program: equal, and nothing to match")
        return True
    ok = share >= 0.99 and abs(eq_main - eq_mine) <= 5.0
    print(f"PROTOCOL 7.12 (at least 99% on pair, direction, entry hour; equity within $5): {'PASS' if ok else 'FAIL'}")
    odd = m[(m["_merge"] != "both") | (m["close_utc"] != m["exit_utc"])].sort_values("open_utc")
    if len(odd):
        print("first differences:")
        cols = ["symbol", "dir", "open_utc", "close_utc", "exit_utc", "px_in", "entry_px", "px_out", "exit_px", "reason", "_merge"]
        print(odd[cols].head(20).to_string(index=False))
    return ok


# ---------------------------------------------------------------- wrong-clock test (P 7.6, A 3.9, I 17)
def shifts(strategy):
    return np.arange(61, 261) if strategy == "T" else np.arange(11, 211)


CONTEST = ("2015-01-01", "2022-05-31")


def moved(D, P, entry, exit_, s, window=CONTEST):
    """Hours of a copy: both ends s of this pair's trading days later, at the same server clock hours.
    A copy pushed past the window's end goes on from its first trading day.
    Returns entry hour, exit hour, and the number of the D1 bar of the entry day."""
    d1 = P.d1
    first = int(np.searchsorted(d1.day, D.clock.index_day(window[0])))
    stop = int(np.searchsorted(d1.day, D.clock.index_day(window[1]), side="right"))     # first bar after the window
    ke = np.searchsorted(d1.start, entry, side="right") - 1
    length = np.searchsorted(d1.start, exit_, side="right") - 1 - ke
    k = ke + s
    if s:
        past = k >= stop                                       # pushed past the end: go on from the first day
        straddles = ~past & (k + length >= stop)               # begins before the end, finishes after it
        k = np.where(past, first + k - stop, np.where(straddles, first, k))
    if len(k) and (ke.min() < first or (k + length).max() >= stop):
        raise SystemExit(f"{P.name}: a trade lies outside {window[0]} to {window[1]}")
    return d1.start[k] + D.clock.hour[entry], d1.start[k + length] + D.clock.hour[exit_], k


def mid_at(P, hour, at_close):
    """Mid at the open (or close) of an hour. If the hour is missing: the last real mid before it."""
    j = P.last_real[hour]
    if (j < 0).any():
        raise SystemExit(f"{P.name}: no real price before a moved trade")
    closing = at_close | (j != hour)
    return np.where(closing, P.bid[3, j] + P.ask[3, j], P.bid[0, j] + P.ask[0, j]) / (2.0 * SCALE[P.name])


def clock_value(D, t, s, window=CONTEST):
    """Sum over all trades of direction x (exit mid - entry mid) / ATR(20, D1), each moved by s trading days."""
    total = 0.0
    for P in D.pairs:
        q = t[t["symbol"] == P.name]
        if not len(q):
            continue
        a = ind(P, "atr20d1", lambda: atr(P.d1, 20)) / SCALE[P.name]
        e, x, k = moved(D, P, q["e"].to_numpy(), q["x"].to_numpy(), s, window)
        by_stop = q["by_stop"].to_numpy()
        move = mid_at(P, x, by_stop) - mid_at(P, e, np.zeros(len(q), bool))
        total += float((q["dir"].to_numpy() * move / a[k - 1]).sum())      # last completed day before the entry day
    return total


def clock_trades(D, t, entry, exit_):
    """Common form for both sources. Reason 1 or 'stop' = ended by a stop; everything else ended at an hour's open."""
    unknown = set(t["symbol"]) - set(D.names)
    if unknown:
        raise SystemExit(f"trades in pairs that are not loaded: {unknown}")

    def hours(c):
        sec = (pd.to_datetime(t[c], utc=True) - FIRST_HOUR) // pd.Timedelta(hours=1)
        return sec.to_numpy().astype(np.int64)

    out = pd.DataFrame({"symbol": t["symbol"], "dir": t["dir"].astype(int), "e": hours(entry), "x": hours(exit_)})
    if len(out) and (out["e"].min() < 0 or out["x"].max() >= D.clock.n or (out["x"] < out["e"]).any()):
        raise SystemExit("trade times outside the data, or an exit before its entry")
    out["by_stop"] = t["reason"].astype(str).str.strip().str.lower().isin(["1", "1.0", "stop"])
    lost = sum(int((~P.real[out.loc[out["symbol"] == P.name, c]]).sum()) for P in D.pairs for c in ("e", "x"))
    if lost:
        print(f"  warning: {lost} entry or exit hours of these trades have no real candle in the audit data")
    return out


def cmd_clocks(D, strategy, t, name):
    g = clock_value(D, t, 0)
    sh = shifts(strategy)
    copies = np.array([clock_value(D, t, int(s)) for s in sh])
    beaten = int((g > copies).sum())                           # strictly greater
    path = os.path.join(HERE, name)
    pd.DataFrame({"shift": np.r_[0, sh], "value": np.r_[g, copies]}).to_csv(path, index=False, float_format="%.10f")
    print(f"{strategy}: {len(t)} trades, {int(t['by_stop'].sum())} ended by a stop")
    print(f"  G = {g:.6f}; beats {beaten} of {len(copies)} wrong-clock copies "
          f"(round 1 needs 190: {'PASS' if beaten >= 190 else 'FAIL'})")
    print(f"  saved {path} (shift 0 = the real clock)")


# ---------------------------------------------------------------- the locked exam, repeated (P 9.4 to 9.8, A 6.4)
EXAM = ("2022-06-10", "2026-12-18")
SEED, SHUFFLES = 20261223, 10000                                      # P 9.5


def profit_factor(net):
    net = np.asarray(net, float)
    win, loss = net[net > 0].sum(), -net[net < 0].sum()
    return win / loss if loss else (np.inf if win else np.nan)


def bet_results(R):
    """P 7.4: the R values of trades opened on the same server day in the same dollar direction are added."""
    t = R.trades
    usd = np.array([USD_BASE[s] for s in t["symbol"]], bool)
    return (t["net_usd"] / t["planned_risk"]).groupby([R.entry_day, (t["dir"].to_numpy() > 0) == usd]).sum().to_numpy()


def t_value(x):
    return float(np.mean(x) / np.std(x, ddof=1) * len(x) ** 0.5) if len(x) > 1 and np.std(x, ddof=1) > 0 else np.nan


def shuffled_drawdown(R):
    """P 9.5: each trade's result as a share of the equity just before it, in 10,000 random orders; 95th percentile."""
    r = (R.trades["net_usd"] / R.trades["equity_before"]).to_numpy()
    if not len(r):
        return np.nan
    rng, worst = np.random.default_rng(SEED), np.zeros(SHUFFLES)
    for j in range(SHUFFLES):
        eq = np.r_[1.0, np.cumprod(1.0 + rng.permutation(r))]
        worst[j] = (1.0 - eq / np.maximum.accumulate(eq)).max()
    return float(np.percentile(worst, 95))


def figures(D, R, window):
    """Everything 9.4 to 9.6 asks for that comes from one run."""
    C, t = D.clock, R.trades
    net, total = t["net_usd"], R.final - R.start_equity
    when = R.entry_day.astype("datetime64[D]").astype("datetime64[M]").astype(int)
    half = pd.Series([f"{1970 + m // 12} H{1 + m % 12 // 6}" for m in when], index=t.index, dtype=object)
    f = dict(trades=len(t), bets=bets(R), net=total, profit_factor=profit_factor(net), dd_usd=R.dd, dd_pct=R.dd_pct,
             hit820=bool(R.hit820), t=t_value(bet_results(R)) if len(t) else np.nan, shuffled_dd=shuffled_drawdown(R))
    f["by_pair"] = {p: float(net[t["symbol"] == p].sum()) for p in D.names}
    f["pair_trades"] = {p: int((t["symbol"] == p).sum()) for p in D.names}
    f["best_pair"] = max(f["by_pair"], key=f["by_pair"].get)
    f["pf_without_best_pair"] = profit_factor(net[t["symbol"] != f["best_pair"]])
    f["pf_without_best_5"] = profit_factor(np.sort(net.to_numpy())[:-5])
    f["by_half_year"] = {k: float(v) for k, v in net.groupby(half).sum().items()}
    # equity at the last hour of every trading day (a server weekday on which at least one pair traded)
    i0, i1 = C.index_of(window[0]), min(C.index_of(window[1], last=True), C.n - 1)
    some = np.zeros(C.n, bool)
    for P in D.pairs:
        some |= P.real
    k = np.flatnonzero(some[i0:i1 + 1]) + i0
    last = k[np.r_[C.day[k][1:] != C.day[k][:-1], True]]
    eq = np.r_[R.start_equity, R.eq[last]]
    ret = eq[1:] / eq[:-1] - 1.0
    f["trading_days"], f["net_per_day"] = len(ret), total / len(ret)
    f["mean_day"], f["days_at_1pct"], f["worst_day"] = float(ret.mean()), int((ret >= 0.01).sum()), float(ret.min())
    found, big = int(R.refused[0]), int(R.refused[5])
    f["signals"], f["too_big"], f["too_big_share"] = found, big, big / found if found else 0.0
    f["fragile"] = [w for w, bad in (
        ("one half-year made over half the net profit", total > 0 and max(f["by_half_year"].values()) > 0.5 * total),
        ("profit factor without the best pair is below 1.00", not f["pf_without_best_pair"] >= 1.0),
        ("profit factor without the 5 best trades is below 1.00", not f["pf_without_best_5"] >= 1.0)) if bad]
    return f


def year_view(D, R, year):
    """P 9.7: a slice of the same run, by entry date."""
    t, y = R.trades, R.entry_day.astype("datetime64[D]").astype("datetime64[Y]").astype(int) + 1970
    net, i = t["net_usd"][y == year], D.clock.index_of(f"{year}-01-01") - 1
    start = R.eq[i] if i >= 0 else R.start_equity
    return dict(trades=len(net), net=float(net.sum()), percent=float(net.sum() / start), profit_factor=float(profit_factor(net)))


def frozen_rule():
    """The one rule in the lock log."""
    e = [x for x in M.lock_events() if x.get("event") == "frozen"]
    if len(e) != 1 or len(e[0]["legs"]) != 1 or e[0].get("target_mode") != 0 or sorted(e[0]["pairs"]) != PAIRS:
        raise SystemExit("the lock log does not hold exactly one frozen rule with one strategy, six pairs and no daily target")
    leg = e[0]["legs"][0]
    return leg["strategy"], leg["setting"], settings(leg["strategy"]).index(leg["setting"]) + 1


def cmd_exam(D, A, path, window, d, o):
    """One frozen setting on the window, $1,000, everything before it only warms up the indicators."""
    strategy, setting, k = frozen_rule()
    pretend = window != EXAM
    tag = "pretend" if pretend else "exam"
    print("PRETEND EXAM ON DEVELOPMENT DATES, A CODE TEST. NOT A RESULT." if pretend else "THE LOCKED EXAM, REPEATED BY THE AUDITOR")
    print(LABEL if d is None else f"TESTED ON RECORDED HOURLY PRICES. {o.checked or '?'} TRADES RE-CHECKED ON REAL TICKS "
                                  f"(average correction {d:+.4f} pips).")
    print(f"rule {strategy} setting {k} {setting}, {window[0]} to {window[1]}, six pairs, no daily target\n")
    sig = make_signals(D, strategy, setting)

    def runs(worse):
        return {name: run_signals(D, A, sig, *window, cost, ledger, worse) for name, cost, ledger in
                (("normal", "normal", "B"), ("stress", "stress", "B"), ("big", "normal", "A"), ("big stress", "stress", "A"))}

    plain = runs(0.0)
    judged = runs(d) if d is not None and d > 0 else plain            # A 6.4: only a loss is charged, never a bonus
    contest = joined(D, A, strategy)[3]
    print(f"joined development run: {bets(contest)} bets, final equity ${contest.final:,.2f}")
    out = {}
    for title, S in ([("as run", plain)] if judged is plain else [("as run", plain), (f"exits worsened by {d} pips", judged)]):
        f = figures(D, S["normal"], window)
        g = figures(D, S["big"], window)
        stress = S["stress"].final - 1000.0
        demo = [("profit factor at least 1.20", f["profit_factor"] >= 1.20, f"{f['profit_factor']:.6f}"),
                ("worst drawdown under 20%, $820 never hit", f["dd_pct"] < 0.20 and not f["hit820"],
                 f"{f['dd_pct']:.4%} (${f['dd_usd']:.2f}), $820 hit: {YESNO[f['hit820']]}"),
                ("at least 100 locked bets", f["bets"] >= 100, f"{f['bets']} ({f['trades']} trades)"),
                ("at least 300 bets in total", f["bets"] + bets(contest) >= 300, str(f["bets"] + bets(contest))),
                ("net profit above $0 with stress costs", stress > 0,
                 f"${stress:+.2f}, $820 hit: {YESNO[bool(S['stress'].hit820)]}")]
        more = [("t at least 2.00", f["t"] >= 2.0, f"{f['t']:.4f}"),
                ("at least 200 unseen bets", f["bets"] >= 200, str(f["bets"])),
                ("shuffled worst drawdown, 95th percentile, under 20%", f["shuffled_dd"] < 0.20, f"{f['shuffled_dd']:.4%}")]
        t = clock_trades(D, S["normal"].trades, "entry_utc", "exit_utc")
        beaten = -1
        if len(t):
            G = clock_value(D, t, 0, window)
            beaten = sum(G > clock_value(D, t, int(s), window) for s in shifts(strategy))
        ok4, ok5 = all(x[1] for x in demo), all(x[1] for x in more)
        print(f"\n=== {title} ===\nnet profit ${f['net']:+.2f}, final equity ${1000 + f['net']:,.2f}")
        for head, bars in (("9.4 DEMO-WORTHY", demo), ("9.5 PROVEN", more)):
            print(head)
            for name, ok, value in bars:
                print(f"  {'pass' if ok else 'FAIL'}  {name}: {value}")
        print(f"  -> bars of 9.4 {'met' if ok4 else 'NOT met'}, bars of 9.5 {'met' if ok4 and ok5 else 'NOT met'}"
              + ("" if d is not None else ". PROVISIONAL: the tick re-check of the locked trades is not given (--d), no label counts"))
        print("9.6")
        print(f"  wrong clocks beaten (information only): {beaten} of 200")
        print(f"  average trading day {f['mean_day']:+.4%} (${f['net_per_day']:+.4f}) against the target of 1.0000%; "
              f"{f['days_at_1pct']} of {f['trading_days']} days reached 1%; worst day {f['worst_day']:.2%}")
        print("  by half-year: " + ", ".join(f"{a} {b:+.2f}" for a, b in f["by_half_year"].items()))
        print("  by pair: " + ", ".join(f"{a} {b:+.2f} ({f['pair_trades'][a]})" for a, b in f["by_pair"].items()))
        print(f"  profit factor without the best pair ({f['best_pair']}): {f['pf_without_best_pair']:.4f}, "
              f"without the 5 best trades: {f['pf_without_best_5']:.4f}")
        print(f"  signals {f['signals']}, too big {f['too_big']} ({f['too_big_share']:.1%})"
              + (" POOR FIT FOR $1,000" if f["too_big_share"] > 1 / 3 else ""))
        print("  FRAGILE: " + ("; ".join(f["fragile"]) if f["fragile"] else "no"))
        print("  settings tried: 56 planned, 52 run, and 2 daily-behaviour options (contest round 1)")
        print(f"$100,000 account: net ${g['net']:+,.2f}, profit factor {g['profit_factor']:.4f}, worst drawdown {g['dd_pct']:.2%}, "
              f"{g['trades']} trades, stress ${S['big stress'].final - 100000:+,.2f}")
        years = [int(window[1][:4]), int(window[1][:4]) - 1]
        view = {f"{y} {n}": year_view(D, S[r], y) for y in years for n, r in (("$1,000", "normal"), ("$100,000", "big"))}
        print("9.7 (slices of the same run)")
        for a, v in view.items():
            print(f"  {a}: {v['trades']} trades, net ${v['net']:+,.2f} ({v['percent']:+.2%}), profit factor {v['profit_factor']:.4f}")
        out[title] = dict(normal=f, big=g, stress_net=stress, big_stress_net=S["big stress"].final - 100000.0,
                          wrong_clocks_beaten=beaten, total_bets=f["bets"] + bets(contest), years=view,
                          demo_worthy_bars=ok4, proven_bars=ok4 and ok5)
    with open(os.path.join(HERE, f"{tag}_figures.json"), "w") as f:
        json.dump(dict(rule=[strategy, setting], window=window, D=d, runs=out), f, indent=1, default=float)
    print()
    ok = True
    for name, file, S in (("$1,000, normal costs", path, plain["normal"]), ("$1,000, stress costs", o.stress, plain["stress"]),
                          ("$100,000, normal costs", o.big, plain["big"]), ("$1,000, corrected", o.corrected, judged["normal"])):
        if file:
            print(f"--- 7.12 against {file}: {name}")
            ok &= compare(read_theirs(file), S)
    for name, S in list(plain.items()) + ([] if judged is plain else [("corrected " + a, b) for a, b in judged.items()]):
        save(S, f"{tag}_trades_{name.replace(' ', '_')}.csv")
    return ok


# ---------------------------------------------------------------- reports without any profit
def cmd_load(D):
    C = D.clock
    print(f"hours read: {C.utc[0]} to {C.utc[-1]} UTC (nothing later is used)")
    print(pd.DataFrame({P.name: P.counts for P in D.all}).to_string())
    print("\nPair checks (A 5.5, A 5.7). Expected: server weekdays without 25 December and 1 January.")
    for P in D.all:
        if P.not_here:
            print(f"  {P.name}: checks wait, {len(P.not_here)} things not settled. First: {P.not_here[0]}")
            continue
        print(f"  {P.name}: hours missing {P.lost:.3%}, H4 bars missing {P.lost4:.3%}, crossed or impossible {P.bad_share:.4%}"
              f" -> {'DROP PAIR' if max(P.lost, P.lost4) > 0.01 else 'ok'}"
              f"{' / BACK TO JUDGE (over 0.1%)' if P.bad_share > 0.001 else ''}")




def cmd_months(D):
    """B 6.3: the auditor's own list. Compares it with the main code only for pairs whose own list is finished."""
    T = pd.DataFrame([r for P in D.all for r in P.table])
    T["rebuilt"] = [YESNO[r.status == M.FAULTY and bool(D.limit[r.pair])] for r in T.itertuples()]
    path = os.path.join(HERE, "months.csv")
    T.to_csv(path, index=False)
    print("OWN MONTH CHECK (one-minute files against the hourly file; faulty = 1 wrong hour or more)\n")
    print(T[T["status"] == M.FAULTY][["pair", "month", "date", "side", "hours_compared", "wrong_hours", "disk_files",
                                      "disk_hours", "disk_wrong", "tick_failed", "rebuilt"]].to_string(index=False))
    odd = T[(T["hours_compared"] != T["both_have"]) & (T["both_have"] < 20)]
    if len(odd):
        print("\nMonths where the reading of 'can be compared' (QUESTIONS 11) matters:\n", odd.to_string(index=False))
    print()
    for P in D.all:
        t = T[T["pair"] == P.name]
        count = {k: int(v) for k, v in t["status"].value_counts().items()}
        print(f"{P.name}: {count}. {'STAYS: ' + D.limit[P.name] if P.name not in D.out else 'OUT: ' + D.out[P.name]}")
        for what, res in (("tick proof of rebuilt months", P.proof), ("tick check 5.8 on the final hours", P.final58)):
            n = {k: sum(1 for _, ok in res if ok is k) for k in (True, False)}
            print(f"    {what}: {n[True]} pass, {n[False]} fail, {len(res) - n[True] - n[False]} not here yet, of {len(res)}")
        if P.from_ticks:
            print(f"    day-sides built from ticks (B 5.6): {P.from_ticks}")
        if P.wait:
            print(f"    NOT FINISHED, {len(P.wait)} open points. First three: {P.wait[:3]}")
    n, m = sum(len(P.faulty) for P in D.pairs), len(MONTHS) * len(D.pairs)
    print(f"\n{n} of {m} pair-months were rebuilt from recorded one-minute prices, because the source's hourly file was wrong."
          + (" (NOT FINAL)" if any(P.wait for P in D.pairs) else ""))
    print(f"own list saved: {path}\n")
    same = []                                                         # True, False, or None = cannot be compared yet
    for P in D.all:
        if any(r["status"] not in (M.CLEAN, M.FAULTY) for r in P.table):
            print(f"{P.name}: my list is not finished, so the main code's list stays closed")
            same.append(None)
        else:
            same.append(compare_list(P, T[T["pair"] == P.name], os.path.join(DATA, "month_check.json")))
        if P.name in D.out:
            continue
        if P.wait:
            print(f"{P.name}: my final hours are not finished, so the main code's hours stay closed")
            same.append(None)
        else:
            same.append(compare_hours(D, P, os.path.join(DATA, "h1", f"{P.name}.parquet")))
    print("\n" + ("DIFFERENCES FOUND" if False in same else "COMPARISON NOT COMPLETE" if None in same
                  else "ALL COMPARISONS EQUAL"))


def cmd_months_locked(D, hours_dir):
    """B 8.2 to 8.5. Shows only pair, month, hours compared, wrong hours, faulty yes or no, and how far the work is."""
    rows = []
    for P in D.all:
        for r in P.locked:
            done = r["status"] in (M.CLEAN, M.FAULTY, M.BUILT)
            rows.append(dict(pair=P.name, month=r["month"], date=r["date"], side=r["side"], hours_compared=r["hours_compared"],
                             wrong_hours=r["wrong_hours"], all_hours_compared=r["disk_hours"], all_wrong_hours=r["disk_wrong"],
                             faulty={M.FAULTY: "yes", M.CLEAN: "no", M.BUILT: "no"}.get(r["status"], r["status"]),
                             rebuilt=YESNO[r["status"] in (M.FAULTY, M.BUILT)], done=YESNO[done]))
    T = pd.DataFrame(rows)
    path = os.path.join(HERE, "months_locked.csv")
    T.drop(columns="done").to_csv(path, index=False)
    print("OWN MONTH CHECK OF THE LOCKED MONTHS (June 2022 to December 2026). 'all' = every one-minute file on disk.\n")
    bad = T[T["faulty"] == "yes"]
    print(bad.drop(columns=["done", "rebuilt"]).to_string(index=False) if len(bad) else "no faulty month so far")
    print(f"\nfaulty pair-months: {len(bad)}; not settled yet: {int((T['done'] == 'no').sum())} of {len(T)}")
    for P in D.all:
        t = T[T["pair"] == P.name]
        n = [P.locked_proof.count(True), P.locked_proof.count(False)]
        print(f"{P.name}: {int(((t['done'] == 'yes') & (t['faulty'] == 'no')).sum())} clean or built from minutes, "
              f"{int((t['faulty'] == 'yes').sum())} faulty, {int((t['done'] == 'no').sum())} not here yet; "
              f"tick proof of rebuilt months: {n[0]} pass, {n[1]} fail, {len(P.locked_proof) - sum(n)} not here yet; "
              + (f"NOT FINISHED, {len(P.wait)} open points, first: {P.wait[0]}" if P.wait else
                 f"finished, hours missing {P.locked_lost:.3%}" + (f"; BACK TO JUDGE: {P.judge}" if P.judge else "")))
    print(f"own list saved: {path}\n")
    same = []
    for P in D.all:
        if any(r["status"] not in (M.CLEAN, M.FAULTY, M.BUILT) for r in P.locked):
            print(f"{P.name}: my list is not finished, so the main code's list stays closed")
            same.append(None)
        else:
            t = T[T["pair"] == P.name].copy()
            t["status"] = np.where(t["faulty"] == "yes", M.FAULTY, M.CLEAN)
            same.append(compare_list(P, t, os.path.join(DATA, "month_check_locked.json"), built=M.ALL_MONTHS[-1]
                                     if P.locked[-1]["status"] == M.BUILT else None))
        if P.wait:
            print(f"{P.name}: my final hours are not finished, so the main code's hours stay closed")
            same.append(None)
        else:
            same.append(compare_hours(D, P, os.path.join(hours_dir, f"{P.name}.parquet"), locked=True))
    print("\n" + ("DIFFERENCES FOUND" if False in same else "COMPARISON NOT COMPLETE" if None in same
                  else "ALL COMPARISONS EQUAL"))


def compare_list(P, mine, path, built=None):
    if not os.path.exists(path):
        print(f"{P.name}: data/{os.path.basename(path)} is not here yet")
        return None
    with open(path) as f:
        d = json.load(f)
    if isinstance(d, dict):
        d = next((v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict)), [])
    d = [{k.lower().replace(" ", "_"): v for k, v in r.items()} for r in d]
    theirs = {}
    for r in d:
        if r.get("pair") == P.name:
            k = str(r["month"]).replace("-", "")
            theirs[M.ALL_MONTHS[int(k) - 1] if len(k) < 6 else k[:6]] = r
    if built:                                                         # December 2026 has no month check (B 8.5)
        theirs.pop(built, None)
        mine = mine[mine["month"] != built]
    yes = lambda v: v is True or str(v).lower() in ("yes", "true", "1")
    bad, small = [], 0
    for r in mine.itertuples():
        t = theirs.pop(r.month, None)
        if t is None:
            bad.append(f"{r.month}: not in the main code's list")
            continue
        a = (r.status == M.FAULTY, r.rebuilt == "yes", r.side, r.date)
        b = (yes(t["faulty"]), yes(t["rebuilt"]), str(t["side"]).upper(), str(t["date"])[:10])
        if a != b:
            bad.append(f"{r.month}: mine (faulty, rebuilt, side, date) {a}, main code {b}")
        small += (r.hours_compared, r.wrong_hours) != (t.get("hours_compared"), t.get("wrong_hours"))
    bad += [f"{k}: only in the main code's list" for k in theirs if k in M.SCOPE.months]
    print(f"{P.name}: list {'EQUAL' if not bad else 'DIFFERENT'}, {len(mine)} months, {len(bad)} differ; "
          f"hour counts differ in {small} months")
    for x in bad[:10]:
        print("    " + x)
    return not bad


def compare_hours(D, P, path, locked=False):
    """Final hours against the main code's file: how many, which only one side has, largest price difference."""
    d = pd.read_parquet(path) if os.path.exists(path) else pd.DataFrame({"t": []})
    t = d["t"].to_numpy(np.int64)
    for unit in (10**9, 10**6, 10**3):                               # ns, us or ms since 1970
        if len(t) and t[0] > 10**9 * unit // 2:
            t = t // unit
            break
    pos = (t - D.clock.t0) // 3600
    if not len(t) or (locked and pos.max() < D.clock.index_of("2022-06-10")):
        print(f"{P.name}: the main code's hours of this period are not in {path}")
        return None
    inside = (pos >= 0) & (pos < D.clock.n)
    their = np.zeros(D.clock.n, bool)
    their[pos[inside]] = True
    px = d[["bo", "bh", "bl", "bc", "ao", "ah", "al", "ac"]].to_numpy(float)[inside].T
    points = np.zeros((8, D.clock.n))
    points[:, pos[inside]] = px if np.median(px) > 1000 else px * SCALE[P.name]
    both = P.real & their
    diff = np.abs(np.vstack([P.bid, P.ask])[:, both] - points[:, both]).max(axis=0)
    diff[diff < 0.01] = 0                                             # decimal prices stored as floats
    only_they = their & ~P.real
    r = dict(mine=int(P.real.sum()), theirs=len(t), outside_dates=int((~inside).sum()), twice=len(t) - len(np.unique(t)),
             only_mine=int((P.real & ~their).sum()), only_theirs=int((only_they & D.clock.weekday).sum()),
             only_theirs_server_weekend=int((only_they & ~D.clock.weekday).sum()),
             hours_that_differ=int((diff > 0).sum()), largest_difference_points=round(float(diff.max(initial=0)), 2))
    ok = not (r["outside_dates"] or r["twice"] or r["only_mine"] or r["only_theirs"] or r["hours_that_differ"])
    if locked:                                                        # B 8.2: no prices
        r.pop("largest_difference_points")
    print(f"{P.name}: hours {'EQUAL' if ok else 'DIFFERENT'} {r}")
    if not ok:
        at = np.flatnonzero(both)[diff > 0]
        months = D.clock.utc[np.r_[at, np.flatnonzero(P.real ^ their)]].strftime("%Y%m").value_counts().head(8)
        print(f"    months with most of them: { {k: int(v) for k, v in months.items()} }")
    return ok


def cmd_selfcheck(D):
    """Slow, separate re-computation on recorded prices. Prints counts of checks, never a trade result."""
    C = D.clock
    done, t0 = 0, time.time()

    def check(ok, what):
        nonlocal done
        done += 1
        if not ok:
            raise SystemExit(f"SELFCHECK FAILED: {what}")

    check_months(D, check)

    # clock: New York plus 7 hours, tested against the zone database one hour at a time
    from zoneinfo import ZoneInfo
    ny, lon = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")
    for i in range(0, C.n, 97):
        u = C.utc[i].to_pydatetime()
        s = u.astimezone(ny).replace(tzinfo=None) + pd.Timedelta(hours=7).to_pytimedelta()
        check(s == C.server[i].to_pydatetime() and u.astimezone(lon).hour == C.lon_hour[i], f"clock {u}")
    wd = np.flatnonzero(C.weekday)
    same = C.day[wd[1:]] == C.day[wd[:-1]]
    check(np.all((C.hour[wd[1:]] - C.hour[wd[:-1]])[same] == 1), "a server weekday has a clock change inside it")

    for P in D.pairs:
        if P.real.sum() < 2000:
            print(f"{P.name}: not enough files yet, skipped")
            continue
        real = np.flatnonzero(P.real)
        for b, H in ((P.h4, 4), (P.d1, 24)):
            check(b.of_hour[real].min() == 0 and b.of_hour[real].max() == b.n - 1, "bar numbering")
            for k in range(0, b.n, 53):
                hrs = [i for i in range(b.start[k], min(b.start[k] + H, C.n)) if P.real[i]]
                check(C.hour[b.start[k]] % H == 0 and len({C.day[i] for i in hrs}) == 1, "bar start")
                check(b.o[k] == P.bid[0, hrs[0]] and b.c[k] == P.bid[3, hrs[-1]], "bar open and close")
                check(b.h[k] == max(P.bid[1, i] for i in hrs) and b.l[k] == min(P.bid[2, i] for i in hrs), "bar high and low")
        for b in (P.h4, P.d1):
            for n in (14, 20):
                a = atr(b, n)
                for k in range(n, b.n, 211):
                    tr = [max(b.h[j] - b.l[j], abs(b.h[j] - b.c[j - 1]), abs(b.l[j] - b.c[j - 1])) for j in range(k - n + 1, k + 1)]
                    check(abs(a[k] - sum(tr) / n) < 1e-6, "ATR")
            sma, sd, _ = sma_sd(b, 20)
            for k in range(19, b.n, 211):
                w = [int(v) for v in b.c[k - 19:k + 1]]
                mu = sum(w) / 20
                check(abs(sma[k] - mu) < 1e-6 and abs(sd[k] - (sum((v - mu) ** 2 for v in w) / 20) ** .5) < 1e-5, "SMA or SD")
            check(np.nanmax(np.abs(adx(b) - adx_textbook(b))) < 1e-6, "ADX")
        r = day_returns(P.d1)
        mean, sd = mean_sd_before(r)
        check(np.isnan(mean[50]) and not np.isnan(mean[51]), "50-day window needs 50 earlier returns")
        for k in range(51, P.d1.n, 37):
            w = [P.d1.c[j] / P.d1.c[j - 1] - 1 for j in range(k - 50, k)]
            mu = sum(w) / 50
            check(abs(mean[k] - mu) < 1e-9 and abs(sd[k] - (sum((v - mu) ** 2 for v in w) / 50) ** .5) < 1e-9, "50-day mean or SD")
        print(f"{P.name}: {len(real)} hours, {P.h4.n} H4 bars, {P.d1.n} D1 bars, indicators agree with the slow version")

    # order timing, from the rules
    for strat in "TRFB":
        total = 0
        for k, st in enumerate(settings(strat)):
            sig = make_signals(D, strat, st)
            total += len(sig)
            check(np.all(np.diff(sig[:, 0]) >= 0), "signals sorted")
            for e, p, d, dist, ex, m, reset, x in sig:
                P, e, ex, x = D.pairs[int(p)], int(e), int(ex), int(x)
                check(P.real[e] and not C.quiet[e] and dist > 0 and d in (1, -1), "entry hour is real and awake")
                check(e >= x, "entry is not before the signal")                          # no look-ahead
                if strat in "TR":
                    if C.hour[x] == 0:
                        check(C.hour[e] in (2, 3), "00:00 close is acted on at 02:00 or 03:00")
                        check(not P.real[x:e - C.hour[e]].any(), "next trading day only")
                    else:
                        check(e - x in (0, 1) and (e == x or not P.real[x]), "same hour, or the next if missing")
                if strat == "F":
                    check(C.hour[e] in (3, 4) and not P.real[x:e - C.hour[e]].any(), "F enters at 03:00 next trading day")
                if strat == "B":
                    check(7 <= C.lon_hour[x] <= st["last"] and e - x in (0, 1), "B checks 07:00 to last London close")
                    check(P.real[x - 1], "B needs a candle that just closed")
                if ex >= 0:
                    check(ex > e and P.real[ex], "exit is a real hour after the entry")
                    if strat in "TR":
                        check(not C.quiet[ex], "T and R exits wait out the quiet window")
                    elif strat == "B" or st["exit"] == "22:00 server":
                        check(ex >= e - C.hour[e] + 22 and not P.real[e - C.hour[e] + 22:ex].any(), "22:00 exit")
                    else:
                        check(C.lon_hour[ex] >= 7 or C.day[ex] > C.day[e], "07:00 London exit")
                else:
                    check(m >= 0 or e > np.flatnonzero(P.real)[-1] - 24 * 22, "only trades near the end lack an exit")
            if strat == "T" and st["exit"] == "time":
                for e, p, d, dist, ex, *_ in sig[::7]:
                    P = D.pairs[int(p)]
                    if ex < 0:
                        continue
                    closes, j = 0, int(e)                      # count bar closes hour by hour
                    while closes < 12:
                        j += 1
                        if C.hour[j] % 4 == 0 and P.real[j - 4:j].any():
                            closes += 1
                    while C.quiet[j] or not P.real[j]:
                        j += 1
                    check(j == int(ex), "T time exit after 12 completed bars")
            if strat == "R":
                b = "D1" if st["tf"] == "D1" else "H4"
                for e, p, d, dist, ex, _, reset, x in sig[::5]:
                    P = D.pairs[int(p)]
                    B = P.d1 if b == "D1" else P.h4
                    if ex < 0:
                        continue
                    H = 24 if b == "D1" else 4
                    j, closes = int(e), 0
                    while True:
                        j += 1
                        if C.hour[j] % H == 0 and P.real[j - H:j].any():
                            closes += 1
                            t = np.searchsorted(B.x, j)
                            mu = sum(int(v) for v in B.c[t - 19:t + 1])
                            if (20 * B.c[t] - mu) * d >= 0 or closes == (10 if b == "D1" else 18):
                                break
                    while C.quiet[j] or not P.real[j]:
                        j += 1
                    check(j == int(ex), "R exit bar")
        print(f"{strat}: {len(settings(strat))} settings, {total} order times checked")
    # wrong-clock test: only WHERE the copies land is checked, on F's order hours. No value is computed.
    for P in D.pairs:
        if P.d1.n < 1000:
            continue
        p = D.pairs.index(P)
        days = [int(d) for d in sorted(set(C.day[P.real].tolist()))]
        whole = days
        slot = {(int(C.day[i]), int(C.hour[i])): i for i in range(C.n)}
        for st, window in itertools.product(settings("F")[::3], (CONTEST, ("2016-06-10", "2019-12-20"))):
            days = [d for d in whole if d <= C.index_day(window[1])]
            first = next(i for i, d in enumerate(days) if d >= C.index_day(window[0]))
            sig = make_signals(D, "F", st)
            sig = sig[(sig[:, 1] == p) & (sig[:, 4] >= 0)]
            e, x = sig[:, 0].astype(int), sig[:, 4].astype(int)
            ok = (C.day[e] >= days[first]) & (C.day[x] <= days[-1])
            e, x = e[ok], x[ok]
            for s in (11, 60, 210, 260):
                me, mx, k = moved(D, P, e, x, s, window)
                for j in range(len(e)):
                    a, b = days.index(int(C.day[e[j]])) + s, days.index(int(C.day[x[j]])) + s
                    if a > len(days) - 1:
                        a, b = a - len(days) + first, b - len(days) + first
                    elif b > len(days) - 1:
                        a, b = first, first + b - a
                    check(me[j] == slot[days[a], int(C.hour[e[j]])] and mx[j] == slot[days[b], int(C.hour[x[j]])], "copy hours")
                    check(P.d1.day[k[j]] == days[a], "copy entry day")
        gaps = np.flatnonzero(~P.real & (P.last_real >= 0))[::101]
        full = np.flatnonzero(P.real)[::101]
        sc = 2.0 * SCALE[P.name]
        for i in gaps:
            j = int(i)
            while not P.real[j]:
                j -= 1
            want = (P.bid[3, j] + P.ask[3, j]) / sc
            check(mid_at(P, np.array([i]), np.array([False]))[0] == want == mid_at(P, np.array([i]), np.array([True]))[0], "missing hour")
        check(np.all(mid_at(P, full, np.zeros(len(full), bool)) == (P.bid[0, full] + P.ask[0, full]) / sc), "mid at open")
        check(np.all(mid_at(P, full, np.ones(len(full), bool)) == (P.bid[3, full] + P.ask[3, full]) / sc), "mid at close")
        print(f"{P.name}: hours and mids of the wrong-clock copies agree with the slow version")
    # the account loop with NO orders: compiles, walks every hour, must return the starting money
    A = prepare(D)
    for cost in COSTS:
        for ledger in "AB":
            R = run_signals(D, A, np.zeros((0, 8)), "2012-01-01", "2022-05-31", cost, ledger)
            check(R.final == R.start_equity and len(R.trades) == 0 and R.dd == 0, "empty run")
    print(f"selfcheck passed: {done} checks in {time.time() - t0:.0f} s. No trade was simulated.")


def check_months(D, check):
    """B 3 to 5 the slow way: dates given by the judge, hours from single minutes, rebuilt hours, missing files."""
    import datetime as dt
    for n, day, side in ((1, (2012, 1, 9), "BID"), (125, (2022, 5, 9), "BID"), (126, (2022, 6, 14), "ASK"),
                         (180, (2026, 12, 10), "ASK")):
        check(M.check_day(n) == (dt.date(*day), side), f"check day of month {n}")
    try:
        M.minute_hours("EURUSD", dt.date(2022, 6, 6), "BID")
        check(False, "a date after 2022-05-31 was opened")
    except SystemExit as e:
        check("LOCKED" in str(e), "lock message")
    for P in D.all:
        days = hours = absent = 0
        for month in P.faulty:                                       # every rebuilt month, minute by minute
            base = int(M.month_start(month).timestamp())
            for day in M.month_days(month):
                got = {s: M.minute_hours(P.name, day, s)[0] for s in M.SIDES}
                at = (base + 86400 * (day.day - 1) - D.clock.t0) // 3600
                real = P.real[at:at + 24]
                if day.weekday() == 5:
                    check(not real.any(), f"{P.name} {day}: Saturday hours used")
                    continue
                if any(v == M.NOT_HERE for v in got.values()):
                    absent += 1
                    check(not real.any(), f"{P.name} {day}: hours used without a file")
                    check(all(any(x.startswith(f"{day} {s}") for x in P.need) == (got[s] == M.NOT_HERE) for s in M.SIDES),
                          f"{P.name} {day}: missing file not listed")
                    continue
                if any(v != M.HAVE for v in got.values()):
                    continue
                slow = {s: M.slow_hours(P.name, day, s) for s in M.SIDES}
                days += 1
                for k in range(24):
                    i = at + k
                    if i >= D.clock.n:
                        break
                    b, a = slow["BID"].get(k), slow["ASK"].get(k)
                    use = bool(b and a and a[0] >= b[0] and D.clock.weekday[i])
                    check(use == bool(P.real[i]), f"{P.name} {day} {k}h: real or not")
                    if use:
                        hours += 1
                        check(P.bid[:, i].tolist() == b and P.ask[:, i].tolist() == a, f"{P.name} {day} {k}h: rebuilt prices")
        for r in P.table:                                            # clean months still come from the hourly file
            if r["status"] == M.CLEAN:
                i0 = int(M.month_start(r["month"]).timestamp() - D.clock.t0) // 3600
                for s, px in (("BID", P.bid), ("ASK", P.ask)):
                    h = M.hourly(P.name, r["month"], s)[1][:max(D.clock.n - i0, 0)]
                    use = P.real[i0:i0 + len(h)]
                    check(all((px[k, i0:i0 + len(h)][use] == h[f][use]).all() for k, f in enumerate(M.OHLC)), "clean month")
        print(f"{P.name}: {len(P.faulty)} faulty months, {days} rebuilt days and {hours} hours agree with the slow version, "
              f"{absent} days without a file kept out")


def adx_textbook(b, n=14):
    """Same definition written the long way, with DI values, for selfcheck."""
    out = [np.nan] * b.n
    tr, up, dn, dxs, v = [], [], [], [], None
    s = [0.0, 0.0, 0.0]
    for i in range(1, b.n):
        h, l, ph, pl, pc = int(b.h[i]), int(b.l[i]), int(b.h[i - 1]), int(b.l[i - 1]), int(b.c[i - 1])
        u, d = h - ph, pl - l
        row = [max(h - l, abs(h - pc), abs(l - pc)), u if u > d and u > 0 else 0, d if d > u and d > 0 else 0]
        tr.append(row)
        if len(tr) < n:
            continue
        s = [sum(q[k] for q in tr) / n for k in range(3)] if len(tr) == n else [s[k] + (row[k] - s[k]) / n for k in range(3)]
        pdi, mdi = (100 * s[1] / s[0], 100 * s[2] / s[0]) if s[0] else (0, 0)
        dx = 100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi else 0.0
        dxs.append(dx)
        if len(dxs) == n:
            v = sum(dxs) / n
        elif len(dxs) > n:
            v = v + (dx - v) / n
        if v is not None:
            out[i] = v
    return np.array(out)


# ---------------------------------------------------------------- command line
def start_exam(o):
    if o.drop:
        raise SystemExit("exam: the frozen rule uses six pairs, --drop is not allowed")
    if o.pretend:                                                     # stays inside the development dates
        window = tuple(o.pretend.split(":"))
        if not "2015-01-01" <= window[0] < window[1] <= "2022-05-31":
            raise SystemExit("--pretend must lie between 2015-01-01 and 2022-05-31")
    else:
        M.open_lock("result")                                         # P 9.8: only after the main run has its result
        window = EXAM
    D = load_all()
    data_gate(D)
    ok = cmd_exam(D, prepare(D), o.args[0] if o.args else None, window, o.d, o)
    sys.exit(0 if ok else 1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["load", "months", "selfcheck", "settings", "run", "joined", "compare", "clocks", "exam"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--ledger", choices=["A", "B"], default="B")
    ap.add_argument("--table", help="year:setting pairs, for example 2015:5,2016:3")
    ap.add_argument("--trades", help="clocks: CSV of the main code (symbol, dir, open_utc, close_utc, reason)")
    ap.add_argument("--drop", default="", help="pairs the data checks removed")
    ap.add_argument("--locked", action="store_true", help="months: the locked months, June 2022 to December 2026")
    ap.add_argument("--hours", default=os.path.join(DATA, "h1"), help="months --locked: folder of the main code's hours")
    ap.add_argument("--d", type=float, help="exam: D of the tick re-check in pips (A 6.3); above 0 it worsens every exit")
    ap.add_argument("--checked", type=int, help="exam: number of trades in the tick re-check, for the label")
    ap.add_argument("--stress", help="exam: main code's trades at stress costs")
    ap.add_argument("--big", help="exam: main code's trades on $100,000")
    ap.add_argument("--corrected", help="exam: main code's trades with D charged")
    ap.add_argument("--pretend", help="exam: code test on development dates, for example 2016-01-01:2019-12-31")
    o = ap.parse_args()
    a = o.args
    if o.command == "settings":
        for k, s in enumerate(settings(a[0]), 1):
            print(k, s)
        return
    if o.command == "exam":
        return start_exam(o)
    if o.command in ("run", "joined", "compare", "clocks") and not os.path.exists(os.path.join(HERE, "GO")):
        raise SystemExit("LOCKED: no strategy run until the data checks (amendment 5.5 to 5.9) have passed.\n"
                         "The file audit/GO is created when the coordinator says so.")
    if o.command == "months" and o.locked:
        M.open_lock("opened")
        return cmd_months_locked(load_all(), o.hours)
    D = load_all([p for p in o.drop.upper().split(",") if p])
    if o.command == "load":
        return cmd_load(D)
    if o.command == "months":
        return cmd_months(D)
    if o.command == "selfcheck":
        return cmd_selfcheck(D)
    data_gate(D)
    t0, A = time.time(), prepare(D)
    print(LABEL)
    if o.command == "run":
        strategy, k, start, end, cost = a
        sig = make_signals(D, strategy, settings(strategy)[int(k) - 1])
        R = run_signals(D, A, sig, start, end, cost, o.ledger)
        show(f"{strategy} setting {k} {settings(strategy)[int(k) - 1]}, {start} to {end}, {cost} costs, ledger {o.ledger}", R)
        save(R, f"trades_{strategy}_{k}_{start}_{end}_{cost}_{o.ledger}.csv")
    elif o.command == "joined":
        strategy = a[0]
        table, detail, sig, R = joined(D, A, strategy, parse_table(o.table) if o.table else None, "normal", o.ledger)
        if detail is not None:
            print(detail[detail["eligible"]].to_string(index=False))
        print(f"{strategy} yearly settings (numbered from 1; main code = one less): {table}")
        show(f"{strategy} joined run, normal costs, ledger {o.ledger}", R)
        save(R, f"trades_{strategy}_joined_normal_{o.ledger}.csv")
        S = run_signals(D, A, sig, "2015-01-01", "2022-05-31", "stress", o.ledger)
        show(f"{strategy} joined run, same settings, STRESS costs, ledger {o.ledger}", S)
        save(S, f"trades_{strategy}_joined_stress_{o.ledger}.csv")
    elif o.command == "clocks":
        strategy = a[0]
        settings(strategy)                                     # stops on an unknown strategy
        if o.trades:
            t = read_theirs(o.trades, ("symbol", "dir", "open_utc", "close_utc", "reason"))
            cmd_clocks(D, strategy, clock_trades(D, t, "open_utc", "close_utc"), f"clocks_{strategy}_given_trades.csv")
        else:
            table, _, _, R = joined(D, A, strategy, parse_table(o.table) if o.table else None, "normal", o.ledger)
            print(f"audit's yearly settings: {table}")
            cmd_clocks(D, strategy, clock_trades(D, R.trades, "entry_utc", "exit_utc"), f"clocks_{strategy}_joined_{o.ledger}.csv")
    else:
        path, strategy, rest = a[0], a[1], a[2:]
        if rest and rest[0] in COSTS:                          # compare FILE T stress = joined run with stress costs
            _, _, _, R = joined(D, A, strategy, parse_table(o.table) if o.table else None, rest[0], o.ledger)
        elif rest:
            k, start, end, cost = rest
            R = run_signals(D, A, make_signals(D, strategy, settings(strategy)[int(k) - 1]), start, end, cost, o.ledger)
        else:
            table, _, _, R = joined(D, A, strategy, parse_table(o.table) if o.table else None, "normal", o.ledger)
            print(f"audit's yearly settings: {table}")
        ok = compare(read_theirs(path), R)
        print(f"{time.time() - t0:.0f} s")
        sys.exit(0 if ok else 1)
    print(f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()

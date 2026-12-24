#!/usr/bin/env python3
"""Attack on the round 1 winner B. Development data only, no new setting, no new rule.

  python audit.py joined B ; python audit.py joined B --ledger A      (first: writes the trade files used here)
  python attack_b.py raw        slow, separate re-pricing of all trades from the raw files; the best trades on raw minutes or ticks
  python attack_b.py ahead      look-ahead test: every signal and yearly pick again, with all later prices removed
  python attack_b.py luck       concentration, lot-size effect, chance figures
"""
import datetime as dt
import os
import sys

import numpy as np
import pandas as pd

import audit as A
import months as M

B1 = os.path.join(M.HERE, "trades_B_joined_normal_B.csv")
A1 = os.path.join(M.HERE, "trades_B_joined_normal_A.csv")
OHLC = ("o", "h", "l", "c")


def pf(x):
    x = np.asarray(x)
    return x[x > 0].sum() / -x[x < 0].sum()


def tstat(x):
    x = np.asarray(x)
    return x.mean() / x.std(ddof=1) * len(x) ** 0.5


def load(path):
    t = pd.read_csv(path)
    for c in ("entry_utc", "exit_utc"):
        t[c] = pd.to_datetime(t[c], utc=True)
    return t


# ---------------------------------------------------------------- raw files, one hour at a time
def raw_hour(pair, u, faulty):
    """(bid, ask) rows of one hour straight from the raw file that the rules name. None if not a real hour."""
    out = []
    for side in M.SIDES:
        if f"{u:%Y%m}" in faulty[pair]:
            k = M.slow_hours(pair, u.date(), side).get(u.hour)
            if k is None:
                return None
            out.append(dict(zip(OHLC, k)))
        else:
            r = M.hourly(pair, f"{u:%Y%m}", side)[1][24 * (u.day - 1) + u.hour]
            if r["v"] <= 0:
                return None
            out.append({f: int(r[f]) for f in OHLC})
    return out


def cmd_raw():
    D = A.load_all()
    faulty = {P.name: set(P.faulty) for P in D.all}
    t = load(B1)
    worst, n, usd = 0.0, 0, 0.0
    for r in t.itertuples():
        p, sc, pip = r.symbol, A.SCALE[r.symbol], A.PIP[r.symbol]
        u, d = r.entry_utc.to_pydatetime(), r.dir
        bid, ask = raw_hour(p, u, faulty)
        fill = (ask["o"] if d == 1 else bid["o"]) / sc + d * 0.2 * pip
        server = (u.astimezone(M.NEW_YORK).replace(tzinfo=None) + dt.timedelta(hours=7))
        leave = M.utc_of_server(server.date(), 22)
        out = why = None
        while out is None:
            q = raw_hour(p, u, faulty)
            if q:
                bid, ask = q
                if u >= leave:                                           # 22:00 server: at that hour's open
                    out, why = (bid["o"] if d == 1 else ask["o"]) / sc - d * 0.2 * pip, "rule"
                    break
                side = bid if d == 1 else ask
                hit = side["l"] / sc <= r.first_stop + 1e-9 if d == 1 else side["h"] / sc >= r.first_stop - 1e-9
                if hit:
                    first = side["o"] / sc
                    level = min(first, r.first_stop) if d == 1 else max(first, r.first_stop)
                    if u == r.entry_utc:
                        level = r.first_stop
                    out, why = level - d * 0.5 * pip, "stop"
                    break
            u += dt.timedelta(hours=1)
        units = r.lots * 100000
        gain = d * (out - fill) * units / (out if p.startswith("USD") else 1.0) - 7.0 * r.lots
        n += why == r.reason and pd.Timestamp(u) == r.exit_utc
        worst = max(worst, abs(gain - r.net_usd))
        usd += gain
    print(f"slow re-pricing from raw files: {len(t)} trades, same exit hour and reason in {n}, sum ${usd:.2f} "
          f"(program ${t.net_usd.sum():.2f}), largest difference in one trade ${worst:.4f}")
    print("\nTen best trades. Raw one-minute and tick files of the trade's day that are on disk:")
    for r in t.sort_values("net_usd", ascending=False).head(10).itertuples():
        day = r.entry_utc.date()
        mins = [s for s in M.SIDES if M.minute_hours(r.symbol, day, s)[0] == M.HAVE]
        ticks, u = [], r.entry_utc.to_pydatetime()
        while u <= r.exit_utc.to_pydatetime():
            if M.tick_hour(r.symbol, u)[0] == M.HAVE:
                ticks.append(u)
            u += dt.timedelta(hours=1)
        print(f"  {r.symbol} {'buy ' if r.dir == 1 else 'sell'} {r.entry_utc:%Y-%m-%d %H:%M} to {r.exit_utc:%H:%M} "
              f"{r.entry_px:.5f} -> {r.exit_px:.5f} net ${r.net_usd:.2f}: minutes {mins or 'not on disk'}, "
              f"ticks {[f'{x:%H}h' for x in ticks] or 'not on disk'}")
    # every B trade hour for which a tick file happens to be on disk
    seen = bad = 0
    pr = {P.name: P for P in D.all}
    for r in t.itertuples():
        u = r.entry_utc.to_pydatetime()
        while u <= r.exit_utc.to_pydatetime():
            state, tick = M.tick_hour(r.symbol, u)
            if state == M.HAVE:
                ok = A.final_ticks(D, pr[r.symbol], [u])[0][1]
                seen, bad = seen + 1, bad + (ok is False)
            u += dt.timedelta(hours=1)
    print(f"\nHours inside B's trades that have a tick file on disk: {seen}, of which {bad} differ from the hour used")
    seen = bad = 0
    for r in t.itertuples():
        for s in M.SIDES:
            day = r.entry_utc.date()
            if M.minute_hours(r.symbol, day, s)[0] != M.HAVE:
                continue
            slow, P = M.slow_hours(r.symbol, day, s), pr[r.symbol]
            i = int((r.entry_utc.timestamp() - D.clock.t0) // 3600)
            for j in range(i, i + int((r.exit_utc - r.entry_utc).total_seconds() // 3600) + 1):
                k = int(D.clock.utc[j].hour)
                px = (P.bid if s == "BID" else P.ask)[:, j]
                seen += 1
                bad += k not in slow or max(abs(int(px[q]) - slow[k][q]) for q in range(4)) > 1
    print(f"Hour-sides inside B's trades that have one-minute files on disk: {seen}, of which {bad} differ")

    # A hourly candle that starts late (as on 12 July 2017, 11:00 UTC) shows as a jump from the last close to the open.
    print("\nJump from the last close to the open of the same side, in pips (B enters and leaves at opens):")
    for P in D.pairs:
        i = np.flatnonzero(P.real)
        same = i[1:][(np.diff(i) == 1) & (D.clock.hour[i[1:]] != 0)]
        P.jump = np.zeros(D.clock.n)
        for px in (P.bid, P.ask):
            j = np.abs(px[0, same] - px[3, same - 1]) / 10.0
            P.jump[same] = np.maximum(P.jump[same], j)
        q = P.jump[same]
        print(f"  {P.name}: all {len(q)} hours: 99% are below {np.quantile(q, 0.99):.1f}, {int((q > 3).sum())} are above 3, largest {q.max():.1f}")
    rows = []
    for r in t.itertuples():
        P = pr[r.symbol]
        e, x = (int((u.timestamp() - D.clock.t0) // 3600) for u in (r.entry_utc, r.exit_utc))
        far = P.bid[2, e:max(x, e + 1)].min() if r.dir == 1 else P.ask[1, e:max(x, e + 1)].max()   # worst price before the exit hour
        room = r.dir * (far / A.SCALE[r.symbol] - r.first_stop) / A.PIP[r.symbol] if x > e else 0.0
        rows.append((r.symbol, f"{r.entry_utc:%Y-%m-%d %H:%M}", r.net_usd, P.jump[e],
                     P.jump[x] if r.reason == "rule" else 0.0, room))
    j = pd.DataFrame(rows, columns=["pair", "entry", "net_usd", "entry_jump", "exit_jump", "nearest_to_stop_pips"])
    print("  five best trades:\n" + j.sort_values("net_usd", ascending=False).head(5).round(1).to_string(index=False))
    odd = j[(j.entry_jump > 3) | (j.exit_jump > 3)]
    print(f"  B trades with a jump above 3 pips at entry or exit: {len(odd)}, their net ${odd.net_usd.sum():.2f}")


# ---------------------------------------------------------------- look-ahead
def cmd_ahead():
    """Signals and yearly picks again from data that ends exactly where the decision was made."""
    D = A.load_all()
    t = load(B1)
    table = {2015: 9, 2016: 7, 2017: 7, 2018: 7, 2019: 7, 2020: 9, 2021: 7, 2022: 7}
    names = [P.name for P in D.pairs]
    ok = 0
    for r in t.itertuples():
        P = D.pairs[names.index(r.symbol)]
        e = int((r.entry_utc.timestamp() - D.clock.t0) // 3600)
        cut = e + 1                                                      # hours from e+1 on do not exist
        real, bid, ask = P.real.copy(), P.bid.copy(), P.ask.copy()
        real[cut:] = False
        bid[:, cut:] = 0
        ask[:, cut:] = 0
        bid[1:, e] = bid[0, e]                                           # of the entry hour only the open is known
        ask[1:, e] = ask[0, e]
        Q = A.Pair()
        Q.name, Q.real, Q.bid, Q.ask = P.name, real, bid, ask
        A.prepare_pair(D, Q)
        E = A.Data()
        E.clock, E.pairs, E.names = D.clock, [Q], [P.name]
        year = int(D.clock.year[e])
        s = A.make_signals(E, "B", A.settings("B")[table[year] - 1])
        last = s[-1]
        stop = r.entry_px - r.dir * last[3]
        ok += int(last[0]) == e and int(last[2]) == r.dir and abs(stop - r.first_stop) < 1e-7
    print(f"signal, direction, entry hour and stop distance unchanged without any later price: {ok} of {len(t)} trades")
    C, whole = D.clock, [(P.real, P.bid, P.ask) for P in D.pairs]
    again = {}
    for y in A.YEARS:                                                    # P 7.3 with nothing after 31 December before
        i = C.index_of(f"{y}-01-01")
        for P, (real, bid, ask) in zip(D.pairs, whole):
            P.real, P.bid, P.ask = real.copy(), bid.copy(), ask.copy()
            P.real[i:], P.bid[:, i:], P.ask[:, i:] = False, 0, 0
            A.prepare_pair(D, P)
        acc, best, top = A.prepare(D), None, 0.0
        for k, setting in enumerate(A.settings("B"), 1):
            R = A.run_signals(D, acc, A.make_signals(D, "B", setting), "2012-01-01", f"{y - 1}-12-31")
            sc = A.score(R.final - 1000.0, R.dd)
            if sc > top and len(R.trades) >= 20 * (y - 2012) and not R.hit820:
                best, top = k, sc
        again[y] = best
    print(f"yearly picks from cut data: {again} -> {'same as the joined run' if again == table else 'DIFFERENT'}")


# ---------------------------------------------------------------- luck
def cmd_luck():
    b, a = load(B1), load(A1)
    b["R"], a["R"] = b.net_usd / b.planned_risk, a.net_usd / a.planned_risk
    s = b.sort_values("net_usd", ascending=False).net_usd.to_numpy()
    print(f"$1,000 run: {len(b)} trades, net ${b.net_usd.sum():.2f}, profit factor {pf(b.net_usd):.3f}, "
          f"average R {b.R.mean():+.4f}, t {tstat(b.R):.2f}")
    print("  profit factor without the best n trades:", {k: round(pf(s[k:]), 3) for k in range(1, 7)})
    print("  profit factor without one pair:", {p: round(pf(b[b.symbol != p].net_usd), 3) for p in M.PAIRS})
    days = b.groupby(b.exit_utc.dt.date).net_usd.sum().sort_values(ascending=False)
    print(f"  best 5 trades ${s[:5].sum():.2f} = {s[:5].sum() / b.net_usd.sum():.0%} of net; trading days with trades {len(days)}")
    # the same rule on $100,000: every signal gets its proper size
    key = ["symbol", "entry_utc"]
    a["in_small"] = pd.MultiIndex.from_frame(a[key]).isin(pd.MultiIndex.from_frame(b[key]))
    a["risk_001"] = [abs(x.entry_px - x.first_stop) * 1000 / (x.entry_px if x.symbol.startswith("USD") else 1) for x in a.itertuples()]
    a["pips"] = [x.dir * (x.exit_px - x.entry_px) / A.PIP[x.symbol] for x in a.itertuples()]
    print(f"\n$100,000 run: {len(a)} trades, average R {a.R.mean():+.4f}, t {tstat(a.R):.2f}")
    for flag, g in a.groupby("in_small"):
        print(f"  {'also in' if flag else 'NOT in '} the $1,000 run: {len(g)} trades, average R {g.R.mean():+.4f}, t {tstat(g.R):.2f}, "
              f"profit factor of R {pf(g.R):.3f}")
    # shuffle which of the real $100,000 trades the lot size let through (no price and no trade is invented)
    rng, R, m = np.random.default_rng(20261223), a.R.to_numpy(), int(a.in_small.sum())
    real = R[a.in_small].mean()
    p = np.mean([rng.permutation(R)[:m].mean() >= real for _ in range(10000)])
    print(f"  a random choice of {m} of the {len(R)} trades does as well as the lot-size filter in {p:.1%} of 10,000 shuffles")
    for q in ("USDJPY", None):
        g = a[a.symbol == q] if q else a[a.symbol != "USDJPY"]
        h = b[b.symbol == q] if q else b[b.symbol != "USDJPY"]
        print(f"  {q or 'the other five pairs'}: $100,000 run t {tstat(g.R):.2f} ({len(g)}), $1,000 run t {tstat(h.R):.2f} ({len(h)})")
    from math import erf, sqrt
    one = 0.5 * (1 - erf(tstat(b.R) / sqrt(2)))
    print(f"  chance that a strategy without any edge after costs reaches B's t: {one:.1%}; that at least one of three does: "
          f"{1 - (1 - one) ** 3:.0%} (normal curve, taken as independent)")
    print(f"  trades of the $1,000 run that are not in the $100,000 run: "
          f"{int((~pd.MultiIndex.from_frame(b[key]).isin(pd.MultiIndex.from_frame(a[key]))).sum())}")
    print("  by dollars at risk with 0.01 lot (the lot-size filter cuts near $5):")
    bins = pd.cut(a.risk_001, [0, 3, 4, 5, 6, 7, 8, 10, 100])
    print(a.groupby(bins, observed=True).R.agg(["size", "mean", "sum"]).round(3).to_string())
    for name, col in (("average R by pair", "symbol"), ("average R by year", a.entry_utc.dt.year)):
        g = a.groupby(col).R.agg(["size", "mean", "sum"]).round(3)
        print(f"  {name}:\n{g.to_string()}")


if __name__ == "__main__":
    {"raw": cmd_raw, "ahead": cmd_ahead, "luck": cmd_luck}[sys.argv[1]]()

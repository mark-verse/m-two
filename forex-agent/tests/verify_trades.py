"""Checks every simulated trade against the recorded candles, without using engine or strategy code.

  python -m tests.verify_trades 3        # first three settings of every strategy, or `all`
  python -m tests.verify_trades 3 hours  # the same on hourly candles (without the clock strategy)
Checks: entry and exit price come from that minute's recorded bid/ask plus the frozen slippage; the stop was not touched before
the exit and was touched if the exit says so (a trailing stop is rebuilt here from the raw minutes); money adds up; risk is at
most 0.5%; never more than two trades, one per pair, one per dollar direction; entries and exits stay out of the quiet window.
Profits are not printed: this is a test of the code, not of the strategies.
"""
import collections, sys
import numpy as np, pandas as pd
from fxlab import contest as C, market as K

M = {20: 10, 55: 13, 120: 30, 240: 60}


def h4(m, p):
    """H4 lows and highs straight from the minutes, by plain pandas grouping."""
    d = pd.DataFrame({"g": np.arange(len(m.t)) // 240, "l": m.px[p, 2], "h": m.px[p, 1]}).dropna().groupby("g").agg({"l": "min", "h": "max"}); return d


def act(close, res=1):                                             # minute at which a bar close is acted on
    a, b = (90, 1350) if res == 1 else (120, 1320); i = close + (res == 1); q = i % 1440; return i if a <= q < b else (i // 1440 + (q >= b)) * 1440 + a


def verify(m, t, name, g, c=K.BASE):
    bad = []; pipv = [K.pip(p) for p in m.pairs]; trail = name == "T" and g["exit"] == "trail"; H = {p: h4(m, p) for p in range(len(m.pairs))} if trail else {}
    for x in t.itertuples():
        p, i, j, d = x.pair, x.i_in, x.i_out, x.dir; px = m.px[p]; s = c.slip_mkt_pips * pipv[p]; e = lambda why, *v: bad.append((name, x.Index, why, *v))
        want = px[4, i] + s if d > 0 else px[0, i] - s
        if abs(want - x.px_in) > 1e-9: e("entry price", want, x.px_in)
        if (x.px_in - x.sl0) * d <= 0: e("stop on the wrong side")
        if px[4, i] - px[0, i] > 0.1 * abs(x.px_in - x.sl0) + 1e-9: e("spread filter")
        path = np.full(j - i + 1, x.sl0); q = np.arange(i, j + 1); real = ~np.isnan(px[0, i:j + 1])
        if trail:
            b = H[p]; k = b.index.to_numpy(); lo, hi = b.l.rolling(M[g["N"]]).min().to_numpy(), b.h.rolling(M[g["N"]]).max().to_numpy(); cur = x.sl0
            for z in range(np.searchsorted(k, i // 240 - 1), np.searchsorted(k, j // 240 + 1)):
                a = act((k[z] + 1) * 240, m.res)
                if a <= i or a > j: continue
                mq = np.arange(a, j + 1) % 1440; r = np.flatnonzero(real[a - i:] & ((mq >= 90) & (mq < 1350) if m.res == 1 else (mq >= 120) & (mq < 1320)))      # INTERPRETATIONS 27
                if not len(r): continue
                a = a + r[0]; v = lo[z] if d > 0 else hi[z] + px[4, a] - px[0, a]
                if (v - cur) * d > 0: cur = v; path[a - i:] = v
        w = px[2, i:j + 1] if d > 0 else px[5, i:j + 1]; touch = np.flatnonzero(np.nan_to_num((path - w) * d, nan=-1) >= 0); first = touch[0] + i if len(touch) else None
        if x.reason == 1:
            if first != j: e("stop minute", first, j)
            o = px[0, j] if d > 0 else px[4, j]; sm = j % 1440; sl = c.slip_stop_pips * (6 if sm >= (1350 if m.res == 1 else 1320) or sm < (90 if m.res == 1 else 120) else 1) * pipv[p]; lv = path[-1]; want = (min(lv, o) if d > 0 else max(lv, o)) - d * sl
            if abs(want - x.px_out) > 1e-9: e("stop price", want, x.px_out)
        else:
            if first is not None and first < j: e("stop was touched before the exit", first, j)
            if x.reason != 7:
                want = (px[0, j] if d > 0 else px[4, j]) - d * s
                if abs(want - x.px_out) > 1e-9: e("exit price", want, x.px_out)
        mid = (px[0, j] + px[4, j]) / 2; usd = x.lots * 1e5 * (1 / mid if m.pairs[p][:3] == "USD" else 1); g_ = (x.px_out - x.px_in) * d * usd
        if x.reason != 7 and abs(g_ - x.gross) > 1e-6: e("gross", g_, x.gross)
        if abs(x.lots * 7 - x.commission) > 1e-9 or abs(x.gross - x.commission + x.swap - x.net) > 1e-9: e("sum")
        if x.risk_usd > 0.005 * x.eq_before + 1e-9: e("risk above 0.5%", x.risk_usd, x.eq_before)
        if x.lots < 0.0099: e("lots")
        for z, what in ((i, "entry"), (j, "exit")):
            if what == "exit" and (x.reason not in (2, 3) or name == "C"): continue
            if what == "exit" and name in "FB" and m.res == 60 and z > (due := i // 1440 * 1440 + 1320) and np.isnan(px[0, due:z]).all(): continue      # 22:00 was missing (holiday): the first real hour after it is right (3.3)
            if (z % 1440 >= 1350 or z % 1440 < 90) if m.res == 1 else (z % 1440 < 120 or z % 1440 > 1320 or (z % 1440 == 1320 and (what == "entry" or name in "TR"))): e(what + " in the quiet window", z % 1440)
    ev = sorted([(x.i_in, 1, x) for x in t.itertuples()] + [(x.i_out, 0 if x.i_out > x.i_in else 2, x) for x in t.itertuples()], key=lambda a: a[:2]); live = {}
    for _, kind, x in ev:
        if kind == 1:
            if len(live) >= 2 or any(y.pair == x.pair or y.usd == x.usd for y in live.values()): bad.append((name, x.Index, "too many or same direction"))
            live[x.Index] = x
        else: live.pop(x.Index, None)
    return bad


if __name__ == "__main__":
    n = None if sys.argv[1:2] == ["all"] else int((sys.argv[1:] or [2])[0]); res = 60 if "hours" in sys.argv else 1; pairs = next((x[6:].split(",") for x in sys.argv if x.startswith("pairs=")), None)
    book = {k: (f, g[:n]) for k, (f, g) in C.S.ROUND1.items() if res == 1 or k != "C"}; lab = C.Lab(book, end=C.K.DEV_END, pairs=pairs, res=res); total = 0; bad = []; clock = collections.defaultdict(collections.Counter)
    for k, (name, g) in enumerate(lab.sets):
        for led in "BA":
            t = lab.run(lab.orders[k], led).t; b = verify(lab.m, t, name, g); bad += b; total += len(t); clock[name].update((t.i_in % 1440 // 60).tolist())
        print(name, g, "trades checked:", len(t), "problems:", len(b), flush=True)
    for a, c in clock.items(): print(a, "server hour of entries:", dict(sorted(c.items())))
    print("TOTAL trades checked", total, "problems", len(bad)); print(*bad[:12], sep="\n")

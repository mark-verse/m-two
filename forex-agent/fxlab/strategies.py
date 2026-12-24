"""The five strategies exactly as frozen in judge/PROTOCOL.md section 6, with the order timing of section 3 and, on hourly candles, of AMENDMENT_1.md section 3.

A strategy turns completed bars into orders: (pair, minute it may fill, direction, stop distance, exit minute, ...).
Sizing, limits, stops and costs belong to engine.py."""
import itertools
from functools import lru_cache
import numpy as np, pandas as pd
from numba import njit
from .engine import NCOL, O_PAIR, O_I0, O_DIR, O_SLD, O_IEXIT, O_TRAIL, O_REARM, O_SET, O_SPREAD
from .market import DAY, atr, bars, pip, true_range

NEVER = 10 ** 9
M_OF_N = {20: 10, 55: 13, 120: 30, 240: 60}; TRAIL_M = [10, 13, 30, 60]
QUIET = {1: (1350, 90), 60: (1320, 120)}         # first and last quiet minute: 22:30 to 01:30 server, or 22:00 to 02:00 on hourly candles


class Ctx:
    def __init__(s, m):
        s.m = m; s.T = len(m.t); s.P = len(m.pairs)
        s.nv = np.empty((s.P, s.T + 1), "i8"); s.nv[:, -1] = s.T                       # next minute with a recorded candle
        for p in range(s.P):
            x = np.where(~np.isnan(m.px[p, 0]), np.arange(s.T), s.T); s.nv[p, :-1] = np.minimum.accumulate(x[::-1])[::-1]
        qa, qb = QUIET[m.res]; mod = np.arange(s.T) % DAY; calm = (mod >= qb) & (mod < qa); s.nq = s.nv.copy()      # the same, outside the quiet window
        for p in range(s.P):
            x = np.where(~np.isnan(m.px[p, 0]) & calm, np.arange(s.T), s.T); s.nq[p, :-1] = np.minimum.accumulate(x[::-1])[::-1]
        s.bars = lru_cache(None)(lambda p, tf: bars(m, p, tf)); s.no_price = 0

    def act(s, close_ix):
        """Minute at which something decided at a bar close may happen: one minute later, or 01:30 if that is in the quiet window.
        With hourly candles: the opening price of the hour that starts at the close, or 02:00."""
        QUIET_A, QUIET_B = QUIET[s.m.res]
        i = np.asarray(close_ix) + (1 if s.m.res == 1 else 0); q = i % DAY
        return np.minimum(np.where(q >= QUIET_A, (i // DAY + 1) * DAY + QUIET_B, np.where(q < QUIET_B, i // DAY * DAY + QUIET_B, i)), s.T)

    def order(s, p, i, d, sld, iexit, trail=-1, rearm=NEVER):
        if i >= s.T or not sld > 0: return None
        j = s.nv[p, i]
        if j >= s.T or j - i > 60: s.no_price += 1; return None
        sp = s.m.px[p, 4, j] - s.m.px[p, 0, j]; r = np.zeros(NCOL)
        r[[O_PAIR, O_I0, O_DIR, O_SLD, O_IEXIT, O_TRAIL, O_REARM, O_SPREAD]] = p, j, d, sld, min(iexit, s.T), trail, rearm, sp
        return (j, sp / sld, s.m.pairs[p], r)


def table(rows, setting):
    rows = sorted((r for r in rows if r is not None), key=lambda r: r[:3])
    o = np.array([r[3] for r in rows]) if rows else np.zeros((0, NCOL)); o[:, O_SET] = setting; return o


def trails(c):
    """What every trailing stop needs: [M, pair, bar] lowest lows and highest highs, and the minute each bar close is acted on."""
    n = max(len(c.bars(p, 240)) for p in range(c.P)); lo = np.full((len(TRAIL_M), c.P, n), np.nan); hi = lo.copy(); ev = np.full((c.P, c.T), -1, "i4")
    for p in range(c.P):
        b = c.bars(p, 240)
        for k, M in enumerate(TRAIL_M): lo[k, p, :len(b)] = b.l.rolling(M).min(); hi[k, p, :len(b)] = b.h.rolling(M).max()
        at = c.nq[p, c.act(b.close_ix.to_numpy())]; ok = at < c.T; ev[p, at[ok]] = np.flatnonzero(ok)       # several at one minute: the latest wins
    return ev, lo, hi


def trend(c, N, stop, exit):
    rows = []
    for p in range(c.P):
        b = c.bars(p, 240); A = atr(b, 20).to_numpy(); C = b.c.to_numpy(); act = c.act(b.close_ix.to_numpy()); first = b["first"].to_numpy()
        hi = b.h.shift().rolling(N).max().to_numpy(); lo = b.l.shift().rolling(N).min().to_numpy(); up = C > hi; dn = C < lo
        known = np.r_[False, ~np.isnan(hi[:-1])]; up1 = up & ~np.r_[False, up[:-1]] & known; dn1 = dn & ~np.r_[False, dn[:-1]] & known
        for j in np.flatnonzero((up1 | dn1) & (A > 0)):
            ix = c.T
            if exit == "time":
                f = c.nv[p, act[j]]; e = np.searchsorted(first, f, side="right") - 1 + 11; ix = c.nq[p, act[e]] if e < len(act) else c.T
            rows.append(c.order(p, act[j], 1 if up1[j] else -1, stop * A[j], ix, TRAIL_M.index(M_OF_N[N]) if exit == "trail" else -1))
    return rows


@njit(cache=True)
def _wilder(x, n):
    out = np.full(len(x), np.nan); i0 = 0
    while i0 < len(x) and np.isnan(x[i0]): i0 += 1
    if i0 + n > len(x): return out
    v = x[i0:i0 + n].mean(); out[i0 + n - 1] = v
    for i in range(i0 + n, len(x)): v += (x[i] - v) / n; out[i] = v
    return out


def adx(b, n=14):
    up = b.h.diff().to_numpy(); dn = -b.l.diff().to_numpy(); nan = np.isnan(up)
    pdm = np.where(nan, np.nan, np.where((up > dn) & (up > 0), up, 0.0)); mdm = np.where(nan, np.nan, np.where((dn > up) & (dn > 0), dn, 0.0))
    a = _wilder(true_range(b).to_numpy(), n); pdi = 100 * _wilder(pdm, n) / a; mdi = 100 * _wilder(mdm, n) / a
    return _wilder(100 * np.abs(pdi - mdi) / (pdi + mdi), n)


def bandfade(c, tf, k, adx_on, stop):
    rows = []; hold = 10 if tf == 1440 else 18
    for p in range(c.P):
        b = c.bars(p, tf); C = b.c.to_numpy(); A = atr(b, 14).to_numpy(); X = adx(b); act = c.act(b.close_ix.to_numpy()); first = b["first"].to_numpy(); cl = b.close_ix.to_numpy()
        mid = b.c.rolling(20).mean().to_numpy(); sd = b.c.rolling(20).std(ddof=0).to_numpy(); n = len(b)
        for d, sig, back in ((1, C < mid - k * sd, C >= mid), (-1, C > mid + k * sd, C <= mid)):
            nxt = np.minimum.accumulate(np.where(back, np.arange(n), n)[::-1])[::-1]            # next bar at or beyond the average
            prv = np.maximum.accumulate(np.where(back, cl, -1))                                   # close of the latest such bar so far
            ok = sig & (A > 0) & ((X < 25) if adx_on else True)
            for j in np.flatnonzero(ok):
                f = c.nv[p, act[j]]; e = max(j + 1, int(np.searchsorted(first, f, side="right")) - 1)
                x = min(nxt[e] if e < n else n, e + hold - 1); rows.append(c.order(p, act[j], d, stop * A[j], c.nq[p, act[x]] if x < n else c.T, rearm=prv[j]))
    return rows


def _days(c, p):
    b = c.bars(p, 1440); r = b.c / b.c.shift() - 1; return b, r, atr(b, 20).to_numpy()


def _at(c, day, clock, minute):
    """Grid minute of `minute` on the London or New York clock inside server day `day`."""
    x = np.flatnonzero(clock[day * DAY:(day + 1) * DAY] == minute); return day * DAY + int(x[0])


def dayfade(c, k, stop, exit):
    rows = []
    for p in range(c.P):
        b, r, A = _days(c, p); M = r.shift().rolling(50).mean(); S = r.shift().rolling(50).std(ddof=0); D = b.day.to_numpy()
        d = np.where(r > M + k * S, -1, np.where(r < M - k * S, 1, 0))
        for j in np.flatnonzero(d[:-1]):
            q = int(D[j + 1]); rows.append(c.order(p, q * DAY + 180, d[j], stop * A[j], _at(c, q, c.m.lon, 420) if exit == "london7" else q * DAY + (1290 if c.m.res == 1 else 1320)))
    return rows


def carryon(c, k, stop, last):
    rows = []
    for p in range(c.P):
        b, r, A = _days(c, p); M = r.rolling(50).mean().to_numpy(); S = r.rolling(50).std(ddof=0).to_numpy(); D = b.day.to_numpy(); o = b.o.to_numpy()
        q = c.bars(p, max(15, c.m.res)); dq = q.day.to_numpy(); pos = np.searchsorted(D, dq); cl = q.close_ix.to_numpy(); inside = (cl // DAY == dq) & (pos > 0)
        lon = c.m.lon[np.minimum(cl, c.T - 1)]; ok = inside & (lon >= 420) & (lon <= last * 60); prev = np.maximum(pos - 1, 0)
        x = q.c.to_numpy() / o[pos] - 1; up = ok & (x > M[prev] + k * S[prev]); dw = ok & (x < M[prev] - k * S[prev]); h = np.flatnonzero(up | dw)
        for j in h[np.unique(dq[h], return_index=True)[1]]:
            rows.append(c.order(p, int(c.act(cl[j])), 1 if up[j] else -1, stop * A[prev[j]], int(dq[j]) * DAY + 1320))
    return rows


def clock(c, legs, stop_pips):
    if c.m.res != 1: raise ValueError("the clock strategy trades at 13:15 and 16:03 London time and needs minute candles")
    p = c.m.pairs.index("EURUSD"); rows = []; sl = stop_pips * pip("EURUSD")
    for q in c.bars(p, 1440).day:
        if legs == "both": rows.append(c.order(p, _at(c, q, c.m.lon, 420), -1, sl, _at(c, q, c.m.lon, 795)))
        rows.append(c.order(p, _at(c, q, c.m.lon, 963), 1, sl, _at(c, q, c.m.ny, 990)))
    return rows


def grid(**k): return [dict(zip(k, v)) for v in itertools.product(*k.values())]


ROUND1 = {
    "T": (trend, grid(N=[20, 55, 120, 240], stop=[1.5, 2.0], exit=["trail", "time"])),
    "R": (bandfade, grid(tf=[1440, 240], k=[2.0, 2.5], adx_on=[False, True], stop=[1.0, 1.5])),
    "F": (dayfade, grid(k=[1.5, 2.0], stop=[0.35, 0.5], exit=["london7", "evening"])),
    "B": (carryon, grid(k=[1.0, 1.5, 2.0], stop=[0.5, 0.75], last=[14, 16])),
    "C": (clock, grid(legs=["both", "second"], stop_pips=[30, 40])),
}

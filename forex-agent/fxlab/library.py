"""Rules taken from the user's trading library (Google Drive "set 1" and uploaded PDFs). One fixed setting each, written
before any result of theirs was seen. Same simulator, costs and account limits as nine.py.

  python -m fxlab.library dev        # January 2012 to 31 May 2022
  python -m fxlab.library lastyear   # 19 December 2025 to 18 December 2026
  python -m fxlab.library fix-dev L01 L02 L03 L05 L09 L11     # the same with the cost-cap fix

June 2022 to 18 December 2025 is not reported. Every run adds a row to reports/trial_log.csv.
"""
import sys
import numpy as np, pandas as pd
from . import lastyear as LY, nine as N
from .nine import EPS, wilder
from .nine_rules import COLS, Rule, Signals

OUT = N.K.ROOT.parent / "library-test"


def atr(b, n=14):
    pc = b.c.shift()
    tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
    return wilder(tr.to_numpy(), n)


def rsi(c, n=14):
    ch = c.diff(); up = wilder(ch.clip(lower=0).to_numpy(), n); dn = wilder((-ch).clip(lower=0).to_numpy(), n)
    with np.errstate(invalid="ignore", divide="ignore"): return 100 * up / (up + dn)


def day_key(D):
    d = D.t // 86400
    return d + np.where((d + 3) % 7 == 6, 1, 0)                                      # UTC days; Sunday joins Monday


class Orders(Rule):
    """Stop or limit orders that rest until hit or expired. A target starts to count from the hour after the entry hour."""
    def __init__(s, D):
        super().__init__(D); s.plan = {}; s.start = []; s.build(); s.first = min(s.start)

    def put(s, k, slot, order):
        j = s.D.next_slot(k, slot)
        if j is not None: s.plan.setdefault(j, {})[k] = order; s.start.append(j)

    def at_open(s, S, i):
        D = s.D
        for k in sorted(S.pos):
            p = S.pos[k]
            if p["kill"] is None and ((p.get("exit_by") is not None and D.t[i] >= p["exit_by"]) or i >= p.get("exit_slot", D.H)):
                S.market_close(p, "time exit")
        for k, o in s.plan.get(i, {}).items():
            if not S.dead and not S.blocked: S.pending[k] = o

    def fill_pending(s, S, i):
        D = s.D
        for k in sorted(S.pending):
            o = S.pending[k]
            if D.t[i] >= o["expiry"]: del S.pending[k]; continue
            if not D.has[k, i] or k in S.pos: continue
            hit = []
            for d, level, stop, rr, target, kind in o["legs"]:
                if kind == "stop": ok = D.px[k, 5, i] >= level - EPS if d > 0 else D.px[k, 2, i] <= level + EPS
                else: ok = D.px[k, 6, i] <= level + EPS if d > 0 else D.px[k, 1, i] >= level - EPS
                if ok:
                    o_px = D.px[k, 4, i] if d > 0 else D.px[k, 0, i]
                    raw = (max if (kind == "stop") == (d > 0) else min)(level, o_px)
                    hit.append((abs(level - o_px), d, raw, stop, rr, target, kind))
            if not hit: continue
            both = len(hit) == 2; _, d, raw, stop, rr, target, kind = min(hit); del S.pending[k]
            fill = raw + d * (S.slip(k, "stop") if kind == "stop" else 0.0)
            if d * (fill - stop) <= EPS: S.ignore("gapped past the stop"); continue
            why = S.limits(k, d)
            if why: S.refuse(why); continue
            lots = S.size(k, d, fill, stop)
            if not lots: continue
            p = S.add(k, d, lots, fill, stop, None, "stop" if kind == "stop" else "none")
            p["later"] = target if target is not None else (None if rr is None else fill + d * rr * abs(fill - stop))
            p["both"] = both; p["exit_by"] = o.get("exit_by"); p["exit_slot"] = i + o.get("hold", D.H)

    def at_close(s, S, i):
        for p in S.pos.values():
            if p.get("later") is not None: p["target"] = p.pop("later")


class Market(Signals):
    """Signals on a closed candle, entry at the next open. Holding limit in hourly slots."""
    hold = None

    def at_open(s, S, i):
        for k in sorted(S.pos):
            p = S.pos[k]
            if p["kill"] is None and ((s.hold and i >= p["i"] + s.hold) or (p.get("exit_by") is not None and s.D.t[i] >= p["exit_by"])): S.market_close(p, "time exit")
        super().at_open(S, i)

    def entry(s, S, k, e):
        d, kw = e[0], e[1]
        if d:
            s.signal(S, k, d, **kw)
            p = S.pos.get(k)
            if p is not None and p["i"] == S.i and len(e) > 2: p["exit_by"] = e[2]


# ---- Toby Crabel: opening range breakout from the London open ----------------------------------------------------
class ORB(Orders):
    name = "Opening-range breakout after a narrow day (Crabel)"
    narrow_only = True

    def build(s):
        D = s.D; date = D.t // 86400; hr = D.utc.hour.to_numpy()
        for k in range(D.P):
            ix = np.flatnonzero(D.has[k] & (hr >= 7) & (hr < 20)); dd = date[ix]
            a = np.flatnonzero(np.r_[True, dd[1:] != dd[:-1]]); e = np.r_[a[1:], len(dd)]
            o = D.px[k, 0, ix[a]]; h = np.maximum.reduceat(D.px[k, 1, ix], a); l = np.minimum.reduceat(D.px[k, 2, ix], a); first = ix[a]; days = dd[a]
            stretch = pd.Series(np.minimum(h - o, o - l)).rolling(10).mean().shift().to_numpy(); r = h - l
            for n in range(11, len(a)):
                m = n - 1
                nr7 = r[m] < r[m - 6:m].min(); idnr4 = r[m] < r[m - 3:m].min() and h[m] < h[m - 1] and l[m] > l[m - 1]
                if (s.narrow_only and not (nr7 or idnr4)) or D.utc[first[n]].hour != 7 or not stretch[n] > 0: continue
                up, dn = o[n] + stretch[n], o[n] - stretch[n]; end = int(days[n]) * 86400 + 20 * 3600
                s.put(k, int(first[n]), {"legs": [(1, up, dn, None, None, "stop"), (-1, dn, up, None, None, "stop")], "expiry": end, "exit_by": end})


class ORBAll(ORB):
    name = "Opening-range breakout every day (control)"
    narrow_only = False


class InsideDay(Orders):
    name = "Inside-day breakout, target 2 to 1"

    def build(s):
        D = s.D; key = day_key(D)
        for k in range(D.P):
            b = D.bars(k, key); h, l = b.h.to_numpy(), b.l.to_numpy()
            for n in range(1, len(b) - 1):
                if not (h[n] < h[n - 1] and l[n] > l[n - 1]): continue
                slot = int(b["last"].iat[n]) + 1; j = D.next_slot(k, slot)
                if j is None: continue
                up, dn = h[n] + D.pip[k], l[n] - D.pip[k]
                s.put(k, j, {"legs": [(1, up, dn, 2, None, "stop"), (-1, dn, up, 2, None, "stop")], "expiry": int(D.t[j]) + 86400, "hold": 72})


class Retest(Orders):
    name = "Break of the 20-day high or low, then buy the retest"

    def build(s):
        D = s.D; key = day_key(D)
        for k in range(D.P):
            b = D.bars(k, key); c, a = b.c.to_numpy(), atr(b)
            hh = b.h.rolling(20).max().shift().to_numpy(); ll = b.l.rolling(20).min().shift().to_numpy()
            for n in range(21, len(b)):
                d = 1 if c[n] > hh[n] and c[n - 1] <= hh[n - 1] else -1 if c[n] < ll[n] and c[n - 1] >= ll[n - 1] else 0
                if not d: continue
                level = hh[n] if d > 0 else ll[n]; j = D.next_slot(k, int(b["last"].iat[n]) + 1)
                if j is None: continue
                s.put(k, j, {"legs": [(d, level, level - d * a[n], 2, None, "limit")], "expiry": int(D.t[min(j + 120, D.H - 1)]), "hold": 240})


class HHLL(Orders):
    name = "New high then break of the last low: sell the old high (4-hour, BATUS)"

    def build(s):
        D = s.D
        for k in range(D.P):
            b = D.bars(k, np.arange(D.H) // 4); h, l, c = b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy()
            highs, lows, used = [], [], set()
            for n in range(4, len(b)):
                m = n - 2                                                            # a swing is known two bars later
                if h[m] == h[m - 2:n + 1].max(): highs.append(h[m])
                if l[m] == l[m - 2:n + 1].min(): lows.append(l[m])
                for d, ext, other in ((-1, highs, lows), (1, lows, highs)):
                    if len(ext) < 2 or not other: continue
                    new, old = ext[-1], ext[-2]
                    if not (-d * (new - old) > 0 and d * (c[n] - other[-1]) > 0) or (d, new) in used: continue
                    used.add((d, new)); j = D.next_slot(k, (int(b.index[n]) + 1) * 4)
                    if j is None: continue
                    s.put(k, j, {"legs": [(d, old, new - d * 2 * D.pip[k], 2, None, "limit")], "expiry": int(D.t[min(j + 48, D.H - 1)]), "hold": 160})


class Zone(Orders):
    name = "Supply and demand zone, first return (4-hour)"

    def build(s):
        D = s.D
        for k in range(D.P):
            b = D.bars(k, np.arange(D.H) // 4); o, h, l, c, a = (b.o.to_numpy(), b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(), atr(b))
            for n in range(20, len(b)):
                m = n - 1
                if not (h[m] - l[m] < 0.7 * a[m] and abs(c[n] - o[n]) > 1.5 * a[m]): continue
                d = 1 if c[n] > o[n] else -1
                level, stop = (h[m], l[m] - 2 * D.pip[k]) if d > 0 else (l[m], h[m] + 2 * D.pip[k])
                if d * (c[n] - level) <= 0: continue
                j = D.next_slot(k, (int(b.index[n]) + 1) * 4)
                if j is None: continue
                s.put(k, j, {"legs": [(d, level, stop, 2, None, "limit")], "expiry": int(D.t[min(j + 120, D.H - 1)]), "hold": 160})


# ---- signals on a closed candle ----------------------------------------------------------------------------------
class Squeeze(Market):
    name = "Bollinger squeeze breakout (daily)"

    def key(s): return day_key(s.D)

    def build(s):
        D = s.D; s.start = []; key = s.key()
        for k in range(D.P):
            b = D.bars(k, key); c = b.c; mid = c.rolling(20).mean(); sd = c.rolling(20).std(ddof=0); bw = 4 * sd / mid
            tight = (bw <= bw.rolling(120).min()).astype(float).rolling(5).max().to_numpy()
            c, mid, sd = c.to_numpy(), mid.to_numpy(), sd.to_numpy()
            for n in range(140, len(b)):
                j = D.next_slot(k, int(b["last"].iat[n]) + 1)
                if j is None: continue
                s.start.append(j)
                d = 1 if tight[n] and c[n] > mid[n] + 2 * sd[n] else -1 if tight[n] and c[n] < mid[n] - 2 * sd[n] else 0
                s.put(k, j, (d, {"stop": float(mid[n])}, None, bool(c[n] < mid[n]), bool(c[n] > mid[n]), int(b["first"].iat[n])))

    def exit(s, S, k, e):
        if len(e) < 6: return
        _, _, _, below, above, first = e; p = S.pos.get(k)
        if p is not None and first >= p["i"] and ((p["dir"] > 0 and below) or (p["dir"] < 0 and above)): S.market_close(p, "close back over the middle band")

    def entry(s, S, k, e):
        if e[0]: s.signal(S, k, e[0], **e[1])


class Squeeze4(Squeeze):
    name = "Bollinger squeeze breakout (4-hour)"

    def key(s): return np.arange(s.D.H) // 4


class Pin(Market):
    name = "Pin bar at a 20-day low or high (daily)"
    look, hold = 20, 240

    def key(s): return day_key(s.D)

    def build(s):
        D = s.D; s.start = []; key = s.key()
        for k in range(D.P):
            b = D.bars(k, key); o, h, l, c = (b[x].to_numpy() for x in ("o", "h", "l", "c"))
            lo = b.l.rolling(s.look).min().shift().to_numpy(); hi = b.h.rolling(s.look).max().shift().to_numpy()
            for n in range(s.look + 1, len(b)):
                j = D.next_slot(k, int(b["last"].iat[n]) + 1)
                if j is None: continue
                s.start.append(j); r = h[n] - l[n]
                if not r > 0: continue
                if min(o[n], c[n]) - l[n] >= 2 * r / 3 and l[n] <= lo[n]: s.put(k, j, (1, {"stop": float(l[n] - 5 * D.pip[k]), "tmult": 2}))
                elif h[n] - max(o[n], c[n]) >= 2 * r / 3 and h[n] >= hi[n]: s.put(k, j, (-1, {"stop": float(h[n] + 5 * D.pip[k]), "tmult": 2}))


class Pin4(Pin):
    name = "Pin bar at a 60-bar low or high (4-hour)"
    look, hold = 60, 160

    def key(s): return np.arange(s.D.H) // 4


class Failed(Market):
    name = "Failed break of yesterday's high or low"

    def build(s):
        D = s.D; s.start = []; date = D.t // 86400; hr = D.utc.hour.to_numpy()
        for k in range(D.P):
            ix = np.flatnonzero(D.has[k]); g = pd.DataFrame({"d": date[ix], "h": D.px[k, 1, ix], "l": D.px[k, 2, ix]}).groupby("d").agg(h=("h", "max"), l=("l", "min"))
            g = g[(g.index + 3) % 7 < 5]; prev = {int(d): (h, l) for d, h, l in zip(g.index[1:], g.h[:-1], g.l[:-1])}
            cur, done, top, bot = None, False, 0.0, 0.0
            for i in ix:
                d = int(date[i]); h, l, c = D.px[k, 1, i], D.px[k, 2, i], D.px[k, 3, i]
                if d != cur: cur, done, top, bot = d, False, h, l
                else: top, bot = max(top, h), min(bot, l)
                if done or d not in prev or not 7 <= hr[i] < 19: continue
                yh, yl = prev[d]
                side = -1 if h > yh and c < yh else 1 if l < yl and c > yl else 0
                if not side: continue
                done = True; j = D.next_slot(k, int(i) + 1)
                if j is None: continue
                s.start.append(j)
                s.put(k, j, (side, {"stop": float(top + 2 * D.pip[k] if side < 0 else bot - 2 * D.pip[k]), "tmult": 2}, d * 86400 + 20 * 3600))


class Pivot(Market):
    name = "Bounce at the daily pivot support or resistance (Person)"

    def build(s):
        D = s.D; s.start = []; date = D.t // 86400; hr = D.utc.hour.to_numpy()
        for k in range(D.P):
            ix = np.flatnonzero(D.has[k]); o, h, l, c = (D.px[k, x, ix] for x in range(4))
            g = pd.DataFrame({"d": date[ix], "h": h, "l": l, "c": c}).groupby("d").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
            g = g[(g.index + 3) % 7 < 5]; prev = {int(d): v for d, v in zip(g.index[1:], g[:-1].itertuples(index=False))}
            done = None
            for n in range(1, len(ix)):
                i = ix[n]; d = int(date[i])
                if done == d or d not in prev or not 7 <= hr[i] < 19: continue
                y = prev[d]; P = (y.h + y.l + y.c) / 3; s1, r1 = 2 * P - y.h, 2 * P - y.l; r = h[n] - l[n]
                if not r > 0: continue
                bull = (min(o[n], c[n]) - l[n] >= 2 * r / 3) or (c[n - 1] < o[n - 1] and c[n] > o[n] and c[n] >= o[n - 1])
                bear = (h[n] - max(o[n], c[n]) >= 2 * r / 3) or (c[n - 1] > o[n - 1] and c[n] < o[n] and c[n] <= o[n - 1])
                side = 1 if bull and l[n] <= s1 < c[n] < P else -1 if bear and h[n] >= r1 > c[n] > P else 0
                if not side: continue
                done = d; j = D.next_slot(k, int(i) + 1)
                if j is None: continue
                s.start.append(j)
                stop = l[n] - 3 * D.pip[k] if side > 0 else h[n] + 3 * D.pip[k]
                s.put(k, j, (side, {"stop": float(stop), "pivot": float(P)}, d * 86400 + 20 * 3600))

    def entry(s, S, k, e):
        side, kw, until = e
        if k in S.pos or k in S.gone: S.ignore("pair already open"); return
        p = S.enter(k, side, stop=kw["stop"])
        if p is None: return
        p["exit_by"] = until
        if side * (kw["pivot"] - p["entry"]) > 0: p["target"] = kw["pivot"]


class EmaCross(Market):
    name = "10/50 average cross with MACD and RSI agreeing (hourly)"

    def build(s):
        D = s.D; s.start = []; hr = D.utc.hour.to_numpy()
        for k in range(D.P):
            b = D.bars(k, np.arange(D.H)); c = b.c; ema = lambda x, n: x.ewm(span=n, adjust=False).mean()
            diff = (ema(c, 10) - ema(c, 50)).to_numpy(); macd = ema(c, 12) - ema(c, 26); md = (macd - ema(macd, 9)).to_numpy(); r = rsi(c)
            for n in range(200, len(b)):
                i = int(b.index[n])
                d = 1 if diff[n] > 0 >= diff[n - 1] and md[n] > 0 and r[n] > 50 else -1 if diff[n] < 0 <= diff[n - 1] and md[n] < 0 and r[n] < 50 else 0
                j = D.next_slot(k, i + 1)
                if j is None: continue
                s.start.append(j)
                if d and 7 <= hr[i] < 17: s.put(k, j, (d, {"dist": 20 * D.pip[k], "tmult": 1}))


class Hayden(Market):
    name = "Pullback in the daily trend by RSI range (Hayden)"

    def build(s):
        D = s.D; s.start = []; key = day_key(D)
        for k in range(D.P):
            day = D.bars(k, key); c = day.c; w = np.arange(1, 46)
            trend = np.sign(c.rolling(9).mean() - c.rolling(45).apply(lambda x: np.dot(x, w) / w.sum(), raw=True)).to_numpy()
            done_at = day["last"].to_numpy()
            b = D.bars(k, np.arange(D.H) // 4); r = rsi(b.c); a = atr(b)
            for n in range(300, len(b)):
                j = D.next_slot(k, (int(b.index[n]) + 1) * 4)
                if j is None: continue
                m = np.searchsorted(done_at, j) - 1                                   # last day that has finished
                if m < 45: continue
                s.start.append(j)
                d = 1 if trend[m] > 0 and r[n - 1] <= 45 and r[n] > r[n - 1] else -1 if trend[m] < 0 and r[n - 1] >= 55 and r[n] < r[n - 1] else 0
                if d: s.put(k, j, (d, {"dist": float(1.5 * a[n]), "tmult": 2}))


class Double(Market):
    name = "Double bottom or double top (daily)"

    def build(s):
        D = s.D; s.start = []; key = day_key(D)
        for k in range(D.P):
            b = D.bars(k, key); h, l, c, a = b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy(), atr(b)
            lows, highs, used = [], [], set()
            for n in range(20, len(b)):
                m = n - 3
                if l[m] == l[m - 3:n + 1].min(): lows.append(m)
                if h[m] == h[m - 3:n + 1].max(): highs.append(m)
                j = D.next_slot(k, int(b["last"].iat[n]) + 1)
                if j is None: continue
                s.start.append(j)
                for d, pts, px, neck_px in ((1, lows, l, h), (-1, highs, h, l)):
                    if len(pts) < 2: continue
                    p1, p2 = pts[-2], pts[-1]
                    if not (10 <= p2 - p1 <= 40 and n - p2 <= 20 and abs(px[p1] - px[p2]) <= 0.5 * a[n]) or (d, p2) in used: continue
                    neck = neck_px[p1:p2 + 1].max() if d > 0 else neck_px[p1:p2 + 1].min()
                    if not (d * (c[n] - neck) > 0 and d * (c[n - 1] - neck) <= 0): continue
                    used.add((d, p2)); base = min(px[p1], px[p2]) if d > 0 else max(px[p1], px[p2])
                    height = abs(neck - base); stop = base - d * 5 * D.pip[k]
                    s.put(k, j, (d, {"stop": float(stop), "tmult": float(height / max(abs(c[n] - stop), D.pip[k]))}))


RULES = {"L01": ORB, "L02": ORBAll, "L03": InsideDay, "L04": Squeeze, "L05": Squeeze4, "L06": Pin, "L07": Pin4, "L08": Retest, "L09": Failed,
         "L10": HHLL, "L11": Pivot, "L12": EmaCross, "L13": Hayden, "L14": Double, "L15": Zone}


COST_CAP = 0.05                                    # the one fix: skip a trade whose cost is over 5% of its stop distance


def cheap_only(n):
    class Cheap(n.Sim):
        def size(s, k, d, fill, stop):
            i = s.i; spread = s.D.px[k, 4, i] - s.D.px[k, 0, i]
            cost = spread + N.COMM / (N.CON * s.lc[k]) + 2 * s.slip(k, "market")
            if cost > COST_CAP * abs(fill - stop): s.refuse("cost over 5% of the stop"); return 0.0
            return super().size(k, d, fill, stop)
    return Cheap


def run(period, seats, fix=False):
    if period == "dev": n, first, last, D = N, N.K.DEV_START, N.END, N.Data()
    else:
        n = LY.nine_for(LY.START, LY.END, "2020-01-01")[0]; first, last, D = LY.START, LY.END, n.Data()
    days = int((D.dates >= pd.Timestamp(first)).sum()); rows = []; OUT.mkdir(exist_ok=True)
    tag = "fix_" if fix else ""
    Base = n.Sim
    if fix: n.Sim = cheap_only(n)
    for seat in seats:
        cls = RULES[seat]
        for account in (1000, 100000):
            if period == "dev": sim = n.Sim(D, cls(D), account).run()
            else: sim = LY.nine_run(n, D, cls, account, first)
            t = pd.DataFrame(sim.trades, columns=COLS); t["exit_time"] = pd.to_datetime(t.exit_time)
            assert abs(sim.bal - account - t.profit.sum()) < 0.01, "money does not add up"
            t["risked"] = (t.entry - t["stop"]).abs() * t.lots * 1e5 * t.usd_per_quote + t.commission_cost
            g = t.groupby("id").agg(p=("profit", "sum"), x=("exit_time", "max"), r=("risked", "sum")).sort_values("x")
            row = LY.stats(seat, cls.name, account, 0.005, days, g.p, g.x, sim.fall, sim.dead, sum(sim.refused.values()) + sim.taken, sim.refused.get("too big for the account", 0), g.p / g.r)
            costs = t[["spread_cost", "commission_cost", "slippage_cost", "interest_cost"]].sum().sum()
            row.update(period=period, before_costs=round(float(t.profit.sum() + costs), 2), costs=round(float(costs), 2),
                       a_year=round(float(g.p.sum()) / ((pd.Timestamp(last) - pd.Timestamp(first)).days / 365.25), 2),
                       good_years=int((g.p.groupby(g.x.dt.year).sum() > 0).sum()) if len(g) else 0)
            t.to_csv(OUT / f"trades_{tag}{period}_{seat}_{account}.csv", index=False, float_format="%.10g")
            rows.append(row); print(period, seat, account, row["trades"], row["net"], row["before_costs"], row["won_per_1_lost"], row["worst_fall"], row["t"], sim.refused, flush=True)
    LY.log(rows, f"library rules, {period}" + (", cost-cap fix" if fix else ""), first, last); n.Sim = Base
    pd.DataFrame(rows).to_csv(OUT / f"results_{tag}{period}_{seats[0]}.csv", index=False)


if __name__ == "__main__": run(sys.argv[1].removeprefix("fix-"), sys.argv[2:] or list(RULES), sys.argv[1].startswith("fix-"))

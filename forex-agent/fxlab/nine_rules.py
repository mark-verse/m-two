"""The nine rules (section 1 of each opening, plus its line in the verdict and in results/READINGS.md). One setting each."""
import datetime as dt
import numpy as np, pandas as pd
import holidays
from . import market as K
from .nine import EPS, wilder

COLS = ["id", "pair", "entry_time", "exit_time", "direction", "lots", "entry", "stop", "last_stop", "target", "exit", "reason", "entry_order",
        "exit_at", "usd_per_quote", "spread_cost", "commission_cost", "slippage_cost", "interest_cost", "profit"]


class Rule:
    def __init__(s, D): s.D = D; s.first = 0
    def at_open(s, S, i): pass
    def at_close(s, S, i): pass
    def on_exit(s, S, p, why): pass


def epoch(d, hour): return int(pd.Timestamp(d).timestamp()) + hour * 3600


class S1(Rule):
    name = "Japan payday: buy dollar-yen overnight"

    def __init__(s, D):
        super().__init__(D); k = s.k = D.k("USDJPY"); jp = holidays.country_holidays("JP", years=range(2011, 2024))
        closed = lambda d: d.weekday() >= 5 or d in jp or (d.month, d.day) in ((12, 31), (1, 1), (1, 2), (1, 3))
        days = set()
        for m in pd.period_range("2012-01", "2022-06", freq="M"):
            last = m.days_in_month
            for n in (5, 10, 15, 20, 25, 30):
                d = dt.date(m.year, m.month, min(n, last))
                while closed(d): d -= dt.timedelta(1)
                if d.weekday() in (1, 2, 3, 4): days.add(d)
        s.entry = {}
        for d in sorted(days):
            i = D.at_utc.get(epoch(d - dt.timedelta(1), 18))
            if i is not None and D.has[k, i]: s.entry[i] = epoch(d, 1)
        s.first = min(s.entry)

    def at_open(s, S, i):
        p = S.pos.get(s.k)
        if p is not None and s.D.t[i] >= p["exit_by"]: S.market_close(p, "time exit 01:00")
        if i in s.entry:
            ask = s.D.px[s.k, 4, i] + S.slip(s.k, "market")
            p = S.enter(s.k, 1, dist=0.004 * ask)                # 0.4% below the fill
            if p: p["exit_by"] = s.entry[i]


class S2(Rule):
    name = "Australian vs New Zealand dollar: bet the gap closes"

    def __init__(s, D):
        super().__init__(D); s.a, s.n = D.k("AUDUSD"), D.k("NZDUSD")
        a, n = D.bars(s.a, D.day, mid=True), D.bars(s.n, D.day, mid=True)
        g = (a.c - n.c).dropna(); r = g.rolling(20); mean, sd = r.mean(), r.std(ddof=0)
        s.days = {int(d): (float(g[d]), float(mean[d]), float(sd[d]), float((g[d] - mean[d]) / sd[d])) for d in g.index if sd[d] > 0}
        s.act = {(d + 1) * 24 + 3: d for d in s.days if (d + 1) * 24 + 3 < D.H}      # 20:00 New York after day d's close
        s.first = min(s.act); s.open = None; s.after = -1                              # after: a day >= this must close inside +-2

    def at_open(s, S, i):
        d = s.act.get(i)
        if d is None: return
        gap, mean, sd, z = s.days[d]; o = s.open
        if o is not None:
            if d >= o["fill_day"]: o["n"] += 1
            why = None
            if o["side"] * z <= 0: why = "z crossed 0"                                  # side +1: the gap was high
            elif o["side"] * (gap - o["stop_gap"]) > 0: why = "gap stop"
            elif o["n"] >= 10: why = "10 days"
            if why:
                for k in (s.a, s.n):
                    p = S.pos.get(k)
                    if p is not None and p["kill"] is None: S.market_close(p, why)
            return
        if s.after >= 0:
            if d >= s.after and abs(z) < 2: s.after = -1
            return
        if not 2 <= abs(z) <= 3.5: return
        side = 1 if z > 0 else -1; stop_gap = mean + side * 3.5 * sd
        if abs(stop_gap - gap) > 0.0100 + 1e-12: S.ignore("gap stop over 100 pips away"); return
        if not (s.D.has[s.a, i] and s.D.has[s.n, i]): S.ignore("no 20:00 candle"); return
        why = S.limits(s.a, -side) or ("two trades open" if S.pos else None)
        if why: S.refuse(why); return
        lots = 0.01 if S.small else 1.00
        if sum(lots * 1e5 * (S.lb[k] + S.la[k]) / 2 for k in (s.a, s.n)) > 3.0 * S.equity(): S.refuse("3x position cap"); return
        tid = None
        for k, direction in ((s.a, -side), (s.n, side)):                                # short gap: sell AUD, buy NZD
            fill = (s.D.px[k, 4, i] if direction > 0 else s.D.px[k, 0, i]) + direction * S.slip(k, "market")
            p = S.add(k, direction, lots, fill, fill - direction * 200 * s.D.pip[k], None, "market", tid); tid = p["id"]
        s.open = {"side": side, "stop_gap": stop_gap, "fill_day": int(s.D.day[i]), "n": 0}

    def on_exit(s, S, p, why):
        other = S.pos.get(s.n if p["k"] == s.a else s.a)
        if other is not None and other["kill"] is None and why == "stop": other["kill"] = "other leg stopped"
        if not (s.a in S.pos or s.n in S.pos): s.open = None; s.after = int(s.D.day[S.i])


def month_start_slots(D, hour_of):
    """First weekday of each month on which all six pairs have the candle `hour_of(day)`."""
    out, done = [], set()
    for n, date in enumerate(D.dates):
        m = (date.year, date.month)
        if m in done: continue
        i = hour_of(n, date)
        if i is not None and D.has[:, i].all(): done.add(m); out.append((i, n, date))
    return out


class S3(Rule):
    name = "Earn interest: buy the high-rate currency, sell the low one"

    def __init__(s, D):
        super().__init__(D)
        s.N = []
        for k in range(D.P):
            b = D.bars(k, D.day); pc = b.c.shift()
            tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
            s.N.append(pd.Series(wilder(tr.to_numpy(), 20), index=b.index))
        s.act = {}
        for i, n, date in month_start_slots(D, lambda n, d: D.at_utc.get(epoch(d, 14))):
            N = [x[x.index < n].iloc[-1] if (x.index < n).any() else np.nan for x in s.N]
            if not np.isnan(N).any(): s.act[i] = (date, N)
        s.first = min(s.act)

    def picks(s, date):
        r = s.D.rates.loc[:pd.Timestamp(date.year, date.month, 1) - pd.Timedelta(days=1)].iloc[-1]
        ccy = [p[:3] if p[3:] == "USD" else p[3:] for p in s.D.pairs]                   # alphabetical by pair: the tie order
        hi = max(range(s.D.P), key=lambda k: (r[ccy[k]], -k)); lo = min(range(s.D.P), key=lambda k: (r[ccy[k]], k))
        out = {}
        if r[ccy[hi]] - r["USD"] > 0.80 + 1e-9: out[hi] = int(s.D.side[hi])             # buy the currency
        if r["USD"] - r[ccy[lo]] > 0.80 + 1e-9: out[lo] = -int(s.D.side[lo])            # sell the currency
        return out

    def at_open(s, S, i):
        if i not in s.act: return
        date, N = s.act[i]; want = s.picks(date)
        for k in sorted(S.pos):
            if want.get(k) != S.pos[k]["dir"]: S.market_close(S.pos[k], "monthly review")
        for k in sorted(want):
            if k not in S.pos: S.enter(k, want[k], dist=2 * N[k])


class S4(Rule):
    name = "Break of yesterday's high or low"

    def __init__(s, D):
        super().__init__(D)
        utc_day = D.t // 86400
        s.hl = []
        for k in range(D.P):
            ix = np.flatnonzero(D.has[k]); g = pd.DataFrame({"d": utc_day[ix], "h": D.px[k, 1, ix], "l": D.px[k, 2, ix]}).groupby("d").agg(h=("h", "max"), l=("l", "min"))
            s.hl.append({int(d): (r.h, r.l) for d, r in g.iterrows() if (d + 3) % 7 < 5})
        s.place = {i: int(utc_day[i]) for i in range(D.H) if D.utc[i].hour == 7}
        first_day = min(min(x) for x in s.hl)
        s.first = next(i for i, d in s.place.items() if d > first_day)

    def at_open(s, S, i):
        D = s.D
        for k in sorted(S.pos):
            p = S.pos.get(k)
            if p is not None and D.t[i] >= p["exit_by"] and D.has[k, i]: S.market_close(p, "Friday close")
        if i not in s.place or i < s.first: return
        day = s.place[i]; wd = D.utc[i].weekday()
        S.pending = {}
        if S.dead or S.blocked: return
        for k in range(D.P):
            if k in S.pos or not D.has[k, i]: continue
            y = day - 1
            while y not in s.hl[k] and y > day - 10: y -= 1
            if y not in s.hl[k]: continue
            h, l = s.hl[k][y]; buy = h + 5 * D.pip[k]; sell = l - 5 * D.pip[k]
            if D.px[k, 4, i] >= buy - EPS: buy = None; S.ignore("side already passed at 07:00")
            if D.px[k, 0, i] <= sell + EPS: sell = None; S.ignore("side already passed at 07:00")
            if buy is None and sell is None: continue
            S.pending[k] = {"buy": buy, "sell": sell, "expiry": epoch(D.utc[i].date(), 20 if wd == 4 else 23)}

    def fill_pending(s, S, i):
        D = s.D
        for k in sorted(S.pending):
            o = S.pending[k]
            if D.t[i] >= o["expiry"]: del S.pending[k]; continue
            if not D.has[k, i]: continue
            up = o["buy"] is not None and D.px[k, 5, i] >= o["buy"] - EPS
            down = o["sell"] is not None and D.px[k, 2, i] <= o["sell"] + EPS
            if not (up or down): continue
            both = up and down
            if both: d = 1 if o["buy"] - D.px[k, 4, i] <= D.px[k, 0, i] - o["sell"] else -1
            else: d = 1 if up else -1
            del S.pending[k]
            raw = max(o["buy"], D.px[k, 4, i]) if d > 0 else min(o["sell"], D.px[k, 0, i])
            fill = raw + d * S.slip(k, "stop"); pip = D.pip[k]
            why = S.limits(k, d)
            if why: S.refuse(why); continue
            lots = S.size(k, d, fill, fill - d * 40 * pip)
            if not lots: continue
            p = S.add(k, d, lots, fill, fill - d * 40 * pip, fill + d * 80 * pip, "stop")
            wd = D.utc[i].weekday(); friday = D.utc[i].date() + dt.timedelta(4 - wd if wd <= 4 else 11 - wd)
            p["exit_by"] = epoch(friday, 20); p["best"] = None
            p["both"] = both                                                  # booked with the other stops of this hour

    def at_close(s, S, i):
        D = s.D
        for k, p in S.pos.items():
            if not D.has[k, i]: continue
            d = p["dir"]; x = D.px[k, 1, i] if d > 0 else D.px[k, 6, i]
            p["best"] = x if p["best"] is None else (max(p["best"], x) if d > 0 else min(p["best"], x))
            gain = (p["best"] - p["entry"]) * d / D.pip[k]
            if gain >= 30 - 1e-6:
                new = p["entry"] + d * (np.floor(gain / 10 + 1e-7) * 10 - 30) * D.pip[k]
                p["stop"] = max(p["stop"], new) if d > 0 else min(p["stop"], new)


class Signals(Rule):
    """Rules that decide on a closed candle and act at the pair's next open. A signal while the pair is open is ignored."""
    order = range(6)

    def __init__(s, D):
        super().__init__(D); s.act = {}                                               # slot -> {pair: event}
        s.build(); s.first = min(s.start)

    def put(s, k, end_slot, event):
        j = s.D.next_slot(k, end_slot)
        if j is not None: s.act.setdefault(j, {}).setdefault(k, []).append(event)

    def at_open(s, S, i):
        ev = s.act.get(i)
        if not ev: return
        for k in s.order:
            for e in ev.get(k, ()): s.exit(S, k, e)
        for k in s.order:
            for e in ev.get(k, ()): s.entry(S, k, e)

    def exit(s, S, k, e): pass

    def signal(s, S, k, d, **kw):
        if k in S.pos or k in S.gone: S.ignore("pair already open")
        else: S.enter(k, d, **kw)


class S5(Signals):
    name = "Momentum turn with the long trend (MACD, 4-hour)"

    def build(s):
        D = s.D; s.start = []
        for k in range(D.P):
            b = D.bars(k, np.arange(D.H) // 4); c = b.c
            ema = lambda x, n: x.ewm(span=n, adjust=False).mean()
            macd = ema(c, 12) - ema(c, 26); sig = ema(macd, 9); trend = ema(c, 200); pc = c.shift()
            tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
            atr = wilder(tr.to_numpy(), 14); diff = (macd - sig).to_numpy()
            for n in range(600, len(b)):
                j = D.next_slot(k, (int(b.index[n]) + 1) * 4)
                if j is None: continue
                if n == 600: s.start.append(j)
                d = 1 if diff[n] > 0 and diff[n - 1] <= 0 and c.iat[n] > trend.iat[n] else -1 if diff[n] < 0 and diff[n - 1] >= 0 and c.iat[n] < trend.iat[n] else 0
                if d: s.put(k, j, (d, float(atr[n])))

    def entry(s, S, k, e): s.signal(S, k, e[0], dist=1.5 * e[1], tmult=2)


class S6(Rule):
    name = "Follow the central bank that raised rates most"

    def __init__(s, D):
        super().__init__(D)
        s.atr = []
        for k in range(D.P):
            b = D.bars(k, D.day, mid=True); pc = b.c.shift()
            tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
            s.atr.append(pd.Series(wilder(tr.to_numpy(), 20), index=b.index))
        s.act = {i: (date, [float(x[x.index < n].iloc[-1]) for x in s.atr])
                 for i, n, date in month_start_slots(D, lambda n, d: n * 24 + 15) if date >= pd.Timestamp("2013-01-01")}
        s.first = min(s.act)

    def picks(s, date):
        end = pd.Timestamp(date.year, date.month, 1) - pd.Timedelta(days=1)
        now = s.D.rates.loc[:end].iloc[-1]; ago = s.D.rates.loc[:end - pd.DateOffset(years=1)].iloc[-1]
        ccy = [p[:3] if p[3:] == "USD" else p[3:] for p in s.D.pairs]
        ch = [round(float(now[c] - ago[c]), 6) for c in ccy]; out = {}
        if ch.count(max(ch)) == 1: k = ch.index(max(ch)); out[k] = int(s.D.side[k])
        if ch.count(min(ch)) == 1: k = ch.index(min(ch)); out[k] = -int(s.D.side[k])
        return out

    def at_open(s, S, i):
        if i not in s.act: return
        date, atr = s.act[i]; want = s.picks(date)
        for k in sorted(S.pos): S.market_close(S.pos[k], "monthly exit")
        for k in sorted(want): S.enter(k, want[k], dist=2 * atr[k])


class S8(Signals):
    name = "Daily reversal candle (engulfing)"
    order = [1, 5, 2, 0, 4, 3]                      # EURUSD, USDJPY, GBPUSD, AUDUSD, USDCAD, NZDUSD

    def build(s):
        D = s.D; s.start = []
        day = D.t // 86400; day = day + np.where((day + 3) % 7 == 6, 1, 0)             # UTC days; Sunday joins Monday
        for k in range(D.P):
            b = D.bars(k, day); o, c, h, l = (b[x].to_numpy() for x in ("o", "c", "h", "l"))
            for n in range(1, len(b)):
                j = D.next_slot(k, int(b["last"].iat[n]) + 1)
                if j is None: continue
                if n == 1: s.start.append(j)
                if c[n - 1] < o[n - 1] and c[n] > o[n] and c[n] >= o[n - 1]: s.put(k, j, (1, float(min(l[n], l[n - 1]) - 10 * D.pip[k])))
                elif c[n - 1] > o[n - 1] and c[n] < o[n] and c[n] <= o[n - 1]: s.put(k, j, (-1, float(max(h[n], h[n - 1]) + 10 * D.pip[k])))

    def entry(s, S, k, e): s.signal(S, k, e[0], stop=e[1], tmult=2)


class S9(Signals):
    name = "Quick bounce after a sharp move (RSI, 4-hour)"

    def build(s):
        D = s.D; s.start = []; s.block = {}                                             # pair -> (exit side, slot of the stop)
        for k in range(D.P):
            b = D.bars(k, np.arange(D.H) // 4); c = b.c; ch = c.diff()
            up = wilder(ch.clip(lower=0).to_numpy(), 2); down = wilder((-ch).clip(lower=0).to_numpy(), 2)
            with np.errstate(invalid="ignore", divide="ignore"): rsi = 100 * up / (up + down)
            sma200 = c.rolling(200).mean().to_numpy(); sma5 = c.rolling(5).mean().to_numpy(); pc = c.shift()
            tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
            atr = tr.rolling(14).mean().to_numpy()
            for n in range(199, len(b)):
                j = D.next_slot(k, (int(b.index[n]) + 1) * 4)
                if j is None: continue
                if n == 199: s.start.append(j)
                x = c.iat[n]; d = 1 if x > sma200[n] and rsi[n] < 5 else -1 if x < sma200[n] and rsi[n] > 95 else 0
                s.put(k, j, (d, float(atr[n]), bool(x > sma5[n]), bool(x < sma5[n]), int(b["first"].iat[n]), (int(b.index[n]) + 1) * 4))

    def exit(s, S, k, e):
        d, atr, above, below, first, end = e
        p = S.pos.get(k)
        if p is not None and first >= p["i"] and ((p["dir"] > 0 and above) or (p["dir"] < 0 and below)):
            S.market_close(p, "close past 5-bar average")

    def entry(s, S, k, e):
        d, atr, above, below, first, end = e
        if k in s.block:
            side, at = s.block[k]
            if end > at and (above if side > 0 else below): del s.block[k]
            if d: S.ignore("waiting after a stop")
            return
        if d: s.signal(S, k, d, dist=2 * atr)

    def on_exit(s, S, p, why):
        if why == "stop": s.block[p["k"]] = (p["dir"], S.i)


class S10(Rule):
    name = "Buy what is cheap against five years ago"

    def __init__(s, D):
        super().__init__(D); s.act = {}                                                # slot -> {pair: (direction, atr)}
        for k in (D.k("EURUSD"), D.k("GBPUSD"), D.k("USDJPY")):
            daily = D.bars(k, D.day, mid=True); close = pd.Series(daily.c.to_numpy(), D.dates[daily.index])
            h4 = D.bars(k, np.arange(D.H) // 4); pc = h4.c.shift()
            tr = pd.concat([h4.h - h4.l, (h4.h - pc).abs(), (h4.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
            atr = wilder(tr.to_numpy(), 20); last = h4["last"].to_numpy()
            for m in pd.period_range("2012-01", "2022-05", freq="M"):
                # entry: first weekday of month m with an 08:00 UTC candle
                i = next((D.at_utc[epoch(d, 8)] for d in pd.bdate_range(m.start_time, m.end_time.normalize())
                          if epoch(d, 8) in D.at_utc and D.has[k, D.at_utc[epoch(d, 8)]]), None)
                if i is None: continue
                before = close[close.index < m.start_time]; direction, a = 0, np.nan
                if len(before):
                    T = before.index[-1]; lo, hi = T - pd.DateOffset(months=66), T - pd.DateOffset(months=54)
                    if close.index[0] <= lo:
                        avg = close[(close.index > lo) & (close.index <= hi)].mean()
                        direction = 1 if before.iat[-1] < avg else -1 if before.iat[-1] > avg else 0
                        a = float(atr[np.searchsorted(last, i) - 1])                    # last 4-hour candle finished before entry
                s.act.setdefault(i, {})[k] = (direction, a)
        s.first = min(i for i, v in s.act.items() if any(d for d, _ in v.values()))

    def at_open(s, S, i):
        ev = s.act.get(i)
        if not ev: return
        for k in sorted(ev):
            if k in S.pos: S.market_close(S.pos[k], "monthly exit")
        for k in sorted(ev):
            d, a = ev[k]
            if d: S.enter(k, d, dist=2 * a)


RULES = {"S1": S1, "S2": S2, "S3": S3, "S4": S4, "S5": S5, "S6": S6, "S8": S8, "S9": S9, "S10": S10}

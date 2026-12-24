"""Nine textbook rules on recorded hourly bid and ask candles, January 2012 to 31 May 2022.
Rules of the run: discuss-topic-team/judge/VERDICT.md and discuss-topic-team/results/READINGS.md.

  cd forex-agent && python -m fxlab.nine          # all nine, on $1,000 and on $100,000

A small separate simulator: engine.py has no take-profit and cannot open a two-leg trade. Data loading, costs, swap,
pip size and the account limits are those of market.py and engine.py. Every run adds a row to reports/trial_log.csv.
"""
import csv, datetime as dt, fcntl, hashlib, io, json, traceback
from pathlib import Path
import numpy as np, pandas as pd
from . import market as K

END = "2022-05-31"
CUT = pd.Timestamp("2022-06-01")                       # no UTC time at or after this is ever read
OUT = K.ROOT.parent / "discuss-topic-team" / "results"
LOG = K.ROOT / "reports" / "trial_log.csv"
CON, RISK, CAP, DAILY, FLOOR = 100000.0, 0.005, 3.0, 0.02, 820.0
COMM = 2 * K.BASE.comm_side                            # dollars a lot, round trip
ACCOUNTS = (1000, 100000)
EPS = 1e-9                                             # a price exactly at a level has touched it


def load_rates():
    """Policy rates, read line by line and no further than 31 May 2022."""
    keep = []
    with open(K.DATA / "policy_rates.csv") as f:
        keep.append(next(f))
        for line in f:
            if line[:10] > END: break
            keep.append(line)
    r = pd.read_csv(io.StringIO("".join(keep)), index_col=0, parse_dates=True)
    assert r.index.max() <= pd.Timestamp(END)
    return r


class Data:
    """The market as hourly slots. Slot i = server day i // 24, server hour i % 24 (server = New York + 7 hours)."""
    def __init__(s):
        m = K.load(K.PAIRS, K.DEV_START, END, None, res=60)
        assert m.dates.max() <= pd.Timestamp(END)
        s.pairs = m.pairs; s.P = len(m.pairs); s.dates = m.dates
        rates = load_rates(); s.rates = rates
        s.swap = K.swap_table(m, rates, K.BASE); s.nights = K.nights(m)          # [pair, long/short, server day]
        s.t = m.t[::60].copy(); s.H = len(s.t); s.px = m.px[:, :, ::60].copy()
        assert (s.t % 3600 == 0).all()
        s.has = ~np.isnan(s.px[:, 3]); s.utc = pd.DatetimeIndex(pd.to_datetime(s.t, unit="s"))
        assert s.utc[s.has.any(0)].max() < CUT, "a candle after 31 May 2022 was loaded"
        s.conv = np.ones((s.P, s.H))
        for k, p in enumerate(s.pairs):
            if p[:3] == "USD": s.conv[k] = 2 / (s.px[k, 0] + s.px[k, 4])
        s.pip = np.array([K.pip(p) for p in s.pairs]); s.side = np.array([1 if p[3:] == "USD" else -1 for p in s.pairs])
        s.day = np.arange(s.H) // 24; s.shour = np.arange(s.H) % 24
        s.at_utc = {int(v): i for i, v in enumerate(s.t)}

    def k(s, pair): return s.pairs.index(pair)

    def next_slot(s, k, i):
        """First slot at or after i with a candle of pair k (None if there is none)."""
        j = i + int(np.argmax(s.has[k, i:])) if i < s.H else s.H
        return j if j < s.H and s.has[k, j] else None

    def bars(s, k, key, mid=False):
        """Candles grouped by `key` (one number per slot, never decreasing). Index = key; first/last = slot numbers."""
        ix = np.flatnonzero(s.has[k]); kk = key[ix]; a = np.flatnonzero(np.r_[True, kk[1:] != kk[:-1]]); e = np.r_[a[1:], len(kk)] - 1
        x = s.px[k][:, ix]; o, h, l, c = ((x[:4] + x[4:]) / 2) if mid else x[:4]
        return pd.DataFrame({"first": ix[a], "last": ix[e], "o": o[a], "h": np.maximum.reduceat(h, a), "l": np.minimum.reduceat(l, a), "c": c[e]}, index=kk[a])


def wilder(x, n):
    """Wilder average: the plain mean of the first n values, then (old * (n - 1) + new) / n."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan); ok = np.flatnonzero(~np.isnan(x))
    if len(ok) < n: return out
    a = ok[0] + n - 1; out[a] = x[ok[0]:a + 1].mean()
    for i in range(a + 1, len(x)): out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


class Sim:
    def __init__(s, D, rule, account):
        s.D, s.rule, s.account = D, rule, account; s.bal = float(account); s.small = account == 1000
        s.pos = {}; s.pending = {}; s.trades = []; s.refused = {}; s.ignored = {}; s.taken = 0; s.next_id = 0
        s.dead = False; s.blocked = False; s.day_eq = s.bal; s.peak = s.bal; s.fall = 0.0; s.fall_pct = 0.0
        s.lb = np.full(D.P, np.nan); s.la = np.full(D.P, np.nan); s.lc = np.ones(D.P); s.i = 0; s.gone = set()

    # ---- helpers ------------------------------------------------------------------------------------------------
    def count(s, book, why): book[why] = book.get(why, 0) + 1
    def refuse(s, why): s.count(s.refused, why); return False
    def ignore(s, why): s.count(s.ignored, why); return False

    def mark(s, p, q_long, q_short):
        """Value of an open trade if closed at these quotes, commission and interest included."""
        q = q_long if p["dir"] > 0 else q_short
        return (q - p["entry"]) * p["dir"] * p["lots"] * CON * s.lc[p["k"]] + p["swap"] - COMM * p["lots"]

    def equity(s): return s.bal + sum(s.mark(p, s.lb[p["k"]], s.la[p["k"]]) for p in s.pos.values())

    def slip(s, k, kind): return {"market": K.BASE.slip_mkt_pips, "stop": K.BASE.slip_stop_pips, "none": 0.0}[kind] * s.D.pip[k]

    # ---- entries ------------------------------------------------------------------------------------------------
    def limits(s, k, d):
        """Account limits that do not depend on the size. None = may trade."""
        if s.dead: return "account stopped at $820"
        if s.blocked: return "2% daily limit"
        if len(s.pos) >= 2: return "two trades open"
        if any(s.D.side[q] * p["dir"] == s.D.side[k] * d for q, p in s.pos.items()): return "same dollar side"
        return None

    def notional(s): return sum(p["lots"] * CON * s.lc[q] * (s.lb[q] + s.la[q]) / 2 for q, p in s.pos.items())

    def size(s, k, d, fill, stop):
        """Lots at 0.5% risk, cut to the 3x cap, then the room check. 0 = refused."""
        e = s.equity(); per_lot = abs(fill - stop) * CON * s.lc[k] + COMM
        lots = np.floor(e * RISK / per_lot * 100 + 1e-9) / 100
        if lots < 0.01: s.refuse("too big for the account"); return 0.0
        room = CAP * e - s.notional()
        lots = min(lots, np.floor(room / (CON * s.lc[k] * (s.lb[k] + s.la[k]) / 2) * 100 + 1e-9) / 100)
        if lots < 0.01: s.refuse("3x position cap"); return 0.0
        stopped = s.bal + sum((p["stop"] - p["entry"]) * p["dir"] * p["lots"] * CON * s.lc[q] - COMM * p["lots"] + p["swap"] for q, p in s.pos.items())
        after = stopped - lots * per_lot
        if after < (1 - DAILY) * s.day_eq - 1e-9 or (s.small and after < FLOOR): s.refuse("no room under the loss limits"); return 0.0
        return float(lots)

    def add(s, k, d, lots, fill, stop, target, kind, tid=None):
        if tid is None: tid = s.next_id; s.next_id += 1; s.taken += 1
        i = s.i
        p = {"id": tid, "k": k, "dir": d, "lots": lots, "entry": fill, "stop": stop, "stop0": stop, "target": target, "i": i, "swap": 0.0, "kill": None,
             "slip_in": s.slip(k, kind), "half_in": (s.D.px[k, 4, i] - s.D.px[k, 0, i]) / 2, "entry_kind": kind, "best": None, "exit_by": None, "both": False}
        s.pos[k] = p; return p

    def enter(s, k, d, dist=None, stop=None, tmult=None):
        """Market order at this hour's open."""
        D, i = s.D, s.i
        if not D.has[k, i]: return None
        if k in s.pos: s.ignore("pair already open"); return None
        why = s.limits(k, d)
        if why: s.refuse(why); return None
        fill = (D.px[k, 4, i] if d > 0 else D.px[k, 0, i]) + d * s.slip(k, "market")
        if stop is None: stop = fill - d * dist
        if d * ((D.px[k, 0, i] if d > 0 else D.px[k, 4, i]) - stop) <= EPS: s.ignore("stop already passed at the open"); return None
        lots = s.size(k, d, fill, stop)
        if not lots: return None
        target = None if tmult is None else fill + d * tmult * abs(fill - stop)
        return s.add(k, d, lots, fill, stop, target, "market")

    # ---- exits --------------------------------------------------------------------------------------------------
    def close(s, p, raw, kind, why, at):
        """raw = price before slippage. at = open, inside or close."""
        D, i, k, d = s.D, s.i, p["k"], p["dir"]; out = raw - d * s.slip(k, kind)
        v = p["lots"] * CON * s.lc[k]; gross = (out - p["entry"]) * d * v; com = COMM * p["lots"]; net = gross - com + p["swap"]; s.bal += net
        half = (D.px[k, 4, i] - D.px[k, 0, i]) / 2
        s.trades.append({"id": p["id"], "pair": D.pairs[k], "entry_time": D.utc[p["i"]].isoformat(), "exit_time": D.utc[i].isoformat(),
                         "direction": "buy" if d > 0 else "sell", "lots": round(p["lots"], 2), "entry": p["entry"], "stop": p["stop0"], "last_stop": p["stop"],
                         "target": p["target"], "exit": out, "reason": why, "entry_order": p["entry_kind"], "exit_at": at, "usd_per_quote": s.lc[k],
                         "spread_cost": (p["half_in"] + half) * v, "commission_cost": com, "slippage_cost": (p["slip_in"] + s.slip(k, kind)) * v,
                         "interest_cost": -p["swap"], "profit": net})
        del s.pos[k]; s.rule.on_exit(s, p, why)

    def market_close(s, p, why):
        """Rule exit at this hour's open. With no candle here, at the pair's next one."""
        D, i, k = s.D, s.i, p["k"]
        if not D.has[k, i]: p["kill"] = why; return
        raw = D.px[k, 0, i] if p["dir"] > 0 else D.px[k, 4, i]
        if p["target"] is not None and p["dir"] * (raw - p["target"]) >= -EPS: s.close(p, p["target"], "none", "target", "open")
        else: s.close(p, raw, "market", why, "open")
        s.gone.add(k)

    # ---- the loop -----------------------------------------------------------------------------------------------
    def run(s):
        D = s.D; cur = -1
        for i in range(D.H):
            s.i = i; here = [k for k in range(D.P) if D.has[k, i]]
            if not here: continue
            for k in here: s.lc[k] = D.conv[k, i]; s.lb[k] = D.px[k, 0, i]; s.la[k] = D.px[k, 4, i]
            if D.day[i] != cur:                                                   # new server day: interest, day-start equity
                first = cur + 1; cur = int(D.day[i])
                for p in s.pos.values():
                    for n in range(first, cur + 1): p["swap"] += D.swap[p["k"], 0 if p["dir"] > 0 else 1, n] * p["lots"] * D.nights[n]
                s.day_eq = s.equity(); s.blocked = False
            s.gone = set()
            for k in sorted(s.pos):                                               # forced exits and stops gapped at the open
                p = s.pos.get(k)
                if p is None or not D.has[k, i]: continue
                raw = D.px[k, 0, i] if p["dir"] > 0 else D.px[k, 4, i]
                if p["dir"] * (raw - p["stop"]) <= EPS: s.close(p, raw, "stop", "stop" if p["stop"] == p["stop0"] else "trailing stop", "open"); s.gone.add(k)
                elif p["kill"]: s.close(p, raw, "market", p["kill"], "open"); s.gone.add(k)
            s.rule.at_open(s, i)                                                  # rule exits, then entries
            if s.pending: s.rule.fill_pending(s, i)
            for k in sorted(s.pos):                                               # stop first, then target
                p = s.pos.get(k)
                if p is None or not D.has[k, i]: continue
                d = p["dir"]; lo, hi = (D.px[k, 2, i], D.px[k, 1, i]) if d > 0 else (D.px[k, 6, i], D.px[k, 5, i])
                if p["both"]: s.close(p, p["stop"], "stop", "both entries in one candle", "inside")
                elif (lo <= p["stop"] + EPS) if d > 0 else (hi >= p["stop"] - EPS):
                    s.close(p, p["stop"], "stop", "stop" if p["stop"] == p["stop0"] else "trailing stop", "inside")
                elif p["target"] is not None and ((hi >= p["target"] - EPS) if d > 0 else (lo <= p["target"] + EPS)):
                    s.close(p, p["target"], "none", "target", "inside")
            low = s.bal                                                           # worst price inside the hour
            for k, p in s.pos.items():
                on = D.has[k, i]
                low += s.mark(p, D.px[k, 2, i] if on else s.lb[k], D.px[k, 5, i] if on else s.la[k])
            for k in here: s.lb[k] = D.px[k, 3, i]; s.la[k] = D.px[k, 7, i]
            eq = s.equity()
            s.fall = max(s.fall, s.peak - low); s.fall_pct = max(s.fall_pct, 1 - low / s.peak); s.peak = max(s.peak, eq)
            why = None
            if s.small and low <= FLOOR and not s.dead: why = "total stop $820"; s.dead = True
            elif low <= (1 - DAILY) * s.day_eq and not s.blocked: why = "2% daily limit"; s.blocked = True
            if why:
                s.pending = {}
                for p in s.pos.values(): p["kill"] = why
            s.rule.at_close(s, i)
        for k in sorted(s.pos):                                                   # end of data: last real price
            s.i = int(np.flatnonzero(D.has[k])[-1]); p = s.pos[k]; s.lc[k] = D.conv[k, s.i]
            s.close(p, D.px[k, 3, s.i] if p["dir"] > 0 else D.px[k, 7, s.i], "market", "end of data", "close")
        return s


def summary(D, sim, first):
    t = pd.DataFrame(sim.trades); start = D.utc[first].normalize(); end = pd.Timestamp(END); years = (end - start).days / 365.25
    out = {"trades": 0, "signals_refused": sum(sim.refused.values()), "refused_why": sim.refused, "ignored_by_rule": sim.ignored,
           "first_possible_trade": str(start.date()), "years_covered": round(years, 2), "win_rate": None, "net_profit": 0.0, "profit_a_year": 0.0,
           "worst_fall": round(sim.fall, 2), "worst_fall_pct": round(100 * sim.fall_pct, 2), "won_per_1_lost": None, "t_value": None,
           "good_years": 0, "calendar_years": end.year - start.year + 1, "account_stopped": sim.dead}
    out["skipped_pct"] = round(100 * out["signals_refused"] / max(1, out["signals_refused"] + sim.taken), 1)
    if not len(t): return out
    t["exit_time"] = pd.to_datetime(t.exit_time)
    g = t.groupby("id").agg(profit=("profit", "sum"), exit_time=("exit_time", "max"))          # a two-leg trade is one trade
    w = g.profit[g.profit > 0].sum(); l = -g.profit[g.profit < 0].sum()
    months = pd.period_range(start, end, freq="M")
    mo = g.profit.groupby(g.exit_time.dt.to_period("M")).sum().reindex(months, fill_value=0.0)
    yr = g.profit.groupby(g.exit_time.dt.year).sum()
    out.update(trades=len(g), win_rate=round(float((g.profit > 0).mean()), 4), net_profit=round(float(g.profit.sum()), 2),
               profit_a_year=round(float(g.profit.sum() / years), 2), won_per_1_lost=None if l == 0 else round(float(w / l), 3),
               t_value=None if len(mo) < 2 or mo.std() == 0 else round(float(mo.mean() / mo.std() * len(mo) ** .5), 3),
               good_years=int((yr > 0).sum()))
    return out


def code_version():
    h = hashlib.sha256()
    for f in ("nine.py", "nine_rules.py"): h.update((K.ROOT / "fxlab" / f).read_bytes())
    return h.hexdigest()[:12]


def log(**kw):
    with open(LOG, "a+", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); rows = list(csv.reader(f)); cols = rows[0]; n = int(rows[-1][0]) + 1 if len(rows) > 1 else 1
        csv.DictWriter(f, cols).writerow({"run": n, "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "code": code_version(),
                                          "round": "nine", "from": K.DEV_START, "to": END, "costs": "normal", "candles": "H1", **kw})


def verdict(r):
    """The five pass numbers of the verdict, on the $1,000 run. The first one missed is named."""
    if r["trades"] == 0: return "FAIL: no trades"
    if r["trades"] < 200: return "FAIL: under 200 trades"
    if r["won_per_1_lost"] is not None and r["won_per_1_lost"] < 1.20: return "FAIL: under $1.20 won per $1 lost"
    if r["worst_fall"] >= 100: return "FAIL: worst fall $100 or more"
    if r["profit_a_year"] <= 43: return "FAIL: $43 a year or less"
    if r["t_value"] is None or r["t_value"] < 2.8: return "FAIL: could be luck (t under 2.8)"
    return "PASS"


def money(x): return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def table(res, names):
    def key(seat):
        r = res[seat]["1000"]
        return (1, r["net_profit"] / r["worst_fall"]) if r["trades"] and r["worst_fall"] > 0 else (0, 0)
    L = ["# Nine strategies, January 2012 to May 2022, after all costs", "",
         "Every number in the table is TESTED: script `forex-agent/fxlab/nine.py` (rules in `nine_rules.py`), data `forex-agent/data/h1/*.parquet` "
         "(Dukascopy hourly bid and ask) and `forex-agent/data/policy_rates.csv`.", "",
         "| Strategy and verdict | Trades (% skipped) | Win rate | $1,000: profit total / a year | Worst fall | Won per $1 lost | $100,000: a year / won per $1 |",
         "|---|---|---|---|---|---|---|"]
    for seat in sorted(res, key=key, reverse=True):
        a, b = res[seat]["1000"], res[seat]["100000"]
        pf = lambda r: "-" if r["won_per_1_lost"] is None else f"${r['won_per_1_lost']:.2f}"
        wr = "-" if a["win_rate"] is None else f"{100 * a['win_rate']:.0f}%"
        L.append(f"| {names[seat]} - **{verdict(a)}** | {a['trades']} ({a['skipped_pct']:.0f}%) | {wr} | {money(a['net_profit'])} / {money(a['profit_a_year'])} | "
                 f"{money(a['worst_fall'])} | {pf(a)} | {money(b['profit_a_year'])} / {pf(b)} |")
    L += ["", "Treasury bills earn about $43 a year on $1,000. SOURCED: https://www.federalreserve.gov/releases/h15", ""]
    return "\n".join(L)


def main():
    from . import nine_rules as R
    OUT.mkdir(exist_ok=True)
    try:
        D = Data()
    except Exception:
        log(strategy="nine rules", setting="load data", result="broken: " + traceback.format_exc(limit=1).splitlines()[-1]); raise
    res = {}
    for seat, cls in R.RULES.items():
        res[seat] = {}
        for account in ACCOUNTS:
            ledger = "B" if account == 1000 else "A"
            try:
                sim = Sim(D, cls(D), account).run(); r = summary(D, sim, sim.rule.first)
                pd.DataFrame(sim.trades, columns=R.COLS).to_csv(OUT / f"trades_{seat}_{account}.csv", index=False, float_format="%.10g")
            except Exception:
                log(strategy=seat, setting=cls.name, ledger=ledger, result="broken: " + traceback.format_exc(limit=1).splitlines()[-1]); raise
            res[seat][str(account)] = r
            log(strategy=seat, setting=cls.name, ledger=ledger, trades=r["trades"], bets=r["trades"], net_usd=r["net_profit"], profit_factor=r["won_per_1_lost"],
                max_drawdown_usd=r["worst_fall"], max_drawdown_pct=r["worst_fall_pct"], hit_820=r["account_stopped"], score=r["t_value"],
                too_big_share=round(sim.refused.get("too big for the account", 0) / max(1, r["signals_refused"] + sim.taken), 4),
                reason="topic team nine rules; score column = t value", result="ok")
            print(seat, account, r["trades"], r["net_profit"], r["profit_a_year"], r["worst_fall"], r["won_per_1_lost"], r["t_value"], sim.refused, sim.ignored, flush=True)
    for seat in res: res[seat]["1000"]["verdict"] = verdict(res[seat]["1000"])
    import holidays
    (OUT / "summary.json").write_text(json.dumps({"data_to": END, "code": code_version(), "holidays_version": holidays.__version__,
                                                  "names": {k: v.name for k, v in R.RULES.items()}, "rules": res}, indent=1))
    (OUT / "TABLE.md").write_text(table(res, {k: v.name for k, v in R.RULES.items()}))


if __name__ == "__main__": main()

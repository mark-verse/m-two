"""The development contest, judge/PROTOCOL.md section 7 with AMENDMENT_1.md. Reads only recorded candles up to 2022-05-31.
T, R, F and B run on hourly candles. C runs once, alone, on EURUSD minute candles (AMENDMENT_1, section 4).

  python -m fxlab.contest --round 1                 # all settings, walk-forward, gates, ranking
  python -m fxlab.contest --round 1 --winner T      # daily-behaviour test (7.10) for the winner
  python -m fxlab.contest --clock                   # the one run of C, when its files are complete
  python -m fxlab.contest --round 1 --recheck T 0.4 # gates 2 to 4 again with D = 0.4 pips taken off every exit (6.4)
Every run adds a row to reports/trial_log.csv. Rows are never deleted.
"""
import argparse, csv, datetime as dt, fcntl, hashlib, json, os, traceback
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import numpy as np, pandas as pd
from . import engine as E, market as K, rates as RT, strategies as S

REP = K.ROOT / "reports"; LOG = REP / "trial_log.csv"
LOGCOLS = ["run", "utc", "code", "round", "strategy", "setting", "from", "to", "ledger", "costs", "trades", "bets", "net_usd", "profit_factor",
           "max_drawdown_usd", "max_drawdown_pct", "hit_820", "score", "too_big_share", "reason", "result", "candles"]
YEARS = range(2015, 2023); BARS = {1: 190, 2: 195, 3: 198}; RES_MIN = 60; HOURLY = "TRFB"; FINAL = "2022-06-01"


def code_version():
    h = hashlib.sha256()
    for f in ("engine", "market", "strategies", "contest"): h.update((K.ROOT / "fxlab" / f"{f}.py").read_bytes())
    return h.hexdigest()[:12]


def log(**k):
    k.setdefault("candles", "H1" if RES_MIN == 60 else "M1")
    REP.mkdir(exist_ok=True)
    with open(LOG, "a+", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); n = sum(1 for _ in f); w = csv.DictWriter(f, LOGCOLS)
        if n == 0: w.writeheader(); n = 1
        w.writerow({"run": n, "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "code": code_version(), **k}); f.flush()


class Lab:
    """Recorded market + costs + orders of every setting. Built once, then shared by all worker processes."""
    def __init__(s, book, start=K.DEV_START, end=None, pairs=None, folder=None, res=1):
        s.m = m = K.load(pairs or K.PAIRS, start, end, folder, res); s.c = S.Ctx(m); s.pip = np.array([K.pip(p) for p in m.pairs])
        s.side = np.array([1 if p[3:] == "USD" else -1 for p in m.pairs]); s.nights = K.nights(m); r = RT.load()
        s.px = {c.name: K.priced(m, c) for c in (K.BASE, K.STRESS)}; s.swap = {c.name: K.swap_table(m, r, c) for c in (K.BASE, K.STRESS)}
        s.trail = S.trails(s.c); s.sets = []; s.orders = []; s.no_price = []; s.end = len(m.t)
        for name, (fn, grid) in book.items():
            for g in grid:
                n0 = s.c.no_price; k = len(s.sets); s.sets.append((name, g)); s.orders.append(S.table(fn(s.c, **g), k)); s.no_price.append(s.c.no_price - n0)

    def run(s, orders, ledger="B", costs=K.BASE, start=None, target=0, reset=(), exit_worse=0.0):
        m = s.m; a = 0 if start is None else m.ix(start); rs = np.zeros(len(m.dates), "i8"); rs[[m.d(x) for x in reset]] = 1
        if len(orders): orders = orders[np.lexsort((orders[:, E.O_PAIR], orders[:, E.O_SPREAD] / orders[:, E.O_SLD], orders[:, E.O_I0]))]
        tr, eq, du, dp, worst, skips, dead = E.run(s.px[costs.name], m.conv, m.day, s.nights, rs, s.swap[costs.name], orders, *s.trail, s.pip, s.side,
            costs.slip_mkt_pips, costs.slip_stop_pips, costs.quiet_mult, int(m.res == 60), exit_worse, costs.comm_side, 1000.0 if ledger == "B" else 1e5, 0.005,
            820.0 if ledger == "B" else 0.0, True, target, a, s.end)
        return Run(s, tr, eq, du, dp, worst, skips, dead, 1000.0 if ledger == "B" else 1e5, a // K.DAY, int((orders[:, E.O_I0] >= a).sum()) if len(orders) else 0)


class Run:
    def __init__(s, lab, tr, eq, du, dp, worst, skips, dead, bal0, d0, signals):
        s.lab, s.eq, s.du, s.dp, s.worst, s.dead, s.bal0, s.d0, s.signals = lab, eq, du, dp, worst, dead, bal0, d0, signals
        s.skips = dict(zip(E.SKIPS, skips.tolist())); s.t = E.table(tr, lab.m); s.bets = E.bets(s.t)
        s.net = float(eq[-1] - bal0); s.ddu = float(np.nanmax(du[d0:])); s.ddp = float(np.nanmax(dp[d0:]))
    def score(s, d=-1): return (s.eq[d] - s.bal0) / max(10.0 * s.bal0 / 1000, s.du[d])
    def pf(s): w = s.t.net[s.t.net > 0].sum(); l = -s.t.net[s.t.net < 0].sum(); return float(w / l) if l > 0 else float("nan")
    def yearly(s):
        e = pd.Series(s.eq, s.lab.m.dates).iloc[s.d0:].ffill(); y = e.groupby(e.index.year).last(); return (y - y.shift().fillna(s.bal0)).round(2)
    def monthly(s):
        e = pd.Series(s.eq, s.lab.m.dates).iloc[s.d0:].ffill(); y = e.groupby(e.index.to_period("M")).last(); return y - y.shift().fillna(s.bal0)
    def too_big(s): return s.skips["too_big"] / s.signals if s.signals else 0.0
    def row(s): return dict(trades=len(s.t), bets=len(s.bets), net_usd=round(s.net, 2), profit_factor=round(s.pf(), 4), max_drawdown_usd=round(s.ddu, 2),
                            max_drawdown_pct=round(100 * s.ddp, 2), hit_820=s.dead >= 0, score=round(float(s.score()), 4), too_big_share=round(s.too_big(), 4), result="ok")


LAB = None
def _setting(k):
    name, g = LAB.sets[k]; out = {}
    for led in "BA":
        base = dict(strategy=name, setting=json.dumps(g), ledger=led, costs="normal", reason="7.1 setting run", **{"from": K.DEV_START, "to": K.DEV_END, "round": ROUND})
        try: r = LAB.run(LAB.orders[k], led); log(**base, **r.row())
        except Exception as e: log(**base, result="CRASH " + repr(e)[:200]); traceback.print_exc(); raise
        if led == "B": out = dict(k=k, eq=r.eq, du=r.du, dead=r.dead, opened=np.sort(r.t.day.to_numpy()), row=r.row(), reasons=r.t.groupby("reason").net.agg(["size", "sum"]).to_dict())
        else: out["rowA"] = r.row()
    return out


def pick(lab, res, name, date):
    """7.3: best setting by score on data before `date` (exclusive), or None."""
    d = lab.m.d(date) - 1; t0 = pd.Timestamp(date); yrs = t0.year - 2012 + (t0.month - 1) / 12; best = None
    for r in res:
        if lab.sets[r["k"]][0] != name or 0 <= r["dead"] <= d: continue
        sc = (r["eq"][d] - 1000) / max(10.0, r["du"][d]); n = np.searchsorted(r["opened"], d, side="right")
        if sc > 0 and n >= 20 * yrs - 1e-9 and (best is None or sc > best[1]): best = (r["k"], float(sc))
    return best


def joined_orders(lab, picks):
    """One stream of orders that switches setting on the first trading day of each year."""
    parts = []
    for y, k in picks.items():
        if k is None: continue
        o = lab.orders[k]; a, b = lab.m.ix(f"{y}-01-01"), min(lab.m.ix(f"{y + 1}-01-01"), lab.end); parts.append(o[(o[:, E.O_I0] >= a) & (o[:, E.O_I0] < b)])
    return np.concatenate(parts) if parts else np.zeros((0, E.NCOL))


def wrong_clock(lab, t, kind, first="2015-01-01"):
    """7.6. Returns (G, the 200 G values of the shifted copies). Real mids only."""
    m, D = lab.m, K.DAY; n_s = 200; S_ = np.arange(61, 261) if kind == "T" else np.arange(11, 211); M_ = np.arange(90, 1285, 6); G = 0.0; C = np.zeros(n_s); d1 = m.d(first)
    assert len(M_) == n_s and len(S_) == n_s
    for p in sorted(t.pair.unique()):
        b = lab.c.bars(p, 1440); days = b.day.to_numpy(); A = K.atr(b, 20).shift().to_numpy(); w0 = np.searchsorted(days, d1); W = days[w0:]; AW = A[w0:]; n = len(W)
        mo, mc = K.last_mid(m, p); x = t[t.pair == p]; i, j, d = x.i_in.to_numpy(), x.i_out.to_numpy(), x.dir.to_numpy()
        if m.res == 60: j = j // 60 * 60                                       # the first minute of an hour carries that hour's open and close
        stopped = x.reason.to_numpy() == 1 if m.res == 60 else np.ones(len(x), bool)     # AMENDMENT_1, 3.9: close of the exit hour after a stop, else its open
        out = lambda ix: np.where(stopped, mc[ix], mo[ix])
        pe = np.searchsorted(W, i // D); px = np.searchsorted(W, j // D); G += float((d * (out(j) - mo[i]) / AW[pe]).sum())
        for q in range(n_s):
            a, z, mi, mj = pe.copy(), px.copy(), i % D, j % D
            if kind == "C":
                mi, mj = (mi + M_[q]) % D, (mj + M_[q]) % D; z = a + (mj < mi)
            else: a, z = a + S_[q], z + S_[q]
            over = a >= n; a[over] -= n; z[over] -= n; stra = z >= n; z[stra] -= a[stra]; a[stra] = 0
            C[q] += float((d * (out(W[z] * D + mj) - mo[W[a] * D + mi]) / AW[a]).sum())
    return G, C


def join(name):
    """Walk-forward record of one strategy with every gate of 7.5."""
    lab, res = LAB, RES; picks = {}; info = {}
    for y in YEARS: b = pick(lab, res, name, f"{y}-01-01"); picks[y] = b and b[0]; info[y] = {"setting": lab.sets[b[0]][1], "score": round(b[1], 3)} if b else None
    o = joined_orders(lab, picks); out = {"strategy": name, "picks": info, "picks_k": picks}; kw = dict(strategy=name, ledger="B", reason="7.3 joined run", setting=json.dumps(info), **{"from": "2015-01-01", "to": K.DEV_END, "round": ROUND})
    r = lab.run(o, start="2015-01-01"); log(costs="normal", **kw, **r.row()); st = lab.run(o, costs=K.STRESS, start="2015-01-01"); log(costs="stress", **kw, **st.row())
    A = lab.run(o, "A", start="2015-01-01"); log(costs="normal", **{**kw, "ledger": "A"}, **A.row())
    G, C = wrong_clock(lab, r.t, name) if len(r.t) else (0.0, np.zeros(200)); beats = int((G > C).sum()); fin = pick(lab, res, name, FINAL); bar = 198 if name == "C" else BARS[ROUND]
    y = r.yearly()
    out |= dict(row=r.row(), stress=st.row(), ledgerA=A.row(), G=G, wrong_clock_beaten=beats, yearly=y.to_dict(), positive_years=int((y > 0).sum()), skips=r.skips, signals=r.signals, no_price=int(sum(lab.no_price[k] for k in set(picks.values()) if k is not None)),
                final=fin and {"k": fin[0], "setting": lab.sets[fin[0]][1], "score": fin[1]}, monthly=r.monthly().round(4).tolist(),
                gates={"1 at least 200 bets": len(r.bets) >= 200, "2 net profit above 0": r.net > 0, "3 drawdown under 20%, 820 not hit": r.ddp < .2 and r.dead < 0,
                       "4 stress profit above 0, 820 not hit": st.net > 0 and st.dead < 0, f"5 beats {bar} of 200 wrong clocks": beats >= bar, "final setting exists": fin is not None})
    out["qualifies"] = all(out["gates"].values()); r.t.to_csv(REP / f"{TAG()}_trades_{name}.csv", index=False)
    pd.DataFrame({"date": lab.m.dates[r.d0:], "equity": r.eq[r.d0:]}).to_csv(REP / f"{TAG()}_equity_{name}.csv", index=False); return out


def rank(q):
    q = sorted(q, key=lambda r: -r["row"]["score"])
    if len(q) > 1 and q[1]["row"]["score"] >= 0.9 * q[0]["row"]["score"] and (q[1]["positive_years"], q[1]["row"]["bets"]) > (q[0]["positive_years"], q[0]["row"]["bets"]): q[0], q[1] = q[1], q[0]
    return q


def pairs(lab, q):
    out = []
    for i in range(len(q)):
        for j in range(i + 1, len(q)):
            a, b = q[i], q[j]; x, y = np.array(a["monthly"]), np.array(b["monthly"]); cor = float(np.corrcoef(x, y)[0, 1]); both = float(((x < 0) & (y < 0)).mean())
            rec = dict(pair=a["strategy"] + "+" + b["strategy"], correlation=cor, both_lose_share=both, ok=False)
            if cor < 0.2 and both < 0.3:
                o = np.concatenate([joined_orders(lab, a["picks_k"]), joined_orders(lab, b["picks_k"])]); kw = dict(strategy=rec["pair"], ledger="B", setting="each its own yearly settings", reason="7.8 pair", **{"from": "2015-01-01", "to": K.DEV_END, "round": ROUND})
                r = lab.run(o, start="2015-01-01"); log(costs="normal", **kw, **r.row()); s = lab.run(o, costs=K.STRESS, start="2015-01-01"); log(costs="stress", **kw, **s.row())
                rec |= dict(row=r.row(), stress=s.row(), ok=bool(r.score() >= 1.1 * max(a["row"]["score"], b["row"]["score"]) and len(r.bets) >= 200 and r.net > 0 and r.ddp < .2 and r.dead < 0 and s.net > 0 and s.dead < 0))
            out.append(rec)
    return out


def daily_behaviour(lab, o, name):
    """7.10, on the winner's joined run."""
    out = []
    for mode, text in ((0, "no daily target"), (1, "close all at +1%"), (2, "no new trades after +1%")):
        kw = dict(strategy=name, ledger="B", setting=text, reason="7.10 daily behaviour", **{"from": "2015-01-01", "to": K.DEV_END, "round": ROUND})
        r = lab.run(o, start="2015-01-01", target=mode); log(costs="normal", **kw, **r.row()); s = lab.run(o, costs=K.STRESS, start="2015-01-01", target=mode); log(costs="stress", **kw, **s.row())
        h = lab.run(o, start="2015-01-01", target=mode, reset=["2019-01-01"]); e = lab.m.d("2019-01-01") - 1
        p1 = (h.eq[e] - 1000) / max(10, h.du[e]); p2 = (h.eq[-1] - h.eq[e]) / max(10, h.du[-1])
        out.append(dict(mode=text, row=r.row(), stress=s.row(), score_2015_2018=float(p1), score_2019_2022=float(p2), gates=bool(len(r.bets) >= 200 and r.net > 0 and r.ddp < .2 and r.dead < 0 and s.net > 0 and s.dead < 0)))
    b = out[0]
    for x in out[1:]: x["replaces_default"] = bool(x["row"]["score"] >= 1.1 * b["row"]["score"] and x["score_2015_2018"] > b["score_2015_2018"] and x["score_2019_2022"] > b["score_2019_2022"] and x["gates"])
    return out


ROUND = 1; RES = None
def TAG(): return f"round{ROUND}" if RES_MIN == 60 else "clock"
def book_for(round_):
    book = {k: (f, list(g)) for k, (f, g) in S.ROUND1.items() if k in HOURLY}
    for r in range(2, round_ + 1):
        for k, (f, extra) in getattr(S, f"ROUND{r}").items(): book[k] = (f, book[k][1] + extra)
    for k, n in dict(T=18, R=18, F=18, B=18).items(): assert len(book[k][1]) <= n, f"{k} is over its cap"
    return book


def main():
    global LAB, RES, ROUND, RES_MIN
    ap = argparse.ArgumentParser(); ap.add_argument("--round", type=int, default=1); ap.add_argument("--winner"); ap.add_argument("--clock", action="store_true"); ap.add_argument("--recheck", nargs=2)
    a = ap.parse_args(); ROUND = a.round; REP.mkdir(exist_ok=True); RES_MIN = 1 if a.clock else 60
    assert not (a.clock and (REP / "clock.json").exists()), "C runs once"
    LAB = Lab({"C": S.ROUND1["C"]}, pairs=["EURUSD"]) if a.clock else Lab(book_for(ROUND), pairs=K.usable_pairs(), res=60); print(f"data {LAB.m.dates[0].date()} to {LAB.m.dates[-1].date()}, {len(LAB.sets)} settings, code {code_version()}", flush=True); fk = mp.get_context("fork")
    with ProcessPoolExecutor(4, fk) as ex: RES = list(ex.map(_setting, range(len(LAB.sets))))
    if a.recheck:
        old = {r["strategy"]: r for r in json.loads((REP / f"round{ROUND}.json").read_text())["strategies"]}; w, D = a.recheck[0], max(0.0, float(a.recheck[1])); out = {"winner": w, "D_pips": D}
        o = np.concatenate([joined_orders(LAB, {int(y): k for y, k in old[x]["picks_k"].items()}) for x in w.split("+")])
        for c in (K.BASE, K.STRESS): r = LAB.run(o, costs=c, start="2015-01-01", exit_worse=D); log(strategy=w, ledger="B", setting=f"exits {D} pips worse", reason="6.4 tick correction", costs=c.name, round=ROUND, **{"from": "2015-01-01", "to": K.DEV_END}, **r.row()); out[c.name] = r.row()
        out["gates_2_to_4"] = bool(out["normal"]["net_usd"] > 0 and out["normal"]["max_drawdown_pct"] < 20 and not out["normal"]["hit_820"] and out["stress"]["net_usd"] > 0 and not out["stress"]["hit_820"])
        (REP / f"round{ROUND}_recheck_{w}.json").write_text(json.dumps(out, indent=1, default=float)); print(json.dumps(out, indent=1, default=float)); return
    if a.winner:
        old = {r["strategy"]: r for r in json.loads((REP / f"round{ROUND}.json").read_text())["strategies"]}
        o = np.concatenate([joined_orders(LAB, {int(y): k for y, k in old[w]["picks_k"].items()}) for w in a.winner.split("+")])
        out = daily_behaviour(LAB, o, a.winner); (REP / f"round{ROUND}_daily.json").write_text(json.dumps(out, indent=1, default=float)); print(json.dumps(out, indent=1, default=float)); return
    with ProcessPoolExecutor(4, fk) as ex: J = list(ex.map(join, dict.fromkeys(n for n, _ in LAB.sets)))
    q = rank([r for r in J if r["qualifies"]]); P = pairs(LAB, q)
    settings = [dict(strategy=LAB.sets[r["k"]][0], setting=LAB.sets[r["k"]][1], **{"B_" + k: v for k, v in r["row"].items()}, **{"A_" + k: v for k, v in r["rowA"].items()}) for r in RES]
    pd.DataFrame(settings).to_csv(REP / f"{TAG()}_settings.csv", index=False)
    (REP / f"{TAG()}.json").write_text(json.dumps({"round": ROUND, "candles": "H1" if RES_MIN == 60 else "M1", "pairs_used": LAB.m.pairs, "code": code_version(), "candles_outside_weekdays": LAB.m.meta, "strategies": J, "ranking": [r["strategy"] for r in q], "pairs": P}, indent=1, default=lambda v: v.item() if hasattr(v, "item") else str(v)))
    for r in J: print(r["strategy"], "QUALIFIES" if r["qualifies"] else "fails", r["row"], "stress", r["stress"]["net_usd"], "clocks", r["wrong_clock_beaten"], [g for g, ok in r["gates"].items() if not ok], flush=True)
    print("ranking", [r["strategy"] for r in q], "pairs", P)


if __name__ == "__main__": main()

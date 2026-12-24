"""Last 12 months only (19 December 2025 to 18 December 2026), asked for by the user on 24 December 2026.

  python -m fxlab.lastyear normal     # every rule and setting we have, unchanged, at 0.5% risk, on $1,000 and $100,000
  python -m fxlab.lastyear bigger     # the same on $1,000 at bigger risk, stopping for good at a $200 loss
  python -m fxlab.lastyear check      # the best ones of `bigger`, same setting and risk, in each full year 2013 to 2021
  python -m fxlab.lastyear buildc     # one-minute EURUSD candles of the period, for strategy C

Earlier prices are read only so that averages can start; no trade is opened before START and no result for June 2022 to
18 December 2025 is computed or printed. Rules and settings are the ones already written (strategies.py, nine_rules.py): only
dates and size are changed, by exact text replacement that stops if the text is not found. Every run goes to trial_log.csv.
"""
import csv, datetime as dt, fcntl, itertools, json, multiprocessing as mp, shutil, sys, types
import numpy as np, pandas as pd
from . import contest as C, dukascopy as DK, engine as E, market as K, nine as N, strategies as S

START, END = "2025-12-19", "2026-12-18"
OUT = K.ROOT.parent / "last-year"; M1LY = K.DATA / "m1_lastyear"
RISKS = (0.005, 0.01, 0.02, 0.03, 0.05, 0.10, 0.20)
SRC = K.ROOT / "fxlab"


def swap_text(name, pairs, **ns):
    """The source of one of our files with exact replacements, as a new module. The file itself is not touched."""
    s = (SRC / f"{name}.py").read_text()
    for a, b, n in pairs:
        assert s.count(a) == n, (name, a, s.count(a)); s = s.replace(a, b)
    m = types.ModuleType(f"fxlab.{name}_ly"); m.__package__ = "fxlab"; m.__file__ = str(SRC / f"{name}.py"); m.__dict__.update(ns); sys.modules[m.__name__] = m
    exec(compile(s, f"{name}_ly", "exec"), m.__dict__); return m


def nine_for(first, last, load_from, risk=0.005, big=False):
    """nine.py and nine_rules.py for the server dates first..last. big = no 3x cap or daily limit, stop for good at $800."""
    n = swap_text("nine", [('END = "2022-05-31"', f'END = "{last}"', 1), ('CUT = pd.Timestamp("2022-06-01")', f'CUT = pd.Timestamp("{last}") + pd.Timedelta(days=1)', 1),
                           ("K.load(K.PAIRS, K.DEV_START, END", f'K.load(K.PAIRS, "{load_from}", END', 1)]
                  + ([("if after < (1 - DAILY) * s.day_eq - 1e-9 or (s.small and after < FLOOR)", "if False", 1)] if big else []))
    n.RISK = risk
    if big: n.CAP, n.DAILY, n.FLOOR = 30.0, 9.0, 800.0
    a, b = pd.Period(first, "M") - 1, pd.Period(last, "M"); y0, y1 = a.year - 1, b.year + 2
    r = swap_text("nine_rules", [("from .nine import EPS, wilder", "", 1), ('pd.Timestamp("2013-01-01")', f'pd.Timestamp("{pd.Timestamp(load_from) + pd.DateOffset(years=1):%Y-%m-%d}")', 1), ("range(2011, 2024)", f"range({y0}, {y1})", 1), ('pd.period_range("2012-01", "2022-06", freq="M")', f'pd.period_range("{a}", "{b}", freq="M")', 1),
                                 ('pd.period_range("2012-01", "2022-05", freq="M")', f'pd.period_range("{a}", "{b}", freq="M")', 1),
                                 ("lots = 0.01 if S.small else 1.00", f"lots = (0.01 if S.small else 1.00) * {round(risk / 0.005)}", 1), ("> 3.0 * S.equity()", f"> {30.0 if big else 3.0} * S.equity()", 1)], EPS=N.EPS, wilder=N.wilder)
    return n, r


def nine_run(n, D, cls, account, first):
    class Sim(n.Sim):
        def limits(s, k, d):
            if s.i < s.i0: return "before the test"
            return super().limits(k, d)
    rule = cls(D); sim = Sim(D, rule, account); sim.i0 = int(np.searchsorted(D.t, pd.Timestamp(first).timestamp() - 7200)); rule.first = max(rule.first, sim.i0); sim.run()
    sim.refused.pop("before the test", None); return sim


def big_engine():
    return swap_text("engine", [("room = 3.0 * e - notional", "room = 30.0 * e - notional", 1), ("if after < 0.98 * day_eq - 1e-9 or after < total_stop: skips[3] += 1; continue", "", 1),
                                ("@njit(cache=True)", "@njit", 1)])


def erun(eng, lab, o, first, last, bal, risk, stop, daily, costs=K.BASE):
    m = lab.m; a = m.ix(first); b = min(m.ix(pd.Timestamp(last) + pd.Timedelta(days=1)), len(m.t)); o = o[(o[:, E.O_I0] >= a) & (o[:, E.O_I0] < b)]
    if len(o): o = o[np.lexsort((o[:, E.O_PAIR], o[:, E.O_SPREAD] / o[:, E.O_SLD], o[:, E.O_I0]))]
    return eng.run(lab.px[costs.name], m.conv, m.day, lab.nights, np.zeros(len(m.dates), "i8"), lab.swap[costs.name], o, *lab.trail, lab.pip, lab.side, costs.slip_mkt_pips, costs.slip_stop_pips,
                   costs.quiet_mult, int(m.res == 60), 0.0, costs.comm_side, bal, risk, stop, daily, 0, a, b), len(o), a, b


def stats(name, setting, account, risk, days, profits, exits, fall, stopped, signals, big, R):
    """profits = one number a trade (two legs together), in order of closing."""
    p = np.asarray(profits, float); w, l = p[p > 0].sum(), -p[p < 0].sum(); day = pd.Series(p, pd.DatetimeIndex(exits).normalize()).groupby(level=0).sum() if len(p) else pd.Series(dtype=float)
    d = np.zeros(days); d[:len(day)] = day.to_numpy()[:days]; net = float(p.sum()); R = np.asarray(R, float)
    return dict(strategy=name, setting=setting, account=account, risk_pct=100 * risk, trades=len(p), signals=signals, too_big=big, win_rate=round(100 * float((p > 0).mean()), 1) if len(p) else None, net=round(net, 2), net_pct=round(100 * net / account, 2),
                a_day_pct=round(100 * net / account / days, 4), worst_fall=round(float(fall), 2), won_per_1_lost=round(w / l, 3) if l > 0 else None, stopped=bool(stopped), days=days,
                days_at_1pct=int((day >= 0.01 * account).sum()), t=round(float(R.mean() / R.std(ddof=1) * len(R) ** .5), 2) if len(R) > 2 and R.std() > 0 else None, avg_R=round(float(R.mean()), 4) if len(R) else None)


def log(rows, reason, first, last, candles="H1"):
    with open(C.LOG, "a+", newline="") as f:
        fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); r = list(csv.reader(f)); n = int(r[-1][0]) + 1; w = csv.DictWriter(f, C.LOGCOLS)
        for x in rows:
            w.writerow({"run": n, "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "code": "lastyear", "round": "last year", "strategy": x["strategy"], "setting": x["setting"], "from": x.get("first", first), "to": x.get("last", last),
                        "ledger": "B" if x["account"] == 1000 else "A", "costs": "normal", "trades": x["trades"], "bets": x["trades"], "net_usd": x["net"], "profit_factor": x["won_per_1_lost"], "max_drawdown_usd": x["worst_fall"],
                        "hit_820": x["stopped"], "score": x["t"], "reason": f"{reason}, risk {x['risk_pct']}%, score = t", "result": "ok", "candles": "M1" if x["strategy"] == "C" else candles}); n += 1


def labs(first, last, load_from, with_c):
    """[(lab, res)] of the 52 hourly settings, and of C's four when its minute file exists."""
    out = [C.Lab(C.book_for(1), load_from, last, K.usable_pairs(), res=60)]
    if with_c: out.append(C.Lab({"C": S.ROUND1["C"]}, with_c[0], last, ["EURUSD"], with_c[1], res=1))
    return out


def lab_rows(eng, lab, first, last, account, risk, stop, daily, only=None, keep=None):
    rows = []
    for k, (name, g) in enumerate(lab.sets):
        if only is not None and (name, json.dumps(g)) not in only: continue
        (tr, eq, du, dp, worst, skips, dead), sig, a, b = erun(eng, lab, lab.orders[k], first, last, float(account), risk, stop, daily)
        t = E.table(tr, lab.m); d0, d1 = a // K.DAY, b // K.DAY; assert abs(t.net.sum() - (np.nan_to_num(eq[d1 - 1]) - account)) < 0.01, "money does not add up"
        rows.append(stats(name, json.dumps(g), account, risk, d1 - d0, t.net, t.close_utc, np.nanmax(du[d0:d1]), dead >= 0, sig, int(skips[0]), t.R))
        if keep is not None: keep[(name, json.dumps(g), risk)] = t
    return rows


def nine_rows(first, last, load_from, account, risk, big, only=None, D=None, keep=None):
    n, r = nine_for(first, last, load_from, risk, big); D = D or n.Data(); rows = []
    days = int((D.dates >= pd.Timestamp(first)).sum())
    for seat, cls in r.RULES.items():
        if only is not None and seat not in only: continue
        try: sim = nine_run(n, D, cls, account, first)
        except (ValueError, IndexError) as e: print("no signal in this window", seat, repr(e)[:80]); continue
        t = pd.DataFrame(sim.trades, columns=r.COLS); t["entry_time"] = pd.to_datetime(t.entry_time); t["exit_time"] = pd.to_datetime(t.exit_time)
        assert not len(t) or t.entry_time.min() >= pd.Timestamp(first) - pd.Timedelta(hours=3), "a trade before the test"
        t["risked"] = (t.entry - t.stop).abs() * t.lots * 1e5 * t.usd_per_quote + t.commission_cost
        g = t.groupby("id").agg(p=("profit", "sum"), x=("exit_time", "max"), r=("risked", "sum")).sort_values("x")
        rows.append(stats(seat, cls.name, account, risk, days, g.p, g.x, sim.fall, sim.dead, sum(sim.refused.values()) + sim.taken, sim.refused.get("too big for the account", 0), g.p / g.r))
        if keep is not None: keep[(seat, cls.name, risk)] = t
    return rows, D


def c_folder(): return ("2025-12-19", M1LY) if (M1LY / "EURUSD.parquet").exists() else None


def buildc():
    want = [p for _, p in DK.candle_jobs("EURUSD", dt.datetime(2025, 12, 18), dt.datetime(2026, 12, 19))]; miss = [p.name for p in want if not p.exists()]; assert not miss, f"{len(miss)} files missing"
    empty = [p.name for p in want if p.stat().st_size == 0 and dt.datetime.strptime(p.name[:8], "%Y%m%d").weekday() < 5]; print("empty weekday files", empty)
    tmp = K.DATA / "raw_lastyear"; shutil.rmtree(tmp, ignore_errors=True); (tmp / "EURUSD").mkdir(parents=True)
    for p in want: shutil.copy(p, tmp / "EURUSD" / p.name)
    DK.CAND, DK.M1 = tmp, M1LY; DK.build("EURUSD"); shutil.rmtree(tmp)
    m = pd.read_parquet(M1LY / "EURUSD.parquet"); m["h"] = m.t // 3600 * 3600; g = m.groupby("h").agg(bo=("bo", "first"), bh=("bh", "max"), bl=("bl", "min"), bc=("bc", "last")); h = pd.read_parquet(K.DATA / "h1/EURUSD.parquet").set_index("t"); j = g.join(h[["bo", "bh", "bl", "bc"]], rsuffix="_h", how="inner")
    d = pd.concat([(j[x] - j[x + "_h"]).abs() for x in ("bo", "bh", "bl", "bc")], axis=1).max(axis=1) * 1e4; print("hours compared with the hourly file", len(j), "worse than 0.1 pip:", int((d > 0.1).sum()))


def normal():
    OUT.mkdir(exist_ok=True); rows, keep = [], {}
    for lab in labs(START, END, "2021-01-01", c_folder()):
        for acc in (1000, 100000): rows += lab_rows(E, lab, START, END, acc, 0.005, 820.0 if acc == 1000 else 0.0, True, keep=keep if acc == 1000 else None)
    D = None
    for acc in (1000, 100000): r, D = nine_rows(START, END, "2020-01-01", acc, 0.005, False, D=D, keep=keep if acc == 1000 else None); rows += r
    x = pd.DataFrame(rows); x.to_csv(OUT / "normal.csv", index=False); log(rows, "last 12 months, unchanged", START, END); pd.to_pickle(keep, OUT / "normal_trades.pkl")
    a = x[x.account == 1000].copy(); a["score"] = a.net / a.worst_fall.clip(lower=10); print(a.sort_values("score", ascending=False).drop(columns=["account", "risk_pct", "days"]).to_string())
    print("on $100,000:"); print(x[x.account == 100000].sort_values("net", ascending=False).head(12).drop(columns=["risk_pct", "days"]).to_string())


def _big(risk):
    rows, keep = [], {}
    for lab in G["L"]: rows += lab_rows(G["eng"], lab, START, END, 1000, risk, 800.0, False, keep=keep)
    r, _ = nine_rows(START, END, "2020-01-01", 1000, risk, True, D=G["D"], keep=keep); return rows + r, keep


G = {}
def bigger():
    G.update(eng=big_engine(), L=labs(START, END, "2021-01-01", c_folder()), D=nine_for(START, END, "2020-01-01")[0].Data()); rows, keep = [], {}
    lab_rows(G["eng"], G["L"][0], START, END, 1000, 0.01, 800.0, False)                                    # compiles once, before the workers start
    with C.ProcessPoolExecutor(4, mp.get_context("fork")) as ex:
        for r, k in ex.map(_big, RISKS): rows += r; keep.update(k)
    x = pd.DataFrame(rows); x.to_csv(OUT / "bigger.csv", index=False); log(rows, "last 12 months, bigger risk", START, END); pd.to_pickle(keep, OUT / "bigger_trades.pkl")
    print(x.sort_values("net", ascending=False).head(25).drop(columns=["account", "days"]).to_string())
    print(x.groupby("risk_pct").agg(runs=("net", "size"), made_money=("net", lambda v: int((v > 0).sum())), lost_200=("stopped", "sum"), made_1pct_a_day=("a_day_pct", lambda v: int((v >= 1).sum())), best=("net", "max"), median=("net", "median")).to_string())


def _check(b):
    rows = []; eng, lab = G["eng"], G["lab"]; risk = b["risk_pct"] / 100
    for y in range(2013, 2022):
        f, l = f"{y}-01-01", f"{y}-12-31"
        if b["strategy"] in N_SEATS: r, _ = nine_rows(f, l, max("2012-01-01", f"{y - 6}-01-01"), 1000, risk, True, [b["strategy"]])
        else: r = lab_rows(eng, clab() if b["strategy"] == "C" else lab, f, l, 1000, risk, 800.0, False, {(b["strategy"], b["setting"])})
        for q in r: q.update(year=y, first=f, last=l, last_year_net=b["net"])
        rows += r
    return rows


def check(top=10):
    """The best risk level of each of the ten best rule-and-setting pairs of last year."""
    x = pd.read_csv(OUT / "bigger.csv"); x = x[x.trades > 0].sort_values("net", ascending=False).drop_duplicates(["strategy", "setting"]).head(top); rows = []
    G.update(eng=big_engine(), lab=labs("2013-01-01", "2022-05-31", K.DEV_START, None)[0]); lab_rows(G["eng"], G["lab"], "2013-01-01", "2013-12-31", 1000, 0.01, 800.0, False, {("R", G["lab"].sets[0][0])})
    with C.ProcessPoolExecutor(4, mp.get_context("fork")) as ex:
        for r in ex.map(_check, x.to_dict("records")): rows += r
    z = pd.DataFrame(rows); z.to_csv(OUT / "check.csv", index=False); log(rows, "same setting and risk in an earlier year", "", "")
    print(z.groupby(["strategy", "setting", "risk_pct", "last_year_net"], sort=False).agg(years=("net", "size"), made_money=("net", lambda v: int((v > 0).sum())), lost_200=("stopped", "sum"), made_1pct_a_day=("a_day_pct", lambda v: int((v >= 1).sum())), best=("net", "max"), median=("net", "median"), worst=("net", "min")).to_string())


N_SEATS = ("S1", "S2", "S3", "S4", "S5", "S6", "S8", "S9", "S10"); _C = []
def clab():
    if not _C: _C.append(C.Lab({"C": S.ROUND1["C"]}, "2013-01-01", "2022-05-31", ["EURUSD"], res=1))
    return _C[0]


def _path(R, risk):
    """Closed trades one after another at a fixed share of the money there is. Stops for good at $800."""
    q = 1000.0
    for x in R:
        q *= max(0.0, 1 + risk * x)
        if q <= 800: return q, True
    return q, False


def mix():
    """Every pair and triple of rules (each with its best setting of last year), last year and then 2013 to 2021. Closed trades only: CALCULATED, a little kinder than a full run."""
    lab = labs(START, END, "2021-01-01", c_folder())[0]; old = labs("2013-01-01", "2022-05-31", K.DEV_START, None)[0]; now, was = {}, {}; best = {}
    for k, (name, g) in enumerate(lab.sets):
        t = E.table(erun(E, lab, lab.orders[k], START, END, 1e5, 0.005, 0.0, True)[0][0], lab.m)
        if len(t) and (name not in best or t.R.sum() > best[name][0]): best[name] = (t.R.sum(), k); now[name] = t.set_index("close_utc").R.sort_index(kind="stable")
    for name, (_, k) in best.items(): t = E.table(erun(E, old, old.orders[k], "2013-01-01", "2021-12-31", 1e5, 0.005, 0.0, True)[0][0], old.m); was[name] = t.set_index("close_utc").R.sort_index(kind="stable")
    def seat(t):
        t["x"] = pd.to_datetime(t.exit_time); t["r"] = (t.entry - t.stop).abs() * t.lots * 1e5 * t.usd_per_quote + t.commission_cost; g = t.groupby("id").agg(p=("profit", "sum"), r=("r", "sum"), x=("x", "max")); return (g.p / g.r).set_axis(pd.DatetimeIndex(g.x)).sort_index(kind="stable")
    keep = {}; nine_rows(START, END, "2020-01-01", 100000, 0.005, False, keep=keep)
    for (n, _, _), t in keep.items():
        if len(t): now[n] = seat(t.copy()); o = seat(pd.read_csv(K.ROOT.parent / "discuss-topic-team/results" / f"trades_{n}_100000.csv")); was[n] = o["2013":"2021"]
    rows = []
    for size in (1, 2, 3):
        for c in itertools.combinations(sorted(now), size):
            R = pd.concat([now[n] for n in c]).sort_index(kind="stable").to_numpy()
            for risk in RISKS: q, dead = _path(R, risk); rows.append(dict(mix="+".join(c), rules=size, risk_pct=100 * risk, trades=len(R), end=round(q, 2), net=round(q - 1000, 2), a_day_pct=round((q - 1000) / 10 / 261, 3), stopped=dead))
    x = pd.DataFrame(rows).sort_values("net", ascending=False); x.to_csv(OUT / "mix.csv", index=False); out = []
    for _, b in x.drop_duplicates("mix").head(10).iterrows():
        ys = [_path(pd.concat([was[n] for n in b.mix.split("+")]).sort_index(kind="stable")[str(y)].to_numpy(), b.risk_pct / 100) for y in range(2013, 2022)]
        out.append(dict(mix=b.mix, risk_pct=b.risk_pct, last_year_net=b.net, a_day_pct=b.a_day_pct, years_made_money=sum(q > 1000 for q, _ in ys), years_lost_200=sum(d for _, d in ys), years_1pct_a_day=sum(q >= 3610 for q, _ in ys), nets=[round(q - 1000) for q, _ in ys]))
    z = pd.DataFrame(out); z.to_csv(OUT / "mix_check.csv", index=False); print(x.groupby(["rules", "risk_pct"]).agg(tries=("net", "size"), lost_200=("stopped", "sum"), at_1pct=("a_day_pct", lambda v: int((v >= 1).sum())), best=("net", "max"), median=("net", "median")).to_string()); print(z.to_string())
    log([dict(strategy="mixes", setting=f"{len(x)} pairs, triples and singles, last-year/mix.csv", account=1000, trades=int(x.trades.iloc[0]), net=x.net.iloc[0], won_per_1_lost=None, worst_fall=None, stopped=False, t=None, risk_pct=x.risk_pct.iloc[0])], "best of all mixes, closed trades only", START, END)


def conly():
    """Strategy C on its own, once its minute file exists: normal risk, bigger risk, then its best row in 2013 to 2021."""
    f = c_folder(); assert f, "run buildc first"; lab = C.Lab({"C": S.ROUND1["C"]}, f[0], END, ["EURUSD"], f[1], res=1); eng = big_engine(); keep = {}
    a = [r for acc in (1000, 100000) for r in lab_rows(E, lab, START, END, acc, 0.005, 820.0 if acc == 1000 else 0.0, True, keep=keep if acc == 1000 else None)]
    b = [r for risk in RISKS for r in lab_rows(eng, lab, START, END, 1000, risk, 800.0, False)]
    log(a, "last 12 months, unchanged", START, END); log(b, "last 12 months, bigger risk", START, END); top = max(b, key=lambda r: r["net"]); c = []
    for y in range(2013, 2022):
        for r in lab_rows(eng, clab(), f"{y}-01-01", f"{y}-12-31", 1000, top["risk_pct"] / 100, 800.0, False, {("C", top["setting"])}): r.update(year=y, first=f"{y}-01-01", last=f"{y}-12-31", last_year_net=top["net"]); c.append(r)
    log(c, "same setting and risk in an earlier year", "", ""); pd.DataFrame(a).to_csv(OUT / "c_normal.csv", index=False); pd.DataFrame(b).to_csv(OUT / "c_bigger.csv", index=False); pd.DataFrame(c).to_csv(OUT / "c_check.csv", index=False); pd.to_pickle(keep, OUT / "c_trades.pkl")
    print(pd.DataFrame(a).drop(columns=["days"]).to_string()); print(pd.DataFrame(b).sort_values("net", ascending=False).drop(columns=["account", "days"]).to_string()); print(pd.DataFrame(c)[["year", "setting", "risk_pct", "trades", "net", "stopped", "a_day_pct"]].to_string())


if __name__ == "__main__": {"normal": normal, "bigger": bigger, "check": check, "mix": mix, "buildc": buildc, "conly": conly}[sys.argv[1]]()

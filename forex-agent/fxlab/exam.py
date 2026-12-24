"""The locked exam, protocol section 9 with AMENDMENT_1. It can be opened once.

  python -m fxlab.exam freeze  T:5 --label exam|information-only [--mode 0]   # writes rule, setting and code hash to LOCK_LOG
  python -m fxlab.exam open                                                   # allows the locked dates to be downloaded and read
  python -m fxlab.exam run                                                    # one run, then the tick re-check of its trades and the corrected run
"""
import argparse, datetime as dt, hashlib, json
import numpy as np, pandas as pd
from . import contest as C, engine as E, market as K, monthcheck, risk, strategies as S, tickcheck

now = lambda: dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
def events(): return [json.loads(x) for x in K.LOCK_LOG.read_text().splitlines()] if K.LOCK_LOG.exists() else []
def write(**k):
    with K.LOCK_LOG.open("a") as f: f.write(json.dumps({"utc": now(), **k}) + "\n")
def code_hash():
    h = hashlib.sha256()
    for f in ("engine", "market", "strategies", "contest", "exam", "risk", "tickcheck", "dukascopy", "monthcheck"): h.update((K.ROOT / "fxlab" / f"{f}.py").read_bytes())
    return h.hexdigest()


def freeze(a):
    assert not any(e["event"] == "frozen" for e in events()), "already frozen"; book = {"C": S.ROUND1["C"]} if a.winner[0] == "C" else C.book_for(a.round); legs = []
    for leg in a.winner.split("+"): n, k = leg.split(":"); legs.append({"strategy": n, "setting": book[n][1][int(k)]})
    write(event="frozen", legs=legs, pairs=["EURUSD"] if a.winner[0] == "C" else K.usable_pairs(), target_mode=a.mode, round=a.round, label=a.label, code=code_hash()); print(events()[-1])


def open_(a):
    ev = events(); f = [e for e in ev if e["event"] == "frozen"]; assert f and f[0]["code"] == code_hash(), "nothing frozen, or the code changed after the freeze"
    assert not any(e["event"] == "opened" for e in ev), "the lock was already opened"; write(event="opened", number=1); print("locked dates may now be read, up to", K.LOCK_END)


def view(r, a, b):
    """A slice of the same run by entry date."""
    t = r.t[(r.t.date >= a) & (r.t.date <= b)]; e = pd.Series(r.eq, r.lab.m.dates).ffill(); x = e[a:b]; d = x.diff(); d.iloc[0] = x.iloc[0] - (e[:a].iloc[-2] if len(e[:a]) > 1 and not np.isnan(e[:a].iloc[-2]) else r.bal0); base = x - d; pct = 100 * d / base
    m = d.groupby(d.index.to_period("M")).sum(); mb = base.groupby(base.index.to_period("M")).first(); eqs = pd.concat([base.iloc[:1], x])
    return dict(first=str(x.index[0].date()), last=str(x.index[-1].date()), trades=len(t), bets=len(E.bets(t)), net_by_entry_usd=float(t.net.sum()), equity_change_usd=float(d.sum()), equity_change_pct=float(100 * d.sum() / base.iloc[0]), profit_factor=risk.pf(t.net) if len(t) else None,
                win_share=float((t.net > 0).mean()) if len(t) else None, average_day_pct=float(pct.mean()), worst_day_pct=float(pct.min()), worst_day=str(pct.idxmin().date()), days=len(d), days_at_1pct=int((pct >= 1).sum()), days_at_1pct_share=float((pct >= 1).mean()),
                worst_month_pct=float((100 * m / mb).min()), worst_month=str((100 * m / mb).idxmin()), months_pct={str(k): round(float(v), 3) for k, v in (100 * m / mb).items()}, drawdown_daily_closes_pct=float(100 * (1 - eqs / eqs.cummax()).max()),
                gross_before_costs_usd=float((t.gross + t.slip_usd).sum()), commission_usd=float(t.commission.sum()), slippage_usd=float(t.slip_usd.sum()), swap_usd=float(t.swap.sum()), by_exit=t.groupby("reason").net.agg(["size", "sum"]).rename(index=E.REASONS).round(2).to_dict("index"))


def run(a):
    ev = events(); f = next(e for e in ev if e["event"] == "frozen"); assert any(e["event"] == "opened" for e in ev), "open first"
    assert f["code"] == code_hash(), "the code changed after the freeze"; assert not any(e["event"] == "result" for e in ev), "the exam was already taken"; assert f["legs"][0]["strategy"] == "C" or json.loads((K.DATA / "month_check_locked.json").read_text())["ok"], "the locked hourly files did not pass: back to the judge (AMENDMENT_2, 8.4)"; write(event="run started")
    legs = {}; clock = f["legs"][0]["strategy"] == "C"; C.RES_MIN = 1 if clock else 60
    for l in f["legs"]: legs[l["strategy"]] = (S.ROUND1[l["strategy"]][0], [l["setting"]])
    lab = C.Lab(legs, "2021-01-01", K.LOCK_END, ["EURUSD"] if clock else f["pairs"], res=C.RES_MIN); C.ROUND = f["round"]
    plain = score(lab, f, legs, 0.0); t = pd.read_csv(C.REP / "exam_trades_uncorrected.csv", parse_dates=["open_utc", "close_utc"])
    write(event="provisional result, tick re-check pending", trades=len(t)); chk = tickcheck.main(C.REP / "exam_trades_uncorrected.csv", 300, list(legs), out="exam_tick_recheck", hourly=not clock)
    D = chk["charge_every_trade_pips"]; out = score(lab, f, legs, D) if D > 0 else dict(plain); (C.REP / "exam_trades.csv").write_bytes((C.REP / "exam_trades_uncorrected.csv").read_bytes()) if D == 0 else None; out |= {"tick_recheck": chk, "uncorrected": plain["rows"], "PROVISIONAL": not chk["hours_ok"], "price_label": f"TESTED ON RECORDED {'ONE-MINUTE' if clock else 'HOURLY'} PRICES. {chk['trades_checked']} TRADES RE-CHECKED ON REAL TICKS (average correction {D} pips).{"" if clock else " " + monthcheck.label()}"}
    txt = json.dumps(out, indent=1, default=lambda v: v.item() if hasattr(v, "item") else str(v)); (C.REP / "exam.json").write_text(txt); write(event="result", sha256=hashlib.sha256(txt.encode()).hexdigest()); print(txt)


def score(lab, f, legs, D):
    o = np.concatenate(lab.orders); L0, L1 = K.LOCK_START, K.LOCK_END; out = {"label": f["label"], "legs": f["legs"], "opening_number": 1, "exit_correction_pips": D}
    B = lab.run(o, "B", start=L0, target=f["target_mode"], exit_worse=D); X = lab.run(o, "B", K.STRESS, L0, f["target_mode"], exit_worse=D); A = lab.run(o, "A", start=L0, target=f["target_mode"], exit_worse=D)
    for r, led, cost in ((B, "B", "normal"), (X, "B", "stress"), (A, "A", "normal")): C.log(round=f["round"], strategy="+".join(legs), setting=json.dumps(f["legs"]), ledger=led, costs=cost, reason=f"9 locked exam: {f['label']}, exits {D} pips worse", **{"from": L0, "to": L1}, **r.row())
    t = B.t; h = t.groupby(t.date.dt.year.astype(str) + "H" + ((t.date.dt.month > 6) + 1).astype(str)).net.sum(); sy = t.groupby("symbol").net.sum(); best5 = t.net.nlargest(5).index; pct = t.net / t.eq_before
    dev = json.loads((C.REP / ("clock.json" if "C" in legs else f"round{f['round']}.json")).read_text())["strategies"]; dev_bets = sum(r["row"]["bets"] for r in dev if r["strategy"] in legs)
    G = [C.wrong_clock(lab, t[t.setting == i], n, L0) for i, n in enumerate(legs) if (t.setting == i).any()]; clocks = int((sum(g[0] for g in G) > sum(g[1] for g in G)).sum()) if G else 0
    wo_pair = risk.pf(t[t.symbol != sy.idxmax()].net) if len(sy) else float("nan"); wo5 = risk.pf(t.drop(best5).net); sh = risk.shuffled_drawdowns(pct) if len(t) else {}; tt = risk.t_stat(B.bets)
    demo = {"profit factor at least 1.20": B.pf() >= 1.2, "drawdown under 20%, 820 not hit": B.ddp < .2 and B.dead < 0, "at least 100 locked bets": len(B.bets) >= 100, "at least 300 bets in total": len(B.bets) + dev_bets >= 300, "profit with stress costs": X.net > 0 and X.dead < 0}
    prov = {"t at least 2.00": tt >= 2, "at least 200 unseen bets": len(B.bets) >= 200, "95th percentile shuffled drawdown under 20%": bool(sh) and sh[0.95] < .2}; exam = f["label"] == "exam"
    fragile = bool(B.net > 0 and h.max() > B.net / 2) or not wo_pair >= 1 or not wo5 >= 1
    out |= dict(rows={"B": B.row(), "stress": X.row(), "A": A.row()}, demo_worthy=demo, proven=prov, DEMO_WORTHY=exam and all(demo.values()), PROVEN=exam and all(demo.values()) and all(prov.values()), t=tt, wrong_clocks_beaten=clocks, development_bets=dev_bets, by_half_year=h.round(2).to_dict(), by_pair=sy.round(2).to_dict(),
                profit_factor_without_best_pair=wo_pair, profit_factor_without_best_5_trades=wo5, FRAGILE=fragile, skips=B.skips, signals=B.signals, too_big_share=B.too_big(), POOR_FIT=B.too_big() > 1 / 3, shuffled_drawdown=sh, lose20_before_double=risk.lose20_before_double(pct) if len(t) else {},
                views={led: {n: view(r, x, z) for n, x, z in (("2026", "2026-01-01", L1), ("2025", "2025-01-01", "2025-12-31"), ("all locked", L0, L1))} for led, r in (("B", B), ("A", A))}, yearly_B=B.yearly().to_dict())
    t = t.assign(strategy=[list(legs)[i] for i in t.setting]); t.to_csv(C.REP / f"exam_trades{'' if D else '_uncorrected'}.csv", index=False); A.t.to_csv(C.REP / "exam_trades_100k.csv", index=False); pd.DataFrame({"date": lab.m.dates[B.d0:], "equity_1000": B.eq[B.d0:], "equity_100k": A.eq[A.d0:]}).to_csv(C.REP / "exam_equity.csv", index=False)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); s = ap.add_subparsers(dest="cmd", required=True); f = s.add_parser("freeze"); f.add_argument("winner", help="T:5 or T:5+R:3"); f.add_argument("--mode", type=int, default=0); f.add_argument("--round", type=int, default=1); f.add_argument("--label", choices=["exam", "information-only"], required=True)
    s.add_parser("open"); s.add_parser("run"); a = ap.parse_args(); {"freeze": freeze, "open": open_, "run": run}[a.cmd](a)

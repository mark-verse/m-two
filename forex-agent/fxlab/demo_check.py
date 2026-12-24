"""Weekly check of the live demo (protocol 11.2): replay the frozen rule on your broker's own recorded prices and compare.

  python -m fxlab.demo_check EXPORT_FOLDER TRADES_CSV 2027-01-04
EXPORT_FOLDER = files made by ExportHistory.mq5. TRADES_CSV = MQL5/Files/FxAgent/trades.csv. Last value = first demo day.
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
from . import contest as C, market as K, strategies as S
from .compare import to_hours


def broker_candles(folder, out, hourly):
    out.mkdir(parents=True, exist_ok=True); pairs = []; last = []
    for p in K.PAIRS:
        f = next(iter(sorted(Path(folder).glob(f"{p}*_m1.csv"))), None)
        if f is None: continue
        d = pd.read_csv(f); ny = pd.DatetimeIndex(pd.to_datetime(d.server_time - 7 * 3600, unit="s")).tz_localize("America/New_York", ambiguous="NaT", nonexistent="NaT")
        d["t"] = pd.Series(ny.tz_convert("UTC").tz_localize(None).as_unit("s").asi8, d.index).where(~ny.isna()); d = d.dropna(subset=["t"]).astype({"t": "i8"}); d = d[(d.ao >= d.bo)].drop_duplicates("t").sort_values("t")
        if hourly: d = to_hours(d, "t")
        d[["t"] + K.F].to_parquet(out / f"{p}.parquet"); pairs.append(p); last.append(pd.Timestamp(int(d.t.iloc[-1]), unit="s"))
    return pairs, min(last).normalize()


def main(folder, trades, first):
    fr = next(json.loads(x) for x in K.LOCK_LOG.read_text().splitlines() if '"frozen"' in x); hourly = fr["legs"][0]["strategy"] != "C"; tmp = K.DATA / ("broker_h1" if hourly else "broker_m1"); pairs, last = broker_candles(folder, tmp, hourly); pairs = [p for p in pairs if p in fr["pairs"]]
    lab = C.Lab({l["strategy"]: (S.ROUND1[l["strategy"]][0], [l["setting"]]) for l in fr["legs"]}, str((pd.Timestamp(first) - pd.Timedelta(days=400)).date()), str(last.date()), pairs, tmp, 60 if hourly else 1)
    r = lab.run(np.concatenate(lab.orders), start=first, target=fr["target_mode"]).t; r["server"] = pd.to_datetime(lab.m.srv[r.i_in.to_numpy()], unit="s")
    d = pd.read_csv(trades); o = d[d.action == "OPEN"].copy(); o["server"] = pd.to_datetime(o.server_time, format="%Y.%m.%d %H:%M:%S"); o = o[(o.server >= first) & ~o.signal.astype(str).str.startswith("X")]; used = set(); hit = 0; miss = []
    for x in r.itertuples():
        k = o[(o.symbol.str[:6] == x.symbol) & (o.direction == ("BUY" if x.dir > 0 else "SELL")) & ((o.server - x.server).abs() <= pd.Timedelta(minutes=5)) & ~o.index.isin(used)]
        if len(k): used.add(k.index[0]); hit += 1
        else: miss.append(f"only in the replay: {x.server} {x.symbol} {'BUY' if x.dir > 0 else 'SELL'}")
    miss += [f"only on the demo: {x.server} {x.symbol} {x.direction}" for x in o[~o.index.isin(used)].itertuples()]
    c = d[d.action == "CLOSE"]; usd = lambda q, col: float(sum(q[col] * q.lots * [10.0 if s[3:6] == "USD" else 1e5 * K.pip(s[:6]) / px for s, px in zip(q.symbol, q.price_filled)]))
    demo_cost = (usd(o, "slippage_pips") + usd(o, "spread_pips") + usd(c, "slippage_pips") - c.commission.sum()) / max(len(o), 1); sp = lab.m.px[r.pair, 4, r.i_in] - lab.m.px[r.pair, 0, r.i_in]
    model = float((r.commission + r.slip_usd + sp * r.lots * 1e5 * np.where(r.symbol.str[:3] == "USD", 1 / r.px_in, 1)).mean()) if len(r) else float("nan")
    rep = {"from": first, "to": str(last.date()), "demo_trades": len(o), "replay_trades": len(r), "matched": hit, "match_share": hit / max(len(o), len(r), 1), "pass_90pct": hit >= 0.9 * max(len(o), len(r), 1), "demo_cost_per_trade_usd": demo_cost, "model_cost_per_trade_usd": model,
           "pass_cost_1_5x": demo_cost <= 1.5 * model, "demo_net_usd": float(c.profit.sum() + c.commission.sum() + c.swap.sum()), "replay_net_usd": float(r.net.sum()), "differences": miss}
    ex = C.REP / "exam_trades.csv"
    if ex.exists() and len(c):
        R = pd.read_csv(ex).R.to_numpy(); n = min(len(c), len(R)); g = np.random.default_rng(20261223); lo = float(np.quantile([g.permutation(R)[:n].sum() for _ in range(10000)], .05)); tot = float((c.profit + c.commission + c.swap).sum() / o.risk_usd.mean()); rep |= {"demo_total_R": tot, "5th_percentile_R": lo, "pass_not_below": tot >= lo}
    (C.REP / "demo_check.json").write_text(json.dumps(rep, indent=1, default=str)); print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__": main(*sys.argv[1:4])

"""AMENDMENT_1, section 6: replay the winner's trades on recorded raw ticks.

  python -m fxlab.tickcheck reports/round1_trades_T.csv --n 200                 # before the lock opens
  python -m fxlab.tickcheck reports/exam_trades.csv --n 300 --strategies T      # after the locked run
Section 7 of AMENDMENT_2: every different hour is also compared with its candle. More than 1% wrong goes back to the judge.
D = average of (candle result - tick result) in pips. Above 0: every exit is made D pips worse and the run is repeated. Never a bonus.
"""
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
from .dukascopy import POINT, TICK, _unpack, fetch, tick_file
from .market import BASE as COST, LOCK_END, ROOT, allowed_end, pip
from .monthcheck import built, tick_wrong


def ticks(pair, hour):
    """[ms since 1970, bid, ask] of one hour, in time order."""
    p = tick_file(pair, hour)[1]; x = _unpack(p, TICK) if p.exists() else np.empty(0, TICK)
    if not len(x): return np.empty((0, 3))
    x = np.column_stack([hour * 1000 + x["ms"].astype("i8"), x["bid"] * POINT[pair], x["ask"] * POINT[pair]]); return x[np.argsort(x[:, 0], kind="stable")]


def replay(r, strategy, hourly=True):
    """(tick result in pips, detail) or None if a needed hour has no ticks. `r` is one row of a trades file."""
    d, pp = r.dir, pip(r.symbol); a, z = (int(x.timestamp()) for x in (r.open_utc, r.close_utc)); s_in, s_out = r.i_in % 1440, r.i_out % 1440
    late = lambda minute, exit_: 60 if hourly and strategy in ("T", "R") + (() if exit_ else ("B",)) and not (strategy in "TR" and minute in (120, 180)) else 0
    x, y = ticks(r.symbol, a // 3600 * 3600), ticks(r.symbol, z // 3600 * 3600); ta = (a + late(s_in, False)) * 1000
    e = x[x[:, 0] >= ta]
    if not len(e): return None
    slip = COST.slip_mkt_pips * pp; fi = (e[0, 2] if d > 0 else e[0, 1]) + d * slip; side = 1 if d > 0 else 2
    if r.reason == 1:
        quiet = (s_out >= 1320 or s_out < 120) if hourly else (s_out >= 1350 or s_out < 90); w = y[(y[:, 0] >= max(z * 1000, ta)) & (y[:, 0] < (z + (3600 if hourly else 60)) * 1000)]
        if not len(y): return None
        k = np.flatnonzero(w[:, side] <= r.sl_last + 1e-9 if d > 0 else w[:, side] >= r.sl_last - 1e-9); px = w[k[0], side] if len(k) else r.sl_last
        fo = px - d * COST.slip_stop_pips * (COST.quiet_mult if quiet else 1) * pp; how = "first tick through the stop" if len(k) else "stop not touched by ticks after the entry"
    else:
        w = y[y[:, 0] >= (z + late(s_out, True)) * 1000]
        if not len(w): return None
        fo = w[0, side] - d * slip; how = "first tick at the exit time"
    return (fo - fi) * d / pp, dict(entry_ticks=fi, exit_ticks=fo, how=how)


def main(path, n, names=None, out="tick_recheck", hourly=True):
    t = pd.read_csv(path, parse_dates=["open_utc", "close_utc"]); t = t[t.reason.isin([1, 2, 3])].reset_index(drop=True)
    names = names or [path.stem.split("_trades_")[1]]; own = "strategy" in t
    s = t.iloc[np.unique(np.linspace(0, len(t) - 1, min(n, len(t))).round().astype(int))]; assert s.close_utc.max() < pd.Timestamp(allowed_end()) + pd.Timedelta(days=1), "trade in locked data"
    H = sorted({(r.symbol, int(v.timestamp()) // 3600 * 3600) for r in s.itertuples() for v in (r.open_utc, r.close_utc)}); fetch([tick_file(p, h) for p, h in H], label="ticks for the re-check"); rows = []
    wrong = sum(len(tick_wrong(p, [h for q, h in H if q == p], built(p))) for p in sorted({p for p, _ in H})) if hourly else 0
    for r in s.itertuples():
        q = replay(r, r.strategy if own else names[0], hourly); base = dict(symbol=r.symbol, open_utc=r.open_utc, close_utc=r.close_utc, dir=r.dir, reason=r.reason, entry_candles=r.px_in, exit_candles=r.px_out, stop=r.sl_last, candles_pips=(r.px_out - r.px_in) * r.dir / pip(r.symbol))
        rows.append(base | ({"how": "left out: no ticks"} if q is None else {"ticks_pips": q[0], "difference_pips": base["candles_pips"] - q[0], **q[1]}))
    o = pd.DataFrame(rows); v = o.difference_pips.dropna(); left = len(o) - len(v)
    rep = dict(file=str(path), trades_in_file=len(t), trades_checked=len(v), left_out=left, D_pips=round(float(v.mean()), 4), median_pips=round(float(v.median()), 4), worst_pips=round(float(v.max()), 2), best_pips=round(float(v.min()), 2),
               standard_error=round(float(v.std(ddof=1) / len(v) ** .5), 4), charge_every_trade_pips=round(max(0.0, float(v.mean())), 4), hours_compared=len(H) if hourly else 0, hours_wrong=wrong, hours_ok=wrong <= 0.01 * len(H), ok=left <= 0.05 * len(o))
    o.to_csv(ROOT / "reports" / f"{out}.csv", index=False); (ROOT / "reports" / f"{out}.json").write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))
    if not rep["ok"]: raise RuntimeError("more than 5% of the trades have no ticks: back to the judge (6.2)")
    if not rep["hours_ok"] and allowed_end() != LOCK_END: raise RuntimeError(f"{wrong} of {len(H)} hourly candles differ from the ticks: back to the judge, do not open the lock (AMENDMENT_2, 7)")
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("path"); ap.add_argument("--n", type=int, default=200); ap.add_argument("--strategies"); ap.add_argument("--minutes", action="store_true"); a = ap.parse_args(); stem = Path(a.path).stem
    main(Path(a.path), a.n, a.strategies and a.strategies.split(","), out=f"tick_recheck_{stem.split('_')[0]}" if stem.startswith("round") else "tick_recheck", hourly=not a.minutes)      # report.py looks for tick_recheck_round1.json

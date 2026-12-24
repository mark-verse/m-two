"""Compare the user's broker history (from ExportHistory.mq5) with Dukascopy, hour by hour.
The broker's real minutes are grouped into hours (first open, highest high, lowest low, last close). Nothing is filled in.

  python -m fxlab.compare EURUSD path/to/EURUSD_m1.csv

Reports missing hours on each side, price differences in pips, spread on each side, and the broker's
clock offset, which is found by matching prices and never assumed."""
import json, sys
import numpy as np, pandas as pd
from .market import DATA, pip


def to_hours(d, col):
    """Recorded minutes grouped into hours. `col` holds epoch seconds."""
    d = d.sort_values(col); g = d.groupby(d[col] // 3600 * 3600); return g.agg(**{f"{s}{k}": (f"{s}{k}", f) for s in "ba" for k, f in (("o", "first"), ("h", "max"), ("l", "min"), ("c", "last"))}).rename_axis(col).reset_index()


def main(pair, path):
    b = to_hours(pd.read_csv(path), "server_time"); d = pd.read_parquet(DATA / "h1" / f"{pair}.parquet"); p = pip(pair); rep = {"pair": pair, "broker_file": str(path)}
    d["mid"] = (d.bc + d.ac) / 2; b["mid"] = (b.bc + b.ac) / 2; ds = d.set_index("t").mid
    # clock offset per ISO week: the whole-hour shift with the smallest median price difference
    b["week"] = pd.to_datetime(b.server_time, unit="s").dt.strftime("%G-%V"); off = {}
    for w, g in b.groupby("week"):
        g = g.sample(min(len(g), 2000), random_state=1)
        e = {h: np.nanmedian(np.abs(ds.reindex(g.server_time - 3600 * h).to_numpy() - g.mid.to_numpy())) if ds.reindex(g.server_time - 3600 * h).notna().sum() > 40 else np.inf for h in range(-6, 8)}
        off[w] = min(e, key=e.get) if np.isfinite(min(e.values())) else None
    b["off"] = b.week.map(off); b = b.dropna(subset=["off"]); b["t"] = (b.server_time - 3600 * b.off).astype("i8")
    lo, hi = max(b.t.min(), d.t.min()), min(b.t.max(), d.t.max()); b = b[b.t.between(lo, hi)]; d = d[d.t.between(lo, hi)]
    m = b.merge(d, on="t", suffixes=("_b", "_d")); diff = (m.mid_b - m.mid_d) / p
    rep |= {"from": str(pd.to_datetime(lo, unit="s")), "to": str(pd.to_datetime(hi, unit="s")), "clock_offsets_hours": sorted({int(x) for x in off.values() if x is not None}),
            "broker_hours": len(b), "dukascopy_hours": len(d), "in_both": len(m), "only_broker": len(b) - len(m), "only_dukascopy": len(d) - len(m),
            "mid_difference_pips": {k: round(float(v), 3) for k, v in diff.abs().quantile([.5, .95, .99, 1]).items()}, "mean_bias_pips": round(float(diff.mean()), 4),
            "spread_pips_broker": round(float(((m.ac_b - m.bc_b) / p).mean()), 3), "spread_pips_dukascopy": round(float(((m.ac_d - m.bc_d) / p).mean()), 3)}
    (DATA / f"compare_{pair}.json").write_text(json.dumps(rep, indent=1)); print(json.dumps(rep, indent=1))


if __name__ == "__main__": main(*sys.argv[1:3])

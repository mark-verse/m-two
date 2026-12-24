"""Separate rebuild of the best row's signals from the hourly candles. Uses none of the fxlab code."""
import json, numpy as np, pandas as pd
k = pd.read_pickle("/home/user/m-two/last-year/bigger_trades.pkl"); t = k[("R", json.dumps({"tf": 1440, "k": 2.5, "adx_on": True, "stop": 1.0}), 0.2)]
def smooth(x, n=14):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); s = int(np.argmax(~np.isnan(x))); v = x[s:s + n].mean(); out[s + n - 1] = v
    for i in range(s + n, len(x)): v = v + (x[i] - v) / n; out[i] = v
    return out
sig = {}
for p in ("AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"):
    d = pd.read_parquet(f"/home/user/m-two/forex-agent/data/h1/{p}.parquet"); d = d[d.t >= pd.Timestamp("2021-01-01").timestamp()]
    day = (pd.to_datetime(d.t, unit="s", utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)).dt.normalize()
    b = d.groupby(day).agg(h=("bh", "max"), l=("bl", "min"), c=("bc", "last")); pc = b.c.shift()
    tr = pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())
    up, dn = b.h.diff(), -b.l.diff(); pdm = up.where((up > dn) & (up > 0), 0.0).where(up.notna()); mdm = dn.where((dn > up) & (dn > 0), 0.0).where(up.notna())
    a = smooth(tr); pi, mi = smooth(pdm) / a, smooth(mdm) / a; adx = smooth(100 * np.abs(pi - mi) / (pi + mi))
    m, sd = b.c.rolling(20).mean(), b.c.rolling(20).std(ddof=0)
    b["atr"] = a; b["d"] = np.where((b.c < m - 2.5 * sd) & (adx < 25), 1, np.where((b.c > m + 2.5 * sd) & (adx < 25), -1, 0)); sig[p] = b
n = sum(int((b.loc["2025-12-18":"2026-12-17", "d"] != 0).sum()) for b in sig.values()); bad = 0
for r in t.itertuples():
    b = sig[r.symbol]; srv = (r.open_utc.tz_localize("UTC").tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)).normalize()
    y = b[b.index < srv].iloc[-1]; dist = abs(r.px_in - r.sl0); ok = y.d == r.dir and abs(dist - y.atr) / y.atr < 0.2
    if not ok: print("differs", r.symbol, r.open_utc, r.dir, y.d, dist, y.atr)
    bad += not ok
print("signals in the year:", n, "| trades checked:", len(t), "| direction or stop differs:", bad)

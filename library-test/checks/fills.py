"""Every trade price in ../trades_*.csv against the recorded hourly candle, and the money arithmetic.
  python library-test/checks/fills.py   (needs forex-agent/data/h1/*.parquet)"""
import glob, pathlib
import numpy as np, pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[2]
raw = {p: pd.read_parquet(ROOT / f"forex-agent/data/h1/{p}.parquet").set_index("t") for p in ["AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"]}
n, money, odd = 0, 0.0, []
for f in sorted(glob.glob(str(ROOT / "library-test/trades_*.csv"))):
    t = pd.read_csv(f)
    if not len(t): continue
    for col, side in (("entry_time", "in"), ("exit_time", "out")):
        ts = pd.to_datetime(t[col]).astype("datetime64[s]").astype("int64")
        for p, g in t.groupby("pair"):
            d = raw[p].reindex(ts[g.index]); pip = .01 if p.endswith("JPY") else .0001
            buy = (g.direction == "buy").to_numpy(); use_ask = buy if side == "in" else ~buy
            lo = np.where(use_ask, d.al, d.bl); hi = np.where(use_ask, d.ah, d.bh)
            px = (g.entry if side == "in" else g.exit).to_numpy()
            out = (px < lo - 0.51 * pip) | (px > hi + 0.51 * pip) | np.isnan(lo)
            n += len(g)
            for j in np.flatnonzero(out):
                long = g.direction.iloc[j] == "buy"
                against = side == "out" and (px[j] < lo[j] if long else px[j] > hi[j])      # a worse price than the market had
                odd.append((against, side, min(abs(px[j] - lo[j]), abs(px[j] - hi[j])) / pip))
    calc = (t.exit - t.entry) * np.where(t.direction == "buy", 1, -1) * t.lots * 1e5 * t.usd_per_quote - t.commission_cost - t.interest_cost
    money = max(money, float((calc - t.profit).abs().max()))
favour = [x for x in odd if not x[0]]
print("prices checked", n, "| outside the candle", len(odd), "| against the trader", len(odd) - len(favour), "| in favour", len(favour),
      "| largest favourable pips", round(max([x[2] for x in favour], default=0), 2), "| largest money mismatch", round(money, 6))

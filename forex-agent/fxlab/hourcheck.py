"""How closely does the test on hourly candles repeat the test on minute candles? Uses only recorded minutes that are already here.

  python -m fxlab.hourcheck AUDUSD 2012-01-02 2012-12-28
The hourly candles are made from the recorded minutes (first open, highest high, lowest low, last close). Compares entries and
exits trade by trade. Profit is not printed: this decides whether the method may be used, before any strategy result is seen.
"""
import json, sys
import numpy as np, pandas as pd
from . import contest as C, market as K

if __name__ == "__main__":
    pair, a, b = sys.argv[1:4]; root = K.DATA / "hourcheck_root"; (root / "h1").mkdir(parents=True, exist_ok=True)
    d = pd.read_parquet(K.DATA / "m1" / f"{pair}.parquet"); d["h"] = d.t // 3600 * 3600; g = d.groupby("h")
    h = pd.DataFrame({"t": g.t.first().index, **{s + "o": g[s + "o"].first().values for s in "ba"}, **{s + "h": g[s + "h"].max().values for s in "ba"}, **{s + "l": g[s + "l"].min().values for s in "ba"}, **{s + "c": g[s + "c"].last().values for s in "ba"}, "v": g.v.sum().values}); h.to_parquet(root / "h1" / f"{pair}.parquet")
    real = K.load; book = {k: v for k, v in C.S.ROUND1.items() if k != "C"}; fine = C.Lab(book, a, b, [pair])
    def hourly(pairs, start, end, folder, res):
        keep = K.DATA; K.DATA = root
        try: return real(pairs, start, end, None, 60)
        finally: K.DATA = keep
    K.load = hourly; coarse = C.Lab(book, a, b, [pair], res=60); K.load = real; pip = K.pip(pair); rows = []; acc = {}
    for k, (n, s) in enumerate(fine.sets):
        x, y = fine.run(fine.orders[k], "A").t, coarse.run(coarse.orders[k], "A").t; z = acc.setdefault(n, dict(minute_trades=0, hourly_trades=0, same=0, same_exit_kind=0, dIn=[], dOut=[], dNet=[], cost=[])); used = set()
        z["minute_trades"] += len(x); z["hourly_trades"] += len(y)
        for r in x.itertuples():
            c = y[(y.dir == r.dir) & ((y.i_in - r.i_in).abs() <= 60) & ~y.index.isin(used)]
            if not len(c): continue
            q = c.iloc[(c.i_in - r.i_in).abs().argmin()]; used.add(q.name); z["same"] += 1; z["same_exit_kind"] += int(q.reason == r.reason)
            z["dIn"].append((q.px_in - r.px_in) * r.dir / pip); z["dOut"].append((q.px_out - r.px_out) * r.dir / pip); z["dNet"].append(((q.px_out - q.px_in) - (r.px_out - r.px_in)) * r.dir / pip)
    for n, z in acc.items():
        dn = np.array(z["dNet"]); rows.append(dict(strategy=n, minute_trades=z["minute_trades"], hourly_trades=z["hourly_trades"], matched=z["same"], matched_share=round(z["same"] / max(1, z["minute_trades"]), 3), same_exit_kind=round(z["same_exit_kind"] / max(1, z["same"]), 3),
            entry_worse_pips=round(float(np.mean(z["dIn"])), 3), result_difference_mean_pips=round(float(dn.mean()), 3), result_difference_median_pips=round(float(np.median(dn)), 3), within_2_pips=round(float((np.abs(dn) <= 2).mean()), 3)))
    print(pd.DataFrame(rows).to_string(index=False)); (C.REP / f"hourcheck_{pair}.json").write_text(json.dumps(dict(pair=pair, first=a, last=b, rows=rows), indent=1))

"""Root cause, part 2. Development prices only (to 31 May 2022). Two questions:
1. After each signal, how many pips did the mid price move in the trade's direction, 1 hour to 60 trading days later? No stops, no costs.
2. The slow trend settings already run in round 1 (trial_log.csv): by pair, by year, by holding time.
No new setting is run here.   python -m fxlab.causes_time"""
import json
import numpy as np, pandas as pd
from . import contest as C, engine as E, market as K, strategies as S

if __name__ == "__main__":
    lab = C.Lab(C.book_for(1), end=K.DEV_END, pairs=K.usable_pairs(), res=60); m = lab.m; print("data", m.dates[0].date(), "to", m.dates[-1].date())
    P = len(m.pairs); mid = np.stack([pd.Series((m.px[p, 0] + m.px[p, 4]) / 2).ffill().to_numpy() for p in range(P)]); H = [60, 480, 1440, 3 * 1440, 5 * 1440, 10 * 1440, 20 * 1440, 40 * 1440, 60 * 1440]; T = mid.shape[1]
    seen = set(); rows = []
    for (name, g), o in zip(lab.sets, lab.orders):
        key = (name, len(o), round(float(o[:, 1].sum())) if len(o) else 0)
        if not len(o) or key in seen: continue
        seen.add(key); p = o[:, E.O_PAIR].astype(int); i = o[:, E.O_I0].astype(int); d = o[:, E.O_DIR]; r = dict(strategy=name, setting=str(g), signals=len(o))
        for h in H:
            ok = i + h < T; x = d[ok] * (mid[p[ok], i[ok] + h] - mid[p[ok], i[ok]]) / lab.pip[p[ok]]; mo = pd.Series(x).groupby(i[ok] // (1440 * 21)).sum(); r[f"{h // 60}h" if h < 1440 else f"{h // 1440}d"] = round(x.mean(), 1); r[f"t{h}"] = round(mo.mean() / mo.std() * np.sqrt(len(mo)), 1)
        rows.append(r)
    f = pd.DataFrame(rows); f.to_csv(C.REP / "causes_time.csv", index=False); pd.set_option("display.width", 250); print(f[[c for c in f if not c.startswith("t")]].to_string(index=False)); print(f[["strategy", "setting"] + [c for c in f if c.startswith("t")]].to_string(index=False))
    out = {}
    for k, (name, g) in enumerate(lab.sets):
        if name != "T" or g["exit"] != "trail": continue
        for led in "BA":
            r = lab.run(lab.orders[k], led); t = r.t; b = t.net / t.eq_before; q = b.groupby(pd.to_datetime(t.date).dt.year).sum() * 100; hold = (t.i_out - t.i_in) / 1440
            out[f"{g['N']}/{g['stop']}/{led}"] = v = dict(trades=len(t), net_pct=round(t.net.sum() / r.bal0 * 100, 1), t=round(b.mean() / b.std() * np.sqrt(len(b)), 2), days_held=round(hold.median(), 1), by_pair={s: round(x, 1) for s, x in (b * 100).groupby(t.symbol).sum().items()}, by_year={int(y): round(x, 1) for y, x in q.items()})
            print(name, g, led, v)
    (C.REP / "causes_time.json").write_text(json.dumps(out, indent=1))

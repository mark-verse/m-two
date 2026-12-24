"""No rule may read the future: cut the prices at mid-2019 and the trades closed before the cut must not change.
  python library-test/checks/no_peek.py   (needs forex-agent/data/h1/*.parquet)"""
import copy, multiprocessing as mp, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "forex-agent"))
import numpy as np, pandas as pd
from fxlab import nine as N, library as L
from fxlab.nine_rules import COLS

CUT = pd.Timestamp("2019-07-03 12:00")
D = N.Data()
C = copy.copy(D); C.px = D.px.copy(); C.has = D.has.copy()
i = int(np.searchsorted(D.utc, CUT)); C.px[:, :, i:] = np.nan; C.has[:, i:] = False


def one(seat):
    out = []
    for data in (D, C):
        t = pd.DataFrame(N.Sim(data, L.RULES[seat](data), 100000).run().trades, columns=COLS)
        t = t[pd.to_datetime(t.exit_time) < CUT - pd.Timedelta(days=1)]
        out.append(t[["pair", "entry_time", "exit_time", "direction", "lots", "entry", "exit"]].reset_index(drop=True))
    return seat, len(out[0]), len(out[1]), out[0].equals(out[1])


if __name__ == "__main__":
    with mp.get_context("fork").Pool(4) as p:
        for r in p.map(one, list(L.RULES)): print(*r)

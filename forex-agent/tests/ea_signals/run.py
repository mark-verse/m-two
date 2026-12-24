"""Does the MT5 agent decide the same as the backtest? Compiles the agent's own Clock.mqh and Signals.mqh as C++ and runs them on recorded candles.

  python -m tests.ea_signals.run
It proves the signal logic, not the MT5 program: orders, account and screen functions are NOT TESTED until the agent runs in MT5.
"""
import re, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
from fxlab import contest as C, freeze_ea, market as K

HERE = Path(__file__).parent; INC = K.ROOT / "mt5/Include/FxAgent"


def translate():
    s = (INC / "Clock.mqh").read_text() + (INC / "Signals.mqh").read_text(); s = re.sub(r'#include ".*"', "", s)
    s = re.sub(r"const MqlRates &(\w)\[\]", r"const Arr<MqlRates> &\1", s); s = re.sub(r"MqlRates &(\w)\[\]", r"Arr<MqlRates> &\1", s)
    s = re.sub(r"MqlRates r\[\], q\[\];", "Arr<MqlRates> r, q;", s); s = re.sub(r"MqlRates r\[\];", "Arr<MqlRates> r;", s)
    return "struct SLeg { string id; double a, b, c, d; };\n" + s


def main(root, first, last, pair="AUDUSD"):
    keep, load = K.DATA, C.RT.load; K.DATA = root; C.RT.load = lambda: pd.read_csv(keep / "policy_rates.csv", index_col=0, parse_dates=True)
    try: lab = C.Lab({k: v for k, v in C.S.ROUND1.items() if k != "C"}, first, last, [pair], res=60)
    finally: K.DATA, C.RT.load = keep, load
    m = lab.m; ix = np.flatnonzero(~np.isnan(m.px[0, 0])); T = Path(tempfile.mkdtemp())
    pd.DataFrame({"t": m.srv[ix], **{n: m.px[0, k, ix] for n, k in (("bo", 0), ("bh", 1), ("bl", 2), ("bc", 3), ("ao", 4))}}).to_csv(T / "c.csv", index=False, header=False, float_format="%.10f")
    (T / "l.csv").write_text("".join(",".join(map(str, (n, *freeze_ea.ORDER[n](g)))) + "\n" for n, g in lab.sets))
    tr = pd.concat([lab.run(o, "A").t.assign(leg=k) for k, o in enumerate(lab.orders) if len(o)], ignore_index=True); tr = tr[tr.reason.isin([1, 2, 3])]
    pd.DataFrame({"leg": tr.leg, "dir": tr.dir.astype(int), "a": m.srv[tr.i_in], "b": m.srv[tr.i_out]}).to_csv(T / "t.csv", index=False, header=False)
    W = []                                                                # R: every signal against the last fill of the same side in that run
    for k, (n, g) in enumerate(lab.sets):
        if n != "R": continue
        for d in (1, -1):
            fills = tr[(tr.leg == k) & (tr.dir == d)].i_in.to_numpy(); o = lab.orders[k]; o = o[o[:, C.E.O_DIR] == d]
            for r in o:
                b = fills[fills < r[C.E.O_I0]]
                if len(b): W.append((k, d, int(m.srv[int(r[C.E.O_I0])]), int(m.srv[b[-1]]), int(b[-1] < r[C.E.O_REARM])))
    pd.DataFrame(W).iloc[:, :4].to_csv(T / "w.csv", index=False, header=False); (T / "signals_translated.h").write_text(translate())
    subprocess.run(["g++", "-std=c++17", "-O2", "-I", str(HERE), "-I", str(T), "-o", str(T / "ea"), str(HERE / "main.cpp")], check=True)
    out = subprocess.run([str(T / "ea"), *(str(T / f"{x}.csv") for x in "cltw")], check=True, capture_output=True, text=True).stdout.splitlines(); rows = [x.split(",") for x in out]
    E = {(int(x[1]), int(x[2]), int(x[3])): float(x[4]) for x in rows if x[0] == "E"}; B = {(k, int(m.srv[int(r[C.E.O_I0])]), int(r[C.E.O_DIR])): r[C.E.O_SLD] for k, o in enumerate(lab.orders) for r in o}
    res = []; name = [n for n, _ in lab.sets]
    for n in "TRFB":
        e, b = {k for k in E if name[k[0]] == n}, {k for k in B if name[k[0]] == n}; both = e & b; far = max((abs(E[k] - B[k]) for k in both), default=0) / K.pip(pair)
        x = [(int(r[1]), int(r[2]), int(r[3]), float(r[4])) for r in rows if r[0] == "X" and name[int(r[1])] == n]; q = tr[tr.leg.map(lambda k: name[k] == n)]; ok = bad = 0; sl = 0.0
        for (leg, i, ex, lv), y in zip(x, q.itertuples()):
            want = int(m.srv[y.i_out]) if y.reason == 2 else 0; good = ex == want or (y.reason == 1 and ex == int(m.srv[y.i_out])); ok += good; bad += not good      # a stop inside the very hour of a rule exit would differ
            if n == "T" and lab.sets[leg][1]["exit"] == "trail" and lv and abs(y.sl_last - y.sl0) > 1e-12: sl = max(sl, abs((max if y.dir > 0 else min)(lv, y.sl0) - y.sl_last) / K.pip(pair))
        res.append(dict(rule=n, signals_backtest=len(b), signals_agent=len(e), same=len(both), stop_distance_max_difference_pips=round(far, 6), exits_checked=ok + bad, exits_same=ok, trailing_stop_max_difference_pips=round(sl, 6)))
    w = [int(x[4]) for x in rows if x[0] == "W"]; agree = sum(a == b[4] for a, b in zip(w, W)); print(pd.DataFrame(res).to_string(index=False)); print(f"R waiting rule: {agree} of {len(W)} decisions the same")
    for n in "TRFB":                                                         # the agent asks for more past bars than the backtest before it starts
        d = {k for k in E if name[k[0]] == n} ^ {k for k in B if name[k[0]] == n}; need = lambda g: {"T": lambda: (g["N"] + 22) / 6, "R": lambda: 61 if g["tf"] == 1440 else 61 / 6, "F": lambda: 52, "B": lambda: 51}[n]()
        day = lambda t: np.unique(m.srv[ix] // 86400).searchsorted(t // 86400); late = [k for k in d if day(k[1]) > need(lab.sets[k[0]][1]) + 1]
        if d: print(f"{n}: {len(d)} signals only in one of the two, {len(d) - len(late)} of them in the first days of the data, where the agent still waits for enough history; unexplained: {len(late)}")
    return res


if __name__ == "__main__":
    root = K.DATA / "hourcheck_root" if len(sys.argv) < 2 else K.DATA; main(root, "2012-01-02", "2012-12-28")

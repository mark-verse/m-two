"""Runs the WHOLE MT5 agent outside MT5: its own .mq5 and .mqh files, compiled as C++, against a stand-in terminal and trade server.
Prices are recorded hourly candles. Only the server's behaviour (replies, refusals, crashes) is pretended.

  python -m tests.ea_full.run compare [2012-12-28] [settings per strategy]   every setting: same trades as the backtest?
  python -m tests.ea_full.run safety                                         every safety feature, set off on purpose
It does not prove that the files compile in MetaEditor or that a broker behaves the same. That stays NOT TESTED until the demo.
"""
import dataclasses, json, re, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, pandas as pd
from fxlab import contest as C, engine as E, freeze_ea, market as K

HERE = Path(__file__).parent; MT5 = K.ROOT / "mt5"


def translate():
    inc = MT5 / "Include/FxAgent"; s = ""
    for f in ("Limits", "Frozen", "Clock", "Journal", "Broker", "Guard", "Signals"):
        x = (inc / f"{f}.mqh").read_text()
        if f in ("Broker", "Guard"): x = re.sub(r"\bj\.(?=[A-Z])", "j->", x)
        if f == "Guard": x = re.sub(r"\bb\.(?=[A-Z])", "b->", x)
        if f == "Frozen": x = x.replace("void FrozenLegs(", "void ShippedLegs("); x = re.sub(r"(?=#endif)", "inline std::vector<SLeg> LEGS; inline int TM = 0;\nvoid FrozenLegs(SLeg &leg[]) { leg.assign(LEGS.begin(), LEGS.end()); }\n", x); x = re.sub(r"#define FXA_TARGET_MODE .*", "#define FXA_TARGET_MODE TM", x)
        s += x + "\n"
    s += (MT5 / "Experts/FxAgent.mq5").read_text(); assert "static " not in s.split("class CSignals")[1].split("int OnInit")[1], "a static variable survives an input change"; s = re.sub(r"#include .*|#property .*", "", s); s = re.sub(r"(?m)^input ", "", s).replace("%I64", "%l")
    s = re.sub(r"const (\w+) &(\w+)\[\]", r"const Arr<\1> &\2", s); s = re.sub(r"\b(\w+) &(\w+)\[\]", r"Arr<\1> &\2", s)
    return re.sub(r"\b(\w+)(\s+)(\w+)\[\](, (\w+)\[\])?;", lambda m: f"Arr<{m[1]}>{m[2]}{m[3]}{', ' + m[5] if m[5] else ''};", s)


START = "2012-07-02"                                                        # both start here: the agent needs about 60 days of history first


def main(what, folder, last, per=99):
    book = {k: (fn, grid[:per]) for k, (fn, grid) in C.S.ROUND1.items() if k != "C"}; pairs = [p for p in K.PAIRS if (folder / f"{p}.parquet").exists()]
    keep = K.DATA; K.DATA = folder.parent; load = C.RT.load; C.RT.load = lambda: pd.read_csv(keep / "policy_rates.csv", index_col=0, parse_dates=True)
    try: lab = C.Lab(book, "2012-01-02", last, pairs, res=60)
    finally: K.DATA, C.RT.load = keep, load
    m = lab.m; W = Path(tempfile.mkdtemp()); rows = []
    for p, name in enumerate(m.pairs):
        ix = np.flatnonzero(~np.isnan(m.px[p, 0])); d = pd.DataFrame(m.px[p][:, ix].T); d.insert(0, "u", m.t[ix]); d.insert(0, "s", m.srv[ix]); d.insert(0, "n", name); rows.append(d)
    pd.concat(rows).to_csv(W / "c.csv", index=False, header=False, float_format="%.10f"); days = (m.dates.astype("datetime64[s]").astype("i8") // 86400)
    pd.concat([pd.DataFrame({"p": n, "d": days, "l": lab.swap["normal"][p, 0] * lab.nights, "s": lab.swap["normal"][p, 1] * lab.nights}) for p, n in enumerate(m.pairs)]).to_csv(W / "s.csv", index=False, header=False)
    (W / "l.csv").write_text("".join(",".join(map(str, (n, *freeze_ea.ORDER[n](g)))) + "\n" for n, g in lab.sets)); (W / "agent_translated.h").write_text(translate())
    subprocess.run(["g++", "-std=c++17", "-O2", "-w", "-I", str(HERE), "-I", str(W), "-o", str(W / "ea"), str(HERE / "main.cpp")], check=True)
    q = subprocess.run([str(W / "ea"), what, *(str(W / f) for f in ("c.csv", "s.csv", "l.csv")), str(W), str(int(pd.Timestamp(START).timestamp()))], capture_output=True, text=True); print("prices:", ", ".join(m.pairs), "2012-01-02 to", last, "recorded hourly candles")
    if what == "safety":
        print(q.stdout); print(q.stderr[-2000:]); f = [json.loads(x) for x in K.LOCK_LOG.read_text().splitlines() if '"frozen"' in x][0]; want = [(l["strategy"], *map(float, freeze_ea.ORDER[l["strategy"]](l["setting"]))) for l in f["legs"]]
        have = [(a, *map(float, b)) for a, *b in (x.split()[1:] for x in q.stdout.splitlines() if x.startswith("SHIPPED"))]; same = have == want; print("PASS" if same else "FAIL", "the rule in Frozen.mqh is the rule in the lock log:", have); return q.returncode or not same
    assert q.returncode == 0, (q.returncode, q.stderr[-2000:]); cols = ["leg", "symbol", "dir", "a", "b", "lots", "px_in", "sl0", "px_out", "sl", "reason"]; e = pd.DataFrame([x.split(",") for x in q.stdout.splitlines()], columns=cols)
    e = e.astype({c: ("str" if c == "symbol" else "int64" if c in ("leg", "dir", "a", "b", "reason") else "float64") for c in cols}); free = dataclasses.replace(K.BASE, slip_mkt_pips=0.0, slip_stop_pips=0.0); out = []; odd = []
    for k, (n, g) in enumerate(lab.sets):
        t = lab.run(lab.orders[k], costs=free, start=START).t; t = t[t.reason != 7]; t = t.assign(a=m.srv[t.i_in] // 3600 * 3600, b=m.srv[t.i_out] // 3600 * 3600); x = e[e.leg == k]; j = t.merge(x, on=["symbol", "dir", "a"], how="outer", suffixes=("", "_ea"), indicator=True); pip = np.array([K.pip(p) for p in j.symbol]); both = j._merge == "both"
        o = dict(rule=n, backtest=len(t), agent=len(x), same_entry=int(both.sum()), same_lots=int((j.lots == j.lots_ea).sum()), same_exit_hour=int((j.b == j.b_ea).sum()), same_exit_kind=int(((j.reason == 1) == (j.reason_ea == 4))[both].sum()),
                 stop_far=float(((j.sl0 - j.sl0_ea).abs() / pip).max()), out_far=float(((j.px_out - j.px_out_ea).abs() / pip)[both & (j.b == j.b_ea)].max())); out.append(o)
        wide = (((j.px_out - j.px_out_ea).abs() / pip) > 0.1) & (j.b == j.b_ea); z = j[~both | (j.lots != j.lots_ea) | (j.b != j.b_ea) | wide]; when = lambda v: str(pd.Timestamp(v, unit="s"))
        odd += [(k, n, r["symbol"], when(r["a"]), int(r["dir"]), str(r["_merge"]), r["lots"], r["lots_ea"], when(r["b"]), when(r["b_ea"]), r["reason"], r["reason_ea"], r["px_out"], r["px_out_ea"]) for _, r in z.iterrows()]
    o = pd.DataFrame(out).groupby("rule", sort=False).agg({**{c: "sum" for c in ("backtest", "agent", "same_entry", "same_lots", "same_exit_hour", "same_exit_kind")}, "stop_far": "max", "out_far": "max"}); print(o.round(4).to_string()); pd.DataFrame(odd, columns=['leg', 'rule', 'symbol', 'entry', 'dir', 'where', 'lots', 'lots_agent', 'exit', 'exit_agent', 'why', 'why_agent', 'price', 'price_agent']).to_csv(K.ROOT / 'reports/ea_full_differences.csv', index=False); bad = [x for x in q.stderr.splitlines() if "stop 0, stop moved away 0, dead 0, paused 0" not in x]; print("runs with a safety problem:", len(bad), bad[:5]); print("pauses after a loss above 1.5 times the plan (lifted at once here):", sum(int(x.rsplit(" ", 1)[1]) for x in q.stderr.splitlines() if "big loss" in x)); print("differences:", len(odd)); [print("  ", x) for x in odd[:25]]


if __name__ == "__main__":
    a = sys.argv[1:]; full = K.DATA / "h1"; folder = full if (full / "USDJPY.parquet").exists() and "small" not in a else K.DATA / "hourcheck_root/h1"
    sys.exit(main(a[0], folder, a[1] if len(a) > 1 and a[1][:2] == "20" else "2012-12-28", int(a[2]) if len(a) > 2 and a[2].isdigit() else 99) or 0)

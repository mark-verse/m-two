"""Proofs for REVIEW_1.md. Reads recorded prices and saved trades only. Runs no strategy on the locked dates and never runs C.

  python audit/review1_checks.py frozen    # do the shipped lines of Frozen.mqh compile? (as C++, g++)
  python audit/review1_checks.py f7        # inputs changed on a running agent: MT5 keeps global and static variables
  python audit/review1_checks.py safety    # the 52 safety checks again, with the frozen rule B instead of rule T (2012 prices)
  python audit/review1_checks.py lock      # last readable date with and without fxlab.clocktest's change
  python audit/review1_checks.py pips      # price move before the spread, spread and other costs of the exam trades
  python audit/review1_checks.py numbers   # figures of FINAL_REPORT.md worked out again
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
os.environ["NUMBA_CACHE_DIR"] = tempfile.mkdtemp(); sys.dont_write_bytecode = True
import numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT)); R = ROOT / "reports"; PIP = lambda s: .01 if s.endswith("JPY") else .0001


def frozen():
    s = (ROOT / "mt5/Include/FxAgent/Frozen.mqh").read_text(); print("blocks that start with ArrayResize:", s.count("ArrayResize(leg"), "| lines with 'void FrozenLegs':", s.count("void FrozenLegs"))
    w = Path(tempfile.mkdtemp()); (w / "p.cpp").write_text("#include <string>\n#include <vector>\n#define string std::string\ntemplate <class T> struct Arr : std::vector<T> {};\ntemplate <class T> int ArrayResize(Arr<T> &a, int n) { a.resize(n); return n; }\n" + re.sub(r"\b(\w+) &(\w+)\[\]", r"Arr<\1> &\2", s) + "\nint main() { Arr<SLeg> l; FrozenLegs(l); return l.size() == 1 ? 0 : 1; }\n")
    q = subprocess.run(["g++", "-std=c++17", "-o", str(w / "p"), str(w / "p.cpp")], capture_output=True, text=True); print("g++ exit", q.returncode); print(q.stderr[:300].replace(str(w), ""))


F7 = r'''
int reinit() { OnDeinit(5); boot_code = OnInit(); if(boot_code != INIT_SUCCEEDED) REMOVED = true; if(!REMOVED) { tick(); X.utc += 16; X.now += 16; tick(); } return boot_code; }
void f7(const std::vector<SLeg> &L) { std::vector<SLeg> none; auto s = [&](const char *n) { printf("  %-46s not trading=%d dead=%d opened so far=%d open now=%d removed=%d daily limit %.2f%% total stop at %.0f\n", n, (int)guard.Paused(), (int)guard.Dead(), entries(), mine(), (int)REMOVED, guard.soft_daily_pct, guard.soft_total_equity); };
  puts("line 2: wrong AccountNumber"); fresh(none); boot(); run(100, 101); AccountNumber = 778; reinit(); run(101, 102); s("after F7");
  puts("lines 3, 5, 6: test trade, then the two order drills"); fresh(none); boot(); run(100, 101); Drill = DRILL_TEST_TRADE; reinit(); run(101, 102); s("drill 5"); Drill = DRILL_NONE; reinit(); broker.CloseAll("x"); deliver(); Drill = DRILL_REJECT; reinit(); run(102, 105); s("drill 3"); Drill = DRILL_NONE; reinit(); Drill = DRILL_LOST_REPLY; reinit(); run(105, 108); s("drill 4");
  puts("line 4 and back to 'No drill'"); fresh(none); boot(); run(100, 101); Drill = DRILL_DAILY_LOSS; reinit(); run(101, 102); Drill = DRILL_NONE; reinit(); run(102, 103); s("no drill");
  puts("line 13 and back to 'No drill'"); fresh(none); boot(); run(100, 101); Drill = DRILL_TOTAL_STOP; reinit(); run(101, 102); Drill = DRILL_NONE; reinit(); run(102, 103); s("no drill");
  puts("ResumeNow after the STOP button"); fresh(L); boot(); run(100, 101); EmergencyStop("STOP button"); ResumeNow = true; reinit(); run(101, 103); s("ResumeNow = true with F7"); boot(); s("ResumeNow = true, attached again");
  puts("line 4, then line 5 on the same day, agent attached again each time"); ResumeNow = false; fresh(none); Drill = DRILL_TEST_TRADE; boot(); run(100, 101); Drill = DRILL_DAILY_LOSS; boot(); run(101, 102); Drill = DRILL_REJECT; boot(); run(102, 104); s("drill 3, two hours later"); printf("  log says 'test trade refused: blocked until tomorrow': %d\n", (int)logged("test trade refused: blocked until tomorrow")); }
'''


def ea(what):
    from fxlab import contest as C, market as K
    from tests.ea_full import run as TR
    w = Path(tempfile.mkdtemp()); lab = C.Lab({"B": (C.S.ROUND1["B"][0], [dict(k=1.5, stop=0.75, last=14)])}, "2012-01-02", "2012-12-28", K.PAIRS, res=60); m = lab.m; rows = []; days = m.dates.astype("datetime64[s]").astype("i8") // 86400
    for p, name in enumerate(m.pairs):
        ix = np.flatnonzero(~np.isnan(m.px[p, 0])); d = pd.DataFrame(m.px[p][:, ix].T); d.insert(0, "u", m.t[ix]); d.insert(0, "s", m.srv[ix]); d.insert(0, "n", name); rows.append(d)
    pd.concat(rows).to_csv(w / "c.csv", index=False, header=False, float_format="%.10f"); pd.concat([pd.DataFrame({"p": n, "d": days, "l": lab.swap["normal"][p, 0] * lab.nights, "s": lab.swap["normal"][p, 1] * lab.nights}) for p, n in enumerate(m.pairs)]).to_csv(w / "s.csv", index=False, header=False)
    (w / "l.csv").write_text("B,1.5,0.75,14,0\n"); (w / "agent_translated.h").write_text(TR.translate()); s = (TR.HERE / "main.cpp").read_text(); i = s.index("int main(int argc")
    (w / "main.cpp").write_text(s[:i] + F7 + s[i:].replace('if(std::string(v[1]) == "safety")', 'if(std::string(v[1]) == "f7") { f7({legs_[0]}); return 0; }\n   if(std::string(v[1]) == "safety")'))
    subprocess.run(["g++", "-std=c++17", "-O2", "-w", "-I", str(TR.HERE), "-I", str(w), "-o", str(w / "ea"), str(w / "main.cpp")], check=True); print(subprocess.run([str(w / "ea"), what, *(str(w / f) for f in ("c.csv", "s.csv", "l.csv")), str(w)], capture_output=True, text=True).stdout)


def lock():
    import datetime as dt
    from fxlab import dukascopy as D, market as K
    end = lambda: dt.datetime.fromtimestamp(int(pd.read_parquet(D.M1 / "AUDUSD.parquet").t.max()), dt.UTC); D.M1 = Path(tempfile.mkdtemp()); print("without the wrapper: a load that names no end date reads to", K.load(["EURUSD"], "2022-01-01", res=60).dates[-1].date())
    D.build("AUDUSD"); print("  build keeps minutes to", end()); K.allowed_end = D.allowed_end = lambda: K.DEV_END; print("with the wrapper: the same load reads to", K.load(["EURUSD"], "2022-01-01", res=60).dates[-1].date()); D.build("AUDUSD"); print("  build keeps minutes to", end(), "(AUDUSD files stand in, because EURUSD is still downloading)")
    for n, f in (("load to 2022-06-01", lambda: K.load(["EURUSD"], "2022-05-01", "2022-06-01", None, 60)), ("load from another folder", lambda: K.load(["EURUSD"], "2022-05-01", None, "/tmp", 60)), ("file list to 2022-06-02", lambda: list(D.candle_jobs("EURUSD", dt.datetime(2022, 5, 30), dt.datetime(2022, 6, 2))))):
        try: f(); print(" ", n, "NOT REFUSED")
        except PermissionError as e: print(" ", n, "refused:", e)


def pips():
    a = pd.read_csv(ROOT / "audit/exam_trades_corrected_normal.csv", parse_dates=["entry_utc", "exit_utc"]); p = a.symbol.map(PIP); h = (a.exit_utc.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None) + pd.Timedelta(hours=7)).dt.hour
    slip = np.where(a.reason == "stop", np.where((h >= 22) | (h < 2), 3.0, .5), .2) + .1316 + .2; value = 1e5 * p / np.where(a.symbol.str[:3] == "USD", a.exit_px, 1); a["after_spread"] = (a.exit_px - a.entry_px) * a.dir / p + slip; a["commission_slippage"] = 7 / value + slip; a["usd"] = value * a.lots; parts = []
    for s, g in a.groupby("symbol"): q = pd.read_parquet(ROOT / f"data/h1/{s}.parquet").set_index("t"); f = lambda c: (q.ao - q.bo).reindex((c - pd.Timestamp(0)).dt.total_seconds().astype(int)).to_numpy() / PIP(s); parts.append(pd.Series((f(g.entry_utc) + f(g.exit_utc)) / 2, g.index))
    a["spread"] = pd.concat(parts); a["before_spread"] = a.after_spread + a.spread; a["group"] = np.where(a.symbol == "USDJPY", "USDJPY", "the other five"); c = ["before_spread", "spread", "after_spread", "commission_slippage"]
    print("average pips a trade"); print(a.groupby("group")[c].mean().assign(trades=a.groupby("group").size()).round(2).to_string()); u = a[c].mul(a.usd, axis=0).sum(); print("dollars, all pairs:", u.round(2).to_dict(), "| all costs as a share of the move before the spread: %.0f%%" % (100 * (u.spread + u.commission_slippage) / u.before_spread))


def numbers():
    x, d, big = (pd.read_csv(R / f, parse_dates=["date"]) for f in ("exam_trades.csv", "round1_trades_B.csv", "exam_trades_100k.csv")); e = json.loads((R / "exam.json").read_text()); eq = pd.read_csv(R / "exam_equity.csv").equity_1000.ffill(); p = 100 * (eq / eq.shift().fillna(1000) - 1); m = np.array(list(e["views"]["B"]["all locked"]["months_pct"].values())); y = 1653 / 365.25
    print(f"net {x.net.sum():.2f} | average day {p.mean():.4f}% | days {len(p)}, at 1%: {(p >= 1).sum()} | months: low, middle, high {np.quantile(m, [.1, .5, .9]).round(2)}, worst {m.min():.2f}, best {m.max():.2f}, without a trade {(m == 0).sum()} of {len(m)}"); print(f"years to double: compounded {np.log(2) / np.log(eq.iloc[-1] / 1000) * y:.0f}, from the average day {np.log(2) / np.log(1 + p.mean() / 100) / len(p) * y:.0f}, without compounding {1000 / x.net.sum() * y:.0f}")
    print(f"chance of losing 20% before doubling with no edge and tiny trades (ln 2 / (ln 2 + ln 1.25)): {np.log(2) / (np.log(2) + np.log(1.25)):.0%}"); print(f"$100,000 account: {e['signals']} signals, {len(big)} trades, so {e['signals'] - len(big)} signals were not taken"); print("USDJPY in development:", round(d[d.symbol == "USDJPY"].net.sum(), 2), "| is 87.61 in round1.json:", "87.6" in (R / "round1.json").read_text()); print("best five:", round(d.net.nlargest(5).sum(), 4)); c = json.loads((ROOT / "data/ecb_check.json").read_text()); print("ECB check covers", c["first"], "to", c["last"])


if __name__ == "__main__": {"frozen": frozen, "f7": lambda: ea("f7"), "safety": lambda: ea("safety"), "lock": lock, "pips": pips, "numbers": numbers}[sys.argv[1]]()

"""Proofs for REVIEW_2.md. Recorded 2012 prices and saved results only. Runs no strategy on the locked dates and never runs C.

  python audit/review2_checks.py guide     # the drill table of SETUP_GUIDE.md, section 8, line by line, inputs changed with F7
  python audit/review2_checks.py days      # the daily phone message: every day, and when the computer was off at midnight
  python audit/review2_checks.py numbers   # chance of losing 20% first, longest start message, strategy R's settings
The checks of round 1 are repeated with: python audit/review1_checks.py frozen | f7 | safety | lock
"""
import json, re, sys
from pathlib import Path
sys.dont_write_bytecode = True; sys.path.insert(0, str(Path(__file__).parent))
import review1_checks as R1                                                 # builds the agent with its stand-in server
import numpy as np, pandas as pd

HEAD = r'''
size_t H = 100; int seen_log = 0;
void more() { fflush(LOGF); FILE *f = fopen((DIR + "/log.txt").c_str(), "r"); char b[4000]; int n = 0; while(fgets(b, 4000, f)) if(++n > seen_log && !strstr(b, "INFO") && !strstr(b, "LABEL") && !strstr(b, "Day ")) printf("        log: %s", b + (b[4] == '.' ? 20 : 0)); seen_log = n; fclose(f); }
void step(const char *n) { X.utc++; X.now++; OnDeinit(5); REMOVED = false; boot_code = OnInit(); if(boot_code != INIT_SUCCEEDED) REMOVED = true; H = run(H, H + 1); printf("  %-58s open now=%d paused=%d stopped=%d left the chart=%d\n", n, mine(), (int)(guard.Paused() && !guard.Dead()), (int)guard.Dead(), (int)REMOVED); more(); }
void say(const char *n) { X.utc++; X.now++; tick(); printf("  %-58s open now=%d paused=%d stopped=%d\n", n, mine(), (int)(guard.Paused() && !guard.Dead()), (int)guard.Dead()); more(); }
void by_hand() { for(int i = (int)X.P.size() - 1; i >= 0; i--) { Sym &s = X.S[X.P[i].sym]; X.close(i, X.P[i].type == 0 ? s.bid : s.ask, DEAL_REASON_MOBILE, 0, ""); } deliver(); }
'''
GUIDE = HEAD + r'''
void f7(const std::vector<SLeg> &L) { std::vector<SLeg> none; fresh(none); X.now = T[H]; boot(); H = run(H, H + 1); fflush(LOGF); more();
  puts("line 1"); RiskPercent = 1.0; step("RiskPercent = 1.0"); RiskPercent = 0.5; REMOVED = false; boot(); H = run(H, H + 1); more();
  puts("line 3"); Drill = DRILL_TEST_TRADE; step("drill 5"); Drill = DRILL_NONE; step("back to No drill");
  puts("line 4, right after line 3, as the guide says"); Drill = DRILL_REJECT; step("drill 3"); Drill = DRILL_NONE; step("back to No drill");
  puts("line 5"); by_hand(); say("that trade closed by hand"); ResumeNow = true; Drill = DRILL_LOST_REPLY; step("ResumeNow = true, drill 4"); ResumeNow = false; Drill = DRILL_NONE; step("back");
  puts("line 6"); for(auto &p : X.P) p.sl = 0; say("stop removed by hand");
  puts("line 7"); Drill = DRILL_TEST_TRADE; step("drill 5"); Drill = DRILL_NONE; step("back to No drill"); by_hand(); say("closed from the phone");
  puts("line 8"); ResumeNow = true; Drill = DRILL_TEST_TRADE; step("ResumeNow = true, drill 5"); ResumeNow = false; Drill = DRILL_NONE; step("back"); OnChartEvent(CHARTEVENT_OBJECT_CLICK, 0, 0, BTN); deliver(); say("STOP button");
  puts("line 9"); ResumeNow = true; Drill = DRILL_TEST_TRADE; step("ResumeNow = true, drill 5"); ResumeNow = false; Drill = DRILL_NONE; step("back"); X.O.push_back({1, A, 0, ORDER_TYPE_BUY_LIMIT}); say("pending order by hand"); X.O.clear();
  puts("line 12"); ResumeNow = true; Drill = DRILL_TEST_TRADE; step("ResumeNow = true, drill 5"); ResumeNow = false; Drill = DRILL_TOTAL_STOP; step("drill 2"); Drill = DRILL_NONE; step("back to No drill");
  puts("line 13"); Drill = DRILL_TEST_TRADE; step("drill 5"); Drill = DRILL_DAILY_LOSS; step("drill 1"); Drill = DRILL_NONE; step("back to No drill");
  puts("line 4 with line 3's trade closed first"); fresh(none); seen_log = 0; H = 200; X.now = T[H]; boot(); H = run(H, H + 1); more(); Drill = DRILL_TEST_TRADE; step("drill 5"); Drill = DRILL_NONE; step("back to No drill"); by_hand(); say("that trade closed by hand"); ResumeNow = true; Drill = DRILL_REJECT; step("ResumeNow = true, drill 3");
}
'''
DAYS = HEAD + r'''
int daymsg() { int n = 0; for(auto &s : X.phone) n += s.find("FxAgent: Day ") == 0; return n; }
int rows_() { int r = -1; FILE *f = fopen((DIR + "/FxAgent/daily.csv").c_str(), "r"); char b[4000]; while(f && fgets(b, 4000, f)) r++; if(f) fclose(f); return r; }
void f7(const std::vector<SLeg> &L) { size_t n = T.size(); std::set<datetime> d; for(auto t : T) d.insert(t / 86400);
  fresh(L); boot(); run(0, n); size_t m = 0; std::string longest; for(auto &s : X.phone) if(s.size() > m) { m = s.size(); longest = s; } printf("agent always on: %zu days of prices, %d daily messages, %d lines in daily.csv. Longest message of the year: %zu characters: %s\n", d.size(), daymsg(), rows_(), m, longest.c_str());
  int nights = 0, cut = 0; fresh(L); boot(); for(size_t i = 0; i < n; i++) { int h = T[i] % 86400 / 3600; if(h == 23) { OnDeinit(1); size_t k = i; while(k < n && T[k] / 86400 == T[i] / 86400) k++; nights++; if(k >= n) break; clock_(T[k], 3000); quotes(T[k], 0, X.now); boot(); i = k; continue; } hour(T[i]); }
  printf("computer off every night from 23:00 server time to 00:50: %d nights, %d daily messages, %d lines in daily.csv\n", nights, daymsg(), rows_());
  std::vector<SLeg> none; fresh(none); ResumeNow = true; boot(); run(100, 101); guard.Pause("a loss was more than 1.5 times the planned risk"); boot(); printf("ResumeNow left on true: a pause, then a restart of MetaTrader: still paused=%d\n", (int)guard.Paused()); }
'''


def numbers():
    e = json.loads((R1.R / "exam.json").read_text()); x = pd.read_csv(R1.R / "exam_trades.csv"); r = x.net.to_numpy()
    print(f"fair game in dollars, 1,000 to 800 or 2,000: {(2000 - 1000) / (2000 - 800):.1%} lose 20% first. Zero average growth of the logarithm: {np.log(2) / (np.log(2) + np.log(1.25)):.1%}")
    c = 40.25 / len(r); s = r.std(ddof=1); th = 2 * c / s ** 2; print(f"no skill at all, so every trade pays its average cost of ${c:.3f} (all costs $40.25 on {len(r)} trades, review1_checks.py pips; standard deviation ${s:.2f}): {1 - np.expm1(th * 200) / np.expm1(th * 1200):.4%} lose $200 before making $1,000")
    q = (R1.ROOT / "mt5/Include/FxAgent/Frozen.mqh").read_text(); g = lambda k: re.search(rf'#define {k}\s+"(.*)"', q)[1]; b = f"FxAgent: {g('FXA_LABEL_SHORT')}. Started v1.0.0, rule {g('FXA_FROZEN_ID')}, equity 1000.00, NOT TRADING: "
    for why in ("EURUSD: broker terms changed from 5|100000.00|0.0100|0.0100|EUR|USD to 5|100000.00|0.1000|0.1000|EUR|USD", "Broker clock is GMT+3.0 h, the tested clock is GMT+2.0 h. Bars would not match the backtest."): print(len(b + why), "characters (cut at 250):", b + why)
    t = pd.read_csv(R1.R / "round1_settings.csv")
    for k, z in t.groupby("strategy"): print(k, "settings", len(z), "| without a trade", int((z.B_trades == 0).sum()), "| made money on $1,000", int((z.B_net_usd > 0).sum()), "| on $100,000", int((z.A_net_usd > 0).sum()), "| lost more than $170", int((z.B_net_usd < -170).sum()))
    f = R1.R / "causes_time.csv"
    if f.exists(): v = pd.read_csv(f); v = v[[c for c in v if c.startswith("t")]].to_numpy(); print(f"causes_time.csv: {v.size} looks, {(abs(v) >= 2).sum()} with t of 2 or more either way (best {v.max()}, worst {v.min()}); luck alone gives about {v.size * .0455:.0f} if they were independent")


if __name__ == "__main__":
    if sys.argv[1] == "numbers": numbers()
    else: R1.F7 = {"guide": GUIDE, "days": DAYS}[sys.argv[1]]; R1.ea("f7")

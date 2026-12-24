// Runs the whole agent against the stand-in server. argv: compare|safety  candles.csv  swap.csv  legs.csv  work_folder
#include "shim.h"
#include "agent_translated.h"
#include <set>
Server X; FILE *LOGF = nullptr; std::string DIR; std::map<int, FILE *> FH; int FN = 0; bool REMOVED = false;
std::vector<datetime> T; std::map<std::string, std::map<datetime, size_t>> AT; Server FRESH; int RUNS = 0; std::string WORK; bool WRONG_CLOCK = false;
const string A("AUDUSD"), E("EURUSD");

void deliver() { while(!X.pending.empty()) { MqlTradeTransaction t; t.type = TRADE_TRANSACTION_DEAL_ADD; t.deal = X.pending.front(); X.pending.erase(X.pending.begin()); OnTradeTransaction(t, MqlTradeRequest(), MqlTradeResult()); } }
void boot(); void hand_close();
int big_losses = 0; bool OWNER = false;   // OWNER: somebody lifts the pause after a loss above 1.5 times the plan, at once
void tick() { if(REMOVED) return; try { OnTimer(); deliver(); if(guard.Dead()) hand_close(); if(OWNER && guard.Paused() && StringFind(journal.Load("PAUSED"), "a loss was more") == 0) { big_losses++; guard.Resume(); } } catch(Crash &) { X.pending.clear(); boot(); } }          // a crash loses every message that was on its way
int  boot_code = 0;
void boot()
  {
   journal = CJournal(); broker = CBroker(); guard = CGuard(); signals = CSignals(); legs.clear(); syms.clear(); was_connected = true; ready = false; online_since = 0; last_step = 0; tested = false; REMOVED = false; X.pending.clear();
   boot_code = OnInit(); if(boot_code != INIT_SUCCEEDED) { REMOVED = true; return; }
   tick(); X.utc += 16; X.now += 16; tick();
  }
void fresh(const std::vector<SLeg> &l)
  {
   if(LOGF) fclose(LOGF); DIR = WORK + "/run" + std::to_string(++RUNS); std::filesystem::create_directories(DIR + "/FxAgent"); LOGF = fopen((DIR + "/log.txt").c_str(), "w");
   X = FRESH; LEGS.assign(l.begin(), l.end()); TM = 0; AccountNumber = 777; RiskPercent = 0.5; Drill = DRILL_NONE; ResumeNow = false; WRONG_CLOCK = false; tested = false; REMOVED = false;
  }
void quotes(datetime t, int k, datetime now) { for(auto &s : X.S) { auto it = AT[s.first].find(t); if(it == AT[s.first].end()) continue; const Candle &c = s.second.c[it->second]; s.second.bid = c.o[k]; s.second.ask = c.a[k]; s.second.time = now; } }
void clock_(datetime t, int sec) { X.now = t + sec; X.utc = 0; for(auto &s : AT) { auto it = s.second.find(t); if(it != s.second.end()) { X.utc = X.S[s.first].c[it->second].utc + sec; break; } } if(WRONG_CLOCK) X.utc += 7200; }
int mine() { int n = 0; for(auto &p : X.P) n += p.magic == FXA_MAGIC; return n; }
int entries(datetime from = 0) { int n = 0; for(auto &d : X.D) n += d.entry == 0 && d.magic == FXA_MAGIC && d.time >= from; return n; }
int most_open = 0, two_in_pair = 0; datetime day_now = 0;
void hour(datetime t, const std::function<void()> &mid = nullptr)
  {
   clock_(t, 5); quotes(t, 0, X.now);
   if(day_now != t / 86400) { day_now = t / 86400; for(auto &p : X.P) { auto &w = X.S[p.sym].swap; auto it = w.find(day_now); if(it != w.end()) p.swap += (p.type == 0 ? it->second.first : it->second.second) * p.vol; } }
   tick(); std::set<std::string> seen; for(auto &p : X.P) if(p.magic == FXA_MAGIC && !seen.insert(p.sym).second) two_in_pair++; most_open = std::max(most_open, mine());
   if(mid) mid();
   for(int late : {70, 240}) { clock_(t, late); tick(); }      // a real terminal calls every second; only the clock moves, the recorded quote stays
   clock_(t, 900);
   for(int i = (int)X.P.size() - 1; i >= 0; i--)
     { Pos &p = X.P[i]; auto it = AT[p.sym].find(t); if(p.sl <= 0 || it == AT[p.sym].end()) continue; const Candle &c = X.S[p.sym].c[it->second];
       if(p.type == 0 && c.o[2] <= p.sl) X.close(i, std::min(p.sl, c.o[0]), DEAL_REASON_SL, 0, "sl"); else if(p.type == 1 && c.a[1] >= p.sl) X.close(i, std::max(p.sl, c.a[0]), DEAL_REASON_SL, 0, "sl"); }
   deliver();
   clock_(t, 1800); for(auto &p : X.P) { auto it = AT[p.sym].find(t); if(it == AT[p.sym].end()) continue; Sym &s = X.S[p.sym]; const Candle &c = s.c[it->second]; int k = p.type == 0 ? 2 : 1; s.bid = c.o[k]; s.ask = c.a[k]; s.time = X.now; }
   tick(); clock_(t, 3590); quotes(t, 3, X.now); tick();
  }
size_t run(size_t a, size_t b, const std::function<void()> &mid = nullptr) { for(size_t i = a; i < b && i < T.size(); i++) hour(T[i], mid); return std::min(b, T.size()); }
std::string deals() { std::string s; char b[200]; for(auto &d : X.D) if(d.pid) { snprintf(b, 200, "%s %ld %d %d %.2f %.5f %.5f|", d.sym.c_str(), d.time / 3600, d.type, d.entry, d.vol, d.price, d.sl); s += b; } return s; }
bool told(const char *w) { for(auto &s : X.phone) if(s.find(w) != std::string::npos) return true; for(auto &s : X.popup) if(s.find(w) != std::string::npos) return true; return false; }
bool logged(const char *w) { fflush(LOGF); std::string s; FILE *f = fopen((DIR + "/log.txt").c_str(), "r"); char b[4000]; while(fgets(b, 4000, f)) if(strstr(b, w)) { fclose(f); return true; } fclose(f); return false; }
int bad = 0, good = 0; void check(const char *n, bool ok, const std::string &x = "") { printf("%-4s %s%s\n", ok ? "PASS" : "FAIL", n, x.empty() ? "" : (" (" + x + ")").c_str()); (ok ? good : bad)++; }
std::string N(long v) { return std::to_string(v); }
int hand(int type, double vol) { Sym &s = X.S[A]; X.open(A, type, vol, type == 0 ? s.ask : s.bid, type == 0 ? 0.0001 : 99.0, 0, "by hand", DEAL_REASON_CLIENT); X.opened_without_stop = 0; X.pending.clear(); return (int)X.P.size() - 1; }
void hand_close() { for(int i = (int)X.P.size() - 1; i >= 0; i--) if(X.P[i].magic == 0) { Sym &s = X.S[X.P[i].sym]; X.close(i, X.P[i].type == 0 ? s.bid : s.ask, DEAL_REASON_CLIENT, 0, "by hand"); } X.pending.clear(); }

int day_messages() { int k = 0; for(auto &s : X.phone) k += s.find("FxAgent: Day ") == 0; return k; }
std::vector<std::vector<std::string>> day_rows() { std::vector<std::vector<std::string>> r; FILE *f = fopen((DIR + "/FxAgent/daily.csv").c_str(), "r"); char b[4000]; while(f && fgets(b, 4000, f)) { std::vector<std::string> c; std::string x; for(char *q = b; *q; q++) if(*q == ',') { c.push_back(x); x = ""; } else x += *q; c.push_back(x); r.push_back(c); } if(f) fclose(f); if(!r.empty()) r.erase(r.begin()); return r; }

void safety(const std::vector<SLeg> &L)
  {
   size_t n = T.size(); bool done; size_t i; int e0; datetime at;
   fresh(L); boot(); run(0, n); const std::string base = deals(); const int trades = entries(), plain_sends = X.sends; size_t rows = 0; { FILE *f = fopen((DIR + "/FxAgent/daily.csv").c_str(), "r"); char b[4000]; while(f && fgets(b, 4000, f)) rows++; if(f) fclose(f); }
   std::set<datetime> days; for(auto t : T) days.insert(t / 86400);
   check("plain run opens trades, every one with a stop", trades > 15 && X.opened_without_stop == 0, N(trades) + " trades"); check("a stop is never moved away", X.stop_moved_away == 0); check("one line a day in the daily report", rows == days.size(), N(rows - 1) + " finished days + title, " + N(days.size()) + " days of prices");
   fresh(L); boot(); for(i = 0; i < n; i++) { hour(T[i], i % 37 == 5 ? std::function<void()>([] { OnDeinit(0); boot(); }) : nullptr); } check("restart every 37 hours: same trades as without restarts", deals() == base);
   fresh(L); boot(); X.faults = {3, 0, 0, 3, 0, 3}; run(0, n); check("terminal dies right after an order was filled, 3 times: same trades, none doubled", deals() == base && X.faults.empty());
   fresh(L); boot(); X.faults = {1, 0, 0, 1, 1, 0, 1}; run(0, n); check("reply lost although the order was filled: same trades, none doubled", deals() == base && X.faults.empty());
   fresh(L); boot(); X.faults = {2}; done = false; for(i = 0; i < n && !done; i++) { int s = X.sends; hour(T[i], [&] { if(X.sends > s) done = true; }); } check("order lost before it reached the market: waits a minute, then one new try", entries() == 1 && mine() <= 1 && X.sends <= 3 && logged("never reached the market"));
   fresh(L); boot(); X.faults = {10004, 10021}; run(0, n); check("refused twice (new price), filled on the third try", deals() == base && X.faults.empty());
   fresh(L); boot(); X.faults = {10019}; run(0, n); check("refused for good: signal dropped, one alert, no repeated orders", entries() == trades - 1 && X.faults.empty() && X.sends <= plain_sends, N(entries()) + " of " + N(trades) + " trades, " + N(X.sends) + " orders sent against " + N(plain_sends)); check("  the owner is told", told("order refused"));
   fresh(L); boot(); done = false; run(0, n, [&] { if(!done && mine() == 1) { done = true; for(auto &p : X.P) p.sl = 0; for(int z = 0; z < 5; z++) { X.now++; X.utc++; tick(); } check("a trade without a stop is found: closed at once", mine() == 0 && told("has no stop loss")); } });
   // limits, with real price moves. A trade by hand on the same account makes the loss big enough.
   fresh(L); boot(); done = false; at = 0; i = run(0, n, [&] { if(at) return; if(mine() && X.P.size() == (size_t)mine()) hand(X.P[0].type, 1.0); if(!mine()) hand_close(); });
   for(auto &s : X.phone) if(s.find("DAILY LOSS LIMIT") != std::string::npos) done = true; check("daily loss limit goes off on real price moves", done);
   fresh(L); boot(); done = false; at = 0; int left = -1, later = 0; for(i = 0; i < n; i++)
     { bool was = told("DAILY LOSS LIMIT"); e0 = entries(); hour(T[i], [&] { if(!at && mine() && X.P.size() == (size_t)mine()) hand(X.P[0].type, 1.0); }); if(!was && told("DAILY LOSS LIMIT")) { at = T[i] / 86400; left = mine(); hand_close(); } else if(at && T[i] / 86400 == at) later += entries() - e0; }
     check("  own trades are closed at once", left == 0); check("  no new trade until the next server day", at > 0 && later == 0); check("  trading goes on the next day", entries((at + 1) * 86400) > 0, N(entries((at + 1) * 86400)) + " later trades");
   for(double money : {1000.0, 10000.0}) {   // a demo account may hold more than 1,000: the agent still counts from 1,000
   printf("-- demo account with %.0f USD\n", money); fresh(L); X.deposit = money; boot(); at = 0; for(i = 0; i < n; i++) { bool was = guard.Dead(); hour(T[i], [&] { if(!at && mine() && X.P.size() == (size_t)mine()) hand(X.P[0].type, 8.0); }); if(!was && guard.Dead()) { at = X.now; left = mine(); hand_close(); break; } if(!mine()) hand_close(); }
     check("total stop goes off on real price moves", at > 0 && told("TOTAL STOP")); check("  own trades are closed at once", left == 0);
     size_t k = i + 1; e0 = entries(); run(k, k + 500); check("  no trade in the next 500 hours", entries() == e0); boot(); run(k + 500, k + 1000); check("  still stopped after a restart", entries() == e0 && (guard.Dead() || REMOVED), REMOVED ? "refuses to start" : "total stop kept");
     std::filesystem::remove_all(DIR + "/FxAgent"); std::filesystem::create_directories(DIR + "/FxAgent"); boot(); run(k + 1000, k + 1500); check("  still stopped after all its files were deleted", entries() == e0);
     Drill = DRILL_TOTAL_STOP; boot(); Drill = DRILL_NONE; boot(); run(k + 1500, k + 2000); check("  a drill afterwards does not lift the real total stop", entries() == e0); }
   for(int mode = 1; mode <= 2; mode++)
     { fresh(L); TM = mode; boot(); at = 0; left = -1; later = 0; for(i = 0; i < n; i++) { bool was = told("+1% reached"); e0 = entries(); hour(T[i], [&] { if(!at && mine() && X.P.size() == (size_t)mine()) hand(X.P[0].type, 0.3); }); if(!was && told("+1% reached")) { at = T[i] / 86400; left = mine(); hand_close(); } else if(at && T[i] / 86400 == at) later += entries() - e0; if(!mine()) hand_close(); }
       check(mode == 1 ? "+1% option 1: closes all, no new trade that day" : "+1% option 2: keeps trades, no new trade that day", at > 0 && later == 0 && (mode == 2 || left == 0)); }
   fresh(L); boot(); run(0, 1000); X.connected = false; e0 = X.sends; run(1000, 1100); bool quiet = X.sends == e0; X.connected = true; run(1100, n); check("no connection for 100 hours: no order is sent, trading goes on afterwards", quiet && X.sends_offline == 0 && entries(T[1100]) > 0); check("  the owner is told", told("Connection lost") && told("Connection is back"));
   fresh(L); boot(); done = false; at = 0; run(0, n, [&] { if(!done && mine()) { done = true; at = X.now; Sym &s = X.S[X.P[0].sym]; X.close(0, X.P[0].type == 0 ? s.bid : s.ask, DEAL_REASON_MOBILE, 0, ""); deliver(); } }); check("a trade closed by hand pauses the agent", entries(at + 1) == 0 && told("closed a trade by hand"));
     boot(); check("  the pause survives a restart", guard.Paused()); ResumeNow = true; boot(); check("  ResumeNow lifts it", !guard.Paused()); 
   for(int v = 0; v < 2; v++)
     { fresh(L); boot(); done = false; at = 0; int flat = 0; run(0, n, [&] { if(!done && mine()) { done = true; at = X.now; if(v == 1) X.faults = {10018}; OnChartEvent(CHARTEVENT_OBJECT_CLICK, 0, 0, BTN); deliver(); flat = mine(); if(v == 1) { X.now++; tick(); flat = flat == 1 ? mine() : 9; } } });
       check(v == 0 ? "STOP button: closes all and pauses" : "STOP button while the broker refuses to close: tried again until closed", flat == 0 && entries(at + 1) == 0); if(v == 0) { boot(); check("  still paused after a restart", guard.Paused()); } }
   fresh(L); boot(); done = false; at = 0; run(0, n, [&] { if(!done && mine()) { done = true; at = X.now; X.O.push_back({1, A, 0, ORDER_TYPE_BUY_LIMIT}); X.now++; tick(); } }); check("STOP from the phone (a pending order placed by hand): closes all and pauses", mine() == 0 && entries(at + 1) == 0 && at > 0);
   fresh(L); AccountNumber = 778; boot(); run(0, 500); check("wrong account number: refuses to start", REMOVED && X.sends == 0); fresh(L); X.mode = 2; boot(); run(0, 500); check("real-money account: refuses to start", REMOVED && X.sends == 0); fresh(L); X.currency = "EUR"; boot(); run(0, 500); check("account not in dollars: refuses to start", REMOVED && X.sends == 0);
   fresh(L); RiskPercent = 0.6; boot(); check("risk above 0.5% typed in: refuses to start", boot_code == INIT_PARAMETERS_INCORRECT);
   fresh(L); X.now = T[0]; WRONG_CLOCK = true; boot(); run(0, n); check("broker clock 2 hours off: no trade, owner told", X.sends == 0 && told("Broker clock"));
   fresh(L); boot(); run(0, 1000); for(auto &s : X.S) s.second.contract = 1000; at = X.now; run(1000, n); check("broker changes the contract size: no new trade", entries(at + 1) == 0 && guard.Paused());
   fresh(L); boot(); run(0, 1000); X.algo = false; at = X.now; run(1000, 1500); e0 = entries(at + 1); X.algo = true; run(1500, n); check("Algo Trading switched off: no trade until it is on again", e0 == 0 && entries(at + 1) > 0);
   // the computer is off every night from 23:00 server time to the first hour of the next day
   fresh(L); boot(); int nights = 0; for(i = 0; i < n; i++) { if(T[i] % 86400 / 3600 != 23) { hour(T[i]); continue; } OnDeinit(1); size_t k = i; while(k < n && T[k] / 86400 == T[i] / 86400) k++; if(k >= n) break; nights++; clock_(T[k], 3000); quotes(T[k], 0, X.now); boot(); i = k; }
     { auto r = day_rows(); double sum = 0, avg = 0; for(auto &x : r) { sum += atof(x[3].c_str()); avg += atof(x[4].c_str()); } double left = guard.Equity() - 1000 - sum;
       check("computer off every midnight: one message and one line for every day", nights > 200 && (int)r.size() >= nights && day_messages() == (int)r.size(), N(nights) + " nights, " + N(r.size()) + " lines, " + N(day_messages()) + " messages");
       check("  the days add up to the account's result", !r.empty() && std::fabs(left) < 6, r.empty() ? "" : "not yet reported: " + std::to_string(left)); check("  the average counts every day", !r.empty() && atoi(r.back()[14].c_str()) == (int)r.size() && std::fabs(atof(r.back()[12].c_str()) - avg / r.size()) < 0.001); }
   // ResumeNow left on true
   { std::vector<SLeg> no; fresh(no); boot(); run(100, 101); guard.Pause("test one"); ResumeNow = true; boot(); check("ResumeNow lifts a pause", !guard.Paused()); guard.Pause("test two"); boot(); check("  left on true, it does not lift the next pause", guard.Paused() && told("ResumeNow works once"));
     ResumeNow = false; boot(); check("  back to false: still paused", guard.Paused()); ResumeNow = true; boot(); check("  true again: lifted", !guard.Paused()); guard.Pause("test three"); Drill = DRILL_TEST_TRADE; boot(); check("  during a drill it always lifts", journal.Load("PAUSED") == ""); }
   // F7: an input changes while the agent runs. MT5 calls OnDeinit(5) and OnInit() and keeps every global object.
   auto f7 = [&](size_t k) { OnDeinit(5); REMOVED = false; boot_code = OnInit(); if(boot_code != INIT_SUCCEEDED) REMOVED = true; run(k, k + 3); };
   fresh(L); boot(); run(0, n / 2); f7(n / 2); run(n / 2 + 3, n); check("F7 without a change, half way: same trades", deals() == base);
   fresh(L); boot(); for(i = 0; i < n; i++) hour(T[i], i % 37 == 5 ? std::function<void()>([] { OnDeinit(3); OnInit(); tick(); X.utc += 16; X.now += 16; tick(); }) : nullptr); check("chart period changed every 37 hours: same trades", deals() == base);
   fresh(L); boot(); run(0, 100); AccountNumber = 778; f7(100); check("F7, wrong account number: refuses to go on", REMOVED);
   fresh(L); boot(); run(0, 100); RiskPercent = 0.6; f7(100); check("F7, risk above 0.5%: refuses to go on", REMOVED);
   { std::vector<SLeg> no; fresh(no); boot(); run(90, 100); Drill = DRILL_TEST_TRADE; f7(100); check("F7 to the test trade: one trade", entries() == 1); hand_close(); broker.CloseAll("test"); Drill = DRILL_REJECT; f7(103); check("F7 to the rejected order: two refusals, then a second trade", entries() == 2 && logged("pretending the order was rejected")); broker.CloseAll("test");
     Drill = DRILL_LOST_REPLY; f7(106); check("F7 to the lost reply: exactly one more trade", entries() == 3 && logged("No second order is sent"));
     Drill = DRILL_TOTAL_STOP; f7(109); check("F7 to the total stop: closed and stopped", mine() == 0 && guard.Dead()); Drill = DRILL_NONE; f7(112); check("  F7 to no drill: cleared, limit back at 820", !guard.Dead() && guard.soft_total_equity == FXA_TOTAL_STOP_EQUITY);
     Drill = DRILL_TEST_TRADE; f7(115); Drill = DRILL_DAILY_LOSS; f7(118); run(121, 125); check("F7 to the daily loss limit: closed", mine() == 0 && told("DAILY LOSS LIMIT")); Drill = DRILL_NONE; f7(125); check("  F7 to no drill: limit back at 2%", guard.soft_daily_pct == FXA_DAILY_LOSS_PCT);
     guard.Pause("test"); f7(128); check("F7 does not lift a pause by itself", guard.Paused()); ResumeNow = true; f7(131); check("  F7 with ResumeNow lifts it", journal.Load("PAUSED") == ""); }
   fresh(L); boot(); at = 0; for(i = 0; i < n && !at; i++) { hour(T[i], [&] { if(!at && mine() && X.P.size() == (size_t)mine()) hand(X.P[0].type, 8.0); }); if(guard.Dead()) { at = X.now; hand_close(); } } check("F7 after a real total stop: the stop went off first", at > 0 && StringFind(journal.Load("DEAD"), "DRILL") != 0, "equity " + N((long)guard.Equity())); e0 = entries(); f7(i); check("  F7 to no drill does not lift it", guard.Dead() || REMOVED); run(i + 3, i + 503); check("  no trade in the next 500 hours", entries() == e0);
   // late start: the program is off at the planned time. For every trade of the plain run: the agent's first working call comes `late` seconds after the hour, at the recorded quote of that hour
   { fresh(L); boot(); run(0, n); std::vector<datetime> when; for(auto &d : X.D) if(d.entry == 0 && d.magic == FXA_MAGIC) when.push_back(d.time / 3600 * 3600);
     auto rest = [&](datetime h) { for(int z : {1800, 3590}) { clock_(h, z); tick(); } }; auto before = [&](datetime h) { fresh(L); boot(); run(0, std::lower_bound(T.begin(), T.end(), h) - T.begin()); };
     auto back = [&](int late) { int k = 0; for(datetime h : when) { before(h); OnDeinit(1); clock_(h, late - 16); quotes(h, 0, X.now); boot(); rest(h); k += entries(h); } return k; };      // boot() makes the agent's first working call 16 seconds later
     const int all = (int)when.size(); auto of = [&](int k) { return N(k) + " of " + N(all) + " trades opened"; }; int k = back(240); check("program off at the planned time, back after 4 minutes: trades", all > 15 && k == all, of(k)); k = back(299); check("  back 1 second before 5 minutes: trades", k == all, of(k));
     k = back(300); check("  back at exactly 5 minutes: does not trade", all > 15 && k == 0, of(k)); k = back(360); check("  back after 6 minutes: does not trade", all > 15 && k == 0, of(k));
     int one = 0, open = 0; for(datetime h : when) { before(h); const int s = X.sends; clock_(h, 5); quotes(h, 0, X.now); X.faults.assign(6, 2); tick(); X.faults.clear(); const int first = X.sends; clock_(h, 301); tick(); rest(h); one += first > s && X.sends == first; open += entries(h); }      // every order of the first call is lost (two pairs can signal at once)
     check("order lost, next call after 5 minutes: no trade, no second order", all > 15 && one == all && open == 0, N(one) + " of " + N(all) + " hours without a second order, " + of(open)); }
   // the five drills of the setup guide, with no rule loaded
   std::vector<SLeg> none; auto drill = [&](ENUM_DRILL d, size_t a) { Drill = d; boot(); run(a, a + 3); };
   fresh(none); drill(DRILL_TEST_TRADE, 100); check("drill, test trade: one 0.01 lot EURUSD trade with a stop", entries() == 1 && mine() == 1 && X.P[0].vol == 0.01 && X.P[0].sl > 0); boot(); drill(DRILL_DAILY_LOSS, 103); run(106, 110); check("drill, daily loss limit: trade closed", mine() == 0 && told("DAILY LOSS LIMIT"));
   fresh(none); drill(DRILL_REJECT, 100); check("drill, rejected order: two refusals, then one trade", entries() == 1); fresh(none); drill(DRILL_LOST_REPLY, 100); check("drill, lost reply: exactly one trade", entries() == 1 && logged("No second order is sent"));
   fresh(none); drill(DRILL_TEST_TRADE, 100); drill(DRILL_TOTAL_STOP, 103); check("drill, total stop: trade closed, agent stopped", mine() == 0 && guard.Dead()); Drill = DRILL_NONE; boot(); check("  a normal restart clears the drill", !guard.Dead());
   check("never more than 2 trades, never 2 in one pair (all runs above)", most_open <= 2 && two_in_pair == 0, "most open at once: " + N(most_open));
   printf("TOTAL %d passed, %d failed\n", good, bad);
  }

int main(int argc, char **v)
  {
   char s[20]; long t, u; double b[8], l, h; FILE *f = fopen(v[2], "r");
   while(fscanf(f, "%19[^,],%ld,%ld,%lf,%lf,%lf,%lf,%lf,%lf,%lf,%lf\n", s, &t, &u, b, b + 1, b + 2, b + 3, b + 4, b + 5, b + 6, b + 7) == 11)
     {
      Sym &x = FRESH.S[s]; x.digits = strstr(s, "JPY") ? 3 : 5; AT[s][t] = x.c.size(); x.c.push_back({t, u, {b[0], b[1], b[2], b[3]}, {b[4], b[5], b[6], b[7]}}); T.push_back(t);
      for(int tf : {60, 240, 1440}) { auto &r = x.bars[tf]; datetime q = t / (tf * 60) * (tf * 60); if(r.empty() || r.back().time != q) r.push_back({q, b[0], b[1], b[2], b[3]}); else { r.back().high = std::max(r.back().high, b[1]); r.back().low = std::min(r.back().low, b[2]); r.back().close = b[3]; } }
     }
   fclose(f); std::sort(T.begin(), T.end()); T.erase(std::unique(T.begin(), T.end()), T.end());
   f = fopen(v[3], "r"); while(fscanf(f, "%19[^,],%ld,%lf,%lf\n", s, &t, &l, &h) == 4) FRESH.S[s].swap[t] = {l, h}; fclose(f);
   std::vector<SLeg> legs_; char id[8]; double a, c, d; f = fopen(v[4], "r"); while(fscanf(f, "%7[^,],%lf,%lf,%lf,%lf\n", id, &a, &l, &c, &d) == 5) { SLeg g; g.id = string(id); g.a = a; g.b = l; g.c = c; g.d = d; legs_.push_back(g); } fclose(f); WORK = v[5];
   if(std::string(v[1]) == "safety") { Arr<SLeg> z; ShippedLegs(z); std::vector<SLeg> own; for(auto &g : z) { own.push_back(g); printf("SHIPPED %s %g %g %g %g\n", g.id.c_str(), g.a, g.b, g.c, g.d); } safety(own); return bad; }
   const size_t first = argc > 6 ? std::lower_bound(T.begin(), T.end(), atol(v[6])) - T.begin() : 0;       // earlier hours are history only
   for(size_t k = 0; k < legs_.size(); k++)
     { fresh({legs_[k]}); day_now = 0; OWNER = true; big_losses = 0; X.now = T[first] - 60; X.utc = 0; for(auto &s : X.S) { auto it = AT[s.first].find(T[first]); if(it != AT[s.first].end()) X.utc = s.second.c[it->second].utc - 60; } boot(); run(first, T.size()); std::map<ulong, Deal> in; for(auto &q : X.D) { if(!q.entry) in[q.pid] = q; else { Deal &i = in[q.pid]; printf("%zu,%s,%d,%ld,%ld,%.2f,%.6f,%.6f,%.6f,%.6f,%d\n", k, q.sym.c_str(), i.type ? -1 : 1, i.time / 3600 * 3600, q.time / 3600 * 3600, q.vol, i.price, i.sl, q.price, q.sl, q.reason); } }
       fprintf(stderr, "%zu guards: without stop %d, stop moved away %d, dead %d, paused %d, pauses after a big loss %d\n", k, X.opened_without_stop, X.stop_moved_away, (int)guard.Dead(), (int)guard.Paused(), big_losses); }
  }

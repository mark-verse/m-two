//+------------------------------------------------------------------+
//| FxAgent.mq5  One agent, one chart, all pairs.                     |
//| Attach it to a single EURUSD chart (any timeframe).               |
//| It never asks for a password. It trades demo accounts only.       |
//+------------------------------------------------------------------+
#property copyright "FxAgent"
#property version   "1.00"
#include <FxAgent/Limits.mqh>
#include <FxAgent/Frozen.mqh>
#include <FxAgent/Clock.mqh>
#include <FxAgent/Journal.mqh>
#include <FxAgent/Broker.mqh>
#include <FxAgent/Guard.mqh>
#include <FxAgent/Signals.mqh>

enum ENUM_DRILL
  {
   DRILL_NONE = 0,         // No drill (normal work)
   DRILL_DAILY_LOSS = 1,   // Daily loss limit: trips after a loss of 0.01%
   DRILL_TOTAL_STOP = 2,   // Total stop: trips at once
   DRILL_REJECT = 3,       // The next 2 orders are treated as rejected
   DRILL_LOST_REPLY = 4,   // The reply to the next order is treated as lost
   DRILL_TEST_TRADE = 5    // Opens one 0.01 lot trade now, so the other drills have something to act on
  };

input long       AccountNumber = 0;       // Your DEMO account number (the agent refuses any other)
input double     RiskPercent   = 0.5;     // Risk per trade in %. 0.5 is the most it accepts
input string     SymbolSuffix  = "";      // Letters your broker adds after EURUSD, for example .r
input bool       PhoneAlerts   = true;    // Send alerts to the MetaTrader phone app
input bool       ResumeNow     = false;   // Set to true once to lift a pause, then back to false
input ENUM_DRILL Drill         = DRILL_NONE; // Safety drill, demo account only

string   PAIRS[] = {"AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"};   // alphabetical: decides ties
CJournal journal;
CBroker  broker;
CGuard   guard;
CSignals signals;
SLeg     legs[];
string   syms[];
bool     was_connected = true, ready = false, tested = false;
datetime online_since = 0;
datetime last_step = 0;
#define  BTN "FxAgentStop"

int OnInit()
  {
   // MT5 does not clear global variables when an input or the chart period changes. Start clean every time.
   ready = false; tested = false; was_connected = true; online_since = 0; last_step = 0;
   guard.Reset(); broker.Reset();
   journal.push_on = PhoneAlerts;
   if(RiskPercent > FXA_MAX_RISK_PCT + 1e-9 || RiskPercent <= 0)
     { Alert(StringFormat("FxAgent refuses to start: risk must be above 0 and at most %.1f%%", FXA_MAX_RISK_PCT)); return(INIT_PARAMETERS_INCORRECT); }
   if(MQLInfoInteger(MQL_TESTER))
     { string s[] = {"DEAD", "PAUSED", "day", "average", "FLATTEN", "RESUMED"}; for(int i = 0; i < 6; i++) journal.Forget(s[i]); }
   else if(StringFind(journal.Load("DEAD"), "DRILL") == 0 && Drill != DRILL_TOTAL_STOP)
     { journal.Forget("DEAD"); journal.Event("DRILL", "total stop drill cleared"); }
   ArrayResize(syms, ArraySize(PAIRS));
   for(int i = 0; i < ArraySize(PAIRS); i++)
     {
      syms[i] = PAIRS[i] + SymbolSuffix;
      if(!SymbolSelect(syms[i], true)) { Alert("FxAgent cannot find ", syms[i], ". Check SymbolSuffix."); return(INIT_FAILED); }
      if(MQLInfoInteger(MQL_TESTER)) { journal.Forget("spec_" + syms[i]); journal.Forget("order_" + syms[i]); journal.Forget("trail_" + syms[i]); }
     }
   broker.Init(GetPointer(journal));
   guard.soft_risk_pct = RiskPercent;
   guard.target_mode   = FXA_TARGET_MODE;
   if(Drill != DRILL_NONE)
     {
      if(!MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO) { Alert("Drills run on a demo account only"); return(INIT_FAILED); }
      if(Drill == DRILL_DAILY_LOSS) guard.soft_daily_pct = 0.01;
      if(Drill == DRILL_TOTAL_STOP) guard.soft_total_equity = 1000000;
      if(Drill == DRILL_REJECT)     broker.test_reject = 2;
      if(Drill == DRILL_LOST_REPLY) broker.test_lost = 1;
      journal.Alert_("SAFETY DRILL: " + EnumToString(Drill));
     }
   FrozenLegs(legs);
   if(!MQLInfoInteger(MQL_TESTER) || MQLInfoInteger(MQL_VISUAL_MODE))
     {
      ObjectCreate(0, BTN, OBJ_BUTTON, 0, 0, 0);
      ObjectSetInteger(0, BTN, OBJPROP_XDISTANCE, 20); ObjectSetInteger(0, BTN, OBJPROP_YDISTANCE, 40);
      ObjectSetInteger(0, BTN, OBJPROP_XSIZE, 220);    ObjectSetInteger(0, BTN, OBJPROP_YSIZE, 40);
      ObjectSetInteger(0, BTN, OBJPROP_BGCOLOR, clrFireBrick); ObjectSetInteger(0, BTN, OBJPROP_COLOR, clrWhite);
      ObjectSetString(0, BTN, OBJPROP_TEXT, "STOP: close all and pause");
     }
   if(ArraySize(legs) == 0) journal.Event("WARN", "No rule is loaded in Frozen.mqh, so the agent will not open trades by itself.");
   EventSetTimer(MQLInfoInteger(MQL_TESTER) ? 10 : 1);
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectDelete(0, BTN);
   if(ready) guard.SaveDay();
   journal.Event("INFO", StringFormat("Stopped, reason %d. Open trades keep their stop at the broker.", reason));
  }

void EmergencyStop(const string why)
  {
   guard.Pause(why);
   journal.Save("FLATTEN", why);                                                        // kept until every trade is closed, also after a restart
   const int left = broker.CloseAll(why);
   if(left > 0) journal.Alert_(StringFormat("%d trades could not be closed yet. They keep their stops. Trying again.", left));
  }

void OnChartEvent(const int id, const long &l, const double &d, const string &s)
  {
   if(id != CHARTEVENT_OBJECT_CLICK || s != BTN || !ready) return;
   ObjectSetInteger(0, BTN, OBJPROP_STATE, false);
   EmergencyStop("STOP button");
  }

//--- the leg that opened a trade: first letter of its order key, saved before the order was sent
int LegOf(const string sym, const string comment)
  {
   string key = journal.Load("order_" + sym);
   if(key == "") key = comment;
   for(int i = 0; i < ArraySize(legs); i++) if(legs[i].id == StringSubstr(key, 0, 1)) return(i);
   return(-1);
  }

void Manage(const datetime now)
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      const ulong t = PositionGetTicket(i);
      if(t == 0 || PositionGetInteger(POSITION_MAGIC) != FXA_MAGIC) continue;
      const string sym = PositionGetString(POSITION_SYMBOL);
      const int    dir = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1, g = LegOf(sym, PositionGetString(POSITION_COMMENT));
      const datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
      if(g < 0) continue;                                      // a drill trade, or a rule that is no longer loaded: its stop protects it
      MqlTick k;
      if(!SymbolInfoTick(sym, k) || now - k.time > 120) continue; // no fresh price: wait
      if(signals.ExitDue(legs[g], sym, dir, opened, now)) { broker.Close(t, "exit rule"); continue; }
      double level; datetime bar;
      if(signals.Trail(legs[g], sym, dir, opened, now, level, bar))
        {
         const string mark = IntegerToString((long)t) + "|" + IntegerToString((long)bar);
         if(journal.Load("trail_" + sym) != mark && broker.Tighten(t, level)) journal.Save("trail_" + sym, mark);
        }
     }
  }

void Trade(const datetime now)
  {
   SPlan p[]; int n = 0;
   for(int g = 0; g < ArraySize(legs); g++)
      for(int i = 0; i < ArraySize(syms); i++)
        {
         SPlan x; MqlTick k;
         if(!SymbolInfoTick(syms[i], k) || !signals.Entry(legs[g], syms[i], now, x)) continue;
         if(k.time < x.target || now < x.target + 5) continue;                       // first fresh price after the target; 5 s so that all pairs can report
         if(journal.Load("seen_" + legs[g].id + syms[i]) == x.key) continue;          // already handled, also after a restart
         ArrayResize(p, n + 1); p[n++] = x;
        }
   for(int a = 0; a < n; a++)                                                          // lowest spread / stop first; the list is already alphabetical
      for(int b = a + 1; b < n; b++) if(p[b].cost < p[a].cost - 1e-12) { SPlan x = p[a]; p[a] = p[b]; p[b] = x; }
   for(int a = 0; a < n; a++)
     {
      const string mark = "seen_" + StringSubstr(p[a].key, 0, 1) + p[a].sym;
      string why = ""; double money = 0;
      if(!guard.Healthy(p[a].sym, why))
        {
         if(why == "no connection") continue;
         journal.Event("SKIP", p[a].key + ": " + why); guard.Skipped(); journal.Save(mark, p[a].key); continue;
        }
      const double lots = guard.Size(p[a].sym, p[a].dir, p[a].dist, money, why);
      if(lots <= 0)
        {
         if(why == "no price") continue;
         journal.Event("SKIP", p[a].key + ": " + why); guard.Skipped(); journal.Save(mark, p[a].key); continue;
        }
      const ENUM_FXA_SEND r = broker.Open(p[a].sym, p[a].dir, lots, p[a].dist, p[a].key, money);
      if(r == FXA_WAIT) continue;
      journal.Save(mark, p[a].key);
      if(r == FXA_OPENED) guard.Opened(100 * broker.LossAtStop(p[a].sym, p[a].dir, lots, SymbolInfoDouble(p[a].sym, SYMBOL_ASK), SymbolInfoDouble(p[a].sym, SYMBOL_ASK) - p[a].dir * p[a].dist) / guard.Equity());
      else guard.Skipped();
     }
  }

void Step(void)
  {
   const datetime now = TimeCurrent();
   if(now == last_step) { journal.Pump(); return; }
   last_step = now;
   const bool on = (bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   if(on != was_connected) { was_connected = on; journal.Alert_(on ? "Connection is back. Checking trades and stops." : "Connection lost. Open trades keep their stops at the broker."); }
   if(!on) return;
   guard.Watch();
   broker.EnsureStops();
   if(journal.Load("FLATTEN") != "" && broker.CloseAll("STOP") == 0) journal.Forget("FLATTEN");
   for(int i = 0; i < ArraySize(syms); i++) broker.Reconcile(syms[i]);
   for(int i = OrdersTotal() - 1; i >= 0; i--)                                          // STOP from the phone: place any pending order by hand
      if(OrderGetTicket(i) > 0 && OrderGetInteger(ORDER_MAGIC) == 0 && OrderGetInteger(ORDER_TYPE) >= ORDER_TYPE_BUY_LIMIT) { EmergencyStop("STOP order placed by hand"); break; }
   if(!tested && (Drill == DRILL_TEST_TRADE || Drill == DRILL_REJECT || Drill == DRILL_LOST_REPLY))
     {
      const string sym = syms[1]; string why = ""; double money = 0;                    // EURUSD, 0.01 lot, 30 pips
      if(guard.Healthy(sym, why) && guard.Size(sym, 1, 30 * broker.Pip(sym), money, why) > 0)
        { if(broker.Open(sym, 1, 0.01, 30 * broker.Pip(sym), "X" + IntegerToString((long)now), money) != FXA_WAIT) tested = true; }
      else { journal.Event("DRILL", "test trade refused: " + why); tested = true; }
     }
   Manage(now);
   if(!guard.Paused() && ArraySize(legs) > 0) Trade(now);
   journal.Pump();
   if(!MQLInfoInteger(MQL_TESTER))
      Comment(StringFormat("%s\nFxAgent %s   rule: %s\nEquity %.2f of 1000 start   total stop at %.0f\n%s", FXA_LABEL, FXA_VERSION, FXA_FROZEN_ID, guard.Equity(), FXA_TOTAL_STOP_EQUITY, guard.Paused() ? "NOT TRADING: " + guard.Why() : "Working"));
  }

//--- account checks wait until the terminal is online and has loaded the account history. Before that the
//    agent does nothing, because today's starting equity and the total loss come from that history.
bool Ready(void)
  {
   if(ready) return(true);
   const bool on = TerminalInfoInteger(TERMINAL_CONNECTED) && AccountInfoInteger(ACCOUNT_LOGIN) > 0 && TimeCurrent() > 0;
   if(!on && !MQLInfoInteger(MQL_TESTER)) { online_since = 0; return(false); }
   if(online_since == 0) online_since = TimeLocal();
   if(!MQLInfoInteger(MQL_TESTER) && TimeLocal() - online_since < 15) return(false);
   string why = "";
   if(!guard.Init(GetPointer(journal), GetPointer(broker), AccountNumber, why))
     { Alert("FxAgent refuses to start: ", why); journal.Event("STOP", why); ExpertRemove(); return(false); }
   // ResumeNow works once. Left on true, it must not lift a later pause at the next restart. During a drill it always works.
   if(!ResumeNow) journal.Forget("RESUMED");
   else if(Drill != DRILL_NONE || journal.Load("RESUMED") == "") { guard.Resume(); if(Drill == DRILL_NONE) journal.Save("RESUMED", "1"); }
   else if(guard.Held()) journal.Alert_("Still paused: ResumeNow works once. Set it to false, then to true again.");
   ready = true;
   journal.Event("LABEL", FXA_LABEL);
   journal.Alert_(StringFormat("%s. Started v%s, rule %s, equity %.2f%s", FXA_LABEL_SHORT, FXA_VERSION, FXA_FROZEN_ID, guard.Equity(), guard.Paused() ? ", NOT TRADING: " + guard.Why() : ""));
   return(true);
  }
void OnTimer(void) { if(Ready()) Step(); }
void OnTick(void)  { if(!MQLInfoInteger(MQL_TESTER) && Ready()) Step(); }

//--- every closed trade is logged; a trade closed by hand pauses the agent
void OnTradeTransaction(const MqlTradeTransaction &tr, const MqlTradeRequest &rq, const MqlTradeResult &rs)
  {
   if(!ready || tr.type != TRADE_TRANSACTION_DEAL_ADD || !HistoryDealSelect(tr.deal) || HistoryDealGetInteger(tr.deal, DEAL_ENTRY) != DEAL_ENTRY_OUT) return;
   const long why = HistoryDealGetInteger(tr.deal, DEAL_REASON), pid = HistoryDealGetInteger(tr.deal, DEAL_POSITION_ID);
   const string sym = HistoryDealGetString(tr.deal, DEAL_SYMBOL);
   const double price = HistoryDealGetDouble(tr.deal, DEAL_PRICE), lots = HistoryDealGetDouble(tr.deal, DEAL_VOLUME);
   double profit = 0, comm = 0, swap = 0, in = 0; bool ours = false;
   if(!HistorySelectByPosition(pid)) return;
   for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
     {
      const ulong d = HistoryDealGetTicket(i);
      profit += HistoryDealGetDouble(d, DEAL_PROFIT); swap += HistoryDealGetDouble(d, DEAL_SWAP); comm += HistoryDealGetDouble(d, DEAL_COMMISSION) + HistoryDealGetDouble(d, DEAL_FEE);
      if(HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_IN) { in = HistoryDealGetDouble(d, DEAL_PRICE); ours = HistoryDealGetInteger(d, DEAL_MAGIC) == FXA_MAGIC; }
     }
   if(!ours) return;
   const double want = why == DEAL_REASON_SL ? HistoryDealGetDouble(tr.deal, DEAL_SL) : why == DEAL_REASON_EXPERT ? StringToDouble(journal.Load("want_" + sym)) : price;
   const int dir = HistoryDealGetInteger(tr.deal, DEAL_TYPE) == DEAL_TYPE_SELL ? 1 : -1, dg = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
   journal.Trade(StringFormat("%s,CLOSE,%s,%s,%.2f,%s,%s,%.2f,%.2f,,,%.2f,%.2f,%.2f,,%I64d,%s", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), sym, dir > 0 ? "BUY" : "SELL", lots,
                              DoubleToString(want, dg), DoubleToString(price, dg), want > 0 ? (want - price) * dir / broker.Pip(sym) : 0,
                              (SymbolInfoDouble(sym, SYMBOL_ASK) - SymbolInfoDouble(sym, SYMBOL_BID)) / broker.Pip(sym), profit, comm, swap, pid, EnumToString((ENUM_DEAL_REASON)why)));
   guard.ClosedOne();
   journal.Alert_(StringFormat("%s closed at %s: %+.2f USD after costs", sym, DoubleToString(price, dg), profit + comm + swap));
   if(profit + comm + swap < -1.5 * FXA_START_CAPITAL * FXA_MAX_RISK_PCT / 100 * MathMax(1.0, guard.Equity() / FXA_START_CAPITAL)) guard.Pause("a loss was more than 1.5 times the planned risk");
   if(why == DEAL_REASON_CLIENT || why == DEAL_REASON_MOBILE || why == DEAL_REASON_WEB) guard.Pause("you closed a trade by hand");
  }
//+------------------------------------------------------------------+

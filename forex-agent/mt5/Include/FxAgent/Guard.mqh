//+------------------------------------------------------------------+
//| Guard.mqh  The risk engine. It decides IF a trade may be opened,  |
//| how big, and when everything must be closed. It knows nothing     |
//| about the strategy.                                               |
//| The account is treated as $1,000 even if the demo holds more:     |
//|   agent equity = 1,000 + everything this agent has won or lost    |
//| The total is rebuilt from the broker's own deal history, so       |
//| reinstalling or deleting files cannot reset the $200 loss limit.  |
//+------------------------------------------------------------------+
#ifndef FXA_GUARD
#define FXA_GUARD
#include "Limits.mqh"
#include "Clock.mqh"
#include "Journal.mqh"
#include "Broker.mqh"
#include "Frozen.mqh"

class CGuard
  {
private:
   CJournal         *j;
   CBroker          *b;
   double            m_day_start, m_day_worst;
   datetime          m_day;
   int               m_block;              // today: 0 open, 1 loss limit (stay flat), 2 target reached (stay flat), 3 target reached (no new trades)
   bool              m_paused, m_dead;
   string            m_reason;
   long              m_login;
   string            m_server;
   double            m_closed;             // closed result of the agent, USD
   int               m_deals;              // history size when m_closed was worked out
   int               m_opened, m_closed_n, m_skipped;
   double            m_risk_sum;

   double            ClosedResult(const datetime until)
     {
      if(!HistorySelect(0, TimeCurrent() + 86400)) return(m_closed);
      double s = 0;
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         const ulong d = HistoryDealGetTicket(i);
         if(d == 0 || (datetime)HistoryDealGetInteger(d, DEAL_TIME) >= until) continue;
         const long type = HistoryDealGetInteger(d, DEAL_TYPE);
         if(type != DEAL_TYPE_BUY && type != DEAL_TYPE_SELL) continue;                 // deposits are not results
         // every trade on this account counts, also one closed by hand (its magic number is 0)
         s += HistoryDealGetDouble(d, DEAL_PROFIT) + HistoryDealGetDouble(d, DEAL_SWAP) + HistoryDealGetDouble(d, DEAL_COMMISSION) + HistoryDealGetDouble(d, DEAL_FEE);
        }
      return(s);
     }
   double            Floating(void) const
     {
      double s = 0;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
         if(PositionGetTicket(i) > 0) s += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP) - FXA_COMMISSION_SIDE * PositionGetDouble(POSITION_VOLUME);   // closing costs money too
      return(s);
     }
public:
   double            soft_daily_pct;       // may only be lower than the compiled limit (used for drills)
   double            soft_total_equity;    // may only be higher than the compiled limit
   double            soft_risk_pct;
   int               target_mode;          // 0 none, 1 close all at +1%, 2 no new trades after +1%

                     CGuard(void) { Reset(); }
   //--- MT5 keeps global objects in memory when an input or the chart period changes, so OnInit calls this too.
   //    What must survive (pause, total stop, today's numbers) is read back from the saved files by Init.
   void              Reset(void)
     {
      j = NULL; b = NULL; m_login = 0; m_server = ""; m_reason = "";
      m_day = 0; m_day_start = 0; m_day_worst = 0; m_block = 0; m_paused = false; m_dead = false;
      m_closed = 0; m_deals = -1; m_opened = 0; m_closed_n = 0; m_skipped = 0; m_risk_sum = 0;
      soft_daily_pct = FXA_DAILY_LOSS_PCT; soft_total_equity = FXA_TOTAL_STOP_EQUITY; soft_risk_pct = FXA_MAX_RISK_PCT; target_mode = 0;
     }

   double            Equity(void)
     {
      if(HistorySelect(0, TimeCurrent() + 86400) && HistoryDealsTotal() != m_deals)
        {
         m_deals = HistoryDealsTotal();
         m_closed = ClosedResult(TimeCurrent() + 86400);
        }
      return(MathMin(FXA_START_CAPITAL + m_closed + Floating(), AccountInfoDouble(ACCOUNT_EQUITY)));
     }
   bool              Paused(void) const { return(m_paused || m_dead || m_block > 0); }
   bool              Dead(void)   const { return(m_dead); }
   bool              Held(void)   const { return(m_paused); }                // paused until the owner lifts it
   string            Why(void)    const { return(m_reason); }
   void              Skipped(void)      { m_skipped++; }
   void              Opened(const double risk_pct) { m_opened++; m_risk_sum += risk_pct; SaveDay(); }
   void              ClosedOne(void)    { m_closed_n++; SaveDay(); }

   void              SaveDay(void)
     {
      j.Save("day", StringFormat("%I64d|%.2f|%.2f|%d|%d|%d|%d|%.4f", (long)m_day, m_day_start, m_day_worst, m_block, m_opened, m_closed_n, m_skipped, m_risk_sum));
     }

   //--- one line in daily.csv, one phone message and the average, for the day that is over
   void              FinishDay(const double eq)
     {
      const double chg = eq - m_day_start;
      const double pct = m_day_start > 0 ? 100 * chg / m_day_start : 0;
      string a[];
      int days = 0; double sum = 0;
      if(StringSplit(j.Load("average"), '|', a) == 2) { days = (int)StringToInteger(a[0]); sum = StringToDouble(a[1]); }
      days++; sum += pct; j.Save("average", StringFormat("%d|%.6f", days, sum));
      j.Daily(StringFormat("%s,%.2f,%.2f,%.2f,%.3f,%d,%d,%d,%.3f,%.2f,%s,%.2f,%.4f,1.0000,%d,\"%s\"", TimeToString(m_day, TIME_DATE), m_day_start, eq, chg, pct,
                           m_opened, m_closed_n, m_skipped, m_opened > 0 ? m_risk_sum / m_opened : 0, m_day_worst, chg >= 0.01 * m_day_start ? "yes" : "no", eq - FXA_START_CAPITAL, sum / days, days, FXA_LABEL));
      j.Alert_(StringFormat("Day %s: %+.2f USD (%+.2f%%), opened %d, closed %d, equity %.2f. Average day %+.3f%%, goal 1%%. %s", TimeToString(m_day, TIME_DATE), chg, pct, m_opened, m_closed_n, eq, sum / days, FXA_LABEL_SHORT));
     }

   bool              Init(CJournal *journal, CBroker *broker, const long login, string &why)
     {
      j = journal; b = broker; m_login = AccountInfoInteger(ACCOUNT_LOGIN); m_server = AccountInfoString(ACCOUNT_SERVER);
      if(!MQLInfoInteger(MQL_TESTER))
        {
         if(login != m_login) { why = StringFormat("Input AccountNumber is %I64d but this account is %I64d", login, m_login); return(false); }
         if(AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO && FXA_DEMO_ONLY) { why = "This is not a demo account. The agent is locked to demo."; return(false); }
        }
      if(AccountInfoString(ACCOUNT_CURRENCY) != "USD") { why = "The account currency must be USD"; return(false); }
      if(AccountInfoDouble(ACCOUNT_BALANCE) < FXA_TOTAL_STOP_EQUITY && PositionsTotal() == 0) { why = "The balance is below the total stop"; return(false); }
      if(j.Load("DEAD") != "") { m_dead = true; m_reason = "total stop was hit: " + j.Load("DEAD"); }
      if(j.Load("PAUSED") != "") { m_paused = true; m_reason = j.Load("PAUSED"); }
      string p[];
      const datetime today = DayStart(TimeCurrent());
      const bool saved = StringSplit(j.Load("day"), '|', p) == 8 && StringToInteger(p[0]) > 0;
      if(saved)
        {
         m_day = (datetime)StringToInteger(p[0]); m_day_start = StringToDouble(p[1]); m_day_worst = StringToDouble(p[2]); m_block = (int)StringToInteger(p[3]);
         m_opened = (int)StringToInteger(p[4]); m_closed_n = (int)StringToInteger(p[5]); m_skipped = (int)StringToInteger(p[6]); m_risk_sum = StringToDouble(p[7]);
        }
      if(!saved || m_day != today)
        {
         // the start of today comes from the broker's history. If the agent was off at midnight, the saved day is finished first.
         const double start = FXA_START_CAPITAL + ClosedResult(today);
         if(saved && m_day < today) FinishDay(start);
         m_day = today; m_day_start = start; m_day_worst = start; m_block = 0; m_opened = 0; m_closed_n = 0; m_skipped = 0; m_risk_sum = 0; SaveDay();
        }
      return(true);
     }

   void              Pause(const string why)
     {
      if(m_paused) return;
      m_paused = true; m_reason = why; j.Save("PAUSED", why); j.Alert_("PAUSED: " + why);
     }
   void              Resume(void)
     {
      if(m_paused) { m_paused = false; j.Forget("PAUSED"); j.Alert_("Pause lifted by the owner"); }
     }

   //--- called every second and on every tick. Closes everything when a limit is reached.
   void              Watch(void)
     {
      const datetime today = DayStart(TimeCurrent());
      const double eq = Equity();
      if(today != m_day)
        {
         FinishDay(eq);
         m_day = today; m_day_start = eq; m_day_worst = eq; m_block = 0; m_opened = 0; m_closed_n = 0; m_skipped = 0; m_risk_sum = 0;
         SaveDay();
        }
      if(eq < m_day_worst - 0.5) { m_day_worst = eq; SaveDay(); }
      if(!m_dead && eq <= MathMax(soft_total_equity, FXA_TOTAL_STOP_EQUITY))
        {
         m_dead = true; m_reason = StringFormat("total stop: equity %.2f", eq);
         j.Save("DEAD", (eq > FXA_TOTAL_STOP_EQUITY ? "DRILL " : "") + TimeToString(TimeCurrent()) + " equity " + DoubleToString(eq, 2));   // only a drill can be cleared
         j.Alert_("TOTAL STOP. Everything is being closed. The agent will not trade again.");
        }
      if(m_block != 1 && eq <= m_day_start * (1 - MathMin(soft_daily_pct, FXA_DAILY_LOSS_PCT) / 100))
        {
         m_block = 1; SaveDay(); j.Alert_(StringFormat("DAILY LOSS LIMIT. Equity %.2f. Closing everything, no new trades until tomorrow.", eq));
        }
      if(target_mode > 0 && m_block == 0 && eq >= m_day_start * 1.01)
        {
         m_block = target_mode == 1 ? 2 : 3; SaveDay(); j.Alert_(StringFormat("+1%% reached today. Equity %.2f. No new trades until tomorrow.", eq));
        }
      if(m_dead) b.CloseAll("total stop");                                        // both are repeated every second until flat
      else if(m_block == 1 || m_block == 2) b.CloseAll(m_block == 1 ? "daily loss limit" : "daily target");
     }

   //--- account, clock, contract and connection must all be right before any order
   bool              Healthy(const string sym, string &why)
     {
      if(m_dead)        { why = "total stop"; return(false); }
      if(m_paused)      { why = "paused: " + m_reason; return(false); }
      if(m_block > 0)   { why = "blocked until tomorrow"; return(false); }
      if(AccountInfoInteger(ACCOUNT_LOGIN) != m_login || AccountInfoString(ACCOUNT_SERVER) != m_server) { why = "the account was changed"; Pause(why); return(false); }
      if(FXA_DEMO_ONLY && !MQLInfoInteger(MQL_TESTER) && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO) { why = "not a demo account"; Pause(why); return(false); }
      if(!TerminalInfoInteger(TERMINAL_CONNECTED)) { why = "no connection"; return(false); }
      if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_EXPERT)) { why = "Algo Trading is switched off"; return(false); }
      if(!ServerClockOk(why)) { Pause(why); return(false); }
      if(!b.SpecOk(sym, why)) { Pause(why); return(false); }
      return(true);
     }

   static int        UsdSide(const string sym) { return(SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT) == "USD" ? 1 : SymbolInfoString(sym, SYMBOL_CURRENCY_BASE) == "USD" ? -1 : 0); }

   //--- size of a new trade in lots, or 0 with the reason. PROTOCOL.md 3.8 and 5.3 to 5.5.
   double            Size(const string sym, const int dir, const double stop_dist, double &money, string &why)
     {
      money = 0;
      const double eq = Equity(), bid = SymbolInfoDouble(sym, SYMBOL_BID), ask = SymbolInfoDouble(sym, SYMBOL_ASK);
      if(bid <= 0 || ask <= 0 || stop_dist <= 0) { why = "no price"; return(0); }
      if(ask - bid > FXA_MAX_SPREAD_SHARE * stop_dist) { why = StringFormat("spread %.1f pips is above 10%% of the stop", (ask - bid) / b.Pip(sym)); return(0); }
      double notional = 0, stopped = FXA_START_CAPITAL + m_closed; int n = 0;       // equity if every open trade were stopped now
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         if(PositionGetTicket(i) == 0) continue;
         const string s = PositionGetString(POSITION_SYMBOL);
         const int    d = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
         const double v = PositionGetDouble(POSITION_VOLUME), sl = PositionGetDouble(POSITION_SL);
         if(sl <= 0) { why = "an open trade has no stop"; return(0); }
         n++; notional += b.NotionalUsd(s, v);
         stopped -= b.LossAtStop(s, d, v, PositionGetDouble(POSITION_PRICE_OPEN), sl) - FXA_COMMISSION_SIDE * v - PositionGetDouble(POSITION_SWAP);   // the opening commission is already in m_closed
         if(s == sym) { why = "already in this pair"; return(0); }
         if(UsdSide(s) * d == UsdSide(sym) * dir) { why = "already one trade in this dollar direction"; return(0); }
        }
      if(n >= FXA_MAX_OPEN) { why = "two trades are open"; return(0); }
      const double price = dir > 0 ? ask : bid;
      money = eq * MathMin(soft_risk_pct, FXA_MAX_RISK_PCT) / 100;
      double lots = b.Lots(sym, dir, price, price - dir * stop_dist, money);
      if(lots <= 0) { why = StringFormat("too big: 0.01 lot would risk more than %.2f USD", money); return(0); }
      const double one = b.NotionalUsd(sym, 1.0);
      lots = MathMin(lots, MathFloor((eq * FXA_MAX_LEVERAGE - notional) / one * 100 + 1e-9) / 100);
      if(lots < 0.0099) { why = "leverage would pass 3:1"; return(0); }
      const double after = stopped - b.LossAtStop(sym, dir, lots, price, price - dir * stop_dist);
      if(after < m_day_start * (1 - MathMin(soft_daily_pct, FXA_DAILY_LOSS_PCT) / 100) - 0.01) { why = "all stops together would pass the daily loss limit"; return(0); }
      if(after < FXA_TOTAL_STOP_EQUITY) { why = "all stops together would pass the total stop"; return(0); }
      double margin = 0;
      if(!OrderCalcMargin(dir > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, sym, lots, price, margin) || margin > AccountInfoDouble(ACCOUNT_MARGIN_FREE) * 0.5) { why = "not enough free margin"; return(0); }
      return(NormalizeDouble(lots, 2));
     }
  };
#endif

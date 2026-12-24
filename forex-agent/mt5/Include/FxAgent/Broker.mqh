//+------------------------------------------------------------------+
//| Broker.mqh  Everything that talks to the trade server.            |
//| Rules: no order without a stop; one position per symbol; one      |
//| signal can never become two positions, even after a crash or a    |
//| lost reply; a position found without a stop is repaired or closed.|
//+------------------------------------------------------------------+
#ifndef FXA_BROKER
#define FXA_BROKER
#include "Limits.mqh"
#include "Journal.mqh"

enum ENUM_FXA_SEND { FXA_OPENED, FXA_WAIT, FXA_DROPPED };

class CBroker
  {
private:
   CJournal         *j;

   ENUM_ORDER_TYPE_FILLING Filling(const string sym) const
     {
      const long f = SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
      if((f & SYMBOL_FILLING_FOK) != 0) return(ORDER_FILLING_FOK);
      if((f & SYMBOL_FILLING_IOC) != 0) return(ORDER_FILLING_IOC);
      return(ORDER_FILLING_RETURN);
     }
   bool              Uncertain(const uint rc) const
     {
      return(rc == 0 || rc == TRADE_RETCODE_TIMEOUT || rc == TRADE_RETCODE_CONNECTION || rc == TRADE_RETCODE_ERROR
             || rc == TRADE_RETCODE_PLACED || rc == TRADE_RETCODE_LOCKED);
     }
   bool              Transient(const uint rc) const
     {
      return(rc == TRADE_RETCODE_REQUOTE || rc == TRADE_RETCODE_PRICE_CHANGED || rc == TRADE_RETCODE_PRICE_OFF
             || rc == TRADE_RETCODE_TOO_MANY_REQUESTS || rc == TRADE_RETCODE_REJECT || rc == TRADE_RETCODE_INVALID_PRICE);
     }
   string            SpecText(const string sym) const
     {
      return(StringFormat("%d|%.2f|%.4f|%.4f|%s|%s", (int)SymbolInfoInteger(sym, SYMBOL_DIGITS), SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE),
                          SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN), SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP),
                          SymbolInfoString(sym, SYMBOL_CURRENCY_BASE), SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT)));
     }
public:
   int               test_reject;        // drill: pretend this many orders were rejected
   int               test_lost;          // drill: pretend the reply to this many orders was lost
                     CBroker(void) { Reset(); }
   void              Reset(void) { j = NULL; test_reject = 0; test_lost = 0; }
   void              Init(CJournal *journal) { j = journal; }

   double            Pip(const string sym) const
     {
      const int d = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      return(SymbolInfoDouble(sym, SYMBOL_POINT) * ((d == 3 || d == 5) ? 10 : 1));
     }

   //--- contract terms must be the tested ones and must not change silently
   bool              SpecOk(const string sym, string &why)
     {
      if(SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE) != 100000.0) { why = sym + ": contract size is not 100,000"; return(false); }
      if(SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN) > 0.01 + 1e-9)        { why = sym + ": smallest trade is above 0.01 lot"; return(false); }
      const string now = SpecText(sym), old = j.Load("spec_" + sym);
      if(old == "") { j.Save("spec_" + sym, now); return(true); }
      if(old != now) { why = sym + ": broker terms changed from " + old + " to " + now; return(false); }
      return(true);
     }

   //--- money lost if the stop is hit, commission included, worked out by the terminal itself
   double            LossAtStop(const string sym, const int dir, const double lots, const double price, const double sl) const
     {
      double p = 0;
      if(!OrderCalcProfit(dir > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, sym, lots, price, sl, p)) return(-1);
      return(-p + 2 * FXA_COMMISSION_SIDE * lots);
     }

   //--- lots that keep the loss at the stop inside `money`. 0 = the smallest trade is already too big: skip.
   double            Lots(const string sym, const int dir, const double price, const double sl, const double money) const
     {
      const double one = LossAtStop(sym, dir, 1.0, price, sl);
      if(one <= 0) return(0);
      const double step = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), mn = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
      const double lots = MathFloor(money / one / step + 1e-9) * step;
      return(lots + 1e-9 < mn ? 0 : NormalizeDouble(lots, 2));
     }

   double            NotionalUsd(const string sym, const double lots) const
     {
      const double units = lots * SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE);
      if(SymbolInfoString(sym, SYMBOL_CURRENCY_BASE) == "USD") return(units);
      if(SymbolInfoString(sym, SYMBOL_CURRENCY_PROFIT) == "USD") return(units * (SymbolInfoDouble(sym, SYMBOL_BID) + SymbolInfoDouble(sym, SYMBOL_ASK)) / 2);
      return(DBL_MAX);                 // crosses are not traded by this agent
     }

   ulong             Mine(const string sym) const
     {
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         const ulong t = PositionGetTicket(i);
         if(t > 0 && PositionGetInteger(POSITION_MAGIC) == FXA_MAGIC && PositionGetString(POSITION_SYMBOL) == sym) return(t);
        }
      return(0);
     }

   //--- was a deal of ours opened on this symbol since `from`? Used when a reply got lost.
   bool              OpenedSince(const string sym, const datetime from) const
     {
      if(!HistorySelect(from - 5, TimeCurrent() + 86400)) return(false);
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         const ulong d = HistoryDealGetTicket(i);
         if(HistoryDealGetInteger(d, DEAL_MAGIC) == FXA_MAGIC && HistoryDealGetString(d, DEAL_SYMBOL) == sym
            && HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_IN) return(true);
        }
      return(false);
     }

   //--- "" = no unfinished order. State text: key|time|INTENT or key|time|DONE
   bool              AlreadyUsed(const string sym, const string key)
     {
      string p[];
      return(StringSplit(j.Load("order_" + sym), '|', p) == 3 && p[0] == key && p[2] == "DONE");
     }

   //--- settles an order whose result is unknown. true = nothing is pending any more
   bool              Reconcile(const string sym)
     {
      string p[];
      if(StringSplit(j.Load("order_" + sym), '|', p) != 3 || p[2] != "INTENT") return(true);
      const datetime at = (datetime)StringToInteger(p[1]);
      if(Mine(sym) > 0 || OpenedSince(sym, at))
        {
         j.Save("order_" + sym, p[0] + "|" + p[1] + "|DONE");
         j.Event("INFO", sym + ": the unanswered order " + p[0] + " was filled. No second order is sent.");
         return(true);
        }
      if(!TerminalInfoInteger(TERMINAL_CONNECTED) || TimeCurrent() - at < 60) return(false);     // keep waiting
      for(int i = OrdersTotal() - 1; i >= 0; i--)
        {
         const ulong t = OrderGetTicket(i);
         if(t > 0 && OrderGetInteger(ORDER_MAGIC) == FXA_MAGIC && OrderGetString(ORDER_SYMBOL) == sym) return(false);   // still working on the server
        }
      j.Forget("order_" + sym);
      j.Event("WARN", sym + ": the unanswered order " + p[0] + " never reached the market.");
      return(true);
     }

   //--- opens one position with its stop attached. The caller has already checked every limit.
   ENUM_FXA_SEND     Open(const string sym, const int dir, const double lots, const double stop_dist, const string key, const double max_loss)
     {
      if(AlreadyUsed(sym, key) || Mine(sym) > 0) return(FXA_DROPPED);
      if(!Reconcile(sym)) return(FXA_WAIT);
      const int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      for(int k = 0; k < 3; k++)
        {
         MqlTick t;
         if(!SymbolInfoTick(sym, t) || t.bid <= 0 || t.ask <= 0) return(FXA_WAIT);
         const double price = dir > 0 ? t.ask : t.bid;
         const double sl = NormalizeDouble(price - dir * stop_dist, digits);
         const double level = SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(sym, SYMBOL_POINT);
         if(stop_dist <= level + (t.ask - t.bid)) { j.Event("SKIP", sym + ": the stop is closer than the broker allows"); return(FXA_DROPPED); }
         if(LossAtStop(sym, dir, lots, price, sl) > max_loss + 0.01) { j.Event("SKIP", sym + ": loss at the stop is above the limit"); return(FXA_DROPPED); }
         MqlTradeRequest q; MqlTradeResult r; MqlTradeCheckResult c;
         ZeroMemory(q); ZeroMemory(r); ZeroMemory(c);
         q.action = TRADE_ACTION_DEAL; q.symbol = sym; q.volume = lots; q.type = dir > 0 ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
         q.price = price; q.sl = sl; q.deviation = 20; q.magic = FXA_MAGIC; q.comment = StringSubstr(key, 0, 27);
         q.type_filling = Filling(sym); q.type_time = ORDER_TIME_GTC;
         if(!OrderCheck(q, c)) { j.Event("REJECT", StringFormat("%s: check failed, code %u %s", sym, c.retcode, c.comment)); return(c.retcode == TRADE_RETCODE_MARKET_CLOSED ? FXA_WAIT : FXA_DROPPED); }
         if(!j.Save("order_" + sym, key + "|" + (string)(long)TimeCurrent() + "|INTENT")) { j.Alert_("cannot write its state file: no new trades"); return(FXA_WAIT); }
         bool sent = false;
         if(test_reject > 0) { test_reject--; r.retcode = TRADE_RETCODE_REJECT; j.Event("DRILL", "pretending the order was rejected"); }
         else sent = OrderSend(q, r);
         if(test_lost > 0 && sent) { test_lost--; r.retcode = TRADE_RETCODE_TIMEOUT; j.Event("DRILL", "pretending the reply was lost"); }
         if(r.retcode == TRADE_RETCODE_DONE || r.retcode == TRADE_RETCODE_DONE_PARTIAL)
           {
            j.Save("order_" + sym, key + "|" + (string)(long)TimeCurrent() + "|DONE");
            const double slip = r.price > 0 ? (r.price - price) * dir / Pip(sym) : 0;
            j.Trade(StringFormat("%s,OPEN,%s,%s,%.2f,%s,%s,%.2f,%.2f,%s,%.2f,,,,%s,%I64u,", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), sym, dir > 0 ? "BUY" : "SELL",
                                 r.volume, DoubleToString(price, digits), DoubleToString(r.price, digits), slip, (t.ask - t.bid) / Pip(sym), DoubleToString(sl, digits), max_loss, key, r.deal));
            j.Alert_(StringFormat("%s %s %.2f lot at %s, stop %s", dir > 0 ? "Bought" : "Sold", sym, r.volume, DoubleToString(r.price, digits), DoubleToString(sl, digits)));
            return(FXA_OPENED);
           }
         if(Uncertain(r.retcode)) { j.Alert_(StringFormat("%s: no clear reply (code %u). Waiting to see what happened, not sending twice.", sym, r.retcode)); return(FXA_WAIT); }
         j.Forget("order_" + sym);
         j.Event("REJECT", StringFormat("%s: code %u %s, try %d of 3", sym, r.retcode, r.comment, k + 1));
         if(!Transient(r.retcode)) { j.Alert_(StringFormat("%s: order refused (code %u). Signal dropped.", sym, r.retcode)); return(FXA_DROPPED); }
         Sleep(700);
        }
      j.Alert_(sym + ": order refused three times. Signal dropped.");
      return(FXA_DROPPED);
     }

   bool              Close(const ulong ticket, const string reason)
     {
      if(!PositionSelectByTicket(ticket)) return(true);
      const string sym = PositionGetString(POSITION_SYMBOL);
      const bool   buy = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY;
      for(int k = 0; k < 3; k++)
        {
         MqlTick t;
         if(!SymbolInfoTick(sym, t)) return(false);
         if(!PositionSelectByTicket(ticket)) return(true);
         MqlTradeRequest q; MqlTradeResult r;
         ZeroMemory(q); ZeroMemory(r);
         q.action = TRADE_ACTION_DEAL; q.position = ticket; q.symbol = sym; q.volume = PositionGetDouble(POSITION_VOLUME);
         q.type = buy ? ORDER_TYPE_SELL : ORDER_TYPE_BUY; q.price = buy ? t.bid : t.ask; q.deviation = 50; q.magic = FXA_MAGIC;
         q.comment = StringSubstr(reason, 0, 27); q.type_filling = Filling(sym);
         j.Save("want_" + sym, DoubleToString(q.price, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)));      // price wanted, for the slippage column of trades.csv
         if(OrderSend(q, r) && (r.retcode == TRADE_RETCODE_DONE || r.retcode == TRADE_RETCODE_DONE_PARTIAL))
           {
            if(!PositionSelectByTicket(ticket)) { j.Event("INFO", sym + " closed: " + reason); return(true); }
            continue;                    // partly closed: close the rest
           }
         j.Event("REJECT", StringFormat("%s: close refused, code %u %s", sym, r.retcode, r.comment));
         if(r.retcode == TRADE_RETCODE_MARKET_CLOSED) return(false);
         Sleep(700);
        }
      return(false);
     }

   //--- moves a stop, only ever in the direction that lowers the risk
   bool              Tighten(const ulong ticket, const double level)
     {
      if(!PositionSelectByTicket(ticket)) return(false);
      const string sym = PositionGetString(POSITION_SYMBOL);
      const int    dir = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      const int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      const double old = PositionGetDouble(POSITION_SL), sl = NormalizeDouble(level, digits);
      if(old > 0 && (sl - old) * dir < SymbolInfoDouble(sym, SYMBOL_POINT) / 2) return(true);
      MqlTick t;
      if(!SymbolInfoTick(sym, t)) return(false);
      if(((dir > 0 ? t.bid : t.ask) - sl) * dir <= 0) return(Close(ticket, "trail already passed"));
      const double gap = SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL) * SymbolInfoDouble(sym, SYMBOL_POINT);
      if(((dir > 0 ? t.bid : t.ask) - sl) * dir <= gap) return(false);          // too close for this broker, try again later
      MqlTradeRequest q; MqlTradeResult r;
      ZeroMemory(q); ZeroMemory(r);
      q.action = TRADE_ACTION_SLTP; q.position = ticket; q.symbol = sym; q.sl = sl; q.tp = PositionGetDouble(POSITION_TP); q.magic = FXA_MAGIC;
      const bool ok = OrderSend(q, r) && (r.retcode == TRADE_RETCODE_DONE || r.retcode == TRADE_RETCODE_NO_CHANGES);
      if(ok) j.Event("INFO", StringFormat("%s stop moved to %s", sym, DoubleToString(sl, digits)));
      else   j.Event("REJECT", StringFormat("%s: stop change refused, code %u", sym, r.retcode));
      return(ok);
     }

   //--- every position of ours must carry a stop. If one does not, it is closed at once.
   void              EnsureStops(void)
     {
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         const ulong t = PositionGetTicket(i);
         if(t == 0 || PositionGetInteger(POSITION_MAGIC) != FXA_MAGIC || PositionGetDouble(POSITION_SL) > 0) continue;
         j.Alert_(PositionGetString(POSITION_SYMBOL) + " has no stop loss. Closing it now.");
         Close(t, "no stop found");
        }
     }
   int               CloseAll(const string reason)
     {
      int left = 0;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         const ulong t = PositionGetTicket(i);
         if(t > 0 && PositionGetInteger(POSITION_MAGIC) == FXA_MAGIC && !Close(t, reason)) left++;
        }
      return(left);
     }
  };
#endif

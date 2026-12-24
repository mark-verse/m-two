//+------------------------------------------------------------------+
//| Journal.mqh  Log files, phone messages, and small saved state     |
//+------------------------------------------------------------------+
#ifndef FXA_JOURNAL
#define FXA_JOURNAL
#include "Limits.mqh"

class CJournal
  {
private:
   string            m_queue[];          // phone messages waiting (limit: 2 a second, 10 a minute)
   datetime          m_sent[];           // times of the last messages
   string            m_last_text;
   string            m_key[], m_val[];   // copy of the saved state in memory, so that files are read once
   datetime          m_last_time;

   void              Append(const string file, const string header, const string line)
     {
      const bool isnew = !FileIsExist(FXA_DIR + file);
      const int h = FileOpen(FXA_DIR + file, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ);
      if(h == INVALID_HANDLE) { Print("LOG ERROR ", GetLastError(), " ", file, " ", line); return; }
      FileSeek(h, 0, SEEK_END);
      if(isnew) FileWriteString(h, header + "\r\n");
      FileWriteString(h, line + "\r\n");
      FileClose(h);
     }
   void              Remember(const string name, const string value)
     {
      const int n = ArraySize(m_key);
      for(int i = 0; i < n; i++) if(m_key[i] == name) { m_val[i] = value; return; }
      ArrayResize(m_key, n + 1); ArrayResize(m_val, n + 1); m_key[n] = name; m_val[n] = value;
     }
public:
   bool              push_on;
                     CJournal(void) : m_last_time(0), push_on(true) {}

   void              Event(const string level, const string what)
     {
      Print(level, ": ", what);
      string w = what; StringReplace(w, ",", ";");
      Append("events.csv", "server_time,level,what", TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS) + "," + level + "," + w);
     }
   void              Trade(const string line)
     {
      Append("trades.csv", "server_time,action,symbol,direction,lots,price_wanted,price_filled,slippage_pips,spread_pips,stop,risk_usd,profit,commission,swap,signal,ticket,reason", line);
     }
   void              Daily(const string line)
     {
      Append("daily.csv", "server_date,start_equity,end_equity,change_usd,change_pct,trades_opened,trades_closed,signals_skipped,average_risk_pct,worst_equity,reached_1pct,total_change_usd,average_day_pct,target_day_pct,days_counted,label", line);
     }
   //--- send now if allowed, otherwise keep it in the queue
   void              Alert_(const string text)
     {
      Event("ALERT", text);
      if(text == m_last_text && TimeLocal() - m_last_time < 3600) return;   // same message at most once an hour
      m_last_text = text; m_last_time = TimeLocal();
      const int n = ArraySize(m_queue);
      if(n < 50) { ArrayResize(m_queue, n + 1); m_queue[n] = StringSubstr("FxAgent: " + text, 0, 250); }
     }
   void              Pump(void)
     {
      if(ArraySize(m_queue) == 0) return;
      if(!push_on || MQLInfoInteger(MQL_TESTER) || !TerminalInfoInteger(TERMINAL_NOTIFICATIONS_ENABLED)) { ArrayResize(m_queue, 0); return; }
      const datetime now = TimeLocal();
      while(ArraySize(m_sent) > 0 && now - m_sent[0] > 60) ArrayRemove(m_sent, 0, 1);
      const int k = ArraySize(m_sent);
      if(k >= 8 || (k > 0 && m_sent[k - 1] == now)) return;
      ResetLastError();
      if(!SendNotification(m_queue[0]) && GetLastError() == 4518) return;    // too frequent: keep it, try later
      ArrayRemove(m_queue, 0, 1);
      ArrayResize(m_sent, k + 1); m_sent[k] = now;
     }
   //--- saved state: one small text file per name, written to a temporary file first
   bool              Save(const string name, const string value)
     {
      const string tmp = FXA_DIR + name + ".tmp", dst = FXA_DIR + name + ".txt";
      const int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI);
      if(h == INVALID_HANDLE) { Print("STATE ERROR ", GetLastError(), " ", name); return(false); }
      FileWriteString(h, value); FileFlush(h); FileClose(h);
      if(!FileMove(tmp, 0, dst, FILE_REWRITE)) return(false);
      Remember(name, value);
      return(true);
     }
   string            Load(const string name)
     {
      for(int i = ArraySize(m_key) - 1; i >= 0; i--) if(m_key[i] == name) return(m_val[i]);
      const string f = FXA_DIR + name + ".txt";
      if(!FileIsExist(f)) { Remember(name, ""); return(""); }
      const int h = FileOpen(f, FILE_READ | FILE_TXT | FILE_ANSI | FILE_SHARE_READ);
      if(h == INVALID_HANDLE) return("");
      const string s = FileIsEnding(h) ? "" : FileReadString(h);
      FileClose(h);
      Remember(name, s);
      return(s);
     }
   void              Forget(const string name) { if(FileIsExist(FXA_DIR + name + ".txt")) FileDelete(FXA_DIR + name + ".txt"); Remember(name, ""); }
  };
#endif

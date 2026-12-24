//+------------------------------------------------------------------+
//| ExportHistory.mq5                                                |
//| Saves YOUR broker's recorded history so it can be compared with  |
//| Dukascopy. It places no trades and needs no password.            |
//| Output: Terminal "Common\Files\fxagent_export\"                  |
//|   <SYMBOL>_m1.csv     one row per minute, built from real ticks  |
//|   <SYMBOL>_spec.csv   contract size, swap, stop level, digits    |
//|   export_log.csv      first tick, last tick, rows, empty days    |
//+------------------------------------------------------------------+
#property copyright "fx agent"
#property version   "1.00"
#property script_show_inputs

input string   InpSymbols = "EURUSD,GBPUSD,USDJPY,AUDUSD,USDCAD,NZDUSD"; // Symbols (add your broker's suffix, e.g. EURUSD.r)
input datetime InpFrom    = D'2020.01.01';   // First day
input datetime InpTo      = 0;               // Last day (0 = today)

#define DIR "fxagent_export\\"

//--- one row per minute from real recorded ticks: bid o/h/l/c, ask o/h/l/c, number of ticks
bool ExportDay(const string sym, const datetime day, const int digits, const int h, long &rows, long &ticks_total)
  {
   MqlTick t[];
   ResetLastError();
   int n = -1;
   for(int k = 0; k < 5 && n < 0; k++)
     {
      n = CopyTicksRange(sym, t, COPY_TICKS_INFO, (ulong)day * 1000, (ulong)(day + 86400) * 1000 - 1);
      if(n < 0) Sleep(1000);
     }
   if(n <= 0) return(false);
   long   cur = -1;
   double bo = 0, bh = 0, bl = 0, bc = 0, ao = 0, ah = 0, al = 0, ac = 0;
   int    cnt = 0;
   for(int i = 0; i <= n; i++)
     {
      const long m = (i < n) ? (long)(t[i].time_msc / 60000) : -2;
      if(m != cur)
        {
         if(cnt > 0)
           {
            FileWriteString(h, StringFormat("%I64d,%s,%s,%s,%s,%s,%s,%s,%s,%d\r\n", cur * 60,
                            DoubleToString(bo, digits), DoubleToString(bh, digits), DoubleToString(bl, digits), DoubleToString(bc, digits),
                            DoubleToString(ao, digits), DoubleToString(ah, digits), DoubleToString(al, digits), DoubleToString(ac, digits), cnt));
            rows++;
           }
         if(i == n) break;
         cur = m; cnt = 0;
        }
      const double b = t[i].bid, a = t[i].ask;
      if(b <= 0 || a <= 0) continue;
      if(cnt == 0) { bo = bh = bl = b; ao = ah = al = a; }
      if(b > bh) bh = b;
      if(b < bl) bl = b;
      if(a > ah) ah = a;
      if(a < al) al = a;
      bc = b; ac = a; cnt++;
     }
   ticks_total += n;
   return(true);
  }

void WriteSpec(const string sym)
  {
   const int h = FileOpen(DIR + sym + "_spec.csv", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h == INVALID_HANDLE) return;
   FileWriteString(h, "name,value\r\n");
   FileWriteString(h, "digits," + (string)SymbolInfoInteger(sym, SYMBOL_DIGITS) + "\r\n");
   FileWriteString(h, "contract_size," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE), 2) + "\r\n");
   FileWriteString(h, "volume_min," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN), 4) + "\r\n");
   FileWriteString(h, "volume_step," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP), 4) + "\r\n");
   FileWriteString(h, "stops_level_points," + (string)SymbolInfoInteger(sym, SYMBOL_TRADE_STOPS_LEVEL) + "\r\n");
   FileWriteString(h, "swap_mode," + EnumToString((ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(sym, SYMBOL_SWAP_MODE)) + "\r\n");
   FileWriteString(h, "swap_long," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_LONG), 5) + "\r\n");
   FileWriteString(h, "swap_short," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_SWAP_SHORT), 5) + "\r\n");
   FileWriteString(h, "swap_triple_day," + EnumToString((ENUM_DAY_OF_WEEK)SymbolInfoInteger(sym, SYMBOL_SWAP_ROLLOVER3DAYS)) + "\r\n");
   FileWriteString(h, "tick_value," + DoubleToString(SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE), 6) + "\r\n");
   FileWriteString(h, "server_minus_gmt_seconds_now," + (string)(long)(TimeTradeServer() - TimeGMT()) + "\r\n");
   FileClose(h);
  }

void OnStart()
  {
   string s[];
   const int ns = StringSplit(InpSymbols, ',', s);
   const datetime to = (InpTo == 0 ? TimeTradeServer() : InpTo);
   const int lg = FileOpen(DIR + "export_log.csv", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(lg == INVALID_HANDLE) { Print("Cannot write files, error ", GetLastError()); return; }
   FileWriteString(lg, "source,symbol,first_day,last_day,minutes,ticks,weekdays_without_ticks,download_date\r\n");
   for(int k = 0; k < ns && !IsStopped(); k++)
     {
      string sym = s[k];
      StringTrimLeft(sym); StringTrimRight(sym);
      if(!SymbolSelect(sym, true)) { Print("Unknown symbol ", sym, ": check the exact name in Market Watch"); continue; }
      const int digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      const int h = FileOpen(DIR + sym + "_m1.csv", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
      if(h == INVALID_HANDLE) { Print("Cannot open the file for ", sym); continue; }
      FileWriteString(h, "server_time,bo,bh,bl,bc,ao,ah,al,ac,ticks\r\n");
      long rows = 0, ticks_total = 0; int empty = 0; string first = "", last = "";
      for(datetime d = InpFrom - InpFrom % 86400; d <= to && !IsStopped(); d += 86400)
        {
         MqlDateTime q; TimeToStruct(d, q);
         if(q.day_of_week == 0 || q.day_of_week == 6) continue;
         if(ExportDay(sym, d, digits, h, rows, ticks_total))
           { last = TimeToString(d, TIME_DATE); if(first == "") first = last; }
         else if(first != "") empty++;
         if(q.day == 1) Comment(sym, "  ", TimeToString(d, TIME_DATE), "  minutes saved: ", rows);
        }
      FileClose(h);
      WriteSpec(sym);
      FileWriteString(lg, StringFormat("%s,%s,%s,%s,%I64d,%I64d,%d,%s\r\n", AccountInfoString(ACCOUNT_SERVER), sym, first, last, rows, ticks_total, empty,
                                       TimeToString(TimeLocal(), TIME_DATE)));
      Print(sym, ": ", rows, " minutes from ", ticks_total, " real ticks, ", first, " to ", last);
     }
   FileClose(lg);
   Comment("");
   Print("Finished. Files are in ", TerminalInfoString(TERMINAL_COMMONDATA_PATH), "\\Files\\", DIR);
  }
//+------------------------------------------------------------------+

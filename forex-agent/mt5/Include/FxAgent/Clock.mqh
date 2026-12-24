//+------------------------------------------------------------------+
//| Clock.mqh  Server clock = New York + 7 hours, the clock used in   |
//| the backtest. GMT, London and New York times are worked out from  |
//| the server time by the official daylight-saving rules, because    |
//| TimeGMT() is not usable inside the strategy tester.               |
//+------------------------------------------------------------------+
#ifndef FXA_CLOCK
#define FXA_CLOCK

datetime MakeDate(const int y, const int mon, const int d, const int h = 0)
  { return(StringToTime(StringFormat("%04d.%02d.%02d %02d:00", y, mon, d, h))); }

//--- n-th Sunday of a month (n = 1..4) or the last one (n = 0)
datetime NthSunday(const int y, const int mon, const int n)
  {
   MqlDateTime q;
   if(n > 0)
     {
      TimeToStruct(MakeDate(y, mon, 1), q);
      return(MakeDate(y, mon, 1 + (7 - q.day_of_week) % 7 + 7 * (n - 1)));
     }
   const int days = (mon == 10 || mon == 3) ? 31 : 30;
   TimeToStruct(MakeDate(y, mon, days), q);
   return(MakeDate(y, mon, days - q.day_of_week));
  }

int YearOf(const datetime t) { MqlDateTime q; TimeToStruct(t, q); return(q.year); }

//--- New York local time from GMT: summer time from 2nd Sunday of March 07:00 GMT to 1st Sunday of November 06:00 GMT
int NyOffsetHours(const datetime gmt)
  {
   const int y = YearOf(gmt);
   return((gmt >= NthSunday(y, 3, 2) + 7 * 3600 && gmt < NthSunday(y, 11, 1) + 6 * 3600) ? -4 : -5);
  }
//--- London: summer time from last Sunday of March 01:00 GMT to last Sunday of October 01:00 GMT
int LondonOffsetHours(const datetime gmt)
  {
   const int y = YearOf(gmt);
   return((gmt >= NthSunday(y, 3, 0) + 3600 && gmt < NthSunday(y, 10, 0) + 3600) ? 1 : 0);
  }
datetime ServerToGmt(const datetime srv)
  {
   // server = GMT + NyOffset + 7. Try winter first, then confirm with the offset that rule gives.
   datetime g = srv - 2 * 3600;
   if(NyOffsetHours(g) == -4) g = srv - 3 * 3600;
   return(g);
  }
datetime ServerToLondon(const datetime srv) { const datetime g = ServerToGmt(srv); return(g + LondonOffsetHours(g) * 3600); }
datetime ServerToNewYork(const datetime srv) { return(srv - 7 * 3600); }
int  MinuteOfDay(const datetime t) { return((int)((t % 86400) / 60)); }
datetime DayStart(const datetime t) { return(t - t % 86400); }

//--- Does the broker really use New York + 7? Only possible live, with a correct computer clock.
bool ServerClockOk(string &why)
  {
   if(MQLInfoInteger(MQL_TESTER)) return(true);
   const datetime gmt = TimeGMT();
   const long want = (NyOffsetHours(gmt) + 7) * 3600, have = (long)(TimeTradeServer() - gmt);
   if(MathAbs((double)(have - want)) <= 300) return(true);
   why = StringFormat("Broker clock is GMT%+.1f h, the tested clock is GMT%+.1f h. Bars would not match the backtest.", have / 3600.0, want / 3600.0);
   return(false);
  }
#endif

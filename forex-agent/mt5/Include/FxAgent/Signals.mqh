//+------------------------------------------------------------------+
//| Signals.mqh  The five tested rules, as frozen in PROTOCOL.md and  |
//| AMENDMENT_1.md: decisions on completed hours, action on the first |
//| tick of the new hour.                                             |
//| Every answer is worked out again from the broker's bars each      |
//| time, so a restart loses nothing.                                 |
//| Leg numbers:  T: a=N b=stop c=0 trail / 1 time                    |
//|               R: a=minutes of bar b=k c=1 ADX filter d=stop       |
//|               F: a=k b=stop c=0 07:00 London / 1 22:00 server     |
//|               B: a=k b=stop c=last hour London                    |
//|               C: a=0 both legs / 1 second only  b=stop in pips    |
//+------------------------------------------------------------------+
#ifndef FXA_SIGNALS
#define FXA_SIGNALS
#include "Clock.mqh"
#include "Frozen.mqh"

struct SPlan { string sym; int dir; double dist; string key; datetime target; double cost; };

//--- when something decided at a bar close X may be done: at X (first tick of the new hour), or 02:00 if X is in the quiet window 22:00-02:00
datetime ActTime(const datetime close)
  {
   datetime t = close;
   const int m = MinuteOfDay(t);
   if(m >= 1320) t = DayStart(t) + 86400 + 120 * 60;
   else if(m < 120) t = DayStart(t) + 120 * 60;
   MqlDateTime q; TimeToStruct(t, q);
   while(q.day_of_week == 0 || q.day_of_week == 6) { t += 86400; TimeToStruct(t, q); }
   return(t);
  }
bool     Quiet(const datetime now) { const int m = MinuteOfDay(now); return(m >= 1320 || m < 120); }
bool     InWindow(const datetime now, const datetime target) { return(now >= target && now < target + 5 * 60); }
//--- server time of a London clock minute on the server day that starts at `day`
datetime LondonAt(const datetime day, const int minute)
  {
   const datetime noon = day + 12 * 3600;
   return(day + minute * 60 + (noon - ServerToLondon(noon)));
  }

class CSignals
  {
private:
   int               Closed(const string sym, const ENUM_TIMEFRAMES tf, const int want, const datetime now, MqlRates &r[]) const
     {
      ArraySetAsSeries(r, false);
      int n = CopyRates(sym, tf, 0, want + 1, r);
      if(n > 0 && r[n - 1].time + PeriodSeconds(tf) > now) n--;            // the last one is still forming
      return(n);
     }
   double            Atr(const MqlRates &r[], const int j, const int n) const
     {
      if(j < n) return(0);
      double s = 0;
      for(int i = j - n + 1; i <= j; i++)
         s += MathMax(r[i].high - r[i].low, MathMax(MathAbs(r[i].high - r[i - 1].close), MathAbs(r[i].low - r[i - 1].close)));
      return(s / n);
     }
   double            High(const MqlRates &r[], const int from, const int n) const { double v = -DBL_MAX; for(int i = from; i < from + n; i++) v = MathMax(v, r[i].high); return(v); }
   double            Low(const MqlRates &r[], const int from, const int n)  const { double v = DBL_MAX;  for(int i = from; i < from + n; i++) v = MathMin(v, r[i].low);  return(v); }
   void              Band(const MqlRates &r[], const int j, double &mid, double &sd) const
     {
      double s = 0, q = 0;
      for(int i = j - 19; i <= j; i++) s += r[i].close;
      mid = s / 20;
      for(int i = j - 19; i <= j; i++) q += (r[i].close - mid) * (r[i].close - mid);
      sd = MathSqrt(q / 20);
     }
   double            Adx(const MqlRates &r[], const int j) const                // Wilder, 14
     {
      double tr = 0, up = 0, dn = 0, dx = 0; int k = 0;
      for(int i = 1; i <= j; i++)
        {
         const double u = r[i].high - r[i - 1].high, d = r[i - 1].low - r[i].low;
         const double a = MathMax(r[i].high - r[i].low, MathMax(MathAbs(r[i].high - r[i - 1].close), MathAbs(r[i].low - r[i - 1].close)));
         const double p = (u > d && u > 0) ? u : 0, m = (d > u && d > 0) ? d : 0;
         if(i <= 14) { tr += a / 14; up += p / 14; dn += m / 14; if(i < 14) continue; }
         else        { tr += (a - tr) / 14; up += (p - up) / 14; dn += (m - dn) / 14; }
         const double pi = 100 * up / tr, mi = 100 * dn / tr, x = pi + mi > 0 ? 100 * MathAbs(pi - mi) / (pi + mi) : 0;
         if(k < 14) dx += x / 14; else dx += (x - dx) / 14;
         k++;
        }
      return(k >= 14 ? dx : DBL_MAX);
     }
   //--- mean and spread of the 50 daily returns that end at bar j
   bool              Returns(const MqlRates &r[], const int j, double &mean, double &sd) const
     {
      if(j < 50) return(false);
      double s = 0, q = 0;
      for(int i = j - 49; i <= j; i++) s += r[i].close / r[i - 1].close - 1;
      mean = s / 50;
      for(int i = j - 49; i <= j; i++) { const double x = r[i].close / r[i - 1].close - 1 - mean; q += x * x; }
      sd = MathSqrt(q / 50);
      return(true);
     }
   datetime          LastFill(const string sym, const int dir) const
     {
      if(!HistorySelect(0, TimeCurrent() + 86400)) return(0);
      for(int i = HistoryDealsTotal() - 1; i >= 0; i--)
        {
         const ulong d = HistoryDealGetTicket(i);
         if(HistoryDealGetInteger(d, DEAL_MAGIC) == FXA_MAGIC && HistoryDealGetString(d, DEAL_SYMBOL) == sym && HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_IN
            && HistoryDealGetInteger(d, DEAL_TYPE) == (dir > 0 ? DEAL_TYPE_BUY : DEAL_TYPE_SELL) && StringGetCharacter(HistoryDealGetString(d, DEAL_COMMENT), 0) == 'R')
            return((datetime)HistoryDealGetInteger(d, DEAL_TIME));
        }
      return(0);
     }
   bool              Fill(SPlan &p, const string id, const string sym, const int dir, const double dist, const datetime target) const
     {
      if(dir == 0 || dist <= 0) return(false);
      p.sym = sym; p.dir = dir; p.dist = dist; p.target = target; p.cost = (SymbolInfoDouble(sym, SYMBOL_ASK) - SymbolInfoDouble(sym, SYMBOL_BID)) / dist;
      p.key = id + StringSubstr(sym, 0, 6) + TimeToString(target, TIME_DATE | TIME_MINUTES) + (dir > 0 ? "B" : "S");
      StringReplace(p.key, ".", ""); StringReplace(p.key, ":", ""); StringReplace(p.key, " ", "");
      return(true);
     }

   bool              T(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      MqlRates r[]; const int N = (int)g.a, n = Closed(sym, PERIOD_H4, N + 30, now, r), j = n - 1;
      if(j < N + 21) return(false);
      const datetime at = ActTime(r[j].time + 14400);
      if(!InWindow(now, at)) return(false);
      const double c = r[j].close, c1 = r[j - 1].close;
      const int d = (c > High(r, j - N, N) && !(c1 > High(r, j - 1 - N, N))) ? 1 : (c < Low(r, j - N, N) && !(c1 < Low(r, j - 1 - N, N))) ? -1 : 0;
      return(Fill(p, "T", sym, d, g.b * Atr(r, j, 20), at));
     }
   bool              R(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      const ENUM_TIMEFRAMES tf = g.a == 1440 ? PERIOD_D1 : PERIOD_H4;
      MqlRates r[]; const int n = Closed(sym, tf, 600, now, r), j = n - 1;
      if(j < 60) return(false);
      const datetime at = ActTime(r[j].time + PeriodSeconds(tf));
      if(!InWindow(now, at)) return(false);
      double mid, sd; Band(r, j, mid, sd);
      const int d = r[j].close < mid - g.b * sd ? 1 : r[j].close > mid + g.b * sd ? -1 : 0;
      if(d == 0 || (g.c > 0 && !(Adx(r, j) < 25))) return(false);
      const datetime last = LastFill(sym, d);
      if(last > 0)                                                            // wait until a bar has closed back at the average
        {
         bool back = false;
         for(int i = j; i >= 20 && r[i].time + PeriodSeconds(tf) > last && !back; i--) { Band(r, i, mid, sd); back = (r[i].close - mid) * d >= 0; }
         if(!back) return(false);
        }
      return(Fill(p, "R", sym, d, g.d * Atr(r, j, 14), at));
     }
   bool              F(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      const datetime at = DayStart(now) + 3 * 3600;
      if(!InWindow(now, at)) return(false);
      MqlRates r[]; const int n = Closed(sym, PERIOD_D1, 60, DayStart(now), r), j = n - 1; double m, s;
      if(j < 51 || !Returns(r, j - 1, m, s)) return(false);
      const double x = r[j].close / r[j - 1].close - 1;
      return(Fill(p, "F", sym, x > m + g.a * s ? -1 : x < m - g.a * s ? 1 : 0, g.b * Atr(r, j, 20), at));
     }
   bool              B(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      const datetime day = DayStart(now), from = LondonAt(day, 420), to = LondonAt(day, (int)g.c * 60);
      if(now < from || now > to + 62 * 60) return(false);
      MqlRates r[], q[]; const int n = Closed(sym, PERIOD_D1, 60, day, r), j = n - 1; double m, s;
      if(j < 50 || !Returns(r, j, m, s)) return(false);
      ArraySetAsSeries(q, false);
      const int k = CopyRates(sym, PERIOD_H1, day, now, q);
      if(k <= 0 || q[0].time < day) return(false);
      for(int i = 0; i < k; i++)
        {
         const datetime x = q[i].time + 3600;
         if(x > now) break;
         if(x < from || x > to) continue;
         const double v = q[i].close / q[0].open - 1;
         const int d = v > m + g.a * s ? 1 : v < m - g.a * s ? -1 : 0;
         if(d != 0) return(InWindow(now, ActTime(x)) && Fill(p, "B", sym, d, g.b * Atr(r, j, 20), ActTime(x)));      // only the first one of the day counts
        }
      return(false);
     }
   bool              C(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      if(StringFind(sym, "EURUSD") != 0) return(false);
      const datetime day = DayStart(now), one = LondonAt(day, 420), two = LondonAt(day, 963);
      const double dist = g.b * 0.0001;
      if(g.a == 0 && InWindow(now, one)) return(Fill(p, "C", sym, -1, dist, one));
      return(InWindow(now, two) && Fill(p, "C", sym, 1, dist, two));
     }
   //--- index of the bar that holds time t
   int               Holds(const MqlRates &r[], const int n, const datetime t) const { for(int i = n - 1; i >= 0; i--) if(r[i].time <= t) return(i); return(-1); }
public:
   bool              Entry(const SLeg &g, const string sym, const datetime now, SPlan &p) const
     {
      switch(StringGetCharacter(g.id, 0))
        {
         case 'T': return(T(g, sym, now, p));
         case 'R': return(R(g, sym, now, p));
         case 'F': return(F(g, sym, now, p));
         case 'B': return(B(g, sym, now, p));
         case 'C': return(C(g, sym, now, p));
        }
      return(false);
     }

   bool              ExitDue(const SLeg &g, const string sym, const int dir, const datetime opened, const datetime now) const
     {
      const int id = StringGetCharacter(g.id, 0);
      const datetime day = DayStart(opened);
      if(id == 'F') return(now >= (g.c == 0 ? LondonAt(day, 420) : day + 1320 * 60));
      if(id == 'B') return(now >= day + 22 * 3600);
      if(id == 'C') return(now >= (dir < 0 ? LondonAt(day, 795) : day + 23 * 3600 + 30 * 60));
      if((id == 'T' && g.c == 0) || Quiet(now)) return(false);                  // exits decided at a bar close never happen in the quiet window
      const ENUM_TIMEFRAMES tf = (id == 'R' && g.a == 1440) ? PERIOD_D1 : PERIOD_H4;
      const int hold = id == 'T' ? 12 : g.a == 1440 ? 10 : 18;
      MqlRates r[]; const int n = Closed(sym, tf, 80, now, r), e = Holds(r, n, opened);
      if(e < 20) return(false);
      for(int i = e; i < n; i++)
        {
         if(r[e].time + PeriodSeconds(tf) <= opened) return(false);            // the entry bar itself is still forming
         bool x = i - e + 1 >= hold;
         if(id == 'R' && !x) { double mid, sd; Band(r, i, mid, sd); x = (r[i].close - mid) * dir >= 0; }
         if(x) return(now >= ActTime(r[i].time + PeriodSeconds(tf)));
        }
      return(false);
     }

   //--- new stop level for a trailing trade. `bar` = the bar it belongs to, so that each bar is used once.
   bool              Trail(const SLeg &g, const string sym, const int dir, const datetime opened, const datetime now, double &level, datetime &bar) const
     {
      if(StringGetCharacter(g.id, 0) != 'T' || g.c != 0 || Quiet(now)) return(false);
      const int M = g.a == 20 ? 10 : g.a == 55 ? 13 : g.a == 120 ? 30 : 60;
      MqlRates r[]; int j = Closed(sym, PERIOD_H4, M + 5, now, r) - 1;
      while(j >= M - 1 && ActTime(r[j].time + 14400) > now) j--;
      if(j < M - 1 || ActTime(r[j].time + 14400) <= opened) return(false);
      bar = r[j].time;
      level = dir > 0 ? Low(r, j - M + 1, M) : High(r, j - M + 1, M) + SymbolInfoDouble(sym, SYMBOL_ASK) - SymbolInfoDouble(sym, SYMBOL_BID);
      return(true);
     }
  };
#endif

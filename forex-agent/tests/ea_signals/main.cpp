// Runs the agent's own Clock.mqh and Signals.mqh over recorded candles. stdin-free: argv = candles.csv legs.csv trades.csv
#include "shim.h"
std::map<int, std::vector<MqlRates>> BARS; datetime NOW = 0, LAST_FILL = 0; int LAST_DIR = 0; double BIDPX = 0, ASKPX = 0;
#include "signals_translated.h"
struct H { datetime t; double bo, ao; };
int main(int, char **v)
  {
   std::vector<H> hours; FILE *f = fopen(v[1], "r"); long long t; double bo, bh, bl, bc, ao;
   while(fscanf(f, "%lld,%lf,%lf,%lf,%lf,%lf", &t, &bo, &bh, &bl, &bc, &ao) == 6)
     {
      hours.push_back({t, bo, ao});
      for(int tf : {60, 240, 1440})
        { auto &b = BARS[tf]; datetime s = t / (tf * 60) * (tf * 60); if(b.empty() || b.back().time != s) b.push_back({s, bo, bh, bl, bc}); else { b.back().high = std::max(b.back().high, bh); b.back().low = std::min(b.back().low, bl); b.back().close = bc; } }
     }
   fclose(f);
   std::vector<SLeg> legs; char id[8]; double a, b, c, d; f = fopen(v[2], "r"); while(fscanf(f, "%7[^,],%lf,%lf,%lf,%lf\n", id, &a, &b, &c, &d) == 5) { SLeg g; g.id = string(id); g.a = a; g.b = b; g.c = c; g.d = d; legs.push_back(g); } fclose(f);
   CSignals S; const string sym("AUDUSD");
   for(size_t k = 0; k < legs.size(); k++)
     { std::string seen; for(auto &h : hours) { NOW = h.t + 5; BIDPX = h.bo; ASKPX = h.ao; LAST_FILL = 0; SPlan p; if(S.Entry(legs[k], sym, NOW, p) && p.key != seen) { seen = p.key; printf("E,%zu,%lld,%d,%.10f\n", k, h.t, p.dir, p.dist); } } }
   // trades of the backtest: when would the agent leave, and where would its trailing stop be?
   int leg, dir; long long in, out; f = fopen(v[3], "r");
   while(fscanf(f, "%d,%d,%lld,%lld\n", &leg, &dir, &in, &out) == 4)
     {
      long long ex = 0; double sl = 0;
      for(auto &h : hours)
        {
         if(h.t <= in || ex) continue; if(h.t > out) break;
         NOW = h.t + 5; BIDPX = h.bo; ASKPX = h.ao;
         if(S.ExitDue(legs[leg], sym, dir, in + 5, NOW)) { ex = h.t; break; }
         double lv; datetime bar; static datetime last = 0; if(S.Trail(legs[leg], sym, dir, in + 5, NOW, lv, bar) && bar != last) { last = bar; if(sl == 0 || (lv - sl) * dir > 0) sl = lv; }
        }
      printf("X,%d,%lld,%lld,%.10f\n", leg, in, ex, sl);
     }
   // R's waiting rule: with a given last fill, is a signal still allowed?
   f = fopen(v[4], "r"); while(fscanf(f, "%d,%d,%lld,%lld\n", &leg, &dir, &in, &out) == 4) { NOW = in + 5; LAST_FILL = out + 5; LAST_DIR = dir; SPlan p; printf("W,%d,%lld,%lld,%d\n", leg, in, out, (int)S.Entry(legs[leg], sym, NOW, p)); }
  }

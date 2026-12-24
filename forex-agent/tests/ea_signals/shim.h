// Small stand-ins for the MT5 functions that Clock.mqh and Signals.mqh call. They serve recorded candles from a file.
#pragma once
#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <map>
#include <string>
#include <vector>
typedef long long datetime;   // ulong comes from sys/types.h
struct string : std::string { string() {} string(const char *s) : std::string(s) {} string(const std::string &s) : std::string(s) {} };
template <class T> struct Arr : std::vector<T> {};
struct MqlRates { datetime time; double open, high, low, close; };
struct MqlDateTime { int year, mon, day, hour, min, sec, day_of_week, day_of_year; };
enum ENUM_TIMEFRAMES { PERIOD_M15 = 15, PERIOD_H1 = 60, PERIOD_H4 = 240, PERIOD_D1 = 1440 };
enum { SYMBOL_ASK, SYMBOL_BID, MQL_TESTER, DEAL_MAGIC, DEAL_SYMBOL, DEAL_ENTRY, DEAL_ENTRY_IN, DEAL_TYPE, DEAL_TYPE_BUY, DEAL_TYPE_SELL, DEAL_COMMENT, DEAL_TIME, TIME_DATE, TIME_MINUTES };
#define FXA_MAGIC 26122301
extern std::map<int, std::vector<MqlRates>> BARS; extern datetime NOW, LAST_FILL; extern int LAST_DIR; extern double BIDPX, ASKPX;
inline int PeriodSeconds(ENUM_TIMEFRAMES t) { return t * 60; }
inline void ArraySetAsSeries(Arr<MqlRates> &, bool) {}
inline size_t started(const std::vector<MqlRates> &v, datetime t) { return std::upper_bound(v.begin(), v.end(), t, [](datetime x, const MqlRates &b) { return x < b.time; }) - v.begin(); }
inline int CopyRates(const string &, ENUM_TIMEFRAMES tf, int, int count, Arr<MqlRates> &r)
  { const auto &v = BARS[tf]; size_t n = started(v, NOW), a = n > (size_t)count ? n - count : 0; r.assign(v.begin() + a, v.begin() + n); return (int)r.size(); }
inline int CopyRates(const string &, ENUM_TIMEFRAMES tf, datetime a, datetime b, Arr<MqlRates> &r)
  { const auto &v = BARS[tf]; size_t n = started(v, b), k = started(v, a - 1); r.assign(v.begin() + k, v.begin() + n); return (int)r.size(); }
inline double MathMax(double a, double b) { return std::max(a, b); } inline double MathMin(double a, double b) { return std::min(a, b); }
inline double MathAbs(double a) { return std::fabs(a); } inline double MathSqrt(double a) { return std::sqrt(a); }
inline double SymbolInfoDouble(const string &, int w) { return w == SYMBOL_ASK ? ASKPX : BIDPX; }
inline bool TimeToStruct(datetime t, MqlDateTime &q)
  { time_t x = t; struct tm g; gmtime_r(&x, &g); q = {g.tm_year + 1900, g.tm_mon + 1, g.tm_mday, g.tm_hour, g.tm_min, g.tm_sec, g.tm_wday, g.tm_yday}; return true; }
inline datetime StringToTime(const string &s) { struct tm g = {}; sscanf(s.c_str(), "%d.%d.%d %d:%d", &g.tm_year, &g.tm_mon, &g.tm_mday, &g.tm_hour, &g.tm_min); g.tm_year -= 1900; g.tm_mon -= 1; return timegm(&g); }
inline string TimeToString(datetime t, int = 0) { MqlDateTime q; TimeToStruct(t, q); char b[40]; snprintf(b, 40, "%04d.%02d.%02d %02d:%02d", q.year, q.mon, q.day, q.hour, q.min); return b; }
inline string StringFormat(const char *f, ...) { char b[600]; va_list a; va_start(a, f); vsnprintf(b, 600, f, a); va_end(a); return b; }
inline string StringSubstr(const string &s, int a, int n) { return s.substr(a, n); }
inline int StringReplace(string &s, const char *a, const char *b) { size_t p; while((p = s.find(a)) != std::string::npos) s.replace(p, strlen(a), b); return 1; }
inline int StringFind(const string &s, const char *a) { size_t p = s.find(a); return p == std::string::npos ? -1 : (int)p; }
inline int StringGetCharacter(const string &s, int i) { return s[i]; }
inline bool MQLInfoInteger(int) { return true; } inline datetime TimeGMT() { return 0; } inline datetime TimeTradeServer() { return 0; } inline datetime TimeCurrent() { return NOW; }
inline bool HistorySelect(datetime, datetime) { return true; } inline int HistoryDealsTotal() { return LAST_FILL > 0 ? 1 : 0; } inline ulong HistoryDealGetTicket(int) { return 1; }
inline long long HistoryDealGetInteger(ulong, int w) { return w == DEAL_MAGIC ? FXA_MAGIC : w == DEAL_ENTRY ? DEAL_ENTRY_IN : w == DEAL_TYPE ? (LAST_DIR > 0 ? DEAL_TYPE_BUY : DEAL_TYPE_SELL) : LAST_FILL; }
inline string HistoryDealGetString(ulong, int w) { return w == DEAL_SYMBOL ? string("AUDUSD") : string("R"); }
template <class T> void ArrayResize(T &, int) {}

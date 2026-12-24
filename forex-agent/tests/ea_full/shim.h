// A stand-in for the MT5 terminal and trade server, just big enough to run the whole agent outside MT5.
// It serves RECORDED candles only. It invents no price. What it pretends is the server: orders, deals, replies, faults.
#pragma once
#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <functional>
#include <map>
#include <string>
#include <type_traits>
#include <vector>
typedef long datetime;
struct string : std::string { string() {} string(const char *s) : std::string(s) {} string(const std::string &s) : std::string(s) {} explicit string(long v) : std::string(std::to_string(v)) {} };
template <class T> struct Arr : std::vector<T> {};
struct MqlRates { datetime time; double open, high, low, close; };
struct MqlDateTime { int year, mon, day, hour, min, sec, day_of_week, day_of_year; };
struct MqlTick { datetime time; double bid, ask; };
struct MqlTradeRequest { int action = 0; string symbol, comment; double volume = 0, price = 0, sl = 0, tp = 0; int type = 0; ulong deviation = 0, magic = 0, position = 0; int type_filling = 0, type_time = 0; };
struct MqlTradeResult { uint retcode = 0; ulong deal = 0; double volume = 0, price = 0; string comment; };
struct MqlTradeCheckResult { uint retcode = 0; string comment; };
struct MqlTradeTransaction { int type = 0; ulong deal = 0; };
enum ENUM_TIMEFRAMES { PERIOD_M15 = 15, PERIOD_H1 = 60, PERIOD_H4 = 240, PERIOD_D1 = 1440 };
enum ENUM_ORDER_TYPE_FILLING { ORDER_FILLING_FOK, ORDER_FILLING_IOC, ORDER_FILLING_RETURN };
enum ENUM_DEAL_REASON { DEAL_REASON_CLIENT, DEAL_REASON_MOBILE, DEAL_REASON_WEB, DEAL_REASON_EXPERT, DEAL_REASON_SL };
enum { SYMBOL_FILLING_FOK = 1, SYMBOL_FILLING_IOC = 2, POSITION_TYPE_BUY = 0, POSITION_TYPE_SELL = 1, ORDER_TYPE_BUY = 0, ORDER_TYPE_SELL = 1, ORDER_TYPE_BUY_LIMIT = 2, DEAL_TYPE_BUY = 0, DEAL_TYPE_SELL = 1,
       DEAL_TYPE_BALANCE = 2, DEAL_ENTRY_IN = 0, DEAL_ENTRY_OUT = 1, ACCOUNT_TRADE_MODE_DEMO = 0, TIME_DATE = 1, TIME_MINUTES = 2, TIME_SECONDS = 4, ORDER_TIME_GTC = 0, TRADE_ACTION_DEAL = 1, TRADE_ACTION_SLTP = 6,
       TRADE_TRANSACTION_DEAL_ADD = 6, FILE_READ = 1, FILE_WRITE = 2, FILE_TXT = 16, FILE_ANSI = 32, FILE_SHARE_READ = 128, FILE_REWRITE = 512, INVALID_HANDLE = -1, INIT_SUCCEEDED = 0, INIT_FAILED = 1, INIT_PARAMETERS_INCORRECT = 2 };
enum { TRADE_RETCODE_REQUOTE = 10004, TRADE_RETCODE_REJECT = 10006, TRADE_RETCODE_PLACED = 10008, TRADE_RETCODE_DONE = 10009, TRADE_RETCODE_DONE_PARTIAL = 10010, TRADE_RETCODE_ERROR = 10011, TRADE_RETCODE_TIMEOUT = 10012,
       TRADE_RETCODE_INVALID_PRICE = 10015, TRADE_RETCODE_MARKET_CLOSED = 10018, TRADE_RETCODE_NO_MONEY = 10019, TRADE_RETCODE_PRICE_CHANGED = 10020, TRADE_RETCODE_PRICE_OFF = 10021, TRADE_RETCODE_TOO_MANY_REQUESTS = 10024,
       TRADE_RETCODE_NO_CHANGES = 10025, TRADE_RETCODE_LOCKED = 10028, TRADE_RETCODE_CONNECTION = 10031 };
enum PROP { SYMBOL_ASK = 100000, SYMBOL_BID, SYMBOL_POINT, SYMBOL_DIGITS, SYMBOL_TRADE_CONTRACT_SIZE, SYMBOL_VOLUME_MIN, SYMBOL_VOLUME_STEP, SYMBOL_TRADE_STOPS_LEVEL, SYMBOL_FILLING_MODE, SYMBOL_CURRENCY_BASE, SYMBOL_CURRENCY_PROFIT,
            MQL_TESTER, MQL_VISUAL_MODE, MQL_TRADE_ALLOWED, TERMINAL_CONNECTED, TERMINAL_TRADE_ALLOWED, TERMINAL_NOTIFICATIONS_ENABLED, ACCOUNT_LOGIN, ACCOUNT_SERVER, ACCOUNT_CURRENCY, ACCOUNT_BALANCE, ACCOUNT_EQUITY,
            ACCOUNT_MARGIN_FREE, ACCOUNT_TRADE_MODE, ACCOUNT_TRADE_EXPERT, POSITION_MAGIC, POSITION_SYMBOL, POSITION_TYPE, POSITION_VOLUME, POSITION_SL, POSITION_TP, POSITION_PRICE_OPEN, POSITION_PROFIT, POSITION_SWAP, POSITION_TIME,
            POSITION_COMMENT, DEAL_MAGIC, DEAL_SYMBOL, DEAL_ENTRY, DEAL_TYPE, DEAL_COMMENT, DEAL_TIME, DEAL_PROFIT, DEAL_SWAP, DEAL_COMMISSION, DEAL_FEE, DEAL_REASON, DEAL_POSITION_ID, DEAL_PRICE, DEAL_VOLUME, DEAL_SL,
            ORDER_MAGIC, ORDER_SYMBOL, ORDER_TYPE, OBJ_BUTTON, OBJPROP_XDISTANCE, OBJPROP_YDISTANCE, OBJPROP_XSIZE, OBJPROP_YSIZE, OBJPROP_BGCOLOR, OBJPROP_COLOR, OBJPROP_TEXT, OBJPROP_STATE, clrFireBrick, clrWhite, CHARTEVENT_OBJECT_CLICK };

// ---------------------------------------------------------------- the pretend server
struct Candle { datetime t, utc; double o[4], a[4]; };                                      // server time, UTC, bid o h l c, ask o h l c
struct Sym { std::vector<Candle> c; std::map<int, std::vector<MqlRates>> bars; std::map<long, std::pair<double, double>> swap; double bid = 0, ask = 0; datetime time = 0; int digits = 5; double contract = 100000; };
struct Pos { ulong ticket; string sym; int type; double vol, open, sl, tp, swap; datetime time; long magic; string comment; };
struct Deal { ulong ticket; datetime time; int type, entry, reason; long magic; ulong pid; string sym, comment; double price, vol, profit, swap, comm, sl; };
struct Order { ulong ticket; string sym; long magic; int type; };
struct Crash {};
struct Server
  {
   std::map<std::string, Sym> S; std::vector<Pos> P; std::vector<Deal> D; std::vector<Order> O; std::vector<ulong> pending; std::vector<size_t> sel; Pos cur; Order ocur;
   datetime now = 0, utc = 0; ulong next = 1; bool connected = true, algo = true; long login = 777, mode = 0; string currency = "USD"; double deposit = 1000;
   std::vector<uint> faults;            // codes for the next orders: refused with that code. 1 = filled but the reply is lost, 2 = lost before it was filled, 3 = filled, then the terminal crashes
   int sends = 0, sends_offline = 0, opened_without_stop = 0, stop_moved_away = 0, sleeps = 0; std::vector<std::string> phone, popup;
   double conv(const Sym &x, const string &s) const { return s.substr(3, 3) == "USD" ? 1.0 : 2 / (x.bid + x.ask); }
   double gain(const Pos &p) { Sym &x = S[p.sym]; return ((p.type == 0 ? x.bid : x.ask) - p.open) * (p.type == 0 ? 1 : -1) * p.vol * x.contract * conv(x, p.sym); }
   double balance() const { double b = deposit; for(auto &d : D) b += d.profit + d.swap + d.comm; return b; }
   double equity() { double e = balance(); for(auto &p : P) e += gain(p) + p.swap; return e; }
   ulong open(const string &s, int type, double vol, double price, double sl, long magic, const string &comment, int reason)
     { Pos p{next++, s, type, vol, price, sl, 0, 0, now, magic, comment}; P.push_back(p); D.push_back({next++, now, type, 0, reason, magic, p.ticket, s, comment, price, vol, 0, 0, -3.5 * vol, sl}); pending.push_back(D.back().ticket); if(sl <= 0) opened_without_stop++; return D.back().ticket; }
   ulong close(size_t i, double price, int reason, long magic, const string &comment)
     { Pos p = P[i]; Sym &x = S[p.sym]; double g = (price - p.open) * (p.type == 0 ? 1 : -1) * p.vol * x.contract * conv(x, p.sym); P.erase(P.begin() + i);
       D.push_back({next++, now, 1 - p.type, 1, reason, magic, p.ticket, p.sym, comment, price, p.vol, g, p.swap, -3.5 * p.vol, p.sl}); pending.push_back(D.back().ticket); return D.back().ticket; }
   int at(ulong t) { for(size_t i = 0; i < P.size(); i++) if(P[i].ticket == t) return (int)i; return -1; }
  };
extern Server X;

// ---------------------------------------------------------------- MQL5 functions the agent calls
template <class T> auto cv(const T &v) { if constexpr(std::is_base_of_v<std::string, T>) return v.c_str(); else if constexpr(std::is_array_v<T>) return (const char *)v; else if constexpr(std::is_enum_v<T>) return (int)v; else return v; }
inline string StringFormat(const char *f) { return f; }
template <class... A> string StringFormat(const char *f, const A &...a) { char b[2000]; snprintf(b, sizeof b, f, cv(a)...); return b; }
inline std::string one(const std::string &s) { return s; } inline std::string one(const char *s) { return s; } template <class T, class = std::enable_if_t<std::is_arithmetic_v<T>>> std::string one(T v) { return std::to_string(v); }
extern FILE *LOGF; string TimeToString(datetime t, int f = 3);
template <class... A> void Print(const A &...a) { std::string s; ((s += one(a)), ...); fprintf(LOGF, "%s %s\n", TimeToString(X.now, 7).c_str(), s.c_str()); }
template <class... A> void Alert(const A &...a) { std::string s; ((s += one(a)), ...); X.popup.push_back(s); fprintf(LOGF, "POPUP %s\n", s.c_str()); }
template <class T> int ArraySize(const Arr<T> &a) { return (int)a.size(); } template <class T, size_t N> int ArraySize(const T (&)[N]) { return (int)N; }
template <class T> int ArrayResize(Arr<T> &a, int n) { a.resize(n); return n; } template <class T> bool ArrayRemove(Arr<T> &a, int s, int n) { a.erase(a.begin() + s, a.begin() + s + n); return true; }
inline void ArraySetAsSeries(Arr<MqlRates> &, bool) {} template <class T> void ZeroMemory(T &x) { x = T(); }
inline int PeriodSeconds(ENUM_TIMEFRAMES t) { return t * 60; }
inline double MathMax(double a, double b) { return std::max(a, b); } inline double MathMin(double a, double b) { return std::min(a, b); } inline double MathAbs(double a) { return std::fabs(a); } inline double MathSqrt(double a) { return std::sqrt(a); } inline double MathFloor(double a) { return std::floor(a); }
inline double NormalizeDouble(double v, int d) { static const bool exact = getenv("FXA_NO_ROUNDING"); if(exact && d > 2) return v; double m = std::pow(10, d); return std::round(v * m) / m; }
inline bool TimeToStruct(datetime t, MqlDateTime &q) { struct tm g; gmtime_r(&t, &g); q = {g.tm_year + 1900, g.tm_mon + 1, g.tm_mday, g.tm_hour, g.tm_min, g.tm_sec, g.tm_wday, g.tm_yday}; return true; }
inline datetime StringToTime(const string &s) { struct tm g = {}; sscanf(s.c_str(), "%d.%d.%d %d:%d", &g.tm_year, &g.tm_mon, &g.tm_mday, &g.tm_hour, &g.tm_min); g.tm_year -= 1900; g.tm_mon -= 1; return timegm(&g); }
inline string TimeToString(datetime t, int f) { MqlDateTime q; TimeToStruct(t, q); char b[40]; std::string r; if(f & 1) { snprintf(b, 40, "%04d.%02d.%02d", q.year, q.mon, q.day); r = b; } if(f & 6) { snprintf(b, 40, f & 4 ? "%s%02d:%02d:%02d" : "%s%02d:%02d", r.empty() ? "" : " ", q.hour, q.min, q.sec); r += b; } return r; }
inline string StringSubstr(const string &s, int a, int n) { return a >= (int)s.size() ? std::string() : s.substr(a, n); }
inline int StringReplace(string &s, const char *a, const char *b) { size_t p = 0; while((p = s.find(a, p)) != std::string::npos) { s.replace(p, strlen(a), b); p += strlen(b); } return 1; }
inline int StringFind(const string &s, const char *a) { size_t p = s.find(a); return p == std::string::npos ? -1 : (int)p; }
inline int StringGetCharacter(const string &s, int i) { return i < (int)s.size() ? s[i] : 0; }
inline int StringSplit(const string &s, char c, Arr<string> &o) { o.clear(); if(s.empty()) return 0; size_t a = 0; while(true) { size_t b = s.find(c, a); o.push_back(s.substr(a, b == std::string::npos ? b : b - a)); if(b == std::string::npos) break; a = b + 1; } return (int)o.size(); }
inline long StringToInteger(const string &s) { return atol(s.c_str()); } inline double StringToDouble(const string &s) { return atof(s.c_str()); }
inline string DoubleToString(double v, int d) { char b[60]; snprintf(b, 60, "%.*f", d, v); return b; } inline string IntegerToString(long v) { return std::to_string(v); } template <class E> string EnumToString(E e) { return std::to_string((int)e); }
inline datetime TimeCurrent() { return X.now; } inline datetime TimeLocal() { return X.utc; } inline datetime TimeGMT() { return X.utc; } inline datetime TimeTradeServer() { return X.now; } inline void Sleep(int) { X.sleeps++; }
inline bool MQLInfoInteger(int w) { return w == MQL_TRADE_ALLOWED; } inline long TerminalInfoInteger(int w) { return w == TERMINAL_CONNECTED ? X.connected : w == TERMINAL_TRADE_ALLOWED ? X.algo : 1; }
inline long AccountInfoInteger(int w) { return w == ACCOUNT_LOGIN ? X.login : w == ACCOUNT_TRADE_MODE ? X.mode : 1; } inline string AccountInfoString(int w) { return w == ACCOUNT_CURRENCY ? X.currency : string("Test-Server"); }
inline double AccountInfoDouble(int w) { return w == ACCOUNT_BALANCE ? X.balance() : w == ACCOUNT_EQUITY ? X.equity() : X.equity(); }
inline bool SymbolSelect(const string &, bool) { return true; }
inline double SymbolInfoDouble(const string &s, int w) { Sym &x = X.S[s]; return w == SYMBOL_ASK ? x.ask : w == SYMBOL_BID ? x.bid : w == SYMBOL_POINT ? std::pow(10, -x.digits) : w == SYMBOL_TRADE_CONTRACT_SIZE ? x.contract : 0.01; }
inline long SymbolInfoInteger(const string &s, int w) { return w == SYMBOL_DIGITS ? X.S[s].digits : w == SYMBOL_FILLING_MODE ? 1 : 0; }
inline string SymbolInfoString(const string &s, int w) { return s.substr(w == SYMBOL_CURRENCY_BASE ? 0 : 3, 3); }
inline bool SymbolInfoTick(const string &s, MqlTick &t) { Sym &x = X.S[s]; t = {x.time, x.bid, x.ask}; return x.time > 0; }
// A bar that is still forming is served with its true open and with NaN for everything not known yet, so a peek into the future would show.
inline int serve(const std::vector<MqlRates> &v, size_t a, size_t n, int tf, Arr<MqlRates> &r) { r.assign(v.begin() + a, v.begin() + n); if(!r.empty() && r.back().time + tf * 60 > X.now) { r.back().high = r.back().low = r.back().close = NAN; } return (int)r.size(); }
inline size_t started(const std::vector<MqlRates> &v, datetime t) { return std::upper_bound(v.begin(), v.end(), t, [](datetime x, const MqlRates &b) { return x < b.time; }) - v.begin(); }
inline int CopyRates(const string &s, ENUM_TIMEFRAMES tf, int, int count, Arr<MqlRates> &r) { const auto &v = X.S[s].bars[tf]; size_t n = started(v, X.now), a = n > (size_t)count ? n - count : 0; return serve(v, a, n, tf, r); }
inline int CopyRates(const string &s, ENUM_TIMEFRAMES tf, datetime a, datetime b, Arr<MqlRates> &r) { const auto &v = X.S[s].bars[tf]; size_t n = started(v, std::min(b, X.now)), k = started(v, a - 1); return serve(v, std::min(k, n), n, tf, r); }
inline bool HistorySelect(datetime a, datetime b) { X.sel.clear(); for(size_t i = 0; i < X.D.size(); i++) if(X.D[i].time >= a && X.D[i].time <= b) X.sel.push_back(i); return true; }
inline bool HistorySelectByPosition(ulong p) { X.sel.clear(); for(size_t i = 0; i < X.D.size(); i++) if(X.D[i].pid == p) X.sel.push_back(i); return !X.sel.empty(); }
inline bool HistoryDealSelect(ulong t) { X.sel.clear(); for(size_t i = 0; i < X.D.size(); i++) if(X.D[i].ticket == t) X.sel.push_back(i); return !X.sel.empty(); }
inline int HistoryDealsTotal() { return (int)X.sel.size(); } inline ulong HistoryDealGetTicket(int i) { return i < (int)X.sel.size() ? X.D[X.sel[i]].ticket : 0; }
inline const Deal *deal(ulong t) { for(size_t i : X.sel) if(X.D[i].ticket == t) return &X.D[i]; return nullptr; }                  // outside the selected list MT5 returns nothing
inline long HistoryDealGetInteger(ulong t, int w) { auto d = deal(t); if(!d) return 0; return w == DEAL_MAGIC ? d->magic : w == DEAL_ENTRY ? d->entry : w == DEAL_TYPE ? d->type : w == DEAL_TIME ? d->time : w == DEAL_REASON ? d->reason : w == DEAL_POSITION_ID ? (long)d->pid : 0; }
inline double HistoryDealGetDouble(ulong t, int w) { auto d = deal(t); if(!d) return 0; return w == DEAL_PROFIT ? d->profit : w == DEAL_SWAP ? d->swap : w == DEAL_COMMISSION ? d->comm : w == DEAL_PRICE ? d->price : w == DEAL_VOLUME ? d->vol : w == DEAL_SL ? d->sl : 0; }
inline string HistoryDealGetString(ulong t, int w) { auto d = deal(t); if(!d) return ""; return w == DEAL_SYMBOL ? d->sym : d->comment; }
inline int PositionsTotal() { return (int)X.P.size(); } inline ulong PositionGetTicket(int i) { if(i >= (int)X.P.size()) return 0; X.cur = X.P[i]; return X.cur.ticket; } inline bool PositionSelectByTicket(ulong t) { int i = X.at(t); if(i < 0) return false; X.cur = X.P[i]; return true; }
inline long PositionGetInteger(int w) { return w == POSITION_MAGIC ? X.cur.magic : w == POSITION_TYPE ? X.cur.type : X.cur.time; } inline string PositionGetString(int w) { return w == POSITION_SYMBOL ? X.cur.sym : X.cur.comment; }
inline double PositionGetDouble(int w) { return w == POSITION_VOLUME ? X.cur.vol : w == POSITION_SL ? X.cur.sl : w == POSITION_TP ? X.cur.tp : w == POSITION_PRICE_OPEN ? X.cur.open : w == POSITION_SWAP ? X.cur.swap : X.gain(X.cur); }
inline int OrdersTotal() { return (int)X.O.size(); } inline ulong OrderGetTicket(int i) { X.ocur = X.O[i]; return X.ocur.ticket; } inline long OrderGetInteger(int w) { return w == ORDER_MAGIC ? X.ocur.magic : X.ocur.type; } inline string OrderGetString(int) { return X.ocur.sym; }
inline bool OrderCalcProfit(int type, const string &s, double lots, double a, double b, double &p) { Sym &x = X.S[s]; if(x.bid <= 0) return false; p = (b - a) * (type == 0 ? 1 : -1) * lots * x.contract * X.conv(x, s); return true; }
inline bool OrderCalcMargin(int, const string &s, double lots, double price, double &m) { m = lots * 1e5 * (s.substr(0, 3) == "USD" ? 1 : price) / 30; return true; }
inline bool OrderCheck(const MqlTradeRequest &, MqlTradeCheckResult &c) { c.retcode = 0; return true; }
inline bool OrderSend(const MqlTradeRequest &q, MqlTradeResult &r)
  {
   X.sends++; if(!X.connected) { X.sends_offline++; r.retcode = TRADE_RETCODE_CONNECTION; return false; }
   uint f = 0; if(!X.faults.empty()) { f = X.faults.front(); X.faults.erase(X.faults.begin()); }
   if(f > 100) { r.retcode = f; r.comment = "pretend refusal"; return false; }
   if(f == 2) { r.retcode = TRADE_RETCODE_TIMEOUT; return false; }
   Sym &x = X.S[q.symbol];
   if(q.action == TRADE_ACTION_SLTP) { int i = X.at(q.position); if(i < 0) { r.retcode = TRADE_RETCODE_REJECT; return false; } Pos &p = X.P[i]; if(p.sl > 0 && (q.sl <= 0 || (q.sl - p.sl) * (p.type == 0 ? 1 : -1) < -1e-9)) X.stop_moved_away++; p.sl = q.sl; r.retcode = TRADE_RETCODE_DONE; return true; }
   const double price = q.type == 0 ? x.ask : x.bid; r.price = price; r.volume = q.volume;
   if(q.position) { int i = X.at(q.position); if(i < 0) { r.retcode = TRADE_RETCODE_REJECT; return false; } r.deal = X.close(i, price, DEAL_REASON_EXPERT, q.magic, q.comment); }
   else r.deal = X.open(q.symbol, q.type, q.volume, price, q.sl, q.magic, q.comment, DEAL_REASON_EXPERT);
   if(f == 3) throw Crash();
   r.retcode = f == 1 ? TRADE_RETCODE_TIMEOUT : TRADE_RETCODE_DONE; return f != 1;
  }
extern std::string DIR; inline std::string path(const string &f) { std::string p = DIR + "/" + f; std::replace(p.begin(), p.end(), '\\', '/'); return p; }
extern std::map<int, FILE *> FH; extern int FN;
inline bool FileIsExist(const string &f) { return std::filesystem::exists(path(f)); } inline bool FileDelete(const string &f) { return std::filesystem::remove(path(f)); }
inline int FileOpen(const string &f, int w) { FILE *h = (w & FILE_WRITE) ? ((w & FILE_READ) ? fopen(path(f).c_str(), std::filesystem::exists(path(f)) ? "r+" : "w+") : fopen(path(f).c_str(), "w")) : fopen(path(f).c_str(), "r"); if(!h) return INVALID_HANDLE; FH[++FN] = h; return FN; }
inline void FileClose(int h) { fclose(FH[h]); FH.erase(h); } inline void FileFlush(int h) { fflush(FH[h]); } inline void FileSeek(int h, long o, int w) { fseek(FH[h], o, w); } inline uint FileWriteString(int h, const string &s) { return (uint)fwrite(s.data(), 1, s.size(), FH[h]); }
inline bool FileIsEnding(int h) { int c = fgetc(FH[h]); if(c == EOF) return true; ungetc(c, FH[h]); return false; } inline string FileReadString(int h) { char b[4000]; if(!fgets(b, sizeof b, FH[h])) return ""; b[strcspn(b, "\r\n")] = 0; return b; }
inline bool FileMove(const string &a, int, const string &b, int) { std::error_code e; std::filesystem::rename(path(a), path(b), e); return !e; }
inline int GetLastError() { return 0; } inline void ResetLastError() {} inline bool SendNotification(const string &s) { X.phone.push_back(s); return true; }
inline void EventSetTimer(int) {} inline void EventKillTimer() {} extern bool REMOVED; inline void ExpertRemove() { REMOVED = true; } inline void Comment(const string &) {}
inline bool ObjectCreate(int, const char *, int, int, int, int) { return true; } inline bool ObjectSetInteger(int, const char *, int, long) { return true; } inline bool ObjectSetString(int, const char *, int, const string &) { return true; } inline bool ObjectDelete(int, const char *) { return true; }
template <class T> T *GetPointer(T &x) { return &x; }

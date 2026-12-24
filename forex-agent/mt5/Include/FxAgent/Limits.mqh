//+------------------------------------------------------------------+
//| Limits.mqh  Hard limits. They are compiled in on purpose: an      |
//| input can make the agent more careful, never less careful.        |
//+------------------------------------------------------------------+
#ifndef FXA_LIMITS
#define FXA_LIMITS
#define FXA_VERSION            "1.0.0"
#define FXA_MAGIC              26122301
#define FXA_START_CAPITAL      1000.0   // USD
#define FXA_MAX_RISK_PCT       0.50     // % of equity one trade may lose, commission included
#define FXA_MAX_OPEN           2        // open trades
#define FXA_MAX_LEVERAGE       3.0      // total position value / equity
#define FXA_DAILY_LOSS_PCT     2.00     // % of the equity at the start of the server day
#define FXA_TOTAL_STOP_EQUITY  820.0    // close everything here, so that slippage does not reach 800
#define FXA_COMMISSION_SIDE    3.50     // USD per lot per side assumed before the broker has reported one
#define FXA_MAX_SPREAD_SHARE   0.10     // skip if spread > 10% of the stop distance
#define FXA_DIR                "FxAgent\\"
#endif

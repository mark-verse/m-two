"""Root cause after the locked exam (PROTOCOL 9.9). Reads only saved trades. Runs no strategy and tries no setting.

  python -m fxlab.exam_causes       # writes reports/exam_causes.json
"""
import json
import numpy as np, pandas as pd
from . import risk
from .market import ROOT, pip

R = ROOT / "reports"


def pips(t):
    """Average pips a trade: price move before slippage and commission (the spread is already inside), costs, net."""
    pp = np.array([pip(s) for s in t.symbol]); usd = t.lots * 1e5 * pp * np.where(t.symbol.str[:3] == "USD", 1 / t.px_out, 1)
    return dict(trades=len(t), move_after_spread_pips=round(float(((t.gross + t.slip_usd) / usd).mean()), 2), commission_and_slippage_pips=round(float(((t.commission + t.slip_usd) / usd).mean()), 2), net_pips=round(float((t.net / usd).mean()), 2), average_R=round(float(t.R.mean()), 4), t=round(risk.t_stat(t.R), 2), profit_factor=round(risk.pf(t.net), 3), net_usd=round(float(t.net.sum()), 2))


if __name__ == "__main__":
    L = lambda f: pd.read_csv(R / f, parse_dates=["open_utc", "date"]); f = "exam_trades.csv" if (R / "exam_trades.csv").exists() else "exam_trades_uncorrected.csv"; x, big, dev = L(f), L("exam_trades_100k.csv"), L("round1_trades_B.csv")
    out = {"file": f, "exam_1000": pips(x), "exam_100k": pips(big), "development_1000": pips(dev), "exam_100k_by_pair": {s: pips(g) for s, g in big.groupby("symbol")}, "exam_1000_by_pair": {s: pips(g) for s, g in x.groupby("symbol")},
           "exam_100k_by_year": {int(y): pips(g) for y, g in big.groupby(big.date.dt.year)}, "exam_1000_by_year": {int(y): pips(g) for y, g in x.groupby(x.date.dt.year)}, "exam_1000_without_USDJPY": pips(x[x.symbol != "USDJPY"]), "exam_100k_without_USDJPY": pips(big[big.symbol != "USDJPY"])}
    k = set(zip(x.symbol, x.open_utc)); m = np.array([q in k for q in zip(big.symbol, big.open_utc)]); out["exam_100k_trades_also_on_1000"] = pips(big[m]); out["exam_100k_trades_not_on_1000"] = pips(big[~m])
    (R / "exam_causes.json").write_text(json.dumps(out, indent=1)); print(pd.DataFrame({k: v for k, v in out.items() if isinstance(v, dict) and "trades" in v}).T.to_string())
    for k in ("exam_1000_by_pair", "exam_100k_by_pair", "exam_1000_by_year", "exam_100k_by_year"): print("\n" + k); print(pd.DataFrame(out[k]).T.to_string())

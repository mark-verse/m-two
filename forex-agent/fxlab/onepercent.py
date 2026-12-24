"""What would the winner have to risk to average 1% a day? Uses only its real development trades (reports/round1_trades_B.csv).

  python -m fxlab.onepercent     # writes reports/onepercent.json. Information only: it changes no setting and never touches the locked result.
The order of the real trades is shuffled 20,000 times (allowed by the brief). No price and no trade is invented.
"""
import json
import numpy as np, pandas as pd
from .market import ROOT

t = pd.read_csv(ROOT / "reports" / "round1_trades_B.csv"); days = len(pd.read_csv(ROOT / "reports" / "round1_equity_B.csv")); R = t.R.to_numpy(); per_day = R.sum() / days; rng = np.random.default_rng(20261223)
out = {"trades": len(R), "trading_days": days, "trades_per_day": round(len(R) / days, 4), "average_R": round(float(R.mean()), 4), "R_per_day": round(float(per_day), 5), "risk_needed_for_1pct_a_day_pct": round(float(1 / per_day), 1), "trades_per_day_needed_at_0.5pct_risk": round(float(1 / 0.5 / R.mean()), 1), "by_risk": {}}
P = np.stack([rng.permutation(R) for _ in range(20000)])
for risk in (0.5, 1, 2, 5, 10, 25, 1 / per_day):
    f = np.maximum(1 + risk / 100 * P, 1e-12); eq = np.cumprod(f, 1); lost = eq <= 0.8; hit = lost.any(1); at = np.where(hit, lost.argmax(1), len(R)); dbl = eq >= 2; d_at = np.where(dbl.any(1), dbl.argmax(1), len(R)); end = np.where(hit, 0.8, eq[:, -1])
    out["by_risk"][f"{risk:.1f}%"] = dict(lost_200_first=round(float((hit & (at < d_at)).mean()), 4), doubled_first=round(float((dbl.any(1) & (d_at < at)).mean()), 4), average_day_if_never_stopped_pct=round(float(100 * (np.prod(f[0]) ** (1 / days) - 1)), 4))
r = np.arange(0.25, 100, 0.25)
def best(R, days): g = np.array([100 * (np.prod(np.maximum(1 + x / 100 * R, 1e-12)) ** (1 / days) - 1) for x in r]); return dict(best_average_day_pct=round(float(g.max()), 4), at_risk_pct=float(r[g.argmax()]), average_R=round(float(R.mean()), 4), trades=len(R))
A = pd.read_csv(ROOT / "audit" / "trades_B_joined_normal_A.csv"); out["best_possible_any_risk"] = {"trades of the $1,000 account": best(R, days), "same without its 5 best trades": best(np.sort(R)[:-5], days), "trades of the $100,000 account (auditor's file)": best((A.net_usd / A.planned_risk).to_numpy(), days)}
(ROOT / "reports" / "onepercent.json").write_text(json.dumps(out, indent=1)); print(json.dumps(out, indent=1))

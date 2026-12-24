"""Why did each strategy win or lose? Splits every setting's result into the price move it caught and the costs it paid.

  python -m fxlab.causes 1        # after contest round 1: writes reports/causes_round1.csv
Runs the same settings again on the same development data. It tries nothing new and changes nothing.
"""
import sys
import numpy as np, pandas as pd
from . import contest as C, market as K

if __name__ == "__main__":
    r = int(sys.argv[1]); lab = C.Lab(C.book_for(r), end=K.DEV_END, pairs=K.usable_pairs(), res=60); rows = []
    for k, (n, g) in enumerate(lab.sets):
        for led in "AB":
            q = lab.run(lab.orders[k], led); t = q.t
            if not len(t): rows.append(dict(strategy=n, setting=str(g), ledger=led, trades=0, skipped_too_big=q.too_big())); continue
            per = t.lots * 1e5 * np.array([K.pip(s) for s in t.symbol]) * np.where(t.symbol.str[:3] == "USD", 1 / t.px_out, 1); cost = t.commission + t.slip_usd; spread = np.array([lab.m.px[p, 4, i] - lab.m.px[p, 0, i] for p, i in zip(t.pair, t.i_in)]) / np.array([K.pip(s) for s in t.symbol])
            rows.append(dict(strategy=n, setting=str(g), ledger=led, trades=len(t), win_share=(t.net > 0).mean(), move_caught_pips=(t.gross + t.slip_usd).div(per).mean(), spread_paid_pips=spread.mean(), commission_slippage_pips=cost.div(per).mean(), swap_pips=t.swap.div(per).mean(), net_pips=t.net.div(per).mean(), net_usd=t.net.sum(), stopped_share=(t.reason == 1).mean(), skipped_too_big=q.too_big()))
    d = pd.DataFrame(rows); d.to_csv(C.REP / f"causes_round{r}.csv", index=False); a = d[(d.ledger == "A") & (d.trades > 0)]
    a = a.assign(move_before_all_costs=a.move_caught_pips + a.spread_paid_pips); w = lambda c: (lambda x: np.average(x[c], weights=x.trades))
    print("ledger A, all settings of a strategy, average per trade in pips, weighted by trades"); print(a.groupby("strategy")[["trades", "win_share", "move_before_all_costs", "spread_paid_pips", "commission_slippage_pips", "swap_pips", "net_pips", "stopped_share"]].apply(lambda x: pd.Series({"trades": x.trades.sum(), **{c: np.average(x[c], weights=x.trades) for c in x.columns if c != "trades"}})).round(3).to_string())

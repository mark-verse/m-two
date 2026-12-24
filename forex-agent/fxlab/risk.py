"""Risk numbers made only from REAL closed trades: their order is shuffled or redrawn, nothing is invented."""
import numpy as np
from numba import njit

SEED = 20261223


@njit(cache=True)
def _paths(pct, n_paths, length, stop, goal, replace, seed):
    np.random.seed(seed); dd = np.zeros(n_paths); a = 0; b = 0; n = len(pct); idx = np.arange(n)
    for p in range(n_paths):
        eq = 1.0; peak = 1.0; worst = 0.0
        if not replace: np.random.shuffle(idx)
        for k in range(length):
            eq *= 1 + (pct[np.random.randint(0, n)] if replace else pct[idx[k]])
            if eq > peak: peak = eq
            if 1 - eq / peak > worst: worst = 1 - eq / peak
            if replace and eq <= stop: a += 1; break
            if replace and eq >= goal: b += 1; break
        dd[p] = worst
    return dd, a / n_paths, b / n_paths


def shuffled_drawdowns(pct, n=10000):
    """Worst drawdown of the same trades in 10,000 other orders. pct = net result / equity before the trade."""
    dd, *_ = _paths(np.asarray(pct, float), n, len(pct), 0.0, 1e9, False, SEED); return {q: float(np.quantile(dd, q)) for q in (0.5, 0.95, 0.99)}


def lose20_before_double(pct, n=10000, max_trades=100000):
    """Chance that equity touches -20% before it doubles, drawing from the real trades with replacement."""
    _, a, b = _paths(np.asarray(pct, float), n, max_trades, 0.8, 2.0, True, SEED); return {"lose_20pct_first": a, "double_first": b, "neither": 1 - a - b}


def t_stat(r): r = np.asarray(r, float); return float(r.mean() / r.std(ddof=1) * len(r) ** .5) if len(r) > 2 and r.std() > 0 else float("nan")


def pf(x): x = np.asarray(x, float); l = -x[x < 0].sum(); return float(x[x > 0].sum() / l) if l > 0 else float("nan")

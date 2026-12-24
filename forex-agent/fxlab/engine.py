"""Account simulator on recorded bid/ask candles (one minute, or one hour). It follows judge/PROTOCOL.md sections 3, 4 and 5
and judge/AMENDMENT_1.md section 3 line by line.

Work inside each minute (3.9): (1) 00:00 server: swap, then day-start equity; (2) exits due; (3) stop updates;
(4) entries; (5) stops hit; (6) value the account at the closing bid/ask, then check the limits.
A minute without a recorded candle is NaN: nothing fills in it, open trades keep their last real price.
"""
import numpy as np, pandas as pd
from numba import njit

BO, BH, BL, BC, AO, AH, AL, AC = range(8)
# order columns: pair, first minute it may fill, direction, stop distance, exit minute, trail set (-1 none),
# rearm = grid minute at which the last bar that re-allowed this side had closed (R only, else NEVER), setting number, recorded spread
O_PAIR, O_I0, O_DIR, O_SLD, O_IEXIT, O_TRAIL, O_REARM, O_SET, O_SPREAD = range(9)
NCOL = 9; NEVER = 10 ** 9
REASONS = {1: "stop", 2: "exit rule", 3: "trail already passed", 4: "daily loss limit", 5: "total stop", 6: "daily target", 7: "end of data"}
TRADE_COLS = ["pair", "dir", "i_in", "i_out", "px_in", "px_out", "lots", "sl0", "gross", "commission", "swap", "net", "risk_usd",
              "reason", "setting", "slip_usd", "eq_before", "sl_last"]
SKIPS = ["too_big", "blocked", "open_limit", "room", "leverage_cut_to_zero", "rearm", "spread"]


@njit(cache=True)
def run(px, conv, day, nights, reset, swap, orders, trail_ev, trail_lo, trail_hi, pip, side,
        slip_mkt, slip_stop, quiet_mult, hourly, exit_worse, comm, bal0, risk_pct, total_stop, daily_loss, target_mode, i_start, i_end):
    """px[pair, 8, minute]; conv[pair, minute] USD per unit of quote currency; nights[day] = nights charged when that
    day begins; reset[day] = 1 starts a fresh drawdown count there; swap[pair, 0 long / 1 short, day] USD per lot per night; trail_ev[pair, minute] = H4 bar number whose close is acted on at this minute, or -1;
    trail_lo/hi[set, pair, bar]. total_stop = 0 switches the $820 rules off (ledger A).
    hourly = 1: a candle on minute :00 holds a whole hour (AMENDMENT_1): quiet window 22:00 to 02:00, limits and drawdown use the worst price inside the hour.
    exit_worse = pips taken off every exit after the tick re-check (AMENDMENT_1, 6.4).
    Every server day has 1440 grid minutes."""
    P = px.shape[0]; CON = 100000.0
    tr = np.zeros((orders.shape[0] + 4, 18)); nt = 0
    D = int(day[i_end - 1]) + 1
    eq_day = np.full(D, np.nan); dd_usd = np.full(D, np.nan); dd_pct = np.full(D, np.nan); worst_day = np.full(D, np.nan)
    skips = np.zeros(7, np.int64)
    on = np.zeros(P, np.bool_); o_dir = np.zeros(P); o_px = np.zeros(P); o_sl = np.zeros(P); o_sl0 = np.zeros(P); o_lots = np.zeros(P)
    o_i = np.zeros(P, np.int64); o_ix = np.zeros(P, np.int64); o_tr = np.zeros(P, np.int64); o_sw = np.zeros(P); o_risk = np.zeros(P)
    o_set = np.zeros(P); o_slip = np.zeros(P); o_eq = np.zeros(P); kill = np.zeros(P, np.int64)
    last_fill = np.full((P, 2), -1, np.int64)
    lb = np.full(P, np.nan); la = np.full(P, np.nan); lc = np.full(P, np.nan)
    bal = bal0; k = 0; cur = -1; day_eq = bal0; blocked = False; lossday = False; dead = -1; peak = bal0; mdu = 0.0; mdp = 0.0; eq = bal0
    n_ord = orders.shape[0]
    while k < n_ord and orders[k, O_I0] < i_start: k += 1

    for i in range(i_start, i_end):
        for p in range(P):
            if not np.isnan(conv[p, i]): lc[p] = conv[p, i]
            if not np.isnan(px[p, BC, i]): lb[p] = px[p, BO, i]; la[p] = px[p, AO, i]          # the last real quote is this candle's opening quote
        # (1) new server day: swap, then day-start equity
        if day[i] != cur:
            cur = int(day[i])
            for p in range(P):
                if on[p]: o_sw[p] += swap[p, 0 if o_dir[p] > 0 else 1, cur] * o_lots[p] * nights[cur]
            eq = bal
            for p in range(P):
                if on[p]: eq += ((lb[p] if o_dir[p] > 0 else la[p]) - o_px[p]) * o_dir[p] * o_lots[p] * CON * lc[p] + o_sw[p] - 2 * comm * o_lots[p]
            day_eq = eq; blocked = False; lossday = False; worst_day[cur] = eq
            if reset[cur]: peak = eq; mdu = 0.0; mdp = 0.0
        sm = i % 1440; quiet = (sm >= 1320 or sm < 120) if hourly else (sm >= 1350 or sm < 90)
        ss = slip_stop * (quiet_mult if quiet else 1.0) + exit_worse; sx = slip_mkt + exit_worse
        # (2) exits due and (3) stop updates
        for p in range(P):
            if not on[p] or np.isnan(px[p, BC, i]): continue
            d = o_dir[p]; op = px[p, BO, i] if d > 0 else px[p, AO, i]; why = 0
            if kill[p] > 0: why = kill[p]
            elif i >= o_ix[p]: why = 2
            elif o_tr[p] >= 0 and trail_ev[p, i] >= 0:
                j = trail_ev[p, i]
                if d > 0:
                    v = trail_lo[o_tr[p], p, j]
                    if v > o_sl[p]:
                        o_sl[p] = v
                        if op <= v: why = 3
                else:
                    v = trail_hi[o_tr[p], p, j] + px[p, AO, i] - px[p, BO, i]
                    if v < o_sl[p]:
                        o_sl[p] = v
                        if op >= v: why = 3
            if why:
                out = op - d * sx * pip[p]; v = o_lots[p] * CON * lc[p]; g = (out - o_px[p]) * d * v; c = 2 * comm * o_lots[p]
                net = g - c + o_sw[p]; bal += net
                tr[nt] = np.array([p, d, o_i[p], i, o_px[p], out, o_lots[p], o_sl0[p], g, c, o_sw[p], net, o_risk[p], why, o_set[p],
                                   o_slip[p] + sx * pip[p] * v, o_eq[p], o_sl[p]]); nt += 1
                on[p] = False; kill[p] = 0
        # (4) entries. orders are sorted by minute, then spread/stop, then pair name
        while k < n_ord and orders[k, O_I0] <= i:
            r = k; k += 1
            p = int(orders[r, O_PAIR]); d = orders[r, O_DIR]; dist = orders[r, O_SLD]
            if np.isnan(px[p, BC, i]): continue
            if dead >= 0 or blocked: skips[1] += 1; continue
            if orders[r, O_SPREAD] > 0.10 * dist: skips[6] += 1; continue
            if orders[r, O_REARM] < NEVER and last_fill[p, 0 if d > 0 else 1] >= orders[r, O_REARM]: skips[5] += 1; continue
            n_on = 0; clash = on[p]; notional = 0.0; stopped = bal; e = bal
            for q in range(P):
                if on[q]:
                    n_on += 1; v = o_lots[q] * CON * lc[q]
                    clash = clash or side[q] * o_dir[q] == side[p] * d
                    notional += v * (lb[q] + la[q]) / 2
                    stopped += (o_sl[q] - o_px[q]) * o_dir[q] * v - 2 * comm * o_lots[q] + o_sw[q]
                    e += ((lb[q] if o_dir[q] > 0 else la[q]) - o_px[q]) * o_dir[q] * v - 2 * comm * o_lots[q] + o_sw[q]
            if clash or n_on >= 2: skips[2] += 1; continue
            fill = (px[p, AO, i] if d > 0 else px[p, BO, i]) + d * slip_mkt * pip[p]
            per_lot = dist * CON * lc[p] + 2 * comm
            lots = np.floor(e * risk_pct / per_lot * 100 + 1e-9) / 100
            if lots < 0.01: skips[0] += 1; continue
            room = 3.0 * e - notional
            lots = min(lots, np.floor(room / (CON * lc[p] * (lb[p] + la[p]) / 2) * 100 + 1e-9) / 100)
            if lots < 0.01: skips[4] += 1; continue
            after = stopped - lots * per_lot
            if after < 0.98 * day_eq - 1e-9 or after < total_stop: skips[3] += 1; continue
            on[p] = True; o_dir[p] = d; o_px[p] = fill; o_sl[p] = fill - d * dist; o_sl0[p] = o_sl[p]; o_lots[p] = lots; o_i[p] = i
            o_ix[p] = int(orders[r, O_IEXIT]); o_tr[p] = int(orders[r, O_TRAIL]); o_sw[p] = 0.0; o_risk[p] = lots * per_lot
            o_set[p] = orders[r, O_SET]; o_slip[p] = slip_mkt * pip[p] * lots * CON * lc[p]; o_eq[p] = e; kill[p] = 0
            if orders[r, O_REARM] < NEVER: last_fill[p, 0 if d > 0 else 1] = i
        # (5) stops hit, entry minute included
        for p in range(P):
            if not on[p] or np.isnan(px[p, BC, i]): continue
            d = o_dir[p]; hit = px[p, BL, i] <= o_sl[p] if d > 0 else px[p, AH, i] >= o_sl[p]
            if hit:
                out = (min(o_sl[p], px[p, BO, i]) if d > 0 else max(o_sl[p], px[p, AO, i])) - d * ss * pip[p]
                v = o_lots[p] * CON * lc[p]; g = (out - o_px[p]) * d * v; c = 2 * comm * o_lots[p]; net = g - c + o_sw[p]; bal += net
                tr[nt] = np.array([p, d, o_i[p], i, o_px[p], out, o_lots[p], o_sl0[p], g, c, o_sw[p], net, o_risk[p], 1, o_set[p],
                                   o_slip[p] + ss * pip[p] * v, o_eq[p], o_sl[p]]); nt += 1
                on[p] = False; kill[p] = 0
        # (6) value the account at the close, then the limits
        eq = bal; low = bal
        if hourly:                                             # every open trade at this hour's low bid or high ask
            for p in range(P):
                if on[p]:
                    a = lb[p] if np.isnan(px[p, BC, i]) else px[p, BL, i]; b = la[p] if np.isnan(px[p, BC, i]) else px[p, AH, i]
                    low += ((a if o_dir[p] > 0 else b) - o_px[p]) * o_dir[p] * o_lots[p] * CON * lc[p] + o_sw[p] - 2 * comm * o_lots[p]
        for p in range(P):
            if not np.isnan(px[p, BC, i]): lb[p] = px[p, BC, i]; la[p] = px[p, AC, i]
            if on[p]: eq += ((lb[p] if o_dir[p] > 0 else la[p]) - o_px[p]) * o_dir[p] * o_lots[p] * CON * lc[p] + o_sw[p] - 2 * comm * o_lots[p]
        if not hourly: low = eq; peak = max(peak, eq)
        if peak - low > mdu: mdu = peak - low
        if 1 - low / peak > mdp: mdp = 1 - low / peak
        if eq > peak: peak = eq
        if low < worst_day[cur]: worst_day[cur] = low
        eq_day[cur] = eq; dd_usd[cur] = mdu; dd_pct[cur] = mdp
        why = 0
        if total_stop > 0 and low <= total_stop and dead < 0: why = 5; dead = cur
        elif daily_loss and low <= 0.98 * day_eq and not lossday: why = 4; blocked = True; lossday = True
        elif target_mode > 0 and eq >= 1.01 * day_eq and not blocked:
            blocked = True
            if target_mode == 1: why = 6
        if why:
            for p in range(P):
                if on[p]: kill[p] = why
        if dead >= 0:
            flat = True
            for p in range(P): flat = flat and not on[p]
            if flat: break
    # end of data: close at the last real price
    for p in range(P):
        if on[p]:
            d = o_dir[p]; out = (lb[p] if d > 0 else la[p]) - d * (slip_mkt + exit_worse) * pip[p]; v = o_lots[p] * CON * lc[p]
            g = (out - o_px[p]) * d * v; c = 2 * comm * o_lots[p]; net = g - c + o_sw[p]; bal += net
            tr[nt] = np.array([p, d, o_i[p], i_end - 1, o_px[p], out, o_lots[p], o_sl0[p], g, c, o_sw[p], net, o_risk[p], 7, o_set[p],
                               o_slip[p] + (slip_mkt + exit_worse) * pip[p] * v, o_eq[p], o_sl[p]]); nt += 1; on[p] = False
    if dead < 0: eq_day[cur] = bal
    else:
        for q in range(cur, D):
            eq_day[q] = bal; dd_usd[q] = mdu; dd_pct[q] = mdp
    return tr[:nt], eq_day, dd_usd, dd_pct, worst_day, skips, dead


def table(tr, m):
    """Trades as a readable table, with the server day and the 'bet' each belongs to (7.4)."""
    t = pd.DataFrame(tr, columns=TRADE_COLS); side = np.array([1 if p[3:] == "USD" else -1 for p in m.pairs])
    for c in ("pair", "i_in", "i_out", "reason", "setting"): t[c] = t[c].astype("i8")
    t["day"] = m.day[t.i_in.to_numpy()]; t["usd"] = side[t.pair.to_numpy()] * t.dir; t["R"] = t.net / t.risk_usd
    t["symbol"] = np.array(m.pairs)[t.pair.to_numpy()]; t["open_utc"] = pd.to_datetime(m.t[t.i_in.to_numpy()], unit="s"); t["close_utc"] = pd.to_datetime(m.t[t.i_out.to_numpy()], unit="s")
    t["date"] = m.dates[t.day.to_numpy()]
    return t


def bets(t): return t.groupby(["day", "usd"]).R.sum() if len(t) else pd.Series(dtype=float)

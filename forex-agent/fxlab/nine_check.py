"""Self-check of the nine-rule run, from the trade files, the hourly price files and the policy rates only.
It does not use the simulator (nine.py) or market.py.

  cd forex-agent && python -m fxlab.nine_check        # also writes results/check_output.txt
"""
import io, json, sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA, OUT = ROOT / "data", ROOT.parent / "discuss-topic-team" / "results"
PAIRS = ["AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"]
CUT = pd.Timestamp("2022-06-01"); TOL = 2e-6
COLS = ["bo", "bh", "bl", "bc", "ao", "ah", "al", "ac"]


def server_day(times):
    """New York + 7 hours."""
    ny = pd.DatetimeIndex(times).tz_localize("UTC").tz_convert("America/New_York").tz_localize(None)
    return (ny + pd.Timedelta(hours=7)).normalize()


def load():
    days = pd.bdate_range("2012-01-02", "2022-05-31"); px = {}; ends = {}
    for p in PAIRS:
        d = pd.read_parquet(DATA / "h1" / f"{p}.parquet", columns=["t"] + COLS, filters=[("t", "<", int(CUT.timestamp()))])
        d.index = pd.to_datetime(d.pop("t"), unit="s"); sd = server_day(d.index); d = d[(sd >= days[0]) & (sd <= days[-1])]
        assert d.index.max() < CUT
        px[p] = d; ends[p] = ((d.bc + d.ac) / 2).groupby(server_day(d.index)).last().reindex(days).ffill()
    hours = px[PAIRS[0]].index
    for p in PAIRS[1:]: hours = hours.union(px[p].index)
    lines = []
    with open(DATA / "policy_rates.csv") as f:
        lines.append(next(f))
        for line in f:
            if line[:10] > "2022-05-31": break
            lines.append(line)
    r = pd.read_csv(io.StringIO("".join(lines)), index_col=0, parse_dates=True)
    r = r.reindex(r.index.union(days)).ffill().reindex(days) / 100
    # total interest per lot from the first day up to each day, long and short
    cum = {}
    nights = np.where(days.weekday == 3, 3.0, 1.0); nights[0] = 0
    for p in PAIRS:
        usd = 1e5 * (ends[p].to_numpy() if p[3:] == "USD" else np.ones(len(days))); gap = (r[p[:3]] - r[p[3:]]).to_numpy()
        for d in (1, -1):
            night = np.zeros(len(days)); night[1:] = np.nan_to_num(usd * (d * gap - 0.008) / 360)[:-1]
            cum[p, d] = np.cumsum(night * nights)
    day_no = np.searchsorted(days.values, server_day(hours).values)
    return px, hours, cum, day_no


def check(seat, account, px, hours, cum, day_no):
    t = pd.read_csv(OUT / f"trades_{seat}_{account}.csv", parse_dates=["entry_time", "exit_time"])
    fails = {}; exceptions = {}
    def bad(name, why=1): fails[name] = fails.get(name, 0) + why
    H = len(hours); arr = {p: px[p].reindex(hours).to_numpy().T for p in PAIRS}
    rows = []
    for x in t.itertuples():
        a = arr[x.pair]; pip = 0.01 if x.pair.endswith("JPY") else 0.0001; d = 1 if x.direction == "buy" else -1
        i, j = hours.get_indexer([x.entry_time, x.exit_time])
        if x.entry_time >= CUT or x.exit_time >= CUT: bad("date after 31 May 2022")
        if i < 0 or j < 0 or np.isnan(a[0, i]) or np.isnan(a[0, j]): bad("no candle at trade time"); continue
        if not (np.isfinite(x.stop) and d * (x.entry - x.stop) > 0): bad("trade without a stop on the losing side")
        bid, ask = slice(0, 4), slice(4, 8)
        # entry: a buy pays the ask, a sell gets the bid
        o, h, l, _ = a[ask if d > 0 else bid, i]
        slip = (0.5 if seat == "S4" else 0.2) * pip; raw = x.entry - d * slip
        if raw < l - TOL or raw > h + TOL: bad("entry price outside the hour's range")
        if seat != "S4" and abs(raw - o) > TOL: bad("market entry not at the open")
        # exit: a long sells at the bid, a short buys at the ask
        o, h, l, _ = a[bid if d > 0 else ask, j]
        slip = (0.5 if x.reason in ("stop", "trailing stop", "both entries in one candle") else 0.0 if x.reason == "target" else 0.2) * pip
        raw = x.exit + d * slip
        if raw < l - TOL or raw > h + TOL:
            worse = raw < l if d > 0 else raw > h                   # a price worse for the trader than anything traded
            if worse and x.reason in ("target", "both entries in one candle"): exceptions[x.reason] = exceptions.get(x.reason, 0) + 1
            else: bad("exit price outside the hour's range")
        # the first stop was never passed over without an exit
        first = i if x.entry_order == "market" else i + 1
        side = a[2, first:j] if d > 0 else a[5, first:j]
        with np.errstate(invalid="ignore"):
            if ((side <= x.stop) if d > 0 else (side >= x.stop)).any(): bad("stop passed without an exit")
        rows.append((x.Index, i, j, d))
    # no more than 2 open, one per pair, one each side of the dollar (entries count against trades still open at that moment)
    most = 0
    idx = {r[0]: r for r in rows}
    for n, i, j, d in rows:
        live = [m for m, a_, b_, _ in rows if a_ <= i and (b_ > i or (b_ == i and t.exit_at[m] != "open")) and (a_ < i or m <= n)]
        if n not in live: live.append(n)
        most = max(most, len(live))
        if len(set(t.pair[m] for m in live)) < len(live): bad("two trades in one pair")
        dollar = [(1 if t.pair[m][3:] == "USD" else -1) * idx[m][3] for m in live]
        if len(set(dollar)) < len(dollar): bad("two trades on the same dollar side")
    if most > 2: bad("more than 2 open trades")
    # profit, interest and worst fall rebuilt from prices
    profit = np.zeros(len(t)); enter, leave = {}, {}
    for n, i, j, d in rows:
        x = t.loc[n]; a = arr[x.pair]; conv = 2 / (a[0, j] + a[4, j]) if x.pair[:3] == "USD" else 1.0
        interest = x.lots * (cum[x.pair, d][day_no[j]] - cum[x.pair, d][day_no[i]])
        profit[n] = (x.exit - x.entry) * d * x.lots * 1e5 * conv - 7.0 * x.lots + interest
        if abs(profit[n] - x.profit) > 0.01 + 2e-8 * x.lots * 1e5: bad("profit of a trade does not rebuild")
        enter.setdefault(i, []).append(n); leave.setdefault(j, []).append(n)
    bal = float(account); peak = bal; fall = 0.0; live = {}; last = {}
    for h in range(H):
        here = {p: arr[p][:, h] for p in PAIRS if not np.isnan(arr[p][0, h])}
        for n in enter.get(h, []): live[n] = idx[n]
        for n in leave.get(h, []):
            if t.exit_at[n] != "close": bal += profit[n]; del live[n]
        low = eq = bal
        for n, i, j, d in live.values():
            p = t.pair[n]; lots = t.lots[n]; c = here.get(p)
            quote = c if c is not None else last[p]
            conv = 2 / (quote[0] + quote[4]) if p[:3] == "USD" else 1.0
            acc = lots * (cum[p, d][day_no[h]] - cum[p, d][day_no[i]]) - 7.0 * lots
            worst = (c[2] if d > 0 else c[5]) if c is not None else (quote[3] if d > 0 else quote[7])
            shut = quote[3] if d > 0 else quote[7]
            low += (worst - t.entry[n]) * d * lots * 1e5 * conv + acc
            eq += (shut - t.entry[n]) * d * lots * 1e5 * conv + acc
        fall = max(fall, peak - low); peak = max(peak, eq)
        last.update(here)
    # totals against summary.json
    s = json.loads((OUT / "summary.json").read_text())["rules"][seat][str(account)]
    g = pd.DataFrame({"id": t.id, "profit": profit, "exit": t.exit_time}).groupby("id").agg(profit=("profit", "sum"), exit=("exit", "max"))
    if len(g) != s["trades"]: bad("trade count differs from summary")
    if abs(g.profit.sum() - s["net_profit"]) > max(0.05, 1e-6 * abs(s["net_profit"])): bad("net profit differs from summary")
    if abs(fall - s["worst_fall"]) > max(0.05, 1e-6 * fall): bad("worst fall differs from summary")
    if len(g):
        w, lost = g.profit[g.profit > 0].sum(), -g.profit[g.profit < 0].sum()
        if abs((g.profit > 0).mean() - s["win_rate"]) > 1e-3: bad("win rate differs from summary")
        if lost and abs(w / lost - s["won_per_1_lost"]) > 2e-3: bad("won per $1 lost differs from summary")
        start = pd.Timestamp(s["first_possible_trade"]); months = pd.period_range(start, "2022-05-31", freq="M")
        mo = g.profit.groupby(g["exit"].dt.to_period("M")).sum().reindex(months, fill_value=0.0)
        if abs(mo.mean() / mo.std() * len(mo) ** .5 - s["t_value"]) > 5e-3: bad("t value differs from summary")
        if int((g.profit.groupby(g["exit"].dt.year).sum() > 0).sum()) != s["good_years"]: bad("good years differ from summary")
        if abs(g.profit.sum() / ((pd.Timestamp("2022-05-31") - start).days / 365.25) - s["profit_a_year"]) > max(0.05, 1e-5 * abs(s["profit_a_year"])): bad("profit a year differs")
    return len(t), most, round(fall, 2), round(float(profit.sum()), 2), fails, exceptions


def rebuild_s1(px, cum):
    """The top rule of the table built again from its text, not from its trade file: 0.01 lot on $1,000."""
    import holidays
    jp = holidays.country_holidays("JP", years=range(2011, 2024)); d = px["USDJPY"]; days = pd.bdate_range("2012-01-02", "2022-05-31")
    paydays = set()
    for m in pd.period_range("2012-01", "2022-06", freq="M"):
        for n in (5, 10, 15, 20, 25, 30):
            x = m.start_time + pd.Timedelta(days=min(n, m.days_in_month) - 1)
            while x.weekday() > 4 or x.date() in jp or x.strftime("%m-%d") in ("12-31", "01-01", "01-02", "01-03"): x -= pd.Timedelta(days=1)
            if 1 <= x.weekday() <= 4: paydays.add(x)
    out = []
    for x in sorted(paydays):
        start, stop_time = x - pd.Timedelta(hours=6), x + pd.Timedelta(hours=1)
        if start not in d.index: continue
        fill = d.ao[start] + 0.002; level = fill * 0.996; price = None
        for when, bar in d.loc[start:].iterrows():
            if when > start and bar.bo <= level: price = bar.bo - 0.005
            elif when >= stop_time: price = bar.bo - 0.002
            elif bar.bl <= level: price = level - 0.005
            if price is not None: break
        a, b = np.searchsorted(days.values, server_day([start, when]).values)
        interest = 0.01 * (cum["USDJPY", 1][b] - cum["USDJPY", 1][a])
        out.append((price - fill) * 1000 / ((bar.bo + bar.ao) / 2) - 0.07 + interest)
    return len(out), round(float(np.sum(out)), 2)


def main():
    px, hours, cum, day_no = load(); lines = [f"Last candle read: {hours.max()} UTC. Rules checked from trade files and data/h1 + policy_rates.csv."]
    failed = 0
    for seat in ["S1", "S2", "S3", "S4", "S5", "S6", "S8", "S9", "S10"]:
        for account in (1000, 100000):
            n, most, fall, net, fails, ex = check(seat, account, px, hours, cum, day_no); failed += bool(fails)
            lines.append(f"{'FAIL' if fails else 'PASS'} {seat} ${account}: {n} trade rows, most open {most}, net {net}, worst fall {fall}"
                         + (f"; FAILED: {fails}" if fails else "") + (f"; booked worse than any traded price (stated conservative fills): {ex}" if ex else ""))
            print(lines[-1], flush=True)
    n, net = rebuild_s1(px, cum); told = json.loads((OUT / "summary.json").read_text())["rules"]["S1"]["1000"]
    same = n == told["trades"] and abs(net - told["net_profit"]) <= 0.05; failed += not same
    lines.append(f"{'PASS' if same else 'FAIL'} S1 rebuilt from its rule text: {n} trades, net {net} (run: {told['trades']}, {told['net_profit']})")
    print(lines[-1])
    lines.append("Checked for every trade: has a stop; entry and exit inside the hour's recorded bid/ask range after the stated slippage; "
                 "stop never passed over; nothing after 31 May 2022; at most 2 open, 1 a pair, 1 a dollar side; profit rebuilt from prices; "
                 "count, net, win rate, won per $1 lost, t, good years and worst fall equal summary.json.")
    lines.append(f"RESULT: {'ALL CHECKS PASSED' if not failed else f'{failed} FILES FAILED'}")
    (OUT / "check_output.txt").write_text("\n".join(lines) + "\n"); print(lines[-1]); sys.exit(bool(failed))


if __name__ == "__main__": main()

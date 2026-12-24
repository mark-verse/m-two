"""Did any setting of B or T bring more trades, more profit and no bigger fall than today's B, all together?

  python -m fxlab.more_trades_check     # writes reports/more_trades_check.csv and prints the count
Reads only reports/round1_settings.csv, columns that start with B_ (the $1,000 account). Runs no strategy and opens no price file.
Ends with an error if today's B is not in that file with exactly the figures of the verdict, or if any other setting wins all three.
"""
import ast, csv, datetime as dt, sys
from pathlib import Path

REP = Path(__file__).resolve().parent.parent / "reports"; SOURCE = REP / "round1_settings.csv"; OUT = REP / "more_trades_check.csv"
YEARS = ((dt.date(2022, 5, 31) - dt.date(2012, 1, 1)).days + 1) / 365.25          # the period of every setting run, see trial_log.csv
FROZEN = {"k": 1.5, "stop": 0.75, "last": 14}; EXPECTED = (396, 108.28, 3.52)     # today's B: trades, profit in dollars, worst fall in percent
COUNTS = {"B": 12, "T": 16}
yes = lambda x: "yes" if x else "no"


def read():
    rows = []
    with open(SOURCE, newline="") as f:
        for r in csv.DictReader(f):
            if r["strategy"] in COUNTS: rows.append((r["strategy"], ast.literal_eval(r["setting"]), int(r["B_trades"]), float(r["B_net_usd"]), float(r["B_max_drawdown_pct"])))
    for s, n in COUNTS.items():
        if (m := sum(r[0] == s for r in rows)) != n: sys.exit(f"ERROR: {n} settings of {s} expected in {SOURCE.name}, {m} found")
    base = [r for r in rows if r[0] == "B" and r[1] == FROZEN]
    if len(base) != 1: sys.exit(f"ERROR: today's B {FROZEN} found {len(base)} times in {SOURCE.name}, expected once")
    if base[0][2:] != EXPECTED: sys.exit(f"ERROR: today's B in {SOURCE.name} is {base[0][2:]}, expected {EXPECTED}")
    return rows, base[0]


def main():
    rows, base = read(); _, _, trades0, profit0, fall0 = base; out = []; better = []
    for r in rows:
        s, setting, trades, profit, fall = r; a, b, c = trades > trades0, profit > profit0, fall <= fall0; name = ", ".join(f"{k} {v}" for k, v in setting.items()) + (" (today's B)" if r is base else "")
        out.append([s, name, trades, f"{trades / YEARS:.1f}", f"{profit:.2f}", f"{profit / YEARS:.2f}", f"{fall:.2f}", yes(a), yes(b), yes(c), yes(a and b and c)])
        if r is not base: better.append((a, b, c))
    with open(OUT, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n"); w.writerow(["strategy", "setting", "trades", "trades_a_year", "profit_usd", "profit_a_year_usd", "worst_fall_pct", "more_trades", "more_profit", "smaller_or_equal_fall", "wins_all_three"]); w.writerows(out)
    wins = [o for o in out if o[-1] == "yes"]; n = lambda *i: sum(all(x[j] for j in i) for x in better)
    print(f"Baseline, read from {SOURCE.name}: today's B (k 1.5, stop 0.75, last 14), {trades0} trades, +${profit0:.2f}, worst fall {fall0}%, over {YEARS:.1f} years on $1,000")
    print(f"Settings compared: {len(rows)}. One of them is today's B itself. It cannot beat itself, so {len(better)} settings had a real chance.")
    print(f"Of those {len(better)}: more trades {n(0)}, more profit {n(1)}, smaller or equal fall {n(2)}")
    print(f"                more trades and more profit {n(0, 1)}, more trades and smaller or equal fall {n(0, 2)}, more profit and smaller or equal fall {n(1, 2)}")
    print(f"Trades a year = trades / {YEARS:.1f} years, also where an account reached the $820 stop before the end.")
    print(f"RESULT: {len(wins)} of {len(rows)} settings win all three. Written: reports/{OUT.name}")
    if wins: print("STOP: return to the judge. Winners:", *wins, sep="\n  "); sys.exit(1)
    print("PASS: 0 was required")


if __name__ == "__main__": main()

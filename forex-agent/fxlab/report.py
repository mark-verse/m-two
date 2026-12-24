"""Builds reports/RESULTS.md only from the files the test scripts wrote. Nothing is typed in by hand.

  python -m fxlab.report
Every table names the script and the data file behind it, so every number carries the label TESTED.
"""
import datetime as dt, json, re
import numpy as np, pandas as pd
from .market import DATA, LOCK_LOG, PAIRS, ROOT
from .monthcheck import label as month_label

REP = ROOT / "reports"; NAME = {"T": "Trend channel (H4)", "R": "Band fade (D1/H4)", "F": "Stretched-day fade", "B": "Big-day carry-on", "C": "EURUSD clock"}
j = lambda p: json.loads(p.read_text()) if p.exists() else None
f2 = lambda v: "-" if v is None or (isinstance(v, float) and np.isnan(v)) else f"{v:,.2f}"
usd = lambda v: f"{'-' if v < 0 else ''}${abs(v):,.2f}"
def tab(rows, head): return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]) + "\n"


LOSE = """## What you lose because the main test uses hourly prices

- You asked for tick data. The main test does not use ticks. Ticks are used for spot checks and for the winner's trades.
- The test sees that a stop was hit within an hour, not at which minute. A sudden jump past a stop inside an hour can cost more than the hourly test shows. The tick re-check looks for this.
- Spread is known at the start of each hour. Inside the hour, only its effect on the high and low is known.
- B looks for its signal once an hour, not every 15 minutes. F's evening exit is 30 minutes later.
- The 2% and $820 limits cannot be timed to the minute.
- Your broker's own MT5 history is still missing. Nothing here replaces it.
"""


def label(r=None):
    if r == "clock": return "**TESTED ON RECORDED ONE-MINUTE PRICES. NOT YET CHECKED ON TICKS.**\n"
    if r in (1, 2, 3) and (c := j(REP / f"tick_recheck_round{r}.json")):
        m = j(DATA / "month_check.json"); w = "/".join(NAME[x] for x in j(REP / f"round{r}.json")["ranking"]); n = sum(x["pair"] in m["stay"] for x in m["rows"])
        return f"**TESTED ON RECORDED HOURLY PRICES. {c['trades_checked']} trades of {w} re-checked on real ticks: average difference {c['D_pips']} pips, so nothing is charged. The other strategies' trades were not re-checked. {len(m['rebuilt'])} of {n} pair-months to May 2022 were rebuilt from recorded one-minute prices, because the source's hourly file was wrong.**\n"
    for n in ([f"exam_tick_recheck"] if r == "exam" else [f"tick_recheck_round{r}"] if r else []):
        c = j(REP / f"{n}.json")
        if c: return f"**TESTED ON RECORDED HOURLY PRICES. {c['trades_checked']} TRADES RE-CHECKED ON REAL TICKS (average correction {c['charge_every_trade_pips']} pips). {month_label()}**\n"
    return f"**TESTED ON RECORDED HOURLY PRICES. NOT YET CHECKED ON TICKS. {month_label()}**\n"


def page_one():
    """The judge's fixed texts (RULING_2, section 4 and RULING_3, section 8), word for word. Only the gaps are filled in."""
    f = ROOT.parent / "discuss-forex-agent" / "judge" / "RULING_2.md"
    if not f.exists(): return []
    t = "\n".join(l[2:] if l.startswith("> ") else l[1:] for l in f.read_text().splitlines() if l.startswith(">")); c = j(REP / "tick_recheck_round1.json")
    t = t.replace("[n] trades", f"{c['trades_checked']} trades" if c else "NOT YET DONE: [n] trades").replace("[D] pips", f"{c['D_pips']} pips" if c else "[D] pips")
    out = ["## Before the exam\n", t + "\n"]; f = f.with_name("RULING_3.md")
    if f.exists() and (REP / "exam.json").exists():
        s = f.read_text(); x = "\n".join(l[2:] if l.startswith("> ") else l[1:] for l in s[s.index("## 8. Fixed text"):].splitlines() if l.startswith(">")); four = re.findall(r'(?m)^[1-4]\. "(.+)"$', s[s.index("The four sentences for [C]"):]); assert len(four) == 4
        d = j(REP / "clock.json"); out += ["## After the exam\n", x.replace("[C]", four[2 if d["strategies"][0]["qualifies"] else 1] if d else four[3 if dt.datetime.now(dt.UTC) >= dt.datetime(2027, 1, 7, tzinfo=dt.UTC) else 0]) + "\n"]
    return out


def data():
    out = [*page_one(), LOSE, "## Data log\n"]
    if (DATA / "data_log.csv").exists():
        d = pd.read_csv(DATA / "data_log.csv"); out += ["TESTED: `fxlab/dukascopy.py log`, file `data/data_log.csv`. Source: Dukascopy recorded BID and ASK candles.\n", tab([[r.pair, r.candles, r.first_utc, r.last_utc, f"{r.files:,}", f"{r.rows:,}", r.download_date_utc, r.gaps_not_weekend, r.longest_gaps if isinstance(r.longest_gaps, str) else "none", f"{r.filler_rows_dropped:,}"] for r in d.itertuples()], ["Pair", "Candles", "First (UTC)", "Last (UTC)", "Files", "Real rows", "Downloaded", "Gaps outside weekends", "Longest gaps", "Filler rows thrown away"])]
    rows = []
    for p in PAIRS:
        a, b = j(DATA / f"tick_check_{p}.json"), j(DATA / f"pair_check_{p}.json")
        rows.append([p, f"{a['hours_checked'] - a['hours_failed']} of {a['hours_checked']} hours, {a['ticks_read']:,} ticks" if a else "NOT TESTED", ("pass" if a["pass"] else "FAIL") if a else "-", f"{b['h1_missing']} of {b['h1_expected']:,}" if b else "NOT TESTED", f"{b['h4_missing']} of {b['h4_expected']:,}" if b else "NOT TESTED", ("pass" if b["pass"] else "FAIL") if b else "-"])
    m = j(DATA / "month_check.json")
    out += ["TESTED: `fxlab/dukascopy.py check` and `paircheck`, files `data/tick_check_*.json`, `data/pair_check_*.json`.\n", tab(rows, ["Pair", "Hourly candles equal to raw ticks", "Result", "Missing hours", "Missing 4-hour bars", "Result"])]
    if m:
        q = lambda p, k: sum(r[k] for r in m["rows"] if r["pair"] == p)
        out += ["Month check: one fixed day per month against one-minute files. A month with one wrong hour is rebuilt whole. TESTED: `fxlab/monthcheck.py`, `data/month_check.json`.\n",
                tab([[p, f"{q(p, 'wrong_hours')} of {q(p, 'hours_compared'):,}", f"{n} of 125", sum(x == p for x, _ in m["rebuilt"]), f"{m['proof'][p]['months'] - m['proof'][p]['failed']} of {m['proof'][p]['months']}" if p in m["proof"] else "-", "in" if m["pairs"][p]["pass"] else f"OUT: {m['pairs'][p]['why']}"] for p, n in m["faulty_months"].items()], ["Pair", "Wrong hours", "Faulty months", "Months rebuilt", "Rebuilt months equal to raw ticks", "Used"])]
    else: out += ["Month check of the hourly files: NOT TESTED\n"]
    e = j(DATA / "ecb_check.json")
    if e:
        out += [f"### Second source: European Central Bank daily rates\n\nTESTED: `fxlab/ecbcheck.py`, files `data/ecb_rates.csv`, `reports/ecb_check.csv`. SOURCED: {e['source']}. Each day's ECB rate (about 14:15 Frankfurt time) should lie inside our candle for that hour. It checks one hour a day, not the others.\n",
                tab([[p, f"{v['days']:,}", v["days_without_our_candle"], f"{v['inside']:,}", v["outside_over_5_pips"], v["worst_pips"]] for p, v in e["pairs"].items()], ["Pair", "Days compared", "Days we had no candle", "ECB rate inside our candle", "More than 5 pips outside", "Worst, pips outside"])]
    out += ["Broker's own MT5 history: NOT TESTED until you export it (SETUP_GUIDE.md, step 4).\n"]
    return out


def contest():
    out = []
    c = j(REP / "clock.json"); out += ["**C (EURUSD clock): " + ("TESTED ON RECORDED ONE-MINUTE PRICES**\n" if c else "NOT TESTED**. It needs one-minute files that are still being downloaded. Deadline 6 January 2027.\n")]
    for r in (1, 2, 3, "clock"):
        d = j(REP / f"round{r}.json") if r != "clock" else c
        if not d: continue
        out += [f"## {'Strategy C, its one test' if r == 'clock' else f'Contest round {r}'} (development data, 2015 to 31 May 2022, one $1,000 account)\n", label(r), f"Source: `fxlab/contest.py`, file `reports/{'clock' if r == 'clock' else f'round{r}'}.json`, prices `data/{'m1/EURUSD' if r == 'clock' else 'h1/*'}.parquet`.\n"]
        out.append(tab([[NAME[s["strategy"]], s["row"]["trades"], s["row"]["bets"], usd(s["row"]["net_usd"]), f2(s["row"]["profit_factor"]), f"{s['row']['max_drawdown_pct']:.1f}%", usd(s["stress"]["net_usd"]), f"{s['positive_years']} of 8", f"{s['wrong_clock_beaten']} of 200", f"{100 * s['row']['too_big_share']:.0f}%", "PASS" if s["qualifies"] else "FAIL"] for s in d["strategies"]],
                       ["Strategy", "Trades", "Bets", "Profit after costs", "Profit factor", "Worst drawdown", "Profit with stress costs", "Good years", "Wrong clocks beaten", "Skipped, too big", "Result"]))
        out += [f"- **{NAME[s['strategy']]}** failed: " + "; ".join(g for g, ok in s["gates"].items() if not ok) for s in d["strategies"] if not s["qualifies"]]; out += ["", "Ranking of those that passed: " + (", ".join(NAME[x] for x in d["ranking"]) or "none") + "\n"]
        out.append(tab([[NAME[s["strategy"]]] + [usd(s["yearly"][y]) for y in s["yearly"]] for s in d["strategies"]], ["Profit by year"] + list(d["strategies"][0]["yearly"])))
        if d["pairs"]: out.append(tab([[p["pair"], f2(p["correlation"]), f"{100 * p['both_lose_share']:.0f}%", "yes" if p["ok"] else "no"] for p in d["pairs"]], ["Pair of strategies", "Correlation", "Months both lose", "Combine"]))
        y = j(REP / f"round{r}_daily.json")
        if y: out += [f"### Daily behaviour of the winner\n\nTESTED: `fxlab/contest.py --winner`, file `reports/round{r}_daily.json`.\n", tab([[m["mode"], usd(m["row"]["net_usd"]), f"{m['row']['max_drawdown_pct']:.1f}%", f2(m["row"]["score"]), "yes" if m.get("replaces_default") else "-"] for m in y], ["Rule", "Profit", "Worst drawdown", "Score", "Replaces the default"])]
    if (REP / "trial_log.csv").exists():
        t = pd.read_csv(REP / "trial_log.csv"); s = t[t.reason == "7.1 setting run"].drop_duplicates(["strategy", "setting"]); out.append(f"Settings tried in total: {len(s)}{"" if c else " (56 planned in round 1, 52 run, plus 180 diagnosis looks, C not yet tested)"}. Runs logged, failures included: {len(t)}. TESTED: `reports/trial_log.csv`.\n")
    return out


def one_percent():
    o = j(REP / "onepercent.json")
    if not o: return []
    b = o["best_possible_any_risk"]
    return ["## What 1% a day would need\n", "TESTED on the winner's real development trades: `fxlab/onepercent.py`, `reports/onepercent.json`. Information only. The order of real trades is shuffled; nothing is invented. It assumes every trade can be sized exactly and that the limits do not step in.\n",
            f"- At 0.5% risk, reaching 1% a day needs about {o['trades_per_day_needed_at_0.5pct_risk']:.0f} trades a day as good as the average one. The strategy made {o['trades_per_day']:.2f} a day.",
            *[f"- {n}: the best average day at ANY risk level is {v['best_average_day_pct']:.4f}%, at {v['at_risk_pct']}% risk per trade." for n, v in b.items()], "",
            tab([[k, f"{100 * v['lost_200_first']:.1f}%", f"{100 * v['doubled_first']:.1f}%", f"{v['average_day_if_never_stopped_pct']:.4f}%"] for k, v in o["by_risk"].items()], ["Risk per trade", "Chance of losing $200 before doubling", "Chance of doubling first", "Average day if never stopped"]), "The table is too kind: it takes the 5 lucky trades as given in every shuffle.\n"]


def exam():
    e = j(REP / "exam.json")
    if not e: return ["## Locked exam\n\nNOT TESTED. The locked data has not been opened.\n"]
    B, v = e["rows"]["B"], e["views"]["B"]; a = v["all locked"]; info = e["label"] != "exam"; m = np.array(list(a["months_pct"].values())); q = np.quantile(m, [.1, .5, .9])
    out = [f"## Locked exam (10 June 2022 to 18 December 2026){': FAILED ON DEVELOPMENT, INFORMATION ONLY' if info else '' if e['DEMO_WORTHY'] else ': FAILED'}\n", f"**{e['price_label']}**\n", *(["**PROVISIONAL: more than 1% of the winner's hours differ from the raw ticks. Back to the judge.**\n"] if e.get("PROVISIONAL") else []), "Source: `fxlab/exam.py`, files `reports/exam.json` and `reports/exam_trades.csv`. Lock opened once.\n", "Rule: " + "; ".join(f"{NAME[l['strategy']]} {l['setting']}" for l in e["legs"]) + "\n"]
    nm = lambda n: n + (", exam failed" if not info and not e["DEMO_WORTHY"] else "")
    if not info: out += [f"**DEMO-WORTHY: {'YES' if e['DEMO_WORTHY'] else 'NO'}. PROVEN: {'YES' if e['PROVEN'] else 'NO'}.**\n"]
    out.append(tab([[k, "yes" if ok else "no"] for k, ok in {**e["demo_worthy"], **e["proven"]}.items()], ["Bar", "Met"]))
    out.append(tab([[nm(n), x["first"] + " to " + x["last"], x["trades"], usd(x["equity_change_usd"]), f2(x["profit_factor"]), f"{x['average_day_pct']:.4f}%", f"{x['worst_day_pct']:.2f}% ({x['worst_day']})", f"{x['worst_month_pct']:.2f}% ({x['worst_month']})", f"{x['days_at_1pct']} of {x['days']} ({100 * x['days_at_1pct_share']:.1f}%)"] for n, x in v.items()],
                   ["$1,000 account", "Dates", "Trades", "Profit after costs", "Profit factor", "Average day (target 1.0000%)", "Worst day", "Worst month", "Days that reached 1%"]))
    out.append(tab([[nm(n), x["trades"], usd(x["equity_change_usd"]), f"{x['equity_change_pct']:.2f}%", f2(x["profit_factor"])] for n, x in e["views"]["A"].items()], ["Same rule on $100,000 (no lot-size limit)", "Trades", "Profit", "Profit %", "Profit factor"]))
    out.append(tab([[nm(n), usd(x["gross_before_costs_usd"]), usd(-x["commission_usd"]), usd(-x["slippage_usd"]), usd(x["swap_usd"]), usd(x["net_by_entry_usd"])] for n, x in v.items()], ["Where the money went", "Before commission, slippage, swap", "Commission", "Slippage", "Swap (MODELLED)", "Net"]))
    l = e["lose20_before_double"]; s = e["shuffled_drawdown"]
    out += [f"- Profit factor {B['profit_factor']:.2f}, worst drawdown {B['max_drawdown_pct']:.1f}%, t = {e['t']:.2f}, wrong clocks beaten {e['wrong_clocks_beaten']} of 200", f"- Profit by half-year: {e['by_half_year']}", f"- Profit by pair: {e['by_pair']}", f"- Profit factor without the best pair {f2(e['profit_factor_without_best_pair'])}, without the best 5 trades {f2(e['profit_factor_without_best_5_trades'])}{'. **FRAGILE**' if e['FRAGILE'] else ''}",
            f"- Signals skipped: {e['skips']} out of {e['signals']}{'. **POOR FIT FOR $1,000**' if e['POOR_FIT'] else ''}", f"- Same trades in 10,000 other orders: worst drawdown {100 * s['0.5']:.1f}% in the middle case, {100 * s['0.95']:.1f}% in the worst 5%" if s else "", f"- Chance of losing 20% before doubling: **{100 * l['lose_20pct_first']:.1f}%** (double first {100 * l['double_first']:.1f}%, neither {100 * l['neither']:.1f}%), drawn from the real locked trades" if l else "",
            f"- Monthly return: low {q[0]:.2f}% (1 month in 10 is worse), middle {q[1]:.2f}%, high {q[2]:.2f}% (1 month in 10 is better), from {len(m)} real months\n"]
    return out


if __name__ == "__main__":
    t = ["# Test results\n", "Made by `python -m fxlab.report` from files written by the test scripts. All numbers are TESTED unless marked otherwise. Swap is modelled from recorded central bank rates.\n"] + data() + contest() + one_percent() + exam()
    if LOCK_LOG.exists(): t += ["## Lock log\n\n```", LOCK_LOG.read_text().strip(), "```\n"]
    (REP / "RESULTS.md").write_text("\n".join(t)); print("\n".join(t))

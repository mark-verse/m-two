"""AMENDMENT_2: find the hourly files that are wrong at the source, rebuild them from recorded one-minute files, prove the result.

  python -m fxlab.monthcheck all        # development months 1 to 125, before the first contest run
  python -m fxlab.monthcheck locked     # months 126 to 180, after exam.py open and before exam.py run

One fixed Monday-to-Thursday day per month, one side. One wrong hour makes that pair's month faulty, and the whole month is then
built from its one-minute files, both sides. Nothing is filled or estimated: an hour without a real minute stays missing.
Prints counts only, never a price. Safe to stop and start again: files on disk are not fetched twice.
"""
import datetime as dt, hashlib, json, sys
import numpy as np, pandas as pd
from .dukascopy import BASE, CAND, CANDLE, COLS, H1, HOURS, POINT, ROOT, TICK, TICKS, UTC, _unpack, build_hours, candle_jobs, check, check_hours, fetch, hour_jobs, paircheck, tick_file
from .market import LOCK_END, LOCK_LOG, LOCK_START, allowed_end, server_epoch

ORDER = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "NZDUSD", "AUDUSD"]                                    # 6.1
LIMIT, KEEP, DEV, LAST = 24, 4, 125, 180                                                                # 5.3, 5.4, 3.1
FILE = {False: ROOT / "month_check.json", True: ROOT / "month_check_locked.json"}
epoch = lambda d: int(d.replace(tzinfo=UTC).timestamp())
first = lambda n: dt.datetime(2012 + (n - 1) // 12, (n - 1) % 12 + 1, 1)
name = lambda n: f"{first(n):%Y%m}"


def day(n, later=0):
    """3.1: the weekday from (n - 1) / 4 between the 8th and the 14th. later=1: one week on (3.5)."""
    d = first(n).replace(day=8); return d + dt.timedelta(days=((n - 1) % 4 - d.weekday()) % 7 + 7 * later)


def side(n): return "BID" if n % 2 else "ASK"
def minute_job(pair, d, s): return f"{BASE}/{pair}/{d.year}/{d.month-1:02d}/{d.day:02d}/{s}_candles_min_1.bi5", CAND / pair / f"{d:%Y}" / f"{d:%Y%m%d}_{s}.bi5"


def group(x, t):
    """Hours from recorded rows with volume: first open, highest high, lowest low, last close. Prices stay whole numbers of points."""
    g = pd.DataFrame({"t": t // 3600 * 3600, **{k: x[k].astype("i8") for k in "ohlc"}, "v": x["v"].astype("f8")}).groupby("t")
    return pd.DataFrame({"o": g.o.first(), "h": g.h.max(), "l": g.l.min(), "c": g.c.last(), "v": g.v.sum()})


def minute_hours(pair, d, s):
    p = minute_job(pair, d, s)[1]; a = _unpack(p, CANDLE) if p.exists() else np.empty(0, CANDLE); a = a[a["v"] > 0]; return group(a, epoch(d) + a["s"].astype("i8"))


def tick_hours(pair, d, s):
    """5.6: the same from the day's 24 hourly tick files, only for a day whose one-minute file stays empty."""
    get([tick_file(pair, epoch(d) + 3600 * h) for h in range(24)], f"{pair} {d:%Y-%m-%d} ticks"); out = []
    for h in range(24):
        p = tick_file(pair, epoch(d) + 3600 * h)[1]; a = _unpack(p, TICK) if p.exists() else np.empty(0, TICK); a = a[np.argsort(a["ms"], kind="stable")]; q = a["bid" if s == "BID" else "ask"]
        out.append(group({**dict.fromkeys("ohlc", q), "v": a["bv" if s == "BID" else "av"]}, np.full(len(a), epoch(d) + 3600 * h, "i8")))
    return pd.concat(out)


def file_hours(pair, month, s):
    p = HOURS / pair / f"{month}_{s}.bi5"; a = _unpack(p, CANDLE) if p.exists() else np.empty(0, CANDLE); a = a[a["v"] > 0]; return group(a, epoch(dt.datetime.strptime(month, "%Y%m")) + a["s"].astype("i8"))


def compare(pair, d, s):
    """(hours compared, wrong hours) of one day and side. Wrong: more than 0.1 pip off on any price, or an hour that only one source has."""
    a, b = minute_hours(pair, d, s), file_hours(pair, f"{d:%Y%m}", s); b = b[(b.index >= epoch(d)) & (b.index < epoch(d) + 86400)]
    z = a.join(b, rsuffix="_f", how="outer"); both = z.o.notna() & z.o_f.notna(); far = np.column_stack([(z[k] - z[k + "_f"]).abs() > 1 for k in "ohlc"]).any(axis=1); return len(z), int((~both | far).sum())


def tick_wrong(pair, hours, table):
    """Hours whose eight prices differ from the raw ticks by more than 0.1 pip. `table`: hour -> eight prices in points."""
    bad = []
    for h in hours:
        p = tick_file(pair, h)[1]; a = _unpack(p, TICK) if p.exists() else np.empty(0, TICK); a = a[np.argsort(a["ms"], kind="stable")]; b, k = a["bid"].astype("i8"), a["ask"].astype("i8")
        if not len(a) and h not in table.index: continue                                                # no trading in either source
        if not len(a) or h not in table.index or (np.abs(np.array([b[0], b.max(), b.min(), b[-1], k[0], k.max(), k.min(), k[-1]]) - table.loc[h].to_numpy("f8")) > 1.001).any(): bad.append(h)
    return bad


def built(pair):
    x = pd.read_parquet(H1 / f"{pair}.parquet").set_index("t")[COLS]; return (x / POINT[pair]).round(3)


def raw_table(pair, hours):
    m = sorted({f"{dt.datetime.fromtimestamp(h, UTC):%Y%m}" for h in hours}); b, a = (pd.concat([file_hours(pair, x, s) for x in m]) for s in ("BID", "ASK")); z = b.join(a, rsuffix="a", how="inner"); return z[["o", "h", "l", "c", "oa", "ha", "la", "ca"]].set_axis(COLS, axis=1)


def empties(paths):
    """1.6: an empty file is asked for again three times, at least one hour apart. Returns (to ask again now, too early, really empty)."""
    if not any(p.exists() and not p.stat().st_size for _, p in paths): return [], [], []
    seen = {}
    for l in (ROOT / "manifest.jsonl").read_text().splitlines():
        r = json.loads(l)
        if r["result"] in ("empty", "404"): seen.setdefault(r["url"], []).append(dt.datetime.fromisoformat(r["utc"]))
    now, early, final = [], [], []
    for u, p in paths:
        if not p.exists() or p.stat().st_size: continue
        k, last = 0, None
        for x in sorted(seen.get(u, [])):
            if last is None or x - last >= dt.timedelta(hours=1): k, last = k + 1, x
        (final if k >= 4 else now if last is None or dt.datetime.now(UTC) - last >= dt.timedelta(hours=1) else early).append((u, p))
    return now, early, final


def get(jobs, label):
    """Fetch, and ask again for empty files. Stops the program while a file is still in its waiting hour."""
    fetch(jobs, label=label); now, early, final = empties(jobs)
    if now: fetch(now, again=True, label=label + ", empty files again"); now, early, final = empties(jobs)
    if now or early: print(f"WAIT: {len(now) + len(early)} empty files must be asked for again an hour after the last try:", *[p.name for _, p in now + early][:12], flush=True); sys.exit(3)
    return {p for _, p in final}


def check_day(pair, n):
    """3.3 to 3.5: one row of the list."""
    for later in (0, 1):
        d, s = day(n, later), side(n); j = minute_job(pair, d, s); get([j], f"{pair} {d:%Y-%m-%d}"); k, w = compare(pair, d, s) if j[1].stat().st_size else (0, 0)
        if k >= 20: break
    return {"pair": pair, "month": name(n), "date": f"{d:%Y-%m-%d}", "side": s, "hours_compared": k, "wrong_hours": w}


def month_jobs(pair, n):
    a = first(n); b = (a + dt.timedelta(days=32)).replace(day=1); return list(candle_jobs(pair, a, min(b, dt.datetime.fromisoformat(allowed_end()) + dt.timedelta(days=1))))


def rebuilt(pair, month):
    """{side: hours} of a rebuilt month, or None if this month keeps its hourly file. dukascopy.build_hours asks this."""
    if not any(f.exists() and [pair, month] in json.loads(f.read_text())["rebuilt"] for f in FILE.values()): return None
    n = (int(month[:4]) - 2012) * 12 + int(month[4:]); out = {"BID": [], "ASK": []}
    for _, p in month_jobs(pair, n):
        d, s = dt.datetime.strptime(p.stem[:8], "%Y%m%d"), p.stem[9:]; assert p.exists(), p; out[s].append(minute_hours(pair, d, s) if p.stat().st_size else tick_hours(pair, d, s))
    return {s: pd.concat(v) for s, v in out.items()}


def months(pairs, numbers, locked):
    jobs = [minute_job(p, day(n), side(n)) for p in pairs for n in numbers]; get(jobs, "check days"); rows = [check_day(p, n) for p in pairs for n in numbers]
    for r in rows:
        r["faulty"] = r["wrong_hours"] > 0; r["why"] = "check day" if r["faulty"] else ""
        if r["faulty"]: continue
        for f in sorted((CAND / r["pair"]).rglob(f"{r['month']}*.bi5")):                                # 3.6: one-minute files that are here anyway
            if f.stat().st_size and compare(r["pair"], dt.datetime.strptime(f.stem[:8], "%Y%m%d"), f.stem[9:])[1]: r |= {"faulty": True, "why": "other one-minute file"}; break
    if not locked:
        H = list(check_hours())
        for p in pairs:
            bad = {f"{dt.datetime.fromtimestamp(h, UTC):%Y%m}" for h in tick_wrong(p, H, raw_table(p, H))}
            for r in rows:
                if r["pair"] == p and r["month"] in bad and not r["faulty"]: r |= {"faulty": True, "why": "raw ticks"}
    return rows


def chosen(rows, pairs):
    """5.3 and 5.4: which pairs are repaired and stay."""
    n = {p: sum(r["faulty"] for r in rows if r["pair"] == p) for p in pairs}; stay = [p for p in pairs if n[p] <= LIMIT or p == "EURUSD"]
    for p in sorted(set(pairs) - set(stay), key=lambda p: (n[p], p)):
        if len(stay) < KEEP: stay.append(p)
    return n, stay


def proof_hour(date): return int((pd.Timestamp(date) + pd.Timedelta(hours=16 - 7)).tz_localize("America/New_York").timestamp())


def finish(rows, pairs, stay, locked, extra=()):
    """Rebuild, build data/h1, prove with raw ticks, save the list. `extra`: months without a check that are rebuilt anyway (December 2026)."""
    todo = [(r["pair"], r["month"]) for r in rows if r["faulty"] and r["pair"] in stay] + list(extra); num = lambda m: (int(m[:4]) - 2012) * 12 + int(m[4:]); empty = set()
    if locked and len(todo) > 40: print(f"{len(todo)} pair-months to rebuild, about {52 * len(todo):,} files: tell the user how long this takes (8.3)", flush=True)
    jobs = [j for p, m in todo for j in month_jobs(p, num(m))]; empty = get(jobs, f"one-minute files of {len(todo)} pair-months") if jobs else set()
    for r in rows: r["rebuilt"] = (r["pair"], r["month"]) in todo
    out = {"rows": rows, "rebuilt": [list(x) for x in todo], "faulty_months": {p: sum(r["faulty"] for r in rows if r["pair"] == p) for p in pairs}, "stay": stay, "empty_after_four_requests": sorted(p.name for p in empty)}; FILE[locked].write_text(json.dumps(out, indent=1))
    for p in stay: build_hours(p)
    proof = {}
    for p in stay:
        H = {m: proof_hour(f"{day(num(m)):%Y-%m-%d}") for q, m in todo if q == p}; get([tick_file(p, h) for h in H.values()], f"{p} proof ticks") if H else None
        bad = tick_wrong(p, H.values(), built(p)) if H else []; proof[p] = {"months": len(H), "failed": len(bad), "pass": len(bad) <= 1, "failed_months": [m for m, h in H.items() if h in bad]}
    out["proof"] = proof; FILE[locked].write_text(json.dumps(out, indent=1)); return out


def label():
    """AMENDMENT_2, section 11."""
    x = [json.loads(f.read_text()) for f in FILE.values() if f.exists()]
    return f"{sum(len(o['rebuilt']) for o in x)} of {sum(sum(r['pair'] in o['stay'] for r in o['rows']) for o in x)} pair-months were rebuilt from recorded one-minute prices, because the source's hourly file was wrong." if x else "Hourly files not yet checked month by month."


def show(out):
    print(pd.DataFrame([{"pair": p, "months": sum(r["pair"] == p for r in out["rows"]), "hours compared": sum(r["hours_compared"] for r in out["rows"] if r["pair"] == p), "wrong hours": sum(r["wrong_hours"] for r in out["rows"] if r["pair"] == p), "faulty months": k,
                         "stays": p in out["stay"], "rebuilt": sum(q == p for q, _ in out["rebuilt"]), "proof failed": f"{out['proof'][p]['failed']} of {out['proof'][p]['months']}" if p in out["proof"] else "-"} for p, k in out["faulty_months"].items()]).to_string(index=False))
    print("faulty:", {p: [r["month"] for r in out["rows"] if r["pair"] == p and r["faulty"]] for p in out["faulty_months"] if out["faulty_months"][p]})


def development():
    from . import contest as C
    if C.LOG.exists():
        x = pd.read_csv(C.LOG); assert not (pd.to_numeric(x["round"], errors="coerce") > 0).any(), "frozen: the contest has started (6.3)"
    for p in ORDER: get([tick_file(p, h) for h in check_hours()], f"{p} check ticks")
    rows = months(ORDER, range(1, DEV + 1), False); n, stay = chosen(rows, ORDER); out = finish(rows, ORDER, stay, False); out["pairs"] = {}
    for p in ORDER:
        if p not in stay: out["pairs"][p] = {"pass": False, "why": f"{n[p]} faulty months, limit {LIMIT}"}; continue
        t, k = check(p), paircheck(p); why = [w for w, ok in (("raw ticks", t["pass"]), ("missing hours", k["pass"]), ("proof of the rebuilt months", out["proof"][p]["pass"])) if not ok]; out["pairs"][p] = {"pass": not why, "why": ", ".join(why)}
    txt = json.dumps(out, indent=1); FILE[False].write_text(txt); show(out); print("pairs:", out["pairs"])
    C.log(round=0, strategy="-", setting="month check of the hourly files (AMENDMENT_2)", **{"from": "2012-01-01", "to": allowed_end()}, reason="data check, no strategy", result=f"sha256 {hashlib.sha256(txt.encode()).hexdigest()}")


def locked():
    assert allowed_end() == LOCK_END, "open the lock first"; f = next(json.loads(x) for x in LOCK_LOG.read_text().splitlines() if '"frozen"' in x); assert f["legs"][0]["strategy"] != "C", "C uses one-minute files only"
    pairs = [p for p in ORDER if p in f["pairs"]]; end = epoch(dt.datetime.fromisoformat(LOCK_END)) + 20 * 3600; dec = f"{LOCK_END[:4]}{LOCK_END[5:7]}"; hj = [j for p in pairs for j in hour_jobs(p, first(DEV + 1), first(LAST + 1))]
    fetch(hj, label="hourly files"); extra = [(p, dec) for p in pairs if min(max(file_hours(p, dec, s).index, default=0) for s in ("BID", "ASK")) < end]      # AMENDMENT_1, 7.2
    get([j for j in hj if dec not in j[1].name], "hourly files"); rows = [r for r in months(pairs, range(DEV + 1, LAST), True)] + [r for r in months([p for p in pairs if (p, dec) not in extra], [LAST], True)]; out = finish(rows, pairs, pairs, True, extra)
    days = [x for x in pd.bdate_range(LOCK_START, LOCK_END) if (x.month, x.day) not in ((12, 25), (1, 1))]; miss = {}
    for p in pairs: have = set((server_epoch(built(p).index.to_numpy()) // 3600).tolist()); miss[p] = sum(int(x.timestamp()) // 3600 + k not in have for x in days for k in range(24)) / (24 * len(days))
    out |= {"missing_share": miss, "ok": all(v <= .01 for v in miss.values()) and all(v["pass"] for v in out["proof"].values())}; FILE[True].write_text(json.dumps(out, indent=1)); show(out); print("missing share:", miss, "\nEXAM MAY RUN" if out["ok"] else "\nBACK TO THE JUDGE (8.4). Do not run the exam.")


if __name__ == "__main__": {"all": development, "locked": locked}[sys.argv[1]]()

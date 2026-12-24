"""Download real recorded prices from Dukascopy's public feed and log exactly what arrived.

Nothing here creates, fills or interpolates a price. A missing minute stays missing.
Dukascopy sometimes returns an EMPTY body for a day that does have data, so an empty weekday file is
never accepted at first sight: it is asked for again on later passes and logged.

  python -m fxlab.dukascopy candles EURUSD 2012-01-01 2022-06-10   # daily files of M1 BID and ASK candles, end exclusive
  python -m fxlab.dukascopy check EURUSD                           # 44 hours of raw ticks against the hourly candles
  python -m fxlab.dukascopy retry   EURUSD                         # ask again for empty weekday files
  python -m fxlab.dukascopy build   EURUSD                         # raw candles -> data/m1/EURUSD.parquet
  python -m fxlab.dukascopy log                                    # data/data_log.csv
"""
import argparse, csv, datetime as dt, hashlib, json, lzma, sys, time
from pathlib import Path
import numpy as np, pandas as pd, requests
from .market import LOCK_END, PAIRS, allowed_end, server_epoch

ROOT = Path(__file__).resolve().parent.parent / "data"
CAND, TICKS, M1, HOURS, H1 = ROOT / "raw_candles", ROOT / "raw_ticks", ROOT / "m1", ROOT / "raw_hours", ROOT / "h1"
BASE = "https://datafeed.dukascopy.com/datafeed"
TICK = np.dtype([("ms", ">u4"), ("ask", ">u4"), ("bid", ">u4"), ("av", ">f4"), ("bv", ">f4")])
CANDLE = np.dtype([("s", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"), ("h", ">u4"), ("v", ">f4")])
UTC = dt.timezone.utc
# Only pairs whose decimals are known. Guessing the scale is a classic way to corrupt prices.
POINT = {p: 1e-5 for p in "EURUSD GBPUSD AUDUSD NZDUSD USDCAD USDCHF EURGBP AUDNZD AUDCAD NZDCAD EURCHF".split()}
POINT |= {p: 1e-3 for p in "USDJPY EURJPY GBPJPY AUDJPY".split()}


def _days(a, b):
    """b is exclusive. Days after the last readable date are refused, not skipped."""
    if (b - dt.timedelta(days=1)).date() > dt.date.fromisoformat(allowed_end()): raise PermissionError(f"dates after {allowed_end()} are locked")
    while a < b: yield a; a += dt.timedelta(days=1)


def candle_jobs(pair, a, b):
    for d in _days(a, b):
        if d.weekday() == 5: continue                                     # Saturday: market closed
        for side in ("BID", "ASK"):
            yield (f"{BASE}/{pair}/{d.year}/{d.month-1:02d}/{d.day:02d}/{side}_candles_min_1.bi5",
                   CAND / pair / f"{d:%Y}" / f"{d:%Y%m%d}_{side}.bi5")


def hour_jobs(pair, a, b):
    """One file holds every hour of one calendar month. A month that contains any locked day is refused as a whole. `b` is exclusive."""
    if b.day != 1 or a.day != 1: raise ValueError("hourly files are whole calendar months: give first days of months")
    if not (allowed_end() == LOCK_END and b <= dt.datetime(2027, 1, 1)): list(_days(b - dt.timedelta(days=1), b))      # after the opening, December 2026 may be read and is cut at the 18th
    while a < b:
        for side in ("BID", "ASK"): yield f"{BASE}/{pair}/{a.year}/{a.month-1:02d}/{side}_candles_hour_1.bi5", HOURS / pair / f"{a:%Y%m}_{side}.bi5"
        a = (a + dt.timedelta(days=32)).replace(day=1)


def fetch(jobs, again=False, label="", gap=0.3, max_seconds=None):
    """One connection, one file at a time. When the server says busy, everything pauses, longer each time it repeats.
    Files already on disk are skipped, so the command can be stopped and started again at any point."""
    jobs = [(u, p) for u, p in jobs if not p.exists() or (again and p.stat().st_size == 0)]; n = {}; t0 = last = time.time(); strikes = good = 0; paused = 0.0; left = []
    man = ROOT / "manifest.jsonl"; ROOT.mkdir(parents=True, exist_ok=True); s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (compatible; research-downloader)"
    print(f"{label}: {len(jobs)} files to fetch, {dt.datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC", flush=True); i = 0; tries = 0
    while i < len(jobs):
        if max_seconds and time.time() - t0 > max_seconds: break
        url, p = jobs[i]; t = time.time(); body = b""
        try: r = s.get(url, timeout=(15, 60)); st = {200: "ok", 404: "404"}.get(r.status_code, f"http {r.status_code}"); body = r.content if st == "ok" else b""; wait = float(r.headers.get("Retry-After", 0) or 0) if r.headers.get("Retry-After", "0").isdigit() else 0
        except requests.RequestException as e: st, wait = type(e).__name__, 0
        if st in ("ok", "404"):
            kind = "empty" if st == "ok" and not body else st; p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(".part"); tmp.write_bytes(body); tmp.rename(p); n[kind] = n.get(kind, 0) + 1; i += 1; tries = 0; good += 1
            if good >= 25: strikes = 0
            with man.open("a") as f: f.write(json.dumps({"url": url, "utc": dt.datetime.now(UTC).isoformat(timespec="seconds"), "result": kind, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest() if body else ""}) + "\n")
            time.sleep(max(0, gap - (time.time() - t)))
        else:
            tries += 1; n[st] = n.get(st, 0) + 1; good = 0; w = max(wait, min(30, 10 * 1.3 ** strikes)); strikes += 1; paused += w; time.sleep(w); s.close(); s = requests.Session(); s.headers["User-Agent"] = "Mozilla/5.0 (compatible; research-downloader)"
            if tries >= 120: left.append(url); i += 1; tries = 0; print("GAVE UP", url, st, flush=True)
        if time.time() - last > 60 or i == len(jobs):
            last = time.time(); e = last - t0; print(f"{dt.datetime.now(UTC):%H:%M:%S} {label} {i}/{len(jobs)} {n} pace {60 * i / e:.0f}/min, paused {100 * paused / e:.0f}% of the time, ready in about {(len(jobs) - i) / max(i, 1) * e / 3600:.1f} h", flush=True)
    if left: n["error"] = len(left)
    return n


def _unpack(p, dtype):
    b = p.read_bytes()
    return np.frombuffer(lzma.decompress(b), dtype=dtype) if b else np.empty(0, dtype)


def build(pair):
    """BID and ASK candles joined on the minute. Kept only if BOTH sides exist with volume above zero and the
    opening ask is not below the opening bid (protocol 1.5)."""
    pt = POINT[pair]; frames = {"BID": [], "ASK": []}
    for p in sorted((CAND / pair).rglob("*.bi5")):
        day, side = p.stem.split("_"); a = _unpack(p, CANDLE)
        if not len(a): continue
        t0 = int(dt.datetime.strptime(day, "%Y%m%d").replace(tzinfo=UTC).timestamp())
        frames[side].append(pd.DataFrame({"t": t0 + a["s"].astype("i8"), **{k: a[k].astype("f8") * pt for k in "ohlc"}, "v": a["v"].astype("f8")}))
    b, a = (pd.concat(frames[s], ignore_index=True) for s in ("BID", "ASK"))
    raw = (len(b), len(a))
    m = b.merge(a, on="t", suffixes=("b", "a"))
    pad = (m.vb == 0) | (m.va == 0); locked = server_epoch(m.t.to_numpy()) // 86400 > int(pd.Timestamp(allowed_end()).timestamp()) // 86400
    bad = (m.hb < m[["ob", "cb"]].max(axis=1)) | (m.lb > m[["ob", "cb"]].min(axis=1)) | (m.ha < m[["oa", "ca"]].max(axis=1)) | (m.la > m[["oa", "ca"]].min(axis=1)) | (m.lb <= 0)
    crossed = m.oa < m.ob
    k = m[~pad & ~bad & ~crossed & ~locked].sort_values("t")
    df = pd.DataFrame({"t": k.t, "bo": k.ob, "bh": k.hb, "bl": k.lb, "bc": k.cb, "ao": k.oa, "ah": k.ha, "al": k.la, "ac": k.ca, "v": k.vb + k.va}).reset_index(drop=True)
    assert df.t.is_unique and df.t.is_monotonic_increasing
    M1.mkdir(parents=True, exist_ok=True); df.to_parquet(M1 / f"{pair}.parquet")
    meta = {"raw_bid_rows": raw[0], "raw_ask_rows": raw[1], "padded_minutes_dropped": int(pad.sum()), "impossible_bars_dropped": int((bad & ~pad).sum()),
            "crossed_quotes_dropped": int((crossed & ~pad & ~bad).sum()), "locked_hours_cut": int(locked.sum()), "one_side_missing": raw[0] + raw[1] - 2 * len(m), "m1_bars": len(df)}
    (M1 / f"{pair}.json").write_text(json.dumps(meta)); print(pair, meta, [str(x) for x in pd.to_datetime(df.t.iloc[[0, -1]], unit="s")])


def build_hours(pair):
    """Same rules as build(), for the monthly files of hourly candles. A month that monthcheck.py found faulty is taken whole from its one-minute files (AMENDMENT_2)."""
    from .monthcheck import rebuilt
    pt = POINT[pair]; fr = {"BID": [], "ASK": []}; again = []
    for p in sorted((HOURS / pair).glob("*.bi5")):
        m, side = p.stem.split("_"); r = rebuilt(pair, m) if m not in again else 0
        if r:
            again.append(m)
            for s in fr: fr[s].append(r[s].reset_index().astype({k: "f8" for k in "ohlc"}).assign(**{k: r[s][k].to_numpy("f8") * pt for k in "ohlc"}))
        if m in again: continue
        a = _unpack(p, CANDLE)
        if len(a): fr[side].append(pd.DataFrame({"t": int(dt.datetime.strptime(m, "%Y%m").replace(tzinfo=UTC).timestamp()) + a["s"].astype("i8"), **{k: a[k].astype("f8") * pt for k in "ohlc"}, "v": a["v"].astype("f8")}))
    b, a = (pd.concat(fr[s], ignore_index=True) for s in ("BID", "ASK")); m = b.merge(a, on="t", suffixes=("b", "a"))
    pad = (m.vb == 0) | (m.va == 0); locked = server_epoch(m.t.to_numpy()) // 86400 > int(pd.Timestamp(allowed_end()).timestamp()) // 86400
    bad = (m.hb < m[["ob", "cb"]].max(axis=1)) | (m.lb > m[["ob", "cb"]].min(axis=1)) | (m.ha < m[["oa", "ca"]].max(axis=1)) | (m.la > m[["oa", "ca"]].min(axis=1)) | (m.lb <= 0); crossed = m.oa < m.ob
    k = m[~pad & ~bad & ~crossed & ~locked].sort_values("t")
    df = pd.DataFrame({"t": k.t, "bo": k.ob, "bh": k.hb, "bl": k.lb, "bc": k.cb, "ao": k.oa, "ah": k.ha, "al": k.la, "ac": k.ca, "v": k.vb + k.va}).reset_index(drop=True)
    assert df.t.is_unique and (df.t % 3600 == 0).all(); H1.mkdir(parents=True, exist_ok=True); df.to_parquet(H1 / f"{pair}.parquet")
    meta = {"raw_bid_rows": len(b), "raw_ask_rows": len(a), "filler_hours_dropped": int(pad.sum()), "impossible_bars_dropped": int((bad & ~pad).sum()), "crossed_quotes_dropped": int((crossed & ~pad & ~bad).sum()),
            "locked_hours_cut": int(locked.sum()), "one_side_missing": len(b) + len(a) - 2 * len(m), "h1_bars": len(df), "months_rebuilt_from_minutes": again}
    (H1 / f"{pair}.json").write_text(json.dumps(meta)); print(pair, meta, [str(x) for x in pd.to_datetime(df.t.iloc[[0, -1]], unit="s")])


COLS = ["bo", "bh", "bl", "bc", "ao", "ah", "al", "ac"]


def check_dates():
    """AMENDMENT_1, 5.8: the Wednesday of the week with the second Monday of March, 2012 to 2022."""
    for y in range(2012, 2023):
        d = dt.datetime(y, 3, 1); yield d + dt.timedelta(days=(7 - d.weekday()) % 7 + 7 + 2)


def check_hours():
    """UTC starts of the hours 00, 04, 10 and 16 server time on those dates."""
    for d in check_dates():
        for h in (0, 4, 10, 16): yield int((pd.Timestamp(d) + pd.Timedelta(hours=h - 7)).tz_localize("America/New_York").timestamp())


def tick_file(pair, epoch):
    d = dt.datetime.fromtimestamp(epoch, UTC); return f"{BASE}/{pair}/{d.year}/{d.month-1:02d}/{d.day:02d}/{d.hour:02d}h_ticks.bi5", TICKS / pair / f"{d:%Y%m}" / f"{d:%Y%m%d}_{d.hour:02d}.bi5"


def check(pair):
    """AMENDMENT_1, 5.8 and AMENDMENT_2, section 4: do the final hourly candles say the same as the raw ticks? All eight prices within 0.1 pip. Pass: at most 1 of 44 hours fails."""
    c = pd.read_parquet(H1 / f"{pair}.parquet").set_index("t"); pt = POINT[pair]; out = []; hours = list(check_hours()); fetch([tick_file(pair, h) for h in hours], label=f"{pair} check ticks")
    for h in hours:
        p = tick_file(pair, h)[1]; a = _unpack(p, TICK) if p.exists() else np.empty(0, TICK); r = {"hour_utc": f"{dt.datetime.fromtimestamp(h, UTC):%Y-%m-%d %H:%M}", "ticks": len(a)}
        if len(a) and h in c.index:
            a = a[np.argsort(a["ms"], kind="stable")]; b, k = a["bid"].astype("f8") * pt, a["ask"].astype("f8") * pt
            d = np.abs(np.array([b[0], b.max(), b.min(), b[-1], k[0], k.max(), k.min(), k[-1]]) - c.loc[h, COLS].to_numpy("f8")) / (10 * pt); r |= {"worst_difference_pips": round(float(d.max()), 3), "match": bool((d < 0.1001).all())}
        else: r |= {"match": not len(a) and h not in c.index, "note": "missing on one side" if len(a) or h in c.index else "no trading on both sides"}
        out.append(r)
    bad = sum(not r["match"] for r in out); rep = {"pair": pair, "ticks_read": sum(r["ticks"] for r in out), "hours_checked": len(out), "hours_failed": bad, "pass": bad <= 1, "hours": out}
    (ROOT / f"tick_check_{pair}.json").write_text(json.dumps(rep, indent=1)); print({k: v for k, v in rep.items() if k != "hours"}, [r for r in out if not r["match"]][:4], flush=True); return rep


def paircheck(pair, res=60):
    """Protocol 1.7 and AMENDMENT_1, 5.5 and 5.7. A pair fails if more than 1% of its H4 bars or hours are missing. Crossed or impossible hours above 0.1% stop everything."""
    d = H1 if res == 60 else M1; srv = server_epoch(pd.read_parquet(d / f"{pair}.parquet", columns=["t"]).t.to_numpy()); meta = json.loads((d / f"{pair}.json").read_text())
    days = [x for x in pd.bdate_range("2012-01-02", allowed_end()) if (x.month, x.day) not in ((12, 25), (1, 1))]; rep = {"pair": pair, "candles": "H1" if res == 60 else "M1"}; ok = True
    for name, n in (("h4", 6), ("h1", 24)):
        z = 86400 // n; have = set(np.unique(srv // z).tolist()); miss = [f"{x:%Y-%m-%d} {k * 24 // n:02d}:00" for x in days for k in range(n) if int(x.timestamp()) // z + k not in have]
        rep |= {f"{name}_expected": n * len(days), f"{name}_missing": len(miss), f"{name}_missing_share": round(len(miss) / (n * len(days)), 5), f"{name}_missing_list": miss}; ok &= len(miss) <= 0.01 * n * len(days)
    bad = (meta["impossible_bars_dropped"] + meta["crossed_quotes_dropped"]) / max(1, len(srv)); rep |= {"removed_share": round(bad, 6), "removed_share_ok": bad <= 0.001, "pass": bool(ok)}
    (ROOT / f"pair_check_{'m1_' if res == 1 else ''}{pair}.json").write_text(json.dumps(rep, indent=1)); print({k: v for k, v in rep.items() if not k.endswith("_list")}, flush=True)
    if res == 60 and bad > 0.001: raise RuntimeError("more than 0.1% of hours removed: back to the judge (5.5)")
    return rep


def log():
    """The data log the user asked for: source, pair, dates, rows, download date, missing periods, and a hash of the raw files."""
    recs = []
    for kind, raw, built, what in (("H1", HOURS, H1, "hourly BID and ASK candle files"), ("M1", CAND, M1, "one-minute BID and ASK candle files")):
        for f in sorted(built.glob("*.parquet")):
            pair = f.stem; files = sorted((raw / pair).rglob("*.bi5")); h = hashlib.sha256()
            for x in files: h.update(x.name.encode()); h.update(x.read_bytes())
            meta = json.loads(f.with_suffix(".json").read_text()); t = pd.read_parquet(f, columns=["t"]).t.to_numpy(); step = 3600 if kind == "H1" else 60; gaps = []
            for i in np.flatnonzero(np.diff(t) > 3600 + step * (kind == "H1")):
                a, b = (dt.datetime.fromtimestamp(int(x), UTC) for x in (t[i] + step, t[i + 1]))
                if not (a.weekday() in (4, 5) and b.weekday() == 6 and b - a < dt.timedelta(hours=50.5)): gaps.append(f"{a:%Y-%m-%d %H:%M} -> {b:%Y-%m-%d %H:%M} ({(b-a).total_seconds()/3600:.1f} h)")
            (ROOT / f"gaps_{kind}_{pair}.txt").write_text("\n".join(gaps)); g = lambda n: f"{dt.datetime.fromtimestamp(int(n), UTC):%Y-%m-%d %H:%M}"
            recs.append({"source": f"Dukascopy datafeed, {what}", "candles": kind, "pair": pair, "first_utc": g(t[0]), "last_utc": g(t[-1]), "files": len(files), "empty_files": sum(x.stat().st_size == 0 for x in files), "rows": len(t),
                         "download_date_utc": f"{dt.datetime.fromtimestamp(max(x.stat().st_mtime for x in files), UTC):%Y-%m-%d}", "gaps_not_weekend": len(gaps), "longest_gaps": "; ".join(sorted(gaps, key=lambda x: -float(x.split("(")[1].split()[0]))[:3]),
                         "filler_rows_dropped": meta.get("filler_hours_dropped", meta.get("padded_minutes_dropped")), "impossible_dropped": meta["impossible_bars_dropped"], "crossed_dropped": meta["crossed_quotes_dropped"], "sha256_of_raw_files": h.hexdigest()})
    with open(ROOT / "data_log.csv", "w", newline="") as f: w = csv.DictWriter(f, fieldnames=list(recs[0])); w.writeheader(); w.writerows(recs)
    print(pd.DataFrame(recs).drop(columns=["source", "sha256_of_raw_files", "longest_gaps"]).to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices="hours buildhours candles retry build check paircheck paircheckm1 log".split())
    ap.add_argument("pair", nargs="?"); ap.add_argument("start", nargs="?"); ap.add_argument("end", nargs="?")
    a = ap.parse_args(); D = dt.datetime.fromisoformat; P = PAIRS if a.pair in ("ALL", None) else a.pair.split(",")
    if a.cmd in ("hours", "candles"):
        n = fetch([j for p in P for j in (hour_jobs if a.cmd == "hours" else candle_jobs)(p, D(a.start), D(a.end))], label=f"{a.pair} {a.cmd}"); sys.exit(1 if n.get("error") else 0)
    elif a.cmd == "retry":                                                 # protocol 1.6: empty weekday files are asked for again
        d = lambda p: dt.datetime.strptime(p.stem[:8], "%Y%m%d"); E = [p for p in (CAND / a.pair).rglob("*.bi5") if p.stat().st_size == 0 and d(p).weekday() < 5]
        fetch([(f"{BASE}/{a.pair}/{d(p).year}/{d(p).month-1:02d}/{d(p).day:02d}/{p.stem[9:]}_candles_min_1.bi5", p) for p in E], again=True, label=f"{a.pair} retry")
    elif a.cmd == "log": log()
    elif a.cmd == "paircheckm1": paircheck("EURUSD", 1)
    else: [{"buildhours": build_hours, "build": build, "check": check, "paircheck": paircheck}[a.cmd](p) for p in P]

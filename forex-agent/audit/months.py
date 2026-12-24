"""Raw files, the month check, the rebuild and the tick checks (AMENDMENT_2). Used by audit.py.

Written from the rulings only ("P" = PROTOCOL, "A" = AMENDMENT_1, "B" = AMENDMENT_2, "I" = INTERPRETATIONS, "Q" = QUESTIONS.md).
A file that is not on disk is NOT_HERE. It is never read as "no trading".
"""
import csv
import datetime as dt
import functools
import json
import lzma
import os
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
PAIRS = ["AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"]     # alphabetical: also the tie-break of P 3.10
ALL_MONTHS = [f"{y}{m:02d}" for y in range(2012, 2027) for m in range(1, 13)]       # B 3.1: numbers 1 to 180
MONTHS = ALL_MONTHS[:125]                                                # development: January 2012 to May 2022
SIDES = ("BID", "ASK")
UTC, NEW_YORK = dt.timezone.utc, ZoneInfo("America/New_York")
DEV_END = dt.datetime(2022, 5, 31, 21, tzinfo=UTC)                       # A 5.1: nothing at or after this is used
EXAM_END = dt.datetime(2026, 12, 18, 22, tzinfo=UTC)                     # A 5.2, 7.1: 24:00 server on 18 December 2026


class SCOPE:
    """What may be read. Only open_lock() can widen it."""
    end, months = DEV_END, MONTHS


LOCK_LOG = os.path.join(DATA, "LOCK_LOG.jsonl")

REC = np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"), ("h", ">u4"), ("v", ">f4")])
TICK = np.dtype([("ms", ">u4"), ("ask", ">u4"), ("bid", ">u4"), ("av", ">f4"), ("bv", ">f4")])
HOUR = np.dtype([("t", "i8"), ("o", "i8"), ("c", "i8"), ("l", "i8"), ("h", "i8"), ("v", "f8")])
OHLC = ("o", "h", "l", "c")

HAVE, EMPTY, ASK_AGAIN, NOT_HERE = "data", "empty", "empty, must be asked again", "not here yet"
CLEAN, FAULTY, JUDGE = "clean", "FAULTY", "BACK TO JUDGE"
BUILT = "built from minutes"                                             # December 2026 only (A 7.2, B 8.5)
POINT = 1                  # 0.1 pip = 1 point of the raw files, for all six pairs
MAX_FAULTY = 24            # B 5.3


# ---------------------------------------------------------------- the lock
def lock_events():
    if not os.path.exists(LOCK_LOG):
        return []
    with open(LOCK_LOG) as f:
        return [json.loads(line) for line in f if line.strip()]


def open_lock(event):
    """'opened' lets the month check read the locked files, 'result' lets the exam be repeated (P 9.1, 9.8)."""
    seen = [e.get("event") for e in lock_events()]
    if "opened" not in seen or event not in seen:
        raise SystemExit(f"LOCKED: data/LOCK_LOG.jsonl has no event '{event}' yet (it has {seen})")
    SCOPE.end, SCOPE.months = EXAM_END, ALL_MONTHS


# ---------------------------------------------------------------- files
@functools.lru_cache(None)
def empty_answers():
    """Times at which the server gave an empty file, by address, from the download log."""
    out, path = {}, os.path.join(DATA, "manifest.jsonl")
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:                                       # the last line may be half written
                    continue
                if d.get("bytes") == 0 or "empty" in str(d.get("result", "")).lower():
                    out.setdefault(d["url"].split("/datafeed/", 1)[-1], []).append(dt.datetime.fromisoformat(d["utc"]))
    return out


def stays_empty(url):
    """P 1.6: asked once and then 3 more times, at least one hour apart."""
    n, last = 0, None
    for t in sorted(empty_answers().get(url, [])):
        if last is None or (t - last).total_seconds() >= 3540:
            n, last = n + 1, t
    return n >= 4


def read_raw(path, url, dtype):
    full = os.path.join(DATA, path)
    if os.path.exists(full) and os.path.getsize(full):
        with open(full, "rb") as f:
            raw = lzma.decompress(f.read())
        if len(raw) % dtype.itemsize:
            raise SystemExit(f"damaged file: {path}")
        if raw:
            return HAVE, np.frombuffer(raw, dtype)
    elif not os.path.exists(full) and url not in empty_answers():
        return NOT_HERE, None
    return (EMPTY if stays_empty(url) else ASK_AGAIN), None


def month_start(month):
    return dt.datetime(int(month[:4]), int(month[4:]), 1, tzinfo=UTC)


def month_of(day):
    return f"{day:%Y%m}"


def month_days(month):
    d, out = month_start(month).date(), []
    while month_of(d) == month:
        out.append(d)
        d += dt.timedelta(1)
    return out


def utc_of_server(day, hour):
    """Server clock = New York + 7 hours."""
    ny = dt.datetime(day.year, day.month, day.day, hour) - dt.timedelta(hours=7)
    return ny.replace(tzinfo=NEW_YORK).astimezone(UTC)


def server_weekday(u):
    return (u.astimezone(NEW_YORK).replace(tzinfo=None) + dt.timedelta(hours=7)).weekday() < 5


# ---------------------------------------------------------------- three sources of one hour
@functools.lru_cache(None)
def hourly(pair, month, side):
    """The source's hourly file, one row per UTC hour of the month (volume 0 = no real hour)."""
    start = month_start(month)
    state, a = read_raw(f"raw_hours/{pair}/{month}_{side}.bi5",
                        f"{pair}/{start:%Y}/{start.month - 1:02d}/{side}_candles_hour_1.bi5", REC)
    if state != HAVE:
        return state, None
    out = blank(24 * len(month_days(month)))
    out["v"] = -1                                                        # not even a filler row in the file
    t = a["t"].astype(np.int64)
    if (t % 3600).any() or (np.diff(t) <= 0).any() or t[-1] >= 3600 * len(out):
        raise SystemExit(f"{pair} {month} {side}: hours out of order, repeated or outside the month")
    for f in ("o", "c", "l", "h", "v"):
        out[f][t // 3600] = a[f]
    return HAVE, out


def blank(n):
    out = np.zeros(n, HOUR)
    out["t"] = 3600 * np.arange(n)
    return out


@functools.lru_cache(None)
def minute_hours(pair, day, side):
    """B 3.3: 24 UTC hours from one side's minutes with volume above zero."""
    guard(day)
    state, a = read_raw(f"raw_candles/{pair}/{day:%Y}/{day:%Y%m%d}_{side}.bi5",
                        f"{pair}/{day:%Y}/{day.month - 1:02d}/{day.day:02d}/{side}_candles_min_1.bi5", REC)
    if state != HAVE:
        return state, None
    t = a["t"].astype(np.int64)
    if (np.diff(t) <= 0).any() or t[-1] >= 86400:
        raise SystemExit(f"{pair} {day} {side}: minutes out of order, repeated or outside the day")
    out, a = blank(24), a[a["v"] > 0]
    if len(a):
        h = a["t"].astype(np.int64) // 3600
        at = np.flatnonzero(np.r_[True, np.diff(h) > 0])
        k = h[at]
        out["o"][k] = a["o"][at]
        out["c"][k] = a["c"][np.r_[at[1:], len(a)] - 1]
        out["h"][k] = np.maximum.reduceat(a["h"].astype(np.int64), at)
        out["l"][k] = np.minimum.reduceat(a["l"].astype(np.int64), at)
        out["v"][k] = np.add.reduceat(a["v"].astype(np.float64), at)
    return HAVE, out


@functools.lru_cache(None)
def tick_hour(pair, u):
    """One UTC hour from raw ticks: {side: row}."""
    guard(u)
    state, a = read_raw(f"raw_ticks/{pair}/{u:%Y%m}/{u:%Y%m%d_%H}.bi5",
                        f"{pair}/{u:%Y}/{u.month - 1:02d}/{u.day:02d}/{u:%H}h_ticks.bi5", TICK)
    if state != HAVE:
        return state, None
    if (np.diff(a["ms"].astype(np.int64)) < 0).any() or a["ms"][-1] >= 3600000:
        raise SystemExit(f"{pair} {u}: ticks out of order")
    out = {}
    for side, f in (("BID", "bid"), ("ASK", "ask")):
        r, p = blank(1)[0], a[f].astype(np.int64)
        r["o"], r["h"], r["l"], r["c"], r["v"] = p[0], p.max(), p.min(), p[-1], len(p)
        out[side] = r
    return HAVE, out


def guard(day):
    day = day.date() if isinstance(day, dt.datetime) else day
    if not dt.date(2012, 1, 1) <= day <= SCOPE.end.date():
        raise SystemExit(f"LOCKED DATE asked for: {day}")


def gap(a, b):
    """Largest difference of the four prices, in points."""
    return np.max([np.abs(a[f] - b[f]) for f in OHLC], axis=0)


# ---------------------------------------------------------------- the month check (B 3)
def check_day(n):
    """B 3.1. n = 1 is January 2012."""
    y, m = 2012 + (n - 1) // 12, (n - 1) % 12 + 1
    day = next(d for d in (dt.date(y, m, k) for k in range(8, 15)) if d.weekday() == (n - 1) % 4)
    return day, "BID" if n % 2 else "ASK"


def day_check(pair, day, side):
    """B 3.3. Returns state, hours that at least one source has, hours that both have, wrong hours."""
    state, m = minute_hours(pair, day, side)
    if state != HAVE:
        return state, 0, 0, []
    state, h = hourly(pair, month_of(day), side)
    if state in (NOT_HERE, ASK_AGAIN):
        return "hourly file " + state, 0, 0, []
    h = blank(24) if state == EMPTY else h[24 * (day.day - 1):24 * day.day]
    usable = np.array([dt.datetime(day.year, day.month, day.day, k, tzinfo=UTC) < SCOPE.end for k in range(24)])
    in_m, in_h = (m["v"] > 0) & usable, (h["v"] > 0) & usable
    wrong = (in_m != in_h) | (in_m & in_h & (gap(m, h) > POINT))
    return HAVE, int((in_m | in_h).sum()), int((in_m & in_h).sum()), np.flatnonzero(wrong).tolist()


@functools.lru_cache(None)
def minutes_on_disk(pair):
    """{month: (day, side) of every one-minute file on disk}, inside the dates that may be read."""
    out, root = {}, os.path.join(DATA, "raw_candles", pair)
    for folder, _, names in os.walk(root):
        for name in names:
            if name.endswith(".bi5") and name[:6] in SCOPE.months:
                day = dt.datetime.strptime(name[:8], "%Y%m%d").date()
                if day <= SCOPE.end.date():
                    out.setdefault(name[:6], []).append((day, name[9:-4]))
    return out


def tick_check_hours(year):
    """A 5.8: Wednesday of the week of March's second Monday; 00:00, 04:00, 10:00 and 16:00 server."""
    monday = next(d for d in (dt.date(year, 3, k) for k in range(8, 15)) if d.weekday() == 0)
    return [utc_of_server(monday + dt.timedelta(2), h) for h in (0, 4, 10, 16)]


def ticks_match(pair, u, rows):
    """rows = {side: row or None}. True or False, or a state that is not an answer."""
    state, tick = tick_hour(pair, u)
    if state != HAVE:
        return state
    return all(rows[s] is not None and rows[s]["v"] > 0 and gap(rows[s], tick[s]) <= POINT for s in SIDES)


def raw_rows(pair, u):
    k, out = 24 * (u.day - 1) + u.hour, {}
    for s in SIDES:
        state, h = hourly(pair, month_of(u), s)
        out[s] = h[k] if state == HAVE else None
    return out


def month_row(pair, n):
    """B 3.1 to 3.6 for one month."""
    month = ALL_MONTHS[n - 1]
    day, side = check_day(n)
    state, some, both, wrong = day_check(pair, day, side)
    if state == EMPTY or (state == HAVE and some < 20):                  # B 3.5, I 36
        day += dt.timedelta(7)
        state, some, both, wrong = day_check(pair, day, side)
        if state == EMPTY or (state == HAVE and some < 20):
            state = JUDGE
    r = dict(pair=pair, n=n, month=month, date=day.isoformat(), side=side, hours_compared=some, both_have=both,
             wrong_hours=len(wrong), disk_files=0, disk_hours=0, disk_wrong=0, tick_failed=0)
    for d, s in minutes_on_disk(pair).get(month, []):                    # B 3.6, second point; locked months too (I 33)
        st, a, _, w = day_check(pair, d, s)
        if st == HAVE:
            r["disk_files"] += 1
            r["disk_hours"] += a
            r["disk_wrong"] += len(w)
    if month[4:] == "03" and month in MONTHS:                            # B 3.6, first point: development only (I 33)
        for u in tick_check_hours(int(month[:4])):
            ok = ticks_match(pair, u, raw_rows(pair, u))
            if ok is False:
                r["tick_failed"] += 1
            elif ok is not True and state == HAVE:
                state = f"tick file {ok}"
    r["status"] = FAULTY if wrong or r["disk_wrong"] or r["tick_failed"] else CLEAN if state == HAVE else state
    return r


@functools.lru_cache(None)
def frozen_list():
    """B 6.3: from the first contest run the development list is frozen. {(pair, month): status}"""
    path = os.path.join(HERE, "months_frozen.csv")
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return {(r["pair"], r["month"]): r["status"] for r in csv.DictReader(f)}


def month_check(pair):
    """The 125 development months. A one-minute file that arrives after the freeze changes nothing."""
    table = [month_row(pair, n) for n in range(1, len(MONTHS) + 1)]
    for r in table:
        r["status"] = frozen_list().get((pair, r["month"]), r["status"])
    return table


def december_is_whole(pair):
    """A 7.2: does the hourly file of December 2026 reach the last hour of 18 December, on both sides?"""
    last = EXAM_END - dt.timedelta(hours=1)
    rows = raw_rows(pair, last)
    return all(rows[s] is not None and rows[s]["v"] > 0 for s in SIDES)


def locked_check(pair):
    """B 8.2, 8.5: months 126 to 180."""
    table = []
    for n in range(len(MONTHS) + 1, len(ALL_MONTHS) + 1):
        if n == len(ALL_MONTHS) and not december_is_whole(pair):
            day, side = check_day(n)
            table.append(dict(pair=pair, n=n, month=ALL_MONTHS[-1], date=day.isoformat(), side=side, hours_compared=0,
                              both_have=0, wrong_hours=0, disk_files=0, disk_hours=0, disk_wrong=0, tick_failed=0, status=BUILT))
        else:
            table.append(month_row(pair, n))
    return table


def pairs_by_limit(tables):
    """B 5.3 and 5.4. Returns {pair: reason it stays or ''}."""
    n = {p: sum(r["status"] == FAULTY for r in t) for p, t in tables.items()}
    keep = {p: f"{n[p]} faulty" for p in n if n[p] <= MAX_FAULTY}
    if "EURUSD" in n and "EURUSD" not in keep:
        keep["EURUSD"] = f"{n['EURUSD']} faulty, kept by 5.4 (EURUSD)"
    for p in sorted((p for p in n if p not in keep), key=lambda p: (n[p], p)):
        if len(keep) < 4:
            keep[p] = f"{n[p]} faulty, kept by 5.4 (fewer than four)"
    return {p: keep.get(p, "") for p in n}


# ---------------------------------------------------------------- the rebuild (B 5)
def rebuild(pair, month):
    """B 5.1, 5.2, 5.6. Returns {side: rows}, files still needed, day-sides built from ticks.

    A day whose file is not on disk gets no rows at all and is listed, so nobody can take it for a closed market."""
    rows, need, from_ticks = {}, [], []
    for side in SIDES:
        parts = []
        for day in month_days(month):
            if day.weekday() == 5 or day > SCOPE.end.date():             # A 7.2: December 2026 stops on the 18th
                continue
            state, a = minute_hours(pair, day, side)
            if state == EMPTY:
                a, lack = day_from_ticks(pair, day, side)
                need += [x for x in lack if x not in need]
                from_ticks.append(f"{day} {side}")
            elif state != HAVE:
                need.append(f"{day} {side} minutes: {state}")
                continue
            a = a.copy()
            a["t"] += 86400 * (day.day - 1)
            parts.append(a)
        rows[side] = np.concatenate(parts) if parts else blank(0)
    return rows, need, from_ticks


def day_from_ticks(pair, day, side):
    out, need = blank(24), []
    for k in range(24):
        u = dt.datetime(day.year, day.month, day.day, k, tzinfo=UTC)
        if u >= SCOPE.end or not server_weekday(u):                            # those hours are dropped anyway (I 1)
            continue
        state, tick = tick_hour(pair, u)
        if state == HAVE:
            t = out["t"][k]
            out[k] = tick[side]
            out["t"][k] = t
        elif state != EMPTY:
            need.append(f"{u:%Y-%m-%d %H}h ticks: {state}")
    return out, need


def proof_hour(month):
    """B 5.5: 16:00 server on the check date of 3.1 (not on the date moved by 3.5)."""
    return utc_of_server(check_day(ALL_MONTHS.index(month) + 1)[0], 16)


# ---------------------------------------------------------------- slow second version, for selfcheck
def slow_hours(pair, day, side):
    _, a = read_raw(f"raw_candles/{pair}/{day:%Y}/{day:%Y%m%d}_{side}.bi5", "", REC)
    out = {}
    for t, o, c, l, h, v in a.tolist():
        if v > 0:
            k = t // 3600
            if k not in out:
                out[k] = [o, h, l, c]
            else:
                out[k] = [out[k][0], max(out[k][1], h), min(out[k][2], l), c]
    return out

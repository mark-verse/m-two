"""Strategy C, one test on development prices only (AMENDMENT_1 section 4, RULING_3 section 4).

The locked exam is open now, so the ordinary programs would read dates after 31 May 2022. C may never use them. This wrapper
puts the end date back to 31 May 2022 for every step and then calls the same, unchanged programs.

  python -m fxlab.clocktest retry      asks again for empty weekday files (PROTOCOL 1.6: 3 times, at least 1 hour apart)
  python -m fxlab.clocktest build      raw one-minute files -> data/m1/EURUSD.parquet, pair check
  python -m fxlab.clocktest run        the one run (contest.py --clock). Refuses while files or checks are missing
"""
import json, sys
import datetime as dt
import pandas as pd
from . import contest as C, dukascopy as D, market as K

K.allowed_end = D.allowed_end = lambda: K.DEV_END                           # load(), build(), paircheck() look this name up when they run


def missing():
    return [p for _, p in D.candle_jobs("EURUSD", dt.datetime(2012, 1, 1), dt.datetime(2022, 6, 1)) if not p.exists()]


TRIES = K.DATA / "clock_empty_tries.json"


def empty():
    """Weekday files that came back empty. 25 December and 1 January are closed days (PROTOCOL 1.7)."""
    d = lambda p: dt.datetime.strptime(p.stem[:8], "%Y%m%d")
    return [(u, p) for u, p in D.candle_jobs("EURUSD", dt.datetime(2012, 1, 1), dt.datetime(2022, 6, 1)) if p.exists() and p.stat().st_size == 0 and d(p).weekday() < 5 and (d(p).month, d(p).day) not in ((12, 25), (1, 1))]


def retry():
    t = json.loads(TRIES.read_text()) if TRIES.exists() else []; now = dt.datetime.now(dt.UTC)
    if t and now - dt.datetime.fromisoformat(t[-1]) < dt.timedelta(hours=1): print("wait: the last request was less than 1 hour ago"); return
    D.fetch(empty(), again=True, label="EURUSD empty files"); TRIES.write_text(json.dumps(t + [now.isoformat(timespec="seconds")]))


if __name__ == "__main__":
    n = missing(); print("one-minute files still missing:", len(n)); assert not n, "files missing: do not run C yet"
    if sys.argv[1] == "retry": retry(); sys.exit()
    e = empty(); k = len(json.loads(TRIES.read_text())) if TRIES.exists() else 0; print("empty weekday files:", [p.name for _, p in e], "asked again:", k, "times"); assert not e or k >= 3, "PROTOCOL 1.6: run `retry` 3 times, at least 1 hour apart"
    if sys.argv[1] == "build": D.build("EURUSD"); D.paircheck("EURUSD", 1)
    if sys.argv[1] == "run":
        assert json.loads((K.DATA / "pair_check_m1_EURUSD.json").read_text())["pass"], "pair check failed"
        t = pd.read_parquet(D.M1 / "EURUSD.parquet", columns=["t"]).t.max(); assert dt.datetime.fromtimestamp(int(t), dt.UTC) < dt.datetime(2022, 5, 31, 21, tzinfo=dt.UTC), "locked minutes in the file"
        sys.argv = ["contest", "--clock"]; C.main()

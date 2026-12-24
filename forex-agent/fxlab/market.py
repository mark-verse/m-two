"""Real M1 bid/ask candles on the server clock, bars, costs and swap. Follows judge/PROTOCOL.md sections 1 to 4 and AMENDMENT_1.md.

Server time = New York + 7 hours (IANA time zones). Weekends are removed, so every server day has exactly 1440 grid
minutes. A minute without a recorded candle is NaN. It is never filled in.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
F = ["bo", "bh", "bl", "bc", "ao", "ah", "al", "ac"]
PAIRS = ["AUDUSD", "EURUSD", "GBPUSD", "NZDUSD", "USDCAD", "USDJPY"]           # alphabetical: decides ties (3.10)
DEV_START, DEV_END, LOCK_START, LOCK_END = "2012-01-01", "2022-05-31", "2022-06-10", "2026-12-18"   # AMENDMENT_1: 1 to 9 June 2022 belong to no test
LOCK_LOG = DATA / "LOCK_LOG.jsonl"
DAY = 1440


def allowed_end():
    """The last server date anyone may read. It moves only after exam.py has written an opening into LOCK_LOG."""
    return LOCK_END if LOCK_LOG.exists() and '"event": "opened"' in LOCK_LOG.read_text() else DEV_END


def usable_pairs():
    """Pairs that passed every data check of AMENDMENT_1, section 5, and of AMENDMENT_2. Refuses to go on while a check is missing."""
    ok = []; month = json.loads((DATA / "month_check.json").read_text())["pairs"]
    for p in PAIRS:
        r = [json.loads((DATA / f"{n}_{p}.json").read_text())["pass"] for n in ("pair_check", "tick_check")] + [month[p]["pass"]]
        if all(r): ok.append(p)
    if len(ok) < 4 or "EURUSD" not in ok: raise RuntimeError(f"only {ok} passed the data checks: back to the judge (5.10)")
    return ok


def pip(pair): return 0.01 if pair.endswith("JPY") else 0.0001


def server_epoch(utc_seconds):
    ix = pd.DatetimeIndex(pd.to_datetime(np.asarray(utc_seconds), unit="s", utc=True)).tz_convert("America/New_York")
    return ix.tz_localize(None).as_unit("s").asi8 + 7 * 3600


@dataclass
class Market:
    pairs: list
    t: np.ndarray                    # UTC epoch seconds of each grid minute
    srv: np.ndarray                  # server epoch seconds of each grid minute
    day: np.ndarray                  # server-day number, 0..N-1
    dates: pd.DatetimeIndex
    px: np.ndarray                   # [pair, 8 fields, minute]
    conv: np.ndarray                 # USD per 1 unit of the quote currency, NaN where no candle
    lon: np.ndarray = None           # minute of day, London
    ny: np.ndarray = None
    meta: dict = field(default_factory=dict)
    res: int = 1                     # minutes per recorded candle: 1, or 60 when built from hourly files

    def d(self, date): return int(self.dates.searchsorted(pd.Timestamp(date)))      # first server day on or after `date`
    def ix(self, date): return self.d(date) * DAY


def _minute_of_day(t, tz):
    ix = pd.DatetimeIndex(pd.to_datetime(t, unit="s", utc=True)).tz_convert(tz); return (ix.hour * 60 + ix.minute).to_numpy("i4")


def load(pairs=PAIRS, start=DEV_START, end=None, folder=None, res=1):
    """`end` = last server date, inclusive. Refuses any date after allowed_end(). A broker folder (demo replay) may only be read
    after the exam has opened the lock, so that it cannot be a side door into the locked dates."""
    end = pd.Timestamp(end or allowed_end())
    if folder and allowed_end() != LOCK_END: raise PermissionError("broker history may be read only after the locked exam")
    if not folder and end > pd.Timestamp(allowed_end()): raise PermissionError(f"{end.date()} is locked. Last readable date: {allowed_end()}")
    folder = Path(folder or DATA / ("m1" if res == 1 else "h1"))   # an hourly candle sits on the first minute of its hour
    a = int(pd.Timestamp(start, tz="UTC").timestamp()) - 2 * 86400; b = int(end.tz_localize("UTC").timestamp()) + 2 * 86400
    t = np.arange(a, b, 60, dtype="i8"); srv = server_epoch(t); d = srv // 86400
    lo, hi = (int(pd.Timestamp(x).timestamp()) // 86400 for x in (start, end))
    keep = ((d + 3) % 7 < 5) & (d >= lo) & (d <= hi); t, srv, d = t[keep], srv[keep], d[keep]
    u, day = np.unique(d, return_inverse=True)
    assert len(t) == len(u) * DAY and (np.bincount(day) == DAY).all(), "a server day does not have 1440 minutes"
    px = np.full((len(pairs), 8, len(t)), np.nan); outside = {}
    for k, p in enumerate(pairs):
        df = pd.read_parquet(folder / f"{p}.parquet", columns=["t"] + F, filters=[("t", ">=", int(t[0])), ("t", "<=", int(t[-1]))])
        x = df.t.to_numpy(); pos = np.minimum(np.searchsorted(t, x), len(t) - 1); ok = t[pos] == x; outside[p] = int((~ok).sum())
        for f, c in enumerate(F): px[k, f, pos[ok]] = df[c].to_numpy()[ok]
    conv = np.ones((len(pairs), len(t)))
    for k, p in enumerate(pairs):
        if p[:3] == "USD": conv[k] = 2 / (px[k, 0] + px[k, 4])
        else: conv[k] = np.where(np.isnan(px[k, 0]), np.nan, 1.0)
    return Market(list(pairs), t, srv, day.astype("i8"), pd.DatetimeIndex(pd.to_datetime(u * 86400, unit="s")), px, conv,
                  _minute_of_day(t, "Europe/London"), _minute_of_day(t, "America/New_York"), {"candles_outside_weekdays": outside}, res)


def bars(m, k, minutes):
    """Completed BID bars. close_ix = grid minute at which the bar has just closed (its first minute is not part of the bar)."""
    key = np.arange(len(m.t)) // minutes; idx = np.flatnonzero(~np.isnan(m.px[k, 3])); kk = key[idx]
    s = np.flatnonzero(np.r_[True, kk[1:] != kk[:-1]]); e = np.r_[s[1:], len(kk)] - 1; bid = m.px[k][:4, idx]
    return pd.DataFrame({"key": kk[s], "first": idx[s], "close_ix": (kk[s] + 1) * minutes, "day": m.day[idx[s]],
                         "o": bid[0][s], "h": np.maximum.reduceat(bid[1], s), "l": np.minimum.reduceat(bid[2], s), "c": bid[3][e], "n": e - s + 1})


def true_range(b):
    pc = b.c.shift(); return pd.concat([b.h - b.l, (b.h - pc).abs(), (b.l - pc).abs()], axis=1).max(axis=1).where(pc.notna())


def atr(b, n): return true_range(b).rolling(n).mean()


@dataclass
class Costs:
    name: str = "normal"
    comm_side: float = 3.5
    slip_mkt_pips: float = 0.2
    slip_stop_pips: float = 0.5
    quiet_mult: float = 6.0              # 3.0 pips normal, 6.0 stress, for stops hit 22:30 to 01:30 server
    swap_cut: float = 0.008
    widen: float = 0.0                   # share of the minute's opening spread added to each side


BASE = Costs()
STRESS = Costs("stress", 5.25, 0.4, 1.0, 6.0, 0.015, 0.25)


def priced(m, c):
    if not c.widen: return m.px
    w = c.widen * (m.px[:, 4:5] - m.px[:, 0:1]); return np.concatenate([m.px[:, :4] - w, m.px[:, 4:] + w], axis=1)


def last_mid(m, k):
    """(mid at open, mid at close) of every minute. Where no candle exists: the last real closing mid before it."""
    o = (m.px[k, 0] + m.px[k, 4]) / 2; c = pd.Series((m.px[k, 3] + m.px[k, 7]) / 2).ffill().to_numpy()
    return np.where(np.isnan(o), c, o), c


def swap_table(m, rates, c):
    """USD per lot for the night that ends when server day d begins: [pair, long/short, d]. MODELLED from recorded policy rates (% a year)."""
    r = rates.reindex(rates.index.union(m.dates)).ffill().reindex(m.dates) / 100; out = np.zeros((len(m.pairs), 2, len(m.dates)))
    for k, p in enumerate(m.pairs):
        end = last_mid(m, k)[1][DAY - 1::DAY]; usd = 1e5 * (end if p[3:] == "USD" else np.ones(len(end)))
        gap = (r[p[:3]] - r[p[3:]]).to_numpy(); L = usd * (gap - c.swap_cut) / 360; S = usd * (-gap - c.swap_cut) / 360
        out[k, 0, 1:] = np.nan_to_num(L[:-1]); out[k, 1, 1:] = np.nan_to_num(S[:-1])
    return out


def nights(m):
    """Nights charged at the first minute of each server day: 3 for the night ending Wednesday, else 1."""
    x = np.where(m.dates.weekday == 3, 3.0, 1.0); x[0] = 0; return x

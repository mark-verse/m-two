"""Second source: the European Central Bank's daily reference rates against our hourly prices. Development dates only.

  python -m fxlab.ecbcheck       # writes data/ecb_rates.csv (as downloaded), data/ecb_check.json, reports/ecb_check.csv
The ECB fixes one rate a day at about 14:15 Frankfurt time, against the euro, independently of Dukascopy.
Test: the ECB rate should lie inside our candle for 14:00 to 15:00 Frankfurt time. Pairs without the euro are divided from two ECB rates.
"""
import datetime as dt, hashlib, io, json
import numpy as np, pandas as pd, requests
from .market import DATA, ROOT, pip

URL = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY+AUD+CAD+NZD.EUR.SP00.A"; END = "2022-05-31"
CROSS = {"EURUSD": lambda e: e.USD, "GBPUSD": lambda e: e.USD / e.GBP, "AUDUSD": lambda e: e.USD / e.AUD, "NZDUSD": lambda e: e.USD / e.NZD, "USDJPY": lambda e: e.JPY / e.USD, "USDCAD": lambda e: e.CAD / e.USD}


def main():
    f = DATA / "ecb_rates.csv"
    if not f.exists():
        r = requests.get(URL, params=dict(startPeriod="2012-01-01", endPeriod=END, format="csvdata"), headers={"User-Agent": "research-downloader"}, timeout=90); r.raise_for_status(); f.write_bytes(r.content)
    e = pd.read_csv(f, parse_dates=["TIME_PERIOD"]).pivot(index="TIME_PERIOD", columns="CURRENCY", values="OBS_VALUE").dropna(); assert e.index.max() <= pd.Timestamp(END)
    rows = []; out = {"source": URL, "rows": int(e.size), "first": str(e.index[0].date()), "last": str(e.index[-1].date()), "downloaded_utc": f"{dt.datetime.fromtimestamp(f.stat().st_mtime, dt.timezone.utc):%Y-%m-%d %H:%M}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "pairs": {}}
    hour = pd.DatetimeIndex((e.index + pd.Timedelta(hours=14)).tz_localize("Europe/Berlin").tz_convert("UTC")).tz_localize(None)
    for p, fn in CROSS.items():
        h = pd.read_parquet(DATA / "h1" / f"{p}.parquet"); h = pick(h).reindex(hour); x = pd.DataFrame({"pair": p, "date": e.index, "ecb": fn(e).to_numpy(), "low": h.low.to_numpy(), "high": h.high.to_numpy()}); pp = pip(p)
        x["outside_pips"] = np.maximum(np.maximum(x.low - x.ecb, x.ecb - x.high), 0) / pp; x["from_middle_pips"] = (x.ecb - (x.low + x.high) / 2) / pp; rows.append(x); v = x.dropna()
        out["pairs"][p] = dict(days=len(x), days_without_our_candle=int(x.low.isna().sum()), inside=int((v.outside_pips <= 0.5).sum()), outside_over_5_pips=int((v.outside_pips > 5).sum()), outside_over_20_pips=int((v.outside_pips > 20).sum()), worst_pips=round(float(v.outside_pips.max()), 1), average_from_middle_pips=round(float(v.from_middle_pips.mean()), 2))
    pd.concat(rows).to_csv(ROOT / "reports" / "ecb_check.csv", index=False); (DATA / "ecb_check.json").write_text(json.dumps(out, indent=1)); print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, indent=1)); print(pd.DataFrame(out["pairs"]).T.to_string()); w = pd.concat(rows).sort_values("outside_pips", ascending=False); print(w.head(12).to_string(index=False))


def pick(h):
    """Low of the bid and high of the ask, by the hour's UTC start."""
    return pd.DataFrame({"low": h.bl.to_numpy(), "high": h.ah.to_numpy()}, index=pd.to_datetime(h.t, unit="s"))


if __name__ == "__main__": main()

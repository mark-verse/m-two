"""Recorded central bank policy rates, used only to MODEL the overnight swap (protocol section 4).

  python -m fxlab.rates      # writes data/policy_rates.csv and data/policy_rates.json (source, date, rows, checksum)
Source: BIS central bank policy rates. The euro column is replaced by the ECB's own deposit facility rate, as the protocol asks.
"""
import datetime as dt, hashlib, io, json
import pandas as pd, requests
from .market import DATA

AREA = {"US": "USD", "XM": "EUR", "GB": "GBP", "JP": "JPY", "AU": "AUD", "CA": "CAD", "NZ": "NZD"}
BIS = "https://stats.bis.org/api/v1/data/WS_CBPOL/D." + "+".join(AREA) + "/all?startPeriod=2011-12-01&format=csv"
ECB = "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?startPeriod=2011-12-01&format=csvdata"


def _get(url):
    r = requests.get(url, timeout=120); r.raise_for_status(); d = pd.read_csv(io.StringIO(r.text)); d.columns = [c.split(":")[0] for c in d.columns]
    return d, {"url": url, "utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "rows": len(d), "sha256": hashlib.sha256(r.content).hexdigest()}


def download():
    b, mb = _get(BIS); e, me = _get(ECB); b["area"] = b["REF_AREA"].astype(str).str.split(":").str[0]
    t = b.pivot_table(index="TIME_PERIOD", columns="area", values="OBS_VALUE").rename(columns=AREA); t.index = pd.to_datetime(t.index)
    x = e.set_index(pd.to_datetime(e.TIME_PERIOD)).OBS_VALUE; t = t.reindex(t.index.union(x.index)).sort_index(); t["EUR_BIS"] = t["EUR"]; t["EUR"] = x; t = t.ffill()
    miss = t.loc["2012-01-01":, list(AREA.values())].isna().sum(); assert miss.sum() == 0, miss
    DATA.mkdir(exist_ok=True); t.to_csv(DATA / "policy_rates.csv"); (DATA / "policy_rates.json").write_text(json.dumps([mb, me], indent=1))
    ch = t[list(AREA.values())]; print(ch[(ch != ch.shift()).any(axis=1)].iloc[::12].to_string()); print(len(t), "rows to", t.index[-1].date())


def load(): return pd.read_csv(DATA / "policy_rates.csv", index_col=0, parse_dates=True)


if __name__ == "__main__": download()

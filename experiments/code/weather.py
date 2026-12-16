"""Open-Meteo archive (ERA5-based, model era5_seamless = ERA5 + ERA5-Land) daily covariates at county centroids.

Variables: tmin, tmax, precipitation sum, max 10 m wind, max snow depth. Days are local calendar days
(timezone=auto) so they align with NFIRS local dates. 2018-12-01 to 2024-12-31.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR  # noqa: E402

OUT = os.path.join(SCR, "weather")
os.makedirs(OUT, exist_ok=True)
VARS = "temperature_2m_min,temperature_2m_max,precipitation_sum,wind_speed_10m_max,snow_depth_max"
BATCH = int(os.environ.get("OM_BATCH", "10"))


def fetch(batch, tag):
    path = os.path.join(OUT, f"b_{tag}.json")
    if os.path.exists(path):
        return "exists"
    q = {"latitude": ",".join(f"{x:.4f}" for x in batch.lat), "longitude": ",".join(f"{x:.4f}" for x in batch.lon),
         "start_date": "2018-12-01", "end_date": "2024-12-31", "daily": VARS, "timezone": "auto",
         "models": "era5_seamless"}
    url = "https://archive-api.open-meteo.com/v1/archive?" + urllib.parse.urlencode(q)
    for i in range(12):
        try:
            d = json.load(urllib.request.urlopen(url, timeout=300))
            if isinstance(d, dict):
                d = [d]
            json.dump({"fips": batch.fips.tolist(), "data": d}, open(path, "w"))
            return "ok"
        except urllib.error.HTTPError as e:
            body = e.read()[:300]
            print(tag, "HTTP", e.code, body, flush=True)
            if e.code == 429:
                time.sleep(65 if b"Minutely" in body else 600 if b"Hourly" in body else 3600)
            else:
                time.sleep(20)
        except Exception as e:
            print(tag, "err", e, flush=True)
            time.sleep(20)
    return "failed"


def assemble():
    rows = []
    for fn in sorted(os.listdir(OUT)):
        if not fn.startswith("b_"):
            continue
        b = json.load(open(os.path.join(OUT, fn)))
        for fips, d in zip(b["fips"], b["data"]):
            dd = pd.DataFrame(d["daily"])
            dd["fips"] = fips
            rows.append(dd)
    w = pd.concat(rows, ignore_index=True).rename(columns={
        "time": "date", "temperature_2m_min": "tmin", "temperature_2m_max": "tmax", "precipitation_sum": "precip",
        "wind_speed_10m_max": "wind", "snow_depth_max": "snow_depth"})
    w["date"] = pd.to_datetime(w.date)
    w.drop_duplicates(["fips", "date"]).to_parquet(os.path.join(SCR, "weather_daily.parquet"), index=False)
    return w


if __name__ == "__main__":
    if sys.argv[1:] == ["assemble"]:
        w = assemble()
        print(len(w), w.fips.nunique(), w.isna().mean().round(4).to_dict())
        sys.exit(0)
    need = pd.read_csv(sys.argv[1]).reset_index(drop=True)
    for i in range(0, len(need), BATCH):
        b = need.iloc[i:i + BATCH]
        s = fetch(b, f"{b.fips.iloc[0]}_{b.fips.iloc[-1]}")
        print(i, len(need), s, flush=True)

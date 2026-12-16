"""Open-Meteo archive (ERA5-based) daily covariates read from Open-Meteo's official open-data mirror
(s3://openmeteo, .om files) because the free archive API's rate limits (600/min, 5,000/h, 10,000/day weighted calls)
cannot serve ~300+ county centroids x 6 years within the budget.

Composition mirrors the API's era5_seamless model: ERA5-Land (0.1 deg) temperature_2m and snow_depth; ERA5
(0.25 deg) precipitation and 10 m wind components. Hourly UTC values at the nearest grid cell are aggregated to the
county's local calendar day: tmin/tmax of temperature, precipitation sum, max wind speed (km/h), max snow depth (m).
Layout: yearly files year_YYYY.om (hours from YYYY-01-01 00 UTC) through 2021, then 504-hour chunks; chunk n holds
hours [504 n, 504 n + 504) since 1970-01-01 UTC (chunk 904 starts 2021-12-23). Chunk values take precedence where
they overlap a yearly file.
"""
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/tmp/elev/pylib")
sys.path.insert(0, "/tmp/elev")
from common import SCR  # noqa: E402
from omfiles import OmFileReader  # noqa: E402
from omhttp import HTTPRange  # noqa: E402

BASE = "https://openmeteo.s3.amazonaws.com/data"
VARS = {"t2m": ("copernicus_era5_land", "temperature_2m", 0.1),
        "snow": ("copernicus_era5_land", "snow_depth", 0.1),
        "pr": ("copernicus_era5", "precipitation", 0.25),
        "u10": ("copernicus_era5", "wind_u_component_10m", 0.25),
        "v10": ("copernicus_era5", "wind_v_component_10m", 0.25)}
OUT = os.path.join(SCR, "weather_om")
os.makedirs(OUT, exist_ok=True)
fs = HTTPRange()
_tl = threading.local()


def reader(url):
    """One reader per thread (a shared reader serialises concurrent reads); keep only the current file open."""
    if getattr(_tl, "url", None) != url:
        _tl.r = OmFileReader.from_fsspec(fs, url)
        _tl.url = url
    return _tl.r


def cell(lat, lon, res):
    return int(round((lat + 90) / res)), int(round((lon + 180) / res))


def read_point(v, src, iy, ix):
    dom, var, _ = VARS[v]
    url = f"{BASE}/{dom}/{var}/{src}.om"
    for i in range(5):
        try:
            return reader(url)[iy:iy + 1, ix:ix + 1, :][0, 0, :]
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    raise last


H0 = int(pd.Timestamp("2020-01-01", tz="UTC").timestamp() // 3600)


def sources(h_end, v=None):
    """(file stem, first hour since epoch) covering 2020-01-01 .. h_end (2019 county-years are never
    reporting-adequate, so earlier weather is unused). ERA5-Land snow depth has a yearly 2022 file and chunks
    only from 921."""
    last_year, first_chunk = (2022, 921) if v == "snow" else (2021, 904)
    s = [(f"year_{y}", int(pd.Timestamp(f"{y}-01-01", tz="UTC").timestamp() // 3600)) for y in range(2020, last_year + 1)]
    s += [(f"chunk_{n}", n * 504) for n in range(first_chunk, h_end // 504 + 1)]
    return s


def fetch_county(f, lat, lon, srcs):
    path = os.path.join(OUT, f"{f}.npz")
    if os.path.exists(path):
        return f, "exists"
    arrs = {}
    n_h = srcs[-1][1] + 504 - H0
    for v, (_, _, res) in VARS.items():
        iy, ix = cell(lat, lon, res)
        a = np.full(n_h, np.nan, np.float32)
        for stem, h in srcs:
            x = read_point(v, stem, iy, ix)
            a[h - H0: h - H0 + len(x)] = x[: n_h - (h - H0)]
        arrs[v] = a
    np.savez_compressed(path, **arrs, h0=np.array(H0))
    return f, "ok"


def daily(f, tz, d):
    h0 = int(d["h0"])
    idx = pd.to_datetime((h0 + np.arange(len(d["t2m"]))) * 3600, unit="s", utc=True).tz_convert(tz).tz_localize(None)
    df = pd.DataFrame({"t2m": d["t2m"], "snow": d["snow"], "pr": d["pr"],
                       "ws": np.sqrt(d["u10"] ** 2 + d["v10"] ** 2) * 3.6}, index=idx)
    g = df.groupby(df.index.normalize())
    return pd.DataFrame({"fips": f, "date": g.size().index, "tmin": g.t2m.min().values, "tmax": g.t2m.max().values,
                         "precip": g.pr.sum(min_count=1).values, "wind": g.ws.max().values,
                         "snow_depth": g.snow.max().values})


def fetch_source(v, stem, need, nthreads):
    """All counties for one (variable, source file); checkpointed as one npz."""
    path = os.path.join(OUT, f"src_{v}_{stem}.npz")
    if os.path.exists(path):
        return "exists"
    res = _v = VARS[v][2]
    cells = [cell(r.lat, r.lon, _v) for r in need.itertuples()]
    with ThreadPoolExecutor(nthreads) as ex:
        res = list(ex.map(lambda c: read_point(v, stem, c[0], c[1]), cells))
    np.savez_compressed(path, fips=need.fips.values, data=np.stack(res))
    return "ok"


if __name__ == "__main__":
    t0 = time.time()
    need = pd.read_csv(sys.argv[1]).sort_values("fips").reset_index(drop=True)
    h_b = int(pd.Timestamp("2025-01-02", tz="UTC").timestamp() // 3600)
    srcs_v = {v: sources(h_b, v) for v in VARS}
    srcs = srcs_v["t2m"]
    nth = int(os.environ.get("OM_THREADS", "128"))
    jobs = [(v, stem) for v in VARS for stem, _ in srcs_v[v]]
    with ThreadPoolExecutor(int(os.environ.get("OM_SOURCES", "6"))) as outer:
        futs = {outer.submit(fetch_source, v, stem, need, nth): (v, stem) for v, stem in jobs}
        for i, fu in enumerate(__import__("concurrent.futures").futures.as_completed(futs)):
            v, stem = futs[fu]
            print(i + 1, len(jobs), v, stem, fu.result(), round(time.time() - t0), "s", fs.nbytes, "bytes", flush=True)
    n_h = srcs[-1][1] + 504 - H0
    hstart = dict(srcs)
    full = {v: np.full((len(need), n_h), np.nan, np.float32) for v in VARS}
    for v in VARS:
        for stem, h in srcs_v[v]:
            z = np.load(os.path.join(OUT, f"src_{v}_{stem}.npz"))
            assert (z["fips"] == need.fips.values).all()
            x = z["data"]
            full[v][:, h - H0: h - H0 + x.shape[1]] = x[:, : n_h - (h - H0)]
    tzs = pd.read_parquet(os.path.join(SCR, "geo", "counties.parquet")).set_index("fips").tzid
    parts = [daily(int(f), tzs.loc[int(f)], {**{v: full[v][i] for v in VARS}, "h0": H0}) for i, f in enumerate(need.fips)]
    chunks = srcs
    w = pd.concat(parts, ignore_index=True)
    w = w[(w.date >= "2018-12-01") & (w.date <= "2024-12-31")]
    w.to_parquet(os.path.join(SCR, "weather_daily.parquet"), index=False)
    info = {"counties": int(need.fips.nunique()), "chunks": len(chunks), "bytes_downloaded": fs.nbytes,
            "rows": int(len(w)), "missing_share": w.isna().mean().round(5).to_dict(), "secs": round(time.time() - t0)}
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "weather_om_info.json"), "w") as fo:
        json.dump(info, fo, indent=1)
    print(json.dumps(info), flush=True)

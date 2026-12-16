"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321), task 1: Open-Meteo daily covariates for 2019.

Same reader and aggregation as the frozen 2020-2024 build and confirm.prep_weather (weather_om.fetch_source, read_point,
cell, daily): ERA5-Land temperature_2m and snow_depth, ERA5 precipitation and 10 m wind, nearest grid cell, hourly UTC
values aggregated to the county's local calendar day. weather_om.sources() starts at 2020 (2019 was never needed), so
this wrapper lists the yearly files itself: year_2019 and year_2020 for all five inputs. year_2020 completes the local
day 2019-12-31 (UTC hours up to 2020-01-01 10:00) and is the verification of the reader path.
Counties: every development-panel county (632; scratch/weather_need_eligible.csv, the county set and order of the
frozen build). No 2018 context: the weather features of G and L are same-day values, and in every panel time zone the
local day 2019-01-01 starts at or after 2019-01-01 05:00 UTC.

Checks
  raw_2020   each year_2020 source array fetched here equals the frozen source cache scratch/weather_om/src_*_year_2020.npz
             (same counties, bitwise, NaN = NaN)
  daily_2020_01  daily tmin, tmax, precip, wind, snow_depth of local days 2020-01-01 .. 2020-01-31 equal
             scratch/weather_daily.parquet exactly for every county
Output: scratch/confirm-v2/C1/weather_daily_2019.parquet (local days 2019-01-01 .. 2019-12-31), weather-2019.json.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd

import v2_c1_common as V

C = V.C
wom = C.wom
wom.OUT = os.path.join(V.XS, "weather_om")
os.makedirs(wom.OUT, exist_ok=True)
FROZEN_CACHE = os.path.join(C.SCR, "weather_om")
YEARS = (2019, 2020)
OUTER, INNER = int(os.environ.get("OM_SOURCES", "5")), int(os.environ.get("OM_THREADS", "48"))


def hour0(y):
    return int(pd.Timestamp(f"{y}-01-01", tz="UTC").timestamp() // 3600)


def main():
    t0 = time.time()
    need = pd.read_csv(os.path.join(C.SCR, "weather_need_eligible.csv")).sort_values("fips").reset_index(drop=True)
    pf = C.dev_panel_fips()
    assert np.array_equal(need.fips.values, pf), "weather county set differs from the development panel"
    cty = C.counties().set_index("fips")
    assert np.allclose(need.lat.values, cty.lat.reindex(need.fips).values) and \
        np.allclose(need.lon.values, cty.lon.reindex(need.fips).values)
    srcs = [(f"year_{y}", hour0(y)) for y in YEARS]
    jobs = [(v, stem) for v in wom.VARS for stem, _ in srcs]
    with ThreadPoolExecutor(OUTER) as outer:
        futs = {outer.submit(wom.fetch_source, v, stem, need, INNER): (v, stem) for v, stem in jobs}
        for i, fu in enumerate(as_completed(futs)):
            V.log(i + 1, len(jobs), *futs[fu], fu.result(), round(time.time() - t0), "s", wom.fs.nbytes, "bytes")
    hs = srcs[0][1]
    n_h = hour0(YEARS[-1] + 1) - hs
    full = {v: np.full((len(need), n_h), np.nan, np.float32) for v in wom.VARS}
    lens = {}
    for v in wom.VARS:
        for stem, h in srcs:
            z = np.load(os.path.join(wom.OUT, f"src_{v}_{stem}.npz"))
            assert (z["fips"] == need.fips.values).all()
            x = z["data"]
            lens[f"{v}_{stem}"] = int(x.shape[1])
            full[v][:, h - hs: h - hs + x.shape[1]] = x[:, : n_h - (h - hs)]
    res = {"step": "v2_c1_weather", "method": " ".join(__doc__.split()), "counties": int(len(need)),
           "sources": [s for s, _ in srcs], "hours_per_source": lens}
    raw = {}
    for v in wom.VARS:
        a = np.load(os.path.join(wom.OUT, f"src_{v}_year_2020.npz"))
        b = np.load(os.path.join(FROZEN_CACHE, f"src_{v}_year_2020.npz"))
        raw[v] = {"same_counties": bool(np.array_equal(a["fips"], b["fips"])), "shape": list(a["data"].shape),
                  "bitwise_equal": bool(a["data"].shape == b["data"].shape and
                                        np.array_equal(a["data"], b["data"], equal_nan=True))}
    res["check_raw_2020_vs_frozen_cache"] = raw
    parts = [wom.daily(int(f), cty.tzid[int(f)], {**{v: full[v][i] for v in wom.VARS}, "h0": hs})
             for i, f in enumerate(need.fips)]
    w = pd.concat(parts, ignore_index=True)
    cols = ["tmin", "tmax", "precip", "wind", "snow_depth"]
    mine = w[(w.date >= "2020-01-01") & (w.date <= "2020-01-31")].copy()
    ref = pd.read_parquet(C.WEATHER_DEV)
    ref = ref[(ref.date >= "2020-01-01") & (ref.date <= "2020-01-31")].copy()
    for t in (mine, ref):
        t["fips"] = t.fips.astype(np.int64)
        t["date"] = pd.to_datetime(t.date).astype("datetime64[ns]")
    mine = mine.set_index(["fips", "date"]).sort_index()
    ref = ref.set_index(["fips", "date"]).sort_index()
    same_index = bool(mine.index.equals(ref.index))
    d = {}
    for c in cols:
        u, r = mine[c].values, ref[c].reindex(mine.index).values
        eq = (u == r) | (np.isnan(u) & np.isnan(r))
        d[c] = {"rows": int(len(u)), "mismatches": int((~eq).sum()), "dtype_mine": str(u.dtype), "dtype_frozen": str(r.dtype),
                "nan_rows": int(np.isnan(r).sum())}
    ex_f = [int(f) for f in (36061, 6037, 17031, 48201, 15003) if f in set(need.fips)]
    res["check_daily_2020_01_vs_weather_daily_parquet"] = {
        "local_days": ["2020-01-01", "2020-01-31"], "counties": int(mine.index.get_level_values(0).nunique()),
        "same_county_day_index": same_index, "columns": d,
        "examples": {str(f): {"date": "2020-01-15", **{c: [float(mine.loc[(f, pd.Timestamp("2020-01-15")), c]),
                                                          float(ref.loc[(f, pd.Timestamp("2020-01-15")), c])]
                                                      for c in cols}} for f in ex_f},
        "pass": bool(same_index and all(v["mismatches"] == 0 for v in d.values()) and
                     all(r["same_counties"] and r["bitwise_equal"] for r in raw.values()))}
    r1231 = pd.read_parquet(C.WEATHER_DEV)
    r1231 = r1231[r1231.date == pd.Timestamp("2019-12-31")].set_index("fips")
    m1231 = w[w.date == pd.Timestamp("2019-12-31")].set_index("fips")
    res["frozen_table_2019_12_31_partial_day"] = {
        "note": "the frozen table's 2019-12-31 row holds only UTC hours from 2020-01-01 (its sources start at 2020); "
                "this build's 2019-12-31 row is the full local day and replaces it for C1",
        "counties_with_different_tmax": int((m1231.tmax.reindex(r1231.index) != r1231.tmax).sum())}
    w19 = w[(w.date >= "2019-01-01") & (w.date <= "2019-12-31")].reset_index(drop=True)
    w19.to_parquet(V.WEATHER19, index=False)
    days = w19.groupby("fips").size()
    res.update({"rows": int(len(w19)), "first_date": str(w19.date.min())[:10], "last_date": str(w19.date.max())[:10],
                "days_per_county": {"min": int(days.min()), "max": int(days.max())},
                "missing_share_2019": w19[cols].isna().mean().round(6).to_dict(),
                "counties_with_missing_tmin_2019": int(w19[w19.tmin.isna()].fips.nunique()),
                "bytes_downloaded": int(wom.fs.nbytes), "file": V.rel(V.WEATHER19), "sha256": V.sha(V.WEATHER19),
                "secs": round(time.time() - t0, 1)})
    V.dump(res, "weather-2019.json")
    if not res["check_daily_2020_01_vs_weather_daily_parquet"]["pass"]:
        raise RuntimeError("reader-path check failed: 2020 values differ from the frozen weather build")


if __name__ == "__main__":
    main()

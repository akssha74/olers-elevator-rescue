"""EXPLORATORY strengthening items 5-6: NFIRS pulls. Every request goes through nfirs.py and is logged in
experiments/logs/outcome-access.jsonl; the 2025 layer is refused by nfirs._guard, and 2020-2021 are refused here
(the item-6 drift pull is seal-conservative: no 2020-2021 query of any kind).

usage: strengthen_pull.py {t353|med|drift}
  t353   353 rows 2022-2024 with time and apparatus fields only (no geometry) -> raw/nfirs/nfirs_353t_{year}.jsonl.gz
  med    311/321 county x local-hour counts (server-side aggregation, county polygon filter) over the item-6 intervals
         (scratch/strengthen/med_intervals.parquet from strengthen.py windows) -> scratch/strengthen/med/*.json
  drift  state x INC_TYPE totals (311, 321) and state all-incident totals for 2019 and 2022-2024; county x INC_TYPE
         annual totals (311, 321) for the item-6 counties, 2019 and 2022-2024 -> scratch/strengthen/drift/*.json
"""
import gzip
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nfirs  # noqa: E402
from common import RAW, SCR  # noqa: E402
from pull_allinc import esri  # noqa: E402

XS = os.path.join(SCR, "strengthen")
MED = os.path.join(XS, "med")
DRIFT = os.path.join(XS, "drift")
ALLOWED = {2019, 2022, 2023, 2024}
AID = "(AID IS NULL OR AID NOT IN ('3','4','5'))"
HOURLY = "INC_TYPE,EXTRACT(YEAR FROM ALARM),EXTRACT(MONTH FROM ALARM),EXTRACT(DAY FROM ALARM),EXTRACT(HOUR FROM ALARM)"
T353_FIELDS = "ALARM,ARRIVAL,LU_CLEAR,SUP_APP,EMS_APP,OTH_APP,SUP_PER,EMS_PER,OTH_PER"
THREADS = 4
CHUNK_DAYS = 40  # 40 d x 24 h x 2 codes = 1,920 groups < the 2,000-row page, so no aggregated-query paging


def guard(year):
    if year not in ALLOWED:
        raise PermissionError(f"strengthen pulls are restricted to {sorted(ALLOWED)}; {year} refused")


def geoms():
    g = pd.read_parquet(os.path.join(SCR, "geo", "counties_geom.parquet"))
    g = gpd.GeoDataFrame(g.assign(geometry=gpd.GeoSeries.from_wkb(g.geometry)), geometry="geometry",
                         crs="EPSG:4269").to_crs(4326)
    return dict(zip(g.fips.astype(int), g.geometry))


def t353():
    for year in (2022, 2023, 2024):
        guard(year)
        path = os.path.join(RAW, "nfirs", f"nfirs_353t_{year}.jsonl.gz")
        if os.path.exists(path):
            print(year, "exists", flush=True)
            continue
        rows = nfirs.rows(year, "INC_TYPE='353'", T353_FIELDS, geometry=False,
                          purpose=f"strengthen item 5: 353 time/apparatus fields (ALARM, ARRIVAL, LU_CLEAR, *_APP, *_PER), {year}, no geometry")
        with gzip.open(path + ".tmp", "wt") as f:
            for r in rows:
                r.pop("x", None)
                r.pop("y", None)
                f.write(json.dumps(r) + "\n")
        os.replace(path + ".tmp", path)
        print(year, len(rows), flush=True)


def _ts(t):
    return pd.Timestamp(t).strftime("%Y-%m-%d %H:%M:%S")


def med_job(a):
    fips, year, ta, tb, geom = a
    guard(year)
    path = os.path.join(MED, f"{fips}_{pd.Timestamp(ta):%Y%m%d%H}_{pd.Timestamp(tb):%Y%m%d%H}.json")
    if os.path.exists(path):
        return a[:4], "exists"
    where = (f"INC_TYPE IN ('311','321') AND {AID} AND ALARM >= timestamp '{_ts(ta)}' AND "
             f"ALARM < timestamp '{_ts(tb)}'")
    r = nfirs.stats(year, where, HOURLY, geometry=geom,
                    purpose=f"strengthen item 6: 311/321 county x local-hour counts, county {fips}, {_ts(ta)}..{_ts(tb)} "
                            "(2022-2024 pilot-event windows and 57-day pre-window baselines)")
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return a[:4], len(r)


def med():
    os.makedirs(MED, exist_ok=True)
    iv = pd.read_parquet(os.path.join(XS, "med_intervals.parquet"))
    assert iv.year.isin([2022, 2023, 2024]).all() and (iv.a >= pd.Timestamp("2022-01-01")).all() and \
        (iv.b <= pd.Timestamp("2025-01-01")).all()
    gm = geoms()
    jobs = []
    for r in iv.itertuples():
        g = esri(gm[int(r.fips)])
        a = r.a
        while a < r.b:
            b = min(r.b, a + pd.Timedelta(days=CHUNK_DAYS))
            jobs.append((int(r.fips), int(r.year), a, b, g))
            a = b
    done, full = 0, []
    with ThreadPoolExecutor(THREADS) as ex:
        for k, n in ex.map(med_job, jobs):
            done += 1
            if n != "exists" and n >= 2000:
                full.append(k)
            if done % 25 == 0 or done == len(jobs):
                print(done, len(jobs), k, n, flush=True)
    print("jobs", len(jobs), "pages_at_limit", full, flush=True)


def drift_job(a):
    fips, year, geom = a
    guard(year)
    path = os.path.join(DRIFT, f"county_{fips}_{year}.json")
    if os.path.exists(path):
        return a[:2], "exists"
    r = nfirs.stats(year, f"INC_TYPE IN ('311','321') AND {AID}", "INC_TYPE", geometry=geom,
                    purpose=f"strengthen item 6 drift: annual 311/321 totals, county {fips}, {year}")
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return a[:2], len(r)


def drift():
    os.makedirs(DRIFT, exist_ok=True)
    for year in sorted(ALLOWED):
        for tag, where, gb in (("state_med", f"INC_TYPE IN ('311','321') AND {AID}", "STATE,INC_TYPE"),
                               ("state_all", "1=1", "STATE")):
            path = os.path.join(DRIFT, f"{tag}_{year}.json")
            if os.path.exists(path):
                continue
            r = nfirs.stats(year, where, gb, purpose=f"strengthen item 6 drift: {tag} annual totals by state, {year}")
            json.dump(r, open(path, "w"))
            print(tag, year, len(r), flush=True)
    iv = pd.read_parquet(os.path.join(XS, "med_intervals.parquet"))
    gm = geoms()
    jobs = [(int(f), y, esri(gm[int(f)])) for f in sorted(iv.fips.unique()) for y in sorted(ALLOWED)]
    done = 0
    with ThreadPoolExecutor(THREADS) as ex:
        for k, n in ex.map(drift_job, jobs):
            done += 1
            if done % 100 == 0 or done == len(jobs):
                print(done, len(jobs), k, n, flush=True)


if __name__ == "__main__":
    {"t353": t353, "med": med, "drift": drift}[sys.argv[1]]()

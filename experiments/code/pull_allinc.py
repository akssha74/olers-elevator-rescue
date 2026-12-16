"""Daily all-incident NFIRS counts per candidate county (county polygon filter, grouped by INC_DATE), 2019-2024.

Used for (a) the reporting-adequacy rule (prior-year share of days with >= 1 incident of any type) and (b) the
learned instrument's feature "county all-incident counts lagged >= 7 days". Aggregate counts only; no incident rows.
Candidate counties: >= 12 AID-filtered type-353 incidents in at least one of 2019-2023 (the prior years for
2020-2024), since the 353 criterion is necessary for adequacy.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import geopandas as gpd
import pandas as pd
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nfirs  # noqa: E402
from common import SCR  # noqa: E402

OUT = os.path.join(SCR, "allinc")
os.makedirs(OUT, exist_ok=True)


def esri(geom):
    geom = geom.simplify(0.002, preserve_topology=True)
    polys = geom.geoms if isinstance(geom, MultiPolygon) else [geom]
    rings = []
    for p in polys:
        p = orient(p, sign=-1.0)
        rings.append([list(map(lambda c: [round(c[0], 5), round(c[1], 5)], p.exterior.coords))])
        rings[-1] += [[[round(x, 5), round(y, 5)] for x, y in r.coords] for r in p.interiors]
    return {"rings": [r for grp in rings for r in grp], "spatialReference": {"wkid": 4326}}


def job(a):
    fips, year, geom = a
    path = os.path.join(OUT, f"{fips}_{year}.json")
    if os.path.exists(path):
        return a[:2], "exists"
    r = nfirs.stats(year, "1=1", "INC_DATE", geometry=geom,
                    purpose=f"pilot eligibility + L feature: daily all-incident counts, county {fips}, {year}")
    json.dump(r, open(path, "w"))
    return a[:2], len(r)


if __name__ == "__main__":
    cand = pd.read_csv(os.path.join(SCR, "nfirs", "candidates.csv"))
    g = pd.read_parquet(os.path.join(SCR, "geo", "counties_geom.parquet"))
    g = gpd.GeoDataFrame(g.assign(geometry=gpd.GeoSeries.from_wkb(g.geometry)), geometry="geometry", crs="EPSG:4269").to_crs(4326)
    geoms = dict(zip(g.fips, g.geometry))
    years = [int(y) for y in sys.argv[1:]] or list(range(2019, 2025))
    jobs = [(int(f), y, esri(geoms[int(f)])) for f in cand.fips for y in years]
    done = 0
    with ThreadPoolExecutor(6) as ex:
        for k, n in ex.map(job, jobs):
            done += 1
            if done % 50 == 0 or n == "exists":
                print(done, len(jobs), k, n, flush=True)
    print("done", done, flush=True)

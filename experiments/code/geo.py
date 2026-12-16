"""County geography: 2020 cartographic boundaries (EAGLE-I uses pre-2022 Connecticut counties), 2020 gazetteer
internal points as centroids, IANA time zone of the centroid (timezone-boundary-builder 2024a polygons), census
division, ACS 2019-2023 5-year population (B01003) and units in structure (B25024), ZCTA -> county fallback
(2020 relationship file, largest land-area share).

Connecticut: ACS 2019-2023 is published for planning regions, so the eight legacy counties use ACS 2017-2021.
"""
import json
import os
import sys
import time
import urllib.request

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR, dump  # noqa: E402

G = os.path.join(SCR, "geo")
os.makedirs(G, exist_ok=True)
DIV = {1: ["CT", "ME", "MA", "NH", "RI", "VT"], 2: ["NJ", "NY", "PA"], 3: ["IL", "IN", "MI", "OH", "WI"],
       4: ["IA", "KS", "MN", "MO", "NE", "ND", "SD"], 5: ["DE", "DC", "FL", "GA", "MD", "NC", "SC", "VA", "WV"],
       6: ["AL", "KY", "MS", "TN"], 7: ["AR", "LA", "OK", "TX"], 8: ["AZ", "CO", "ID", "MT", "NV", "NM", "UT", "WY"],
       9: ["AK", "CA", "HI", "OR", "WA"], 10: ["PR"]}
S2D = {s: d for d, ss in DIV.items() for s in ss}


def get_json(url, tries=8):
    for i in range(tries):
        try:
            b = urllib.request.urlopen(url, timeout=180).read()
            if b:
                return json.loads(b)
        except Exception as e:
            print("retry", i, e, flush=True)
        time.sleep(10 * (i + 1))
    raise RuntimeError(url)


def _sf(year, table):
    """County rows (summary level 050) of an ACS 5-year table-based summary file (www2.census.gov)."""
    d = pd.read_csv(os.path.join(SCR, f"acsdt5y{year}-{table}.dat"), sep="|", dtype=str)
    d = d[d.GEO_ID.str.startswith("0500000US")].copy()
    d["fips"] = d.GEO_ID.str[-5:].astype(int)
    return d


def acs():
    """The Census data API now requires a key, so the identical estimates are read from the table-based
    summary files."""
    rows = []
    for year, vint in ((2023, "2019-2023"), (2021, "2017-2021")):
        p = _sf(year, "b01003")[["fips", "B01003_E001"]]
        u = _sf(year, "b25024")[["fips", "B25024_E001", "B25024_E008", "B25024_E009"]]
        m = p.merge(u, on="fips")
        m = m[(m.fips // 1000 == 9)] if year == 2021 else m[(m.fips // 1000 != 9)]
        for r in m.itertuples():
            rows.append({"fips": r.fips, "pop": float(r.B01003_E001), "units": float(r.B25024_E001),
                         "units20": float(r.B25024_E008) + float(r.B25024_E009), "acs_vintage": vint})
    df = pd.DataFrame(rows)
    df["share20"] = df.units20 / df.units.where(df.units > 0)
    return df


if __name__ == "__main__":
    cb = gpd.read_file(os.path.join(SCR, "cb_2020_us_county_500k.shp"))
    cb["fips"] = cb.GEOID.astype(int)
    gaz = pd.read_csv(os.path.join(SCR, "2020_Gaz_counties_national.txt"), sep="\t", dtype={"GEOID": str})
    gaz.columns = [c.strip() for c in gaz.columns]
    gaz["fips"] = gaz.GEOID.astype(int)
    cty = cb[["fips", "STUSPS", "NAME", "geometry"]].rename(columns={"STUSPS": "state_abbr", "NAME": "name"})
    cty = cty.merge(gaz[["fips", "INTPTLAT", "INTPTLONG"]].rename(columns={"INTPTLAT": "lat", "INTPTLONG": "lon"}),
                    on="fips", how="left")
    tz = gpd.read_file(os.path.join(SCR, "tz", "combined.json"))
    pts = gpd.GeoDataFrame(cty[["fips"]], geometry=[Point(xy) for xy in zip(cty.lon, cty.lat)], crs="EPSG:4326")
    j = gpd.sjoin(pts, tz[["tzid", "geometry"]], how="left", predicate="within").drop_duplicates("fips")
    cty = cty.merge(j[["fips", "tzid"]], on="fips", how="left")
    cty["division"] = cty.state_abbr.map(S2D)
    a = acs()
    cty = cty.merge(a, on="fips", how="left")
    cty.to_parquet(os.path.join(G, "counties_geom.parquet"), index=False)
    pd.DataFrame(cty.drop(columns="geometry")).to_parquet(os.path.join(G, "counties.parquet"), index=False)
    z = pd.read_csv(os.path.join(SCR, "zcta_county.txt"), sep="|", dtype={"GEOID_ZCTA5_20": str, "GEOID_COUNTY_20": str})
    z = z.dropna(subset=["GEOID_ZCTA5_20"])
    z = z.sort_values("AREALAND_PART", ascending=False).drop_duplicates("GEOID_ZCTA5_20")
    z[["GEOID_ZCTA5_20", "GEOID_COUNTY_20"]].rename(columns={"GEOID_ZCTA5_20": "zip5", "GEOID_COUNTY_20": "fips"}) \
        .assign(fips=lambda d: d.fips.astype(int)).to_parquet(os.path.join(G, "zcta_county.parquet"), index=False)
    summ = {"counties": int(len(cty)), "missing_tz": cty[cty.tzid.isna()][["fips", "state_abbr"]].values.tolist(),
            "missing_acs": int(cty["pop"].isna().sum()), "tz_counts": cty.tzid.value_counts().head(20).to_dict()}
    dump(summ, "geo-summary.json")
    print(json.dumps(summ, indent=1, default=str))

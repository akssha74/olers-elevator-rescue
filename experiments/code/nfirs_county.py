"""Assign NFIRS outcome rows to counties and local wall-clock hours.

AID: keep received or none (drop 3, 4, 5 = aid given). County: point-in-polygon of the geocoded point (2020 county
boundaries); fallback to the ZCTA's largest-land-share county. Hour: ALARM stores local wall-clock time in a UTC
epoch, so the naive timestamp of the epoch is the local wall-clock time.
"""
import glob
import gzip
import json
import os
import sys

import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RAW, SCR, dump  # noqa: E402

OUT = os.path.join(SCR, "nfirs")
os.makedirs(OUT, exist_ok=True)


def load(code):
    parts = []
    for p in sorted(glob.glob(os.path.join(RAW, "nfirs", f"nfirs_{code}_*.jsonl.gz"))):
        year = int(os.path.basename(p).split("_")[2].split(".")[0])
        with gzip.open(p, "rt") as f:
            d = pd.DataFrame([json.loads(line) for line in f])
        d["layer"] = year
        parts.append(d)
    return pd.concat(parts, ignore_index=True)


def assign(d, cty_geom, zmap):
    n0 = len(d)
    d = d[~d.AID.astype(str).isin(["3", "4", "5"])].copy()
    n_aid = n0 - len(d)
    x = pd.to_numeric(d.x, errors="coerce")
    y = pd.to_numeric(d.y, errors="coerce")
    has = x.notna() & y.notna() & (x != 0) & (y != 0) & ~d.Status.astype(str).eq("U")
    pts = gpd.GeoDataFrame(d.loc[has, ["OBJECTID", "layer"]], geometry=gpd.points_from_xy(x[has], y[has]), crs="EPSG:4326")
    j = gpd.sjoin(pts, cty_geom[["fips", "state_abbr", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    d["fips"] = np.nan
    d.loc[j.index, "fips"] = j.fips.values
    d["pip_state"] = None
    d.loc[j.index, "pip_state"] = j.state_abbr.values
    d["how"] = np.where(d.fips.notna(), "point", None)
    miss = d.fips.isna()
    zf = d.loc[miss, "ZIP5"].astype(str).str[:5].map(zmap)
    d.loc[miss, "fips"] = zf
    d.loc[miss & zf.notna(), "how"] = "zip"
    d["alarm_local"] = pd.to_datetime(pd.to_numeric(d.ALARM, errors="coerce"), unit="ms")
    d["inc_date"] = pd.to_datetime(d.INC_DATE, errors="coerce").dt.normalize()
    d["hour"] = d.alarm_local.dt.floor("h")
    diag = {"rows": n0, "dropped_aid_given": int(n_aid), "kept": int(len(d)),
            "assigned_point": int((d.how == "point").sum()), "assigned_zip": int((d.how == "zip").sum()),
            "unassigned": int(d.fips.isna().sum()),
            "point_state_mismatch": int(((d.how == "point") & (d.pip_state != d.STATE)).sum()),
            "no_alarm": int(d.alarm_local.isna().sum()),
            "alarm_date_ne_inc_date": int((d.alarm_local.dt.normalize() != d.inc_date).sum())}
    return d, diag


if __name__ == "__main__":
    cty_geom = gpd.GeoDataFrame(pd.read_parquet(os.path.join(SCR, "geo", "counties_geom.parquet")).assign(
        geometry=lambda df: gpd.GeoSeries.from_wkb(df.geometry)), geometry="geometry", crs="EPSG:4269").to_crs(4326)
    z = pd.read_parquet(os.path.join(SCR, "geo", "zcta_county.parquet"))
    zmap = dict(zip(z.zip5, z.fips))
    dp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "derived", "nfirs-assignment-diagnostics.json")
    diags = json.load(open(dp)) if os.path.exists(dp) else {}
    for code in sys.argv[1:] or ("353", "424"):
        d, diag = assign(load(code), cty_geom, zmap)
        diag["by_layer"] = d.groupby("layer").size().to_dict()
        diags[code] = diag
        keep = ["OBJECTID", "layer", "STATE", "FDID", "ZIP5", "PROP_USE", "AID", "fips", "how", "inc_date", "alarm_local", "hour"]
        d[keep].to_parquet(os.path.join(OUT, f"rows_{code}.parquet"), index=False)
        print(code, json.dumps(diag, default=str), flush=True)
        if code == "353":
            d["year"] = d.inc_date.dt.year
            n = d.dropna(subset=["fips"]).groupby(["fips", "year"]).size().unstack(fill_value=0)
            cand = n.loc[(n[[y for y in range(2019, 2024) if y in n.columns]] >= 12).any(axis=1)].reset_index()[["fips"]]
            cand["fips"] = cand.fips.astype(int)
            cand.to_csv(os.path.join(OUT, "candidates.csv"), index=False)
            diag["candidate_counties_ge12_any_2019_2023"] = int(len(cand))
            print("candidates", len(cand), flush=True)
    dump(diags, "nfirs-assignment-diagnostics.json")

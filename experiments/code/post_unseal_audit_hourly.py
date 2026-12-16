"""POST-UNSEAL AUDIT (exposure only; no NFIRS data are read): EAGLE-I county x UTC-hour means for 2014-2018 and
raw-file coverage statistics for 2014-2025, for research/next-test-2019-audit.md.

  build YEAR...     build_eaglei.build unchanged (hourly mean = snapshot sum / national snapshots in the hour; gap
                    hours recorded) with its output folder redirected to /tmp/post_unseal_audit/eaglei_hourly, so the
                    study's frozen scratch/eaglei_hourly files and logs/eaglei_build_info.jsonl are not touched.
  rawstats YEAR...  per-year coverage proxies of the raw 15-min file (snapshots, counties with any row, null
                    customers_out rows) and per-county rows / null rows / days with rows for the audit's city counties
                    -> /tmp/post_unseal_audit/rawstats/rawstats_YEAR.json
"""
import json
import os
import sys
import time

import pandas as pd
import pyarrow as pa
import pyarrow.csv as pacsv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import KILLED_EAGLEI, RAW  # noqa: E402
import build_eaglei as be  # noqa: E402

TMP = "/tmp/post_unseal_audit"
HOURLY = os.path.join(TMP, "eaglei_hourly")
RAWSTATS = os.path.join(TMP, "rawstats")
SRC = {y: os.path.join(RAW, "eaglei", f"eaglei_outages_{y}.csv") for y in range(2014, 2022)}
SRC.update({y: os.path.join(KILLED_EAGLEI, f"eaglei_outages_{y}.csv") for y in range(2022, 2026)})
CITY = {6075: "San Francisco CA", 53033: "King WA", 36061: "New York (Manhattan) NY", 36047: "Kings (Brooklyn) NY",
        36081: "Queens NY", 36005: "Bronx NY", 36085: "Richmond (Staten Island) NY", 24031: "Montgomery MD",
        39061: "Hamilton OH", 48453: "Travis TX", 48113: "Dallas TX", 25025: "Suffolk MA", 17031: "Cook IL",
        15003: "Honolulu HI", 41051: "Multnomah OR", 8031: "Denver CO", 27053: "Hennepin MN", 6037: "Los Angeles CA",
        6073: "San Diego CA", 48201: "Harris TX", 12086: "Miami-Dade FL", 42003: "Allegheny PA",
        42101: "Philadelphia PA", 11001: "District of Columbia"}


def build(years):
    os.makedirs(HOURLY, exist_ok=True)
    be.OUT = HOURLY
    be.SRC.update(SRC)
    for y in years:
        info = be.build(y)
        with open(os.path.join(HOURLY, f"build_info_{y}.json"), "w") as f:
            json.dump(info, f, indent=1)


def rawstats(year):
    t0 = time.time()
    path = SRC[year]
    with open(path) as f:
        hdr = f.readline().strip().split(",")
    col = "customers_out" if "customers_out" in hdr else "sum"
    tbl = pacsv.read_csv(path, convert_options=pacsv.ConvertOptions(
        column_types={"fips_code": pa.string(), col: pa.float64(), "run_start_time": pa.timestamp("s")},
        include_columns=["fips_code", col, "run_start_time"], strings_can_be_null=True))
    df = pd.DataFrame({"fips": pd.to_numeric(tbl["fips_code"].to_pandas(), errors="coerce"),
                       "out": tbl[col].to_pandas(), "ts": tbl["run_start_time"].to_pandas()})
    del tbl
    snaps = pd.Series(df.ts.unique())
    per_month = df.groupby(df.ts.dt.month).agg(rows=("ts", "size"), counties=("fips", "nunique"),
                                               snapshots=("ts", "nunique"))
    nat = {"year": year, "source": path, "rows_15min": int(len(df)), "rows_null_customers_out": int(df.out.isna().sum()),
           "rows_bad_fips": int(df.fips.isna().sum()), "counties_with_any_row": int(df.fips.nunique()),
           "counties_with_nonnull_row": int(df.loc[df.out.notna(), "fips"].nunique()),
           "snapshots": int(len(snaps)), "first_snapshot": str(snaps.min()), "last_snapshot": str(snaps.max()),
           "days_with_any_snapshot": int(snaps.dt.normalize().nunique()),
           "by_month": {int(m): {k: int(v) for k, v in r.items()} for m, r in per_month.iterrows()}}
    sub = df[df.fips.isin(list(CITY))]
    cty = {}
    for f, name in CITY.items():
        g = sub[sub.fips == f]
        nn = g[g.out.notna()]
        cty[str(f)] = {"name": name, "rows": int(len(g)), "rows_null_customers_out": int(g.out.isna().sum()),
                       "days_with_row": int(g.ts.dt.normalize().nunique()),
                       "days_with_nonnull_row": int(nn.ts.dt.normalize().nunique()),
                       "first_row": str(g.ts.min()) if len(g) else None, "last_row": str(g.ts.max()) if len(g) else None,
                       "max_customers_out_15min": float(nn.out.max()) if len(nn) else None}
    res = {"label": "POST-UNSEAL AUDIT (exposure only): EAGLE-I raw-file coverage statistics; no NFIRS data read",
           "national": nat, "city_counties": cty, "secs": round(time.time() - t0, 1)}
    os.makedirs(RAWSTATS, exist_ok=True)
    with open(os.path.join(RAWSTATS, f"rawstats_{year}.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps({"year": year, **{k: v for k, v in nat.items() if k != "by_month"}, "secs": res["secs"]}), flush=True)


if __name__ == "__main__":
    step, years = sys.argv[1], [int(a) for a in sys.argv[2:]]
    if step == "build":
        build(years)
    elif step == "rawstats":
        for y in years:
            rawstats(y)
    else:
        raise SystemExit(__doc__)

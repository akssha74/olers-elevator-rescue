"""EAGLE-I 15-minute county records -> county x UTC-hour mean customers out (sparse parquet, one file per year).

Hourly mean = sum of the county's customers_out over the 15-min snapshots in the hour divided by the number of
snapshots that exist nationally in that hour (EAGLE-I omits zero rows, so a missing county row is a zero, but a
snapshot missing for every county is a collection gap, not a zero). Hours with no national snapshot are recorded
as gaps and later carried forward from the previous hour so that collection gaps do not create artificial onsets.
"""
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.csv as pacsv

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = "/tmp/elev/eaglei_hourly"
os.makedirs(OUT, exist_ok=True)
SRC = {y: os.path.join(HERE, "..", "raw", "eaglei", f"eaglei_outages_{y}.csv") for y in (2019, 2020, 2021)}
KILLED = os.path.join(HERE, "..", "..", "..", "disaster-power-telecom-restoration", "experiments", "raw", "external", "eaglei")
SRC.update({y: os.path.join(KILLED, f"eaglei_outages_{y}.csv") for y in (2022, 2023, 2024)})


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def build(year):
    t0 = time.time()
    path = SRC[year]
    tbl = pacsv.read_csv(path, convert_options=pacsv.ConvertOptions(
        column_types={"fips_code": "string"}, strings_can_be_null=True))
    df = tbl.to_pandas()
    col = "customers_out" if "customers_out" in df.columns else "sum"
    df = df[["fips_code", col, "run_start_time"]].rename(columns={col: "out"})
    df["fips"] = pd.to_numeric(df.fips_code, errors="coerce")
    bad = int(df.fips.isna().sum())
    df = df.dropna(subset=["fips"])
    df["fips"] = df.fips.astype(np.int32)
    df["ts"] = pd.to_datetime(df.run_start_time)
    df["out"] = pd.to_numeric(df.out, errors="coerce").fillna(0).astype(np.float64)
    df = df.groupby(["fips", "ts"], as_index=False).out.sum()
    df["hour"] = df.ts.dt.floor("h")
    snaps = df.drop_duplicates("ts")[["ts", "hour"]]
    nsnap = snaps.groupby("hour").size()
    full = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
    nsnap = nsnap.reindex(full, fill_value=0)
    h = df.groupby(["fips", "hour"], as_index=False).out.sum()
    h["out"] = (h.out / h.hour.map(nsnap)).astype(np.float32)
    h.to_parquet(os.path.join(OUT, f"eaglei_hourly_{year}.parquet"), index=False)
    gaps = nsnap[nsnap == 0]
    info = {"year": year, "source": os.path.relpath(path, os.path.join(HERE, "..", "..")), "md5": md5(path),
            "bytes": os.path.getsize(path), "rows_15min": int(len(df)), "rows_bad_fips": bad,
            "county_hours_nonzero": int(len(h)), "counties": int(h.fips.nunique()),
            "hours_with_no_snapshot": int(len(gaps)), "hours_with_partial_snapshots": int(((nsnap > 0) & (nsnap < 4)).sum()),
            "gap_hours_first20": [str(x) for x in gaps.index[:20]], "secs": round(time.time() - t0, 1)}
    json.dump({"gaps": [str(x) for x in gaps.index]}, open(os.path.join(OUT, f"gaps_{year}.json"), "w"))
    print(json.dumps(info), flush=True)
    return info


if __name__ == "__main__":
    for y in [int(a) for a in sys.argv[1:]]:
        info = build(y)
        with open(os.path.join(HERE, "..", "logs", "eaglei_build_info.jsonl"), "a") as f:
            f.write(json.dumps(info) + "\n")

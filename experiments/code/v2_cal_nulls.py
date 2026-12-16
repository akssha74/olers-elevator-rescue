"""V2 CALIBRATION task: null-record exclusion (exposure only; no NFIRS and no outcome read).

build_eaglei.py reads EAGLE-I 15-minute rows with pd.to_numeric(customers_out, errors='coerce').fillna(0) before the
hourly aggregation, so a null customers_out is stored as zero in eaglei_hourly_<year>.parquet and in the panel; nulls
are recoverable only from the raw CSVs. The 2022-2024 raw files are the ones build_eaglei reads
(common.KILLED_EAGLEI/eaglei_outages_<year>.csv; md5 checked against logs/eaglei_build_info.jsonl). Only 2022, 2023
and 2024 are read (not 2021, a B1 year, and not 2025, B2).

Rule: a development window (outage or placebo, primary set) is flagged if its county has at least one raw row with a
null or non-numeric customers_out whose UTC hour lies in onset_utc - 24 h .. onset_utc + 24 h. Windows whose range
extends outside 2022-2024 are checked on the in-range hours only (counted and disclosed).

usage: v2_cal_nulls.py   -> scratch/confirm-v2/calibration/null_flags.parquet, derived/.../null-records.json
"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
import pyarrow.csv as pacsv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402

D, C = V.D, V.C
YEARS = (2022, 2023, 2024)
LO, HI = pd.Timestamp("2022-01-01 00:00"), pd.Timestamp("2024-12-31 23:00")


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def nulls(year):
    path = os.path.join(C.KILLED_EAGLEI, f"eaglei_outages_{year}.csv")
    header = open(path).readline().strip().split(",")
    col = "customers_out" if "customers_out" in header else "sum"
    tbl = pacsv.read_csv(path, convert_options=pacsv.ConvertOptions(
        include_columns=["fips_code", col, "run_start_time"],
        column_types={"fips_code": "string", col: "string", "run_start_time": "string"},
        strings_can_be_null=True))
    df = tbl.to_pandas().rename(columns={col: "customers_out"})
    v = pd.to_numeric(df.customers_out, errors="coerce")
    bad = v.isna()
    n_null_raw = int(df.customers_out.isna().sum())
    d = df.loc[bad, ["fips_code", "run_start_time"]].copy()
    d["fips"] = pd.to_numeric(d.fips_code, errors="coerce")
    d = d.dropna(subset=["fips"])
    d["hour"] = pd.to_datetime(d.run_start_time).dt.floor("h")
    info = {"year": year, "file": os.path.relpath(path, C.STUDY), "md5": md5(path), "value_column": col,
            "header": header, "rows": int(len(df)),
            "rows_customers_out_null": n_null_raw, "rows_customers_out_non_numeric": int(bad.sum()) - n_null_raw,
            "rows_flagging": int(len(d)), "counties_with_null": int(d.fips.nunique())}
    print(json.dumps(info), flush=True)
    return d[["fips", "hour"]].astype({"fips": int}).drop_duplicates(), info


def main():
    ws, _, _ = D.load_block("DEV")
    ref = {}
    for line in open(os.path.join(C.EXP, "logs", "eaglei_build_info.jsonl")):
        r = json.loads(line)
        ref[r["year"]] = r["md5"]
    parts, infos = [], []
    for y in YEARS:
        d, info = nulls(y)
        info["md5_matches_build"] = info["md5"] == ref.get(y)
        parts.append(d)
        infos.append(info)
    nh = pd.concat(parts, ignore_index=True)
    by = {f: np.sort(g.hour.values) for f, g in nh.groupby("fips")}
    on = pd.to_datetime(ws.onset_utc).values
    lo, hi = on - np.timedelta64(24, "h"), on + np.timedelta64(24, "h")
    cnt = np.zeros(len(ws), int)
    for i, (f, a, b) in enumerate(zip(ws.fips.values, lo, hi)):
        h = by.get(int(f))
        if h is not None:
            cnt[i] = int(np.searchsorted(h, b, "right") - np.searchsorted(h, a, "left"))
    partial = (lo < np.datetime64(LO)) | (hi > np.datetime64(HI))
    fl = ws[["event_id", "fips", "role", "onset_utc"]].copy()
    fl["null_hours_pm24"] = cnt
    fl["flag"] = cnt > 0
    fl["range_partly_outside_2022_2024"] = partial
    os.makedirs(V.XV, exist_ok=True)
    fl.to_parquet(os.path.join(V.XV, "null_flags.parquet"), index=False)
    isO = fl.role == "O"
    keepO = fl[isO & ~fl.flag]
    ev_all, ev_keep = set(fl.event_id[isO]), set(keepO.event_id)
    out = {"label": V.LABEL, "written_utc": V.now(), "method": " ".join(__doc__.split("usage:")[0].split()),
           "hourly_build_preserves_nulls": False,
           "hourly_build_note": "build_eaglei.py: df['out'] = pd.to_numeric(df.out, errors='coerce').fillna(0) before "
                                "the hourly sum, so nulls are zeros in eaglei_hourly_*.parquet and the panel",
           "raw_files": infos,
           "windows": {"outage": int(isO.sum()), "placebo": int((~isO).sum())},
           "flagged": {"outage": int((isO & fl.flag).sum()), "placebo": int((~isO & fl.flag).sum())},
           "events": {"all": len(ev_all), "keeping_an_outage_window": len(ev_keep),
                      "dropped_entirely": sorted(int(e) for e in ev_all - ev_keep)},
           "windows_range_partly_outside_2022_2024": {"outage": int((isO & fl.range_partly_outside_2022_2024).sum()),
                                                      "placebo": int((~isO & fl.range_partly_outside_2022_2024).sum())},
           "flagged_windows_null_hours_quantiles": {str(q): float(np.quantile(cnt[cnt > 0], q)) for q in (0.5, 0.9, 1.0)}
           if (cnt > 0).any() else None}
    V.dump(out, os.path.join(V.OUT, "null-records.json"))
    print(json.dumps({k: out[k] for k in ("flagged", "events", "windows_range_partly_outside_2022_2024")}), flush=True)


if __name__ == "__main__":
    main()

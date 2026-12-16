"""CONFIRM-v2 C2: EAGLE-I null customers_out records in the C2 counties, 2014-2025, from the RAW 15-minute files.

build_eaglei reads customers_out with pd.to_numeric(errors='coerce').fillna(0), so the hourly build holds nulls as
zeros; they are recoverable only from the raw CSVs. Files: raw/eaglei/eaglei_outages_2014..2021.csv and
common.KILLED_EAGLEI/eaglei_outages_2022..2025.csv (the files build_eaglei, the audit, the calibration and B2 prep
read; md5 checked against logs/eaglei_build_info.jsonl, scratch/exploratory/eaglei_hourly/build_info_2025.json and
the audit's 2014-2018 build_info). A record is null if customers_out (2023: column `sum`) is empty or non-numeric
(as v2_cal_nulls). Rows are streamed and kept only for the C2 county FIPS codes.
-> scratch/confirm-v2/C2/eaglei_null_records.parquet (fips, run_start_time of every null record) and
   derived/confirm-v2/C2/null-records.json (per file md5 and span, per county-year rows and null rows).
Exposure only.
"""
import hashlib
import json
import os
import sys
import time

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pacsv

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
from v2_c2_common import C2D, C2S, EXP, log, utcnow  # noqa: E402

C2_FIPS = [6075, 53033, 36005, 36047, 36061, 36081, 36085, 39061, 24031, 27123, 53061]
YEARS = list(range(2014, 2026))
SRC = {y: os.path.join(common.RAW, "eaglei", f"eaglei_outages_{y}.csv") for y in range(2014, 2022)}
SRC.update({y: os.path.join(common.KILLED_EAGLEI, f"eaglei_outages_{y}.csv") for y in range(2022, 2026)})
OUT_PQ = os.path.join(C2S, "eaglei_null_records.parquet")
OUT_JSON = os.path.join(C2D, "null-records.json")
AUDIT_BI = "/tmp/post_unseal_audit/eaglei_hourly/build_info_{}.json"


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def ref_md5():
    ref = {}
    for line in open(os.path.join(common.LOGS, "eaglei_build_info.jsonl")):
        r = json.loads(line)
        ref[r["year"]] = (r["md5"], "logs/eaglei_build_info.jsonl")
    p = os.path.join(common.SCR, "exploratory", "eaglei_hourly", "build_info_2025.json")
    if os.path.exists(p):
        ref[2025] = (json.load(open(p))["md5"], os.path.relpath(p, EXP))
    for y in range(2014, 2019):
        p = AUDIT_BI.format(y)
        if os.path.exists(p):
            ref[y] = (json.load(open(p))["md5"], p)
    return ref


def scan(year):
    t0 = time.time()
    path = SRC[year]
    header = open(path).readline().strip().split(",")
    col = "customers_out" if "customers_out" in header else "sum"
    keys = pa.array([f"{f:05d}" for f in C2_FIPS] + [str(f) for f in C2_FIPS])
    rd = pacsv.open_csv(path, read_options=pacsv.ReadOptions(block_size=64 << 20),
                        convert_options=pacsv.ConvertOptions(
                            include_columns=["fips_code", col, "run_start_time"],
                            column_types={"fips_code": pa.string(), col: pa.string(), "run_start_time": pa.string()},
                            strings_can_be_null=True))
    n, parts, tmin, tmax = 0, [], None, None
    for b in rd:
        n += b.num_rows
        ts = b.column("run_start_time")
        lo, hi = pc.min(ts).as_py(), pc.max(ts).as_py()
        tmin = lo if tmin is None or (lo is not None and lo < tmin) else tmin
        tmax = hi if tmax is None or (hi is not None and hi > tmax) else tmax
        m = pc.is_in(pc.utf8_trim_whitespace(b.column("fips_code")), value_set=keys)
        t = pa.Table.from_batches([b]).filter(m)
        if t.num_rows:
            parts.append(t)
    df = pa.concat_tables(parts).to_pandas().rename(columns={col: "customers_out"})
    df["fips"] = pd.to_numeric(df.fips_code, errors="coerce").astype(int)
    v = pd.to_numeric(df.customers_out, errors="coerce")
    df["null"] = v.isna()
    df["ts"] = pd.to_datetime(df.run_start_time)
    nul = df[df.null][["fips", "ts"]].rename(columns={"ts": "run_start_time"})
    per = {str(f): {"rows": int((df.fips == f).sum()), "null_rows": int(((df.fips == f) & df.null).sum()),
                    "empty_rows": int(((df.fips == f) & df.customers_out.isna()).sum()),
                    "days_with_row": int(df[df.fips == f].ts.dt.floor("D").nunique()),
                    "days_with_null_row": int(nul[nul.fips == f].run_start_time.dt.floor("D").nunique())}
           for f in C2_FIPS}
    info = {"year": year, "file": os.path.relpath(path, EXP), "value_column": col, "header": header, "rows": n,
            "first_record": tmin, "last_record": tmax, "c2_rows": int(len(df)), "c2_null_rows": int(len(nul)),
            "by_county": per, "secs": round(time.time() - t0, 1)}
    log(year, n, "rows;", len(df), "C2 rows;", len(nul), "null;", info["secs"], "s")
    return nul, info


def main():
    ref = ref_md5()
    parts, infos = [], []
    for y in YEARS:
        nul, info = scan(y)
        info["md5"] = md5(SRC[y])
        r = ref.get(y)
        info["md5_reference"] = r[1] if r else None
        info["md5_matches_reference"] = (info["md5"] == r[0]) if r else None
        parts.append(nul)
        infos.append(info)
    nul = pd.concat(parts, ignore_index=True).sort_values(["fips", "run_start_time"]).reset_index(drop=True)
    nul.to_parquet(OUT_PQ, index=False)
    rawstats = {}
    for y in YEARS:
        p = f"/tmp/post_unseal_audit/rawstats/rawstats_{y}.json"
        if os.path.exists(p):
            cc = json.load(open(p))["city_counties"]
            rawstats[y] = {f: cc[str(f)]["rows_null_customers_out"] for f in C2_FIPS if str(f) in cc}
    agree = {str(i["year"]): {str(f): [i["by_county"][str(f)]["empty_rows"], v] for f, v in rawstats.get(i["year"], {}).items()
                              if i["by_county"][str(f)]["empty_rows"] != v} for i in infos}
    out = {"label": "CONFIRM-v2 C2 EAGLE-I null customers_out records, C2 counties, raw files 2014-2025 (exposure only)",
           "created_utc": utcnow(), "method": " ".join(__doc__.split("->")[0].split()),
           "records_file": os.path.relpath(OUT_PQ, EXP), "null_records_total": int(len(nul)),
           "null_records_by_county_year": {str(f): {str(y): int(((nul.fips == f) & (nul.run_start_time.dt.year == y)).sum())
                                                    for y in YEARS} for f in C2_FIPS},
           "audit_rawstats_crosscheck": {"compared": "empty customers_out rows per county-year vs "
                                                     "/tmp/post_unseal_audit/rawstats (audit counties only)",
                                         "disagreements": {k: v for k, v in agree.items() if v}},
           "files": infos}
    json.dump(out, open(OUT_JSON, "w"), indent=1, default=str)
    log("null records", len(nul), "md5 ok", {i["year"]: i["md5_matches_reference"] for i in infos})
    log("audit disagreements", out["audit_rawstats_crosscheck"]["disagreements"])


if __name__ == "__main__":
    main()

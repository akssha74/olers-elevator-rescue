"""Execution-validity checks (prereg section 'Execution validity'), run before any E1 estimate.

1. EAGLE-I UTC convention on two non-weather outages:
   - Moore County NC (FIPS 37125) substation attack; the first substation was shot at about 7 pm EST on 3 Dec 2022.
     Pass: under the UTC reading, the first 15-min snapshot with >= 10,000 customers out falls at 18:45-21:00 EST on
     3 Dec 2022.
   - Manhattan (New York County, FIPS 36061) Con Ed blackout, onset 18:47 EDT on 13 Jul 2019.
     Pass: under the UTC reading, the first snapshot with >= 20,000 customers out falls at 18:45-19:30 EDT.
2. Manhattan 13 Jul 2019 type-353 surge: the peak local hour (ALARM) of AID-filtered 353 incidents in the blackout
   ZIPs is 19, 20 or 21. Blackout ZIPs fixed from Con Ed's footprint (West 30s to West 72nd St, Fifth Ave to the
   Hudson): 10001, 10018, 10019, 10020, 10023, 10036, 10069.
3. Full-pipeline smoke run on one event (see smoke()).
"""
import gzip
import io
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, KILLED_EAGLEI, RAW  # noqa: E402

OUTF = os.path.join(DERIVED, "execution-validity.json")
ZIPS = ["10001", "10018", "10019", "10020", "10023", "10036", "10069"]


def load_out():
    return json.load(open(OUTF)) if os.path.exists(OUTF) else {}


def save(d):
    json.dump(d, open(OUTF, "w"), indent=1, default=str)


def raw_county(path, fips5):
    txt = subprocess.run(["grep", "-E", f"^{fips5},", path], capture_output=True, text=True).stdout
    hdr = open(path).readline().strip()
    d = pd.read_csv(io.StringIO(hdr + "\n" + txt), dtype={"fips_code": str})
    col = "customers_out" if "customers_out" in d.columns else "sum"
    d = d.rename(columns={col: "out"})
    d["ts"] = pd.to_datetime(d.run_start_time)
    return d[["ts", "out"]].sort_values("ts")


def utc_check(path, fips5, t0, t1, tz, thr, lo, hi, label):
    d = raw_county(path, fips5)
    d = d[(d.ts >= t0) & (d.ts <= t1)]
    first = d[d.out >= thr].ts.min()
    local = pd.Timestamp(first).tz_localize("UTC").tz_convert(tz).tz_localize(None)
    ok = bool(pd.Timestamp(lo) <= local <= pd.Timestamp(hi))
    series = d.assign(local_if_utc=d.ts.dt.tz_localize("UTC").dt.tz_convert(tz).dt.tz_localize(None))
    return {"event": label, "fips": fips5, "threshold": thr, "first_snapshot_raw": str(first),
            "local_time_if_raw_is_utc": str(local), "pass_window_local": [lo, hi], "pass": ok,
            "local_time_if_raw_were_local": str(first),
            "series_15min": series.astype(str).values.tolist()}


def jump_check(path, fips5, t0, t1, tz, jump, lo, hi, label):
    """First 15-min snapshot whose customers_out rises by >= jump over the previous snapshot."""
    d = raw_county(path, fips5)
    d = d[(d.ts >= t0) & (d.ts <= t1)].copy()
    full = pd.DataFrame({"ts": pd.date_range(t0, t1, freq="15min")}).merge(d, on="ts", how="left").fillna({"out": 0})
    full["rise"] = full.out.diff()
    first = full[full.rise >= jump].ts.min()
    local = pd.Timestamp(first).tz_localize("UTC").tz_convert(tz).tz_localize(None)
    ok = bool(pd.Timestamp(lo) <= local <= pd.Timestamp(hi))
    return {"event": label, "fips": fips5, "criterion": f"first 15-min rise >= {jump}", "first_snapshot_raw": str(first),
            "local_time_if_raw_is_utc": str(local), "pass_window_local": [lo, hi], "pass": ok,
            "local_time_if_raw_were_local": str(first),
            "series_15min": full.assign(local_if_utc=full.ts.dt.tz_localize("UTC").dt.tz_convert(tz).dt.tz_localize(None))
            .astype(str).values.tolist()}


def tz_checks():
    res = load_out()
    checks = [utc_check(os.path.join(KILLED_EAGLEI, "eaglei_outages_2022.csv"), "37125", "2022-12-03 12:00",
                        "2022-12-04 12:00", "America/New_York", 10000, "2022-12-03 18:45", "2022-12-03 21:00",
                        "Moore County NC substation attack, 3 Dec 2022")]
    p19 = os.path.join(RAW, "eaglei", "eaglei_outages_2019.csv")
    manh = utc_check(p19, "36061", "2019-07-13 12:00", "2019-07-14 12:00", "America/New_York", 20000,
                     "2019-07-13 18:45", "2019-07-13 19:30", "Manhattan Con Ed blackout, 13 Jul 2019")
    manh["usable"] = manh["first_snapshot_raw"] != "NaT"
    manh["note"] = ("EAGLE-I 2019 has no customers_out values for New York County (the field is empty on all 2,838 "
                    "rows), so the Manhattan blackout is not observable in EAGLE-I; replaced as the second "
                    "non-weather event by the Pierce County WA substation sabotage.")
    # Pierce County WA sabotage, 25 Dec 2022: PSE outage at 02:39 PST (~30 min, ~7,300 customers); Tacoma Power
    # substations attacked before the 05:26 PST burglary call (>7,000 customers until afternoon).
    pierce = jump_check(os.path.join(KILLED_EAGLEI, "eaglei_outages_2022.csv"), "53053", "2022-12-24 12:00",
                        "2022-12-26 00:00", "America/Los_Angeles", 5000, "2022-12-25 02:30", "2022-12-25 05:45",
                        "Pierce County WA substation sabotage, 25 Dec 2022")
    checks.append(pierce)
    res["check1_eaglei_utc"] = {"checks": checks, "manhattan_attempt": {k: v for k, v in manh.items() if k != "series_15min"},
                                "pass": all(c["pass"] for c in checks) and len(checks) == 2, "n_events": len(checks)}
    save(res)
    print(json.dumps({k: {kk: vv for kk, vv in c.items() if kk != "series_15min"} for k, c in
                      enumerate(checks)}, indent=1))


def manhattan353():
    res = load_out()
    rows = []
    with gzip.open(os.path.join(RAW, "nfirs", "nfirs_353_2019.jsonl.gz"), "rt") as f:
        for line in f:
            r = json.loads(line)
            if r.get("STATE") == "NY":
                rows.append(r)
    d = pd.DataFrame(rows)
    d = d[~d.AID.astype(str).isin(["3", "4", "5"])]
    d["alarm_local"] = pd.to_datetime(pd.to_numeric(d.ALARM, errors="coerce"), unit="ms")
    d["zip5"] = d.ZIP5.astype(str).str[:5]
    out = {}
    for day in ("2019-07-13", "2019-07-06"):
        s = d[(d.alarm_local.dt.normalize() == pd.Timestamp(day)) & d.zip5.isin(ZIPS)]
        out[day] = s.alarm_local.dt.hour.value_counts().reindex(range(24), fill_value=0).tolist()
    h = np.array(out["2019-07-13"])
    peak = int(h.argmax())
    res["check2_manhattan_353"] = {"zips": ZIPS, "hourly_2019_07_13": out["2019-07-13"],
                                   "hourly_2019_07_06_reference": out["2019-07-06"], "peak_local_hour": peak,
                                   "count_hours_19_21": int(h[19:22].sum()), "pass": peak in (19, 20, 21)}
    save(res)
    print(json.dumps(res["check2_manhattan_353"]))


if __name__ == "__main__":
    {"tz": tz_checks, "manhattan353": manhattan353}[sys.argv[1]]()

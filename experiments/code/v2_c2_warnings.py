"""CONFIRM-v2 C2 task 4: NWS warnings table for the C2 states, 2014-11 .. 2018-11, by the warnings_full.py method.

The study table (scratch/warnings_full_W_county.parquet) starts 2018-12. This extends it backwards for the C2 states
(CA, WA, NY, OH, MD, MN) without touching the study files:
  download  IEM watchwarn.py?accept=csv monthly, location_group=states&states=CA,WA,NY,OH,MD,MN (same service and
            columns as warnings_full.download; the state filter returns exactly the national file's county/zone rows
            for these states: checked on 2018-12, 2,509 of 2,509 rows), months 2014-11 .. 2018-12 (2018-12 is an
            overlap check) -> scratch/confirm-v2/C2/iem_vtec/raw/; IEM /api/1/nws/ugcs public-zone and fire-zone
            geometries for the six states at semi-annual dates 2014-11-01 .. 2018-10-01 -> .../ugc_geo/.
  build     warnings_full.build unchanged (significance W; county UGC by FIPS; public zones by the NWS zone-county
            file in effect, else union, else polygon overlay; FW by fire-zone overlay), module paths redirected to
            the C2 scratch folder, geometry dates = the early snapshots + the study's 2018-12-01 snapshot.
            Before 2019-04-02 no zone-county file version is on disk, so "in effect" resolves to bp02ap19 (as in
            warnings_full.latest_on_or_before); `check` compares that mapping with the overlay of the zone geometry
            valid at the warning time for the C2 counties.
            -> scratch/confirm-v2/C2/warnings_W_ugc_2014_2018.parquet, warnings_W_county_2014_2018.parquet
  check     2018-12 overlap with the study table (C2 counties), zone-mapping agreement, monthly coverage
            -> derived/confirm-v2/C2/warnings-extension.json
Exposure only.
"""
import gzip
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import warnings_full as wf  # noqa: E402
from v2_c2_common import C2D, C2S, log  # noqa: E402

STATES = ["CA", "WA", "NY", "OH", "MD", "MN"]
C2_FIPS = [6075, 53033, 36005, 36047, 36061, 36081, 36085, 39061, 24031, 27123, 53061]
IEM = os.path.join(C2S, "iem_vtec")
RAWD = os.path.join(IEM, "raw")
GEOD = os.path.join(IEM, "ugc_geo")
MONTHS = pd.period_range("2014-11", "2018-12", freq="M")
BUILD_MONTHS = pd.period_range("2014-11", "2018-11", freq="M")
EARLY_GEO = ["2014-11-01", "2015-04-01", "2015-10-01", "2016-04-01", "2016-10-01", "2017-04-01", "2017-10-01",
             "2018-04-01", "2018-10-01"]
UGC_OUT = os.path.join(C2S, "warnings_W_ugc_2014_2018.parquet")
CTY_OUT = os.path.join(C2S, "warnings_W_county_2014_2018.parquet")
for d in (RAWD, GEOD):
    os.makedirs(d, exist_ok=True)


def download():
    man = os.path.join(IEM, "manifest.jsonl")
    for m in MONTHS:
        p = os.path.join(RAWD, f"{m}.csv.gz")
        if os.path.exists(p):
            continue
        sts, ets = m.start_time.strftime("%Y-%m-%dT00:00Z"), (m + 1).start_time.strftime("%Y-%m-%dT00:00Z")
        t0 = time.time()
        params = {"accept": "csv", "sts": sts, "ets": ets, "location_group": "states", "states": ",".join(STATES)}
        b = wf.get(wf.WW, params, timeout=600)
        if not b[:400].decode("utf-8", "replace").startswith("wfo,utc_issue"):
            raise RuntimeError(f"unexpected response for {m}: {b[:200]}")
        n = b.count(b"\n") - 1
        with gzip.open(p + ".part", "wb", compresslevel=6) as f:
            f.write(b)
        os.replace(p + ".part", p)
        with open(man, "a") as f:
            f.write(json.dumps({"kind": "vtec_month", "month": str(m), "params": params, "rows": n, "bytes": len(b),
                                "sha256": wf.sha(b), "secs": round(time.time() - t0, 1),
                                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        log(m, n, "rows", round(time.time() - t0, 1), "s")
        time.sleep(2)
    for d in EARLY_GEO:
        for kind, extra in (("fire", {"just_firewx": "true"}), ("all", {})):
            p = os.path.join(GEOD, f"{kind}_{d}.geojson.gz")
            if os.path.exists(p):
                continue
            feats, shas = [], {}
            for st in STATES:
                b = wf.get(wf.UGCAPI, {"valid": d + "T12:00Z", "state": st, **extra}, timeout=300)
                feats += json.loads(b)["features"]
                shas[st] = wf.sha(b)
                time.sleep(1)
            body = json.dumps({"type": "FeatureCollection", "features": feats}).encode()
            with gzip.open(p + ".part", "wb", compresslevel=6) as f:
                f.write(body)
            os.replace(p + ".part", p)
            with open(man, "a") as f:
                f.write(json.dumps({"kind": f"ugc_geo_{kind}", "valid": d, "states": STATES, "features": len(feats),
                                    "sha256_by_state": shas,
                                    "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            log("geo", kind, d, len(feats), "features")
    for n in ("all_2018-12-01.geojson.gz", "fire_2018-12-01.geojson.gz", "all_2022-03-22.geojson.gz"):
        dst = os.path.join(GEOD, n)
        if not os.path.lexists(dst):
            os.symlink(os.path.join(wf.GEOD, n), dst)
    log("download complete")


def redirect():
    wf.IEM, wf.RAWD, wf.GEOD = IEM, RAWD, GEOD
    wf.GEO_DATES = EARLY_GEO + ["2018-12-01"]


def build():
    redirect()
    wf.build(("W",), UGC_OUT, CTY_OUT, "build_info_2014_2018.json", BUILD_MONTHS)


def check():
    redirect()
    t0 = time.time()
    res = {"source": "IEM watchwarn.py accept=csv, location_group=states, states=" + ",".join(STATES),
           "months": [str(BUILD_MONTHS[0]), str(BUILD_MONTHS[-1])],
           "build_info": json.load(open(os.path.join(IEM, "build_info_2014_2018.json")))}
    # 2018-12 overlap with the study's table (C2 counties): build the overlap month with the same code
    ov_u, ov_c = os.path.join(C2S, "warnings_W_ugc_2018_12.parquet"), os.path.join(C2S, "warnings_W_county_2018_12.parquet")
    wf.build(("W",), ov_u, ov_c, "build_info_2018_12.json", pd.period_range("2018-12", "2018-12", freq="M"))
    k = ["fips", "wfo", "vtec_year", "phenomena", "significance", "eventid", "utc_issue", "utc_expire"]
    mine = pd.read_parquet(ov_c)
    study = pd.read_parquet(wf.CTY_OUT)
    study = study[(study.utc_issue >= "2018-12-01") & (study.utc_issue < "2019-01-01")]
    a = set(map(tuple, mine[mine.fips.isin(C2_FIPS)][k].astype(str).values))
    b = set(map(tuple, study[study.fips.isin(C2_FIPS)][k].astype(str).values))
    res["overlap_2018_12_C2_counties"] = {"extension_rows": len(a), "study_rows": len(b), "common": len(a & b),
                                          "only_extension": sorted(a - b)[:20], "only_study": sorted(b - a)[:20]}
    # zone mapping: bp02ap19 used as "in effect" before 2019-04-02 versus overlay of the geometry valid then
    u = pd.read_parquet(UGC_OUT)
    c = pd.read_parquet(CTY_OUT)
    cb = wf.county_polys()
    z = u[(u.ukind == "public_zone") & u.map_src.isin(["bp_in_effect", "bp_union"])]
    gi = wf.latest_on_or_before(pd.to_datetime(wf.GEO_DATES).values, z.utc_issue.values)
    z = z.assign(geo_date=[wf.GEO_DATES[i] for i in gi])
    vers, union = wf.load_bp()
    rows = []
    for d, g in z.groupby("geo_date"):
        ov = wf.overlay_map("all", d, cb, set(g.ugc))
        for ugc in sorted(set(g.ugc)):
            bp = set(vers["bp02ap19"].get(ugc) or union.get(ugc) or ())
            o = set(ov.get(ugc, ()))
            if (bp | o) & set(C2_FIPS):
                rows.append({"geo_date": d, "ugc": ugc, "bp": sorted(bp), "overlay": sorted(o),
                             "c2_counties_bp": sorted(bp & set(C2_FIPS)), "c2_counties_overlay": sorted(o & set(C2_FIPS)),
                             "agree_on_c2_counties": (bp & set(C2_FIPS)) == (o & set(C2_FIPS)),
                             "n_rows": int((g.ugc == ugc).sum())})
    zz = pd.DataFrame(rows)
    res["zone_mapping_check_c2_counties"] = {
        "zone_date_pairs": int(len(zz)), "agree": int(zz.agree_on_c2_counties.sum()) if len(zz) else 0,
        "disagreements": zz[~zz.agree_on_c2_counties].to_dict("records") if len(zz) else []}
    cc = c[c.fips.isin(C2_FIPS)]
    res["c2_county_rows_by_year"] = cc.groupby([cc.fips, cc.utc_issue.dt.year]).size().unstack(0).fillna(0).astype(int)\
        .to_dict()
    mon = u[u.ugc.str[:2].isin(STATES)].groupby(u.utc_issue.dt.to_period("M")).size()
    res["monthly_W_ugc_rows_six_states"] = {str(k_): int(v) for k_, v in mon.items()}
    thr = 0.25 * float(mon.median())
    res["months_below_25pct_of_median"] = [str(k_) for k_, v in mon.items() if v < thr]
    res["missing_months"] = [str(m) for m in BUILD_MONTHS if m not in mon.index]
    res["secs"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(C2D, "warnings-extension.json"), "w"), indent=1, default=str)
    log(json.dumps({k_: res[k_] for k_ in ("overlap_2018_12_C2_counties", "months_below_25pct_of_median",
                                            "missing_months")}, default=str)[:1500])
    log("zone check", {k_: v for k_, v in res["zone_mapping_check_c2_counties"].items() if k_ != "disagreements"})


if __name__ == "__main__":
    {"download": download, "build": build, "check": check}[sys.argv[1]]()

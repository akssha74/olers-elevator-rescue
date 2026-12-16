"""Complete county-level NWS warnings table, Dec 2018 - Dec 2025, from the IEM VTEC archive (strengthening plan v2,
item 1). The Zenodo 18472460 file used by warnings_prep.py covers only Dec 2021 - Dec 2022.

download : all-US monthly CSVs from IEM watchwarn.py (accept=csv, all phenomena and significances; IEM selects rows
           whose VTEC begin time falls in [sts, ets), so monthly files do not overlap), gzipped to
           scratch/iem_vtec/raw/ with a manifest; NWS public-zone and fire-weather-zone geometries from the IEM
           /api/1/nws/ugcs service at each zone-county correlation version date (scratch/iem_vtec/ugc_geo/).
build    : significance W rows with a county (C) or zone (Z) UGC -> county FIPS. County UGC: state FIPS + county code.
           Public-zone UGC: NWS zone-county correlation file (bp*.dbx) in effect at the warning's begin time (latest
           version effective on or before it), else the union of all versions, else polygon overlay of the IEM zone
           geometry. Red flag warnings (FW) are issued for fire-weather zones, which the bp file does not describe, so
           FW UGCs map by polygon overlay of the IEM fire-zone geometry valid at the warning time. Overlay keeps a
           county if the intersection is >= 1% of the zone area (rule checked against bp for public zones).
           Writes scratch/warnings_full_W_ugc.parquet and scratch/warnings_full_W_county.parquet.
coverage : coverage by year and month, agreement with the Zenodo file on their overlap, known-event checks ->
           derived/strengthen/warnings-coverage.json.
s3       : S3 non-weather event list for the 2022-2024 pilot events (prereg definition) and S3 E1 ->
           derived/strengthen/S3-rerun.json.
"""
import gzip
import hashlib
import io
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, SCR, SEED  # noqa: E402

IEM = os.path.join(SCR, "iem_vtec")
RAWD = os.path.join(IEM, "raw")
GEOD = os.path.join(IEM, "ugc_geo")
ZCD = os.path.join(SCR, "nws_zonecounty")
OUTD = os.path.join(DERIVED, "strengthen")
UGC_OUT = os.path.join(SCR, "warnings_full_W_ugc.parquet")
CTY_OUT = os.path.join(SCR, "warnings_full_W_county.parquet")
WW = "https://mesonet.agron.iastate.edu/cgi-bin/request/gis/watchwarn.py"
UGCAPI = "https://mesonet.agron.iastate.edu/api/1/nws/ugcs.geojson"
NWSBP = "https://www.weather.gov/source/gis/Shapefiles/County/{}.dbx"
MONTHS = pd.period_range("2018-12", "2025-12", freq="M")
# NWS zone-county correlation versions reachable on weather.gov (names from the Wayback index and direct probes).
BP = {"bp02ap19": "2019-04-02", "bp10oc19": "2019-10-10", "bp03mr20": "2020-03-03", "bp10nv20": "2020-11-10",
      "bp30mr21": "2021-03-30", "bp08se21": "2021-09-08", "bp22mr22": "2022-03-22", "bp13se22": "2022-09-13",
      "bp08mr23": "2023-03-08", "bp19se23": "2023-09-19", "bp05mr24": "2024-03-05", "bp18mr25": "2025-03-18"}
GEO_DATES = ["2018-12-01"] + list(BP.values())
OVERLAY_MIN_ZONE_SHARE = 0.01
KEEP = ["wfo", "utc_issue", "utc_expire", "utc_prodissue", "phenomena", "gtype", "significance", "eventid", "status",
        "ugc", "is_emergency", "vtec_year"]
ST_FIPS = {"AL": 1, "AK": 2, "AZ": 4, "AR": 5, "CA": 6, "CO": 8, "CT": 9, "DE": 10, "DC": 11, "FL": 12, "GA": 13,
           "HI": 15, "ID": 16, "IL": 17, "IN": 18, "IA": 19, "KS": 20, "KY": 21, "LA": 22, "ME": 23, "MD": 24, "MA": 25,
           "MI": 26, "MN": 27, "MS": 28, "MO": 29, "MT": 30, "NE": 31, "NV": 32, "NH": 33, "NJ": 34, "NM": 35, "NY": 36,
           "NC": 37, "ND": 38, "OH": 39, "OK": 40, "OR": 41, "PA": 42, "RI": 44, "SC": 45, "SD": 46, "TN": 47, "TX": 48,
           "UT": 49, "VT": 50, "VA": 51, "WA": 53, "WV": 54, "WI": 55, "WY": 56, "AS": 60, "GU": 66, "MP": 69, "PR": 72,
           "VI": 78}
for d in (RAWD, GEOD, ZCD, OUTD):
    os.makedirs(d, exist_ok=True)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def get(url, params=None, timeout=900, tries=6):
    import requests
    for k in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers={"User-Agent": "paper-activities research"})
            if r.status_code == 200:
                return r.content
            log("HTTP", r.status_code, url, params)
        except Exception as e:  # noqa: BLE001
            log("error", type(e).__name__, str(e)[:200])
        time.sleep(min(300, 20 * 2 ** k))
    raise RuntimeError(f"failed: {url} {params}")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def download(reverse_months_only=False):
    man = os.path.join(IEM, "manifest.jsonl")
    if reverse_months_only:
        months = MONTHS[::-1]
    else:
        months = MONTHS
    for bp in BP:
        p = os.path.join(ZCD, bp + ".dbx")
        if not os.path.exists(p):
            b = get(NWSBP.format(bp), timeout=120)
            open(p, "wb").write(b)
            with open(man, "a") as f:
                f.write(json.dumps({"kind": "zonecounty", "name": bp, "bytes": len(b), "sha256": sha(b),
                                    "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            time.sleep(1)
    for m in months:
        p = os.path.join(RAWD, f"{m}.csv.gz")
        if os.path.exists(p) or os.path.exists(p + ".inprogress"):
            continue
        open(p + ".inprogress", "w").close()
        sts, ets = m.start_time.strftime("%Y-%m-%dT00:00Z"), (m + 1).start_time.strftime("%Y-%m-%dT00:00Z")
        t0 = time.time()
        b = get(WW, {"accept": "csv", "sts": sts, "ets": ets})
        head = b[:400].decode("utf-8", "replace")
        if not head.startswith("wfo,utc_issue"):
            raise RuntimeError(f"unexpected response for {m}: {head[:200]}")
        n = b.count(b"\n") - 1
        tmp = p + ".part"
        with gzip.open(tmp, "wb", compresslevel=6) as f:
            f.write(b)
        os.replace(tmp, p)
        os.remove(p + ".inprogress")
        with open(man, "a") as f:
            f.write(json.dumps({"kind": "vtec_month", "month": str(m), "sts": sts, "ets": ets, "rows": n,
                                "bytes": len(b), "sha256": sha(b), "secs": round(time.time() - t0, 1),
                                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        log(m, n, "rows", len(b) // 1_000_000, "MB", round(time.time() - t0, 1), "s")
        time.sleep(2)
    if reverse_months_only:
        log("reverse month pass complete")
        return
    download_geo()
    log("download complete")


def download_chunked(reverse=False, days=5):
    """Same monthly files as download(), each assembled from <= 5-day requests (IEM stalls on all-US month queries)."""
    man = os.path.join(IEM, "manifest.jsonl")
    for m in (MONTHS[::-1] if reverse else MONTHS):
        p = os.path.join(RAWD, f"{m}.csv.gz")
        if os.path.exists(p) or os.path.exists(p + ".inprogress"):
            continue
        open(p + ".inprogress", "w").close()
        t0 = time.time()
        edges = list(pd.date_range(m.start_time, (m + 1).start_time, freq=f"{days}D"))
        if edges[-1] != (m + 1).start_time:
            edges.append((m + 1).start_time)
        body, n, chunks = [], 0, []
        for a, b in zip(edges[:-1], edges[1:]):
            sts, ets = a.strftime("%Y-%m-%dT%H:%MZ"), b.strftime("%Y-%m-%dT%H:%MZ")
            r = get(WW, {"accept": "csv", "sts": sts, "ets": ets}, timeout=240)
            txt = r.decode("utf-8")
            if not txt.startswith("wfo,utc_issue"):
                raise RuntimeError(f"unexpected response for {sts}: {txt[:200]}")
            head, _, rest = txt.partition("\n")
            if not body:
                body.append(head + "\n")
            elif head != body[0].rstrip("\n"):
                raise RuntimeError(f"header changed within {m}")
            body.append(rest if rest.endswith("\n") or not rest else rest + "\n")
            k = rest.count("\n") + (0 if rest.endswith("\n") or not rest else 1)
            n += k
            chunks.append({"sts": sts, "ets": ets, "rows": k, "sha256": sha(r)})
            time.sleep(1)
        b = "".join(body).encode("utf-8")
        tmp = p + ".part"
        with gzip.open(tmp, "wb", compresslevel=6) as f:
            f.write(b)
        os.replace(tmp, p)
        os.remove(p + ".inprogress")
        with open(man, "a") as f:
            f.write(json.dumps({"kind": "vtec_month", "month": str(m), "sts": chunks[0]["sts"], "ets": chunks[-1]["ets"],
                                "rows": n, "bytes": len(b), "sha256": sha(b), "chunks": chunks,
                                "secs": round(time.time() - t0, 1),
                                "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
        log(m, n, "rows", len(chunks), "chunks", round(time.time() - t0, 1), "s")
    log("chunked month pass complete")


def download_geo():
    man = os.path.join(IEM, "manifest.jsonl")
    for d in GEO_DATES:
        for kind, extra in (("fire", {"just_firewx": "true"}), ("all", {})):
            p = os.path.join(GEOD, f"{kind}_{d}.geojson.gz")
            if os.path.exists(p) or os.path.exists(p + ".inprogress"):
                continue
            open(p + ".inprogress", "w").close()
            t0 = time.time()
            b = get(UGCAPI, {"valid": d + "T12:00Z", **extra})
            tmp = p + ".part"
            with gzip.open(tmp, "wb", compresslevel=6) as f:
                f.write(b)
            os.replace(tmp, p)
            os.remove(p + ".inprogress")
            with open(man, "a") as f:
                f.write(json.dumps({"kind": f"ugc_geo_{kind}", "valid": d, "bytes": len(b), "sha256": sha(b),
                                    "secs": round(time.time() - t0, 1),
                                    "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            log("geo", kind, d, len(b) // 1_000_000, "MB", round(time.time() - t0, 1), "s")
            time.sleep(2)
    log("geometry snapshots complete")


# ---------------------------------------------------------------- build
def load_bp():
    vers = {}
    for bp in BP:
        z = pd.read_csv(os.path.join(ZCD, bp + ".dbx"), sep="|", header=None, dtype=str, encoding="latin-1")
        z = z[z[6].str.fullmatch(r"\d{5}", na=False)]
        z["ugc"] = z[0] + "Z" + z[1].str.zfill(3)
        vers[bp] = z.groupby("ugc")[6].apply(lambda s: tuple(sorted(set(int(x) for x in s)))).to_dict()
    union = {}
    for m in vers.values():
        for u, fl in m.items():
            union.setdefault(u, set()).update(fl)
    return vers, {u: tuple(sorted(s)) for u, s in union.items()}


def county_polys():
    import geopandas as gpd
    cb = gpd.read_file(os.path.join(SCR, "cb_2020_us_county_500k.shp"))[["GEOID", "geometry"]]
    cb["fips"] = cb.GEOID.astype(int)
    cb = cb.to_crs(6933)
    cb["geometry"] = cb.geometry.make_valid()
    return cb[["fips", "geometry"]]


def overlay_map(kind, date, cb, ugcs=None):
    """zone UGC -> tuple of county FIPS with intersection >= OVERLAY_MIN_ZONE_SHARE of the zone area."""
    import geopandas as gpd
    with gzip.open(os.path.join(GEOD, f"{kind}_{date}.geojson.gz")) as f:
        g = gpd.read_file(io.BytesIO(f.read()))
    g = g[(g.ugc.str[2] == "Z") & g.ugc.str[:2].isin(list(ST_FIPS))]  # marine zones (AMZ, GMZ, PKZ, ...) excluded
    if ugcs is not None:
        g = g[g.ugc.isin(ugcs)]
    if g.empty:
        return {}
    g = g.to_crs(6933)
    g["geometry"] = g.geometry.make_valid()
    g = g.dissolve(by="ugc").reset_index()
    g["zarea"] = g.geometry.area
    j = gpd.sjoin(g[["ugc", "zarea", "geometry"]], cb, predicate="intersects", how="inner")
    import shapely
    inter = shapely.area(shapely.intersection(np.asarray(j.geometry.values), np.asarray(cb.geometry.loc[j.index_right].values)))
    j = j.assign(share=inter / j.zarea.values)
    j = j[j.share >= OVERLAY_MIN_ZONE_SHARE]
    return j.groupby("ugc").fips.apply(lambda s: tuple(sorted(set(int(x) for x in s)))).to_dict()


def latest_on_or_before(dates, ts):
    """index into sorted dates of the latest date <= ts (0 if ts precedes all)."""
    i = np.searchsorted(dates, ts, side="right") - 1
    return np.maximum(i, 0)


def build(sigs=("W",), ugc_out=None, cty_out=None, info_name="build_info.json", months=None):
    """sigs=("W",) is the S3 table; build_wy (W + Y advisories, 2021-12..2025-01) feeds a sensitivity count only."""
    ugc_out, cty_out = ugc_out or UGC_OUT, cty_out or CTY_OUT
    t0 = time.time()
    parts, allrows, sig_counts = [], 0, {}
    for m in (MONTHS if months is None else months):
        p = os.path.join(RAWD, f"{m}.csv.gz")
        d = pd.read_csv(p, usecols=KEEP, dtype=str, keep_default_na=False)
        allrows += len(d)
        for s, c in d.significance.value_counts().items():
            sig_counts[s] = sig_counts.get(s, 0) + int(c)
        d = d[d.significance.isin(sigs) & (d.gtype == "C") & (d.ugc.str.len() == 6) & d.ugc.str[2].isin(["C", "Z"])]
        d["month_file"] = str(m)
        parts.append(d)
    w = pd.concat(parts, ignore_index=True)
    for c in ("utc_issue", "utc_expire", "utc_prodissue"):
        w[c] = pd.to_datetime(w[c], format="%Y-%m-%d %H:%M", errors="coerce")
    w["eventid"] = pd.to_numeric(w.eventid, errors="coerce").astype("Int64")
    w["vtec_year"] = pd.to_numeric(w.vtec_year, errors="coerce").astype("Int64")
    ndup = int(w.duplicated(["wfo", "vtec_year", "phenomena", "significance", "eventid", "ugc"]).sum())
    w["never_active"] = ~(w.utc_expire > w.utc_issue)
    w["ukind"] = np.where(w.ugc.str[2] == "C", "county", np.where(w.phenomena == "FW", "fire_zone", "public_zone"))
    log("W rows", len(w), "of", allrows, "dups", ndup, round(time.time() - t0, 1), "s")

    vers, union = load_bp()
    bp_names = list(BP)
    bp_dates = pd.to_datetime(list(BP.values())).values
    geo_dates = pd.to_datetime(GEO_DATES).values
    cb = county_polys()
    iss = w.utc_issue.values

    fl_col = [None] * len(w)
    src = np.array([""] * len(w), dtype=object)
    # county UGCs
    mC = (w.ukind == "county").values
    for i in np.where(mC)[0]:
        u = w.ugc.iat[i]
        sf = ST_FIPS.get(u[:2])
        if sf is not None and u[3:].isdigit():
            fl_col[i] = (sf * 1000 + int(u[3:]),)
            src[i] = "county_ugc"
    # public zones: bp in effect, else union, else overlay (public snapshot)
    mP = (w.ukind == "public_zone").values
    vi = latest_on_or_before(bp_dates, iss)
    need_pub = {}
    for i in np.where(mP)[0]:
        u = w.ugc.iat[i]
        if u[:2] not in ST_FIPS:
            continue
        fl = vers[bp_names[vi[i]]].get(u)
        if fl is not None:
            fl_col[i], src[i] = fl, "bp_in_effect"
            continue
        fl = union.get(u)
        if fl is not None:
            fl_col[i], src[i] = fl, "bp_union"
            continue
        need_pub.setdefault(GEO_DATES[latest_on_or_before(geo_dates, iss[i:i + 1])[0]], set()).add(u)
    pub_ov = {d: overlay_map("all", d, cb, us) for d, us in need_pub.items()}
    for i in np.where(mP & (src == ""))[0]:
        u = w.ugc.iat[i]
        if u[:2] not in ST_FIPS:
            continue
        d = GEO_DATES[latest_on_or_before(geo_dates, iss[i:i + 1])[0]]
        fl = pub_ov.get(d, {}).get(u)
        if fl is None:
            for dd in pub_ov:
                if u in pub_ov[dd]:
                    fl = pub_ov[dd][u]
                    break
        if fl is not None:
            fl_col[i], src[i] = fl, "overlay_public"
    log("public zones mapped", round(time.time() - t0, 1), "s")
    # fire zones: overlay of the fire snapshot in effect, else any fire snapshot, else bp
    mF = (w.ukind == "fire_zone").values
    fire_ov = {d: overlay_map("fire", d, cb) for d in GEO_DATES}
    log("fire overlays", {d: len(v) for d, v in fire_ov.items()}, round(time.time() - t0, 1), "s")
    gi = latest_on_or_before(geo_dates, iss)
    for i in np.where(mF)[0]:
        u = w.ugc.iat[i]
        k = gi[i]
        fl = fire_ov[GEO_DATES[k]].get(u)
        s = "overlay_fire_in_effect"
        if fl is None:
            for kk in sorted(range(len(GEO_DATES)), key=lambda x: abs(x - k)):
                fl = fire_ov[GEO_DATES[kk]].get(u)
                if fl is not None:
                    s = "overlay_fire_other_snapshot"
                    break
        if fl is None:
            fl = vers[bp_names[vi[i]]].get(u) or union.get(u)
            s = "bp_fallback"
        if fl is not None:
            fl_col[i], src[i] = fl, s
    w["map_src"] = src
    w["n_counties"] = [len(f) if f else 0 for f in fl_col]
    w["marine_or_other"] = (w.ukind != "county") & ~w.ugc.str[:2].isin(list(ST_FIPS))
    w.to_parquet(ugc_out, index=False)
    rep = np.repeat(np.arange(len(w)), w.n_counties.values)
    c = w.iloc[rep][["wfo", "phenomena", "significance", "eventid", "vtec_year", "status", "ugc", "ukind", "map_src",
                     "utc_issue", "utc_expire", "utc_prodissue", "never_active", "is_emergency"]].reset_index(drop=True)
    c.insert(0, "fips", np.concatenate([np.array(f, dtype=np.int64) for f in fl_col if f]))
    nb = len(c)
    c = c.drop_duplicates(["fips", "wfo", "vtec_year", "phenomena", "significance", "eventid", "utc_issue", "utc_expire"])
    c.to_parquet(cty_out, index=False)
    # overlay rule check against bp for public zones (snapshot 2022-03-22 vs bp22mr22)
    chk = overlay_map("all", "2022-03-22", cb)
    ref = vers["bp22mr22"]
    both = [u for u in ref if u in chk]
    tp = sum(len(set(ref[u]) & set(chk[u])) for u in both)
    npr = sum(len(ref[u]) for u in both)
    npo = sum(len(chk[u]) for u in both)
    exact = sum(set(ref[u]) == set(chk[u]) for u in both)
    info = {"all_rows_read": int(allrows), "rows_by_significance": sig_counts, "W_ugc_rows": int(len(w)),
            "W_ugc_duplicate_event_ugc_rows": ndup, "never_active_rows": int(w.never_active.sum()),
            "ugc_kind_rows": w.ukind.value_counts().to_dict(), "map_src_rows": w.map_src.value_counts().to_dict(),
            "marine_zone_rows_unmapped_by_design": int(w.marine_or_other.sum()),
            "unmapped_land_rows_by_kind": w[(w.map_src == "") & ~w.marine_or_other].ukind.value_counts().to_dict(),
            "unmapped_land_ugcs_top": w[(w.map_src == "") & ~w.marine_or_other].ugc.value_counts().head(25).to_dict(),
            "unmapped_land_rows_by_year": w[(w.map_src == "") & ~w.marine_or_other].utc_issue.dt.year.value_counts().sort_index().to_dict(),
            "county_rows_before_dedup": int(nb), "county_rows": int(len(c)),
            "overlay_rule_check_public_2022-03-22_vs_bp22mr22": {
                "zones_compared": len(both), "zones_exact_same_county_set": int(exact),
                "county_pair_recall": tp / npr, "county_pair_precision": tp / npo},
            "secs": round(time.time() - t0, 1)}
    info["significances"] = list(sigs)
    json.dump(info, open(os.path.join(IEM, info_name), "w"), indent=1, default=str)
    log(json.dumps(info, default=str))


# ---------------------------------------------------------------- coverage
KNOWN = [
    {"id": "ian_2022_landfall", "desc": "Hurricane Ian landfall, Lee County FL", "fips": 12071, "ph": ["HU"],
     "at": "2022-09-28 19:00", "state": "FL"},
    {"id": "elliott_2022_blizzard_buffalo", "desc": "December 2022 winter storm (Elliott), blizzard, Erie County NY",
     "fips": 36029, "ph": ["BZ"], "at": "2022-12-24 12:00", "state": "NY"},
    {"id": "elliott_2022_national", "desc": "December 2022 winter storm (Elliott), winter/cold/wind warnings, any county",
     "fips": None, "ph": ["BZ", "WS", "WC", "HW", "IS", "LE", "EC", "HZ"], "window": ["2022-12-21 00:00", "2022-12-27 00:00"]},
    {"id": "beryl_2024_landfall", "desc": "Hurricane Beryl landfall, Matagorda County TX", "fips": 48321, "ph": ["HU"],
     "at": "2024-07-08 09:00", "state": "TX"},
    {"id": "beryl_2024_houston", "desc": "Hurricane Beryl, Harris County TX (Houston outage)", "fips": 48201,
     "ph": ["HU", "TR"], "at": "2024-07-08 09:00", "state": "TX"},
    {"id": "helene_2024_landfall", "desc": "Hurricane Helene landfall, Taylor County FL", "fips": 12123, "ph": ["HU"],
     "at": "2024-09-27 03:00", "state": "FL"},
    {"id": "helene_2024_asheville", "desc": "Hurricane Helene inland flooding, Buncombe County NC", "fips": 37021,
     "ph": ["FF", "FA", "FL"], "window": ["2024-09-26 00:00", "2024-09-28 00:00"], "state": "NC"},
    {"id": "milton_2024_landfall", "desc": "Hurricane Milton landfall, Sarasota County FL", "fips": 12115, "ph": ["HU"],
     "at": "2024-10-10 00:30", "state": "FL"},
]
KNOWN_EVENTS = [("Ian 2022", "2022-09-26", "2022-10-02", {"FL", "SC", "NC", "VA"}),
                ("Dec 2022 winter storm (Elliott)", "2022-12-21", "2022-12-27", None),
                ("Beryl 2024", "2024-07-07", "2024-07-10", {"TX", "LA"}),
                ("Helene 2024", "2024-09-25", "2024-09-29", {"FL", "GA", "SC", "NC", "TN", "VA"}),
                ("Milton 2024", "2024-10-08", "2024-10-12", {"FL"})]


def active(c, t0, t1):
    return c[(~c.never_active) & (c.utc_issue <= t1) & (c.utc_expire >= t0)]


def coverage():
    t0 = time.time()
    u = pd.read_parquet(UGC_OUT)
    c = pd.read_parquet(CTY_OUT)
    info = json.load(open(os.path.join(IEM, "build_info.json")))
    man = [json.loads(x) for x in open(os.path.join(IEM, "manifest.jsonl"))]
    mv = pd.DataFrame([m for m in man if m["kind"] == "vtec_month"]).drop_duplicates("month", keep="last")
    res = {"source": "IEM VTEC archive, cgi-bin/request/gis/watchwarn.py?accept=csv (all-US monthly, all phenomena); "
                     "NWS zone-county correlation files; IEM api/1/nws/ugcs geometries (fire-weather and public zones)",
           "months_downloaded": int(len(mv)), "first_month": mv.month.min(), "last_month": mv.month.max(),
           "all_rows_downloaded": int(mv.rows.sum()), "bytes_downloaded": int(sum(m.get("bytes", 0) for m in man)),
           "build": info}
    u["year"] = u.utc_issue.dt.year
    c["year"] = c.utc_issue.dt.year
    u["ym"] = u.utc_issue.dt.to_period("M").astype(str)
    by = {}
    for y in range(2018, 2026):
        uy, cy = u[u.year == y], c[c.year == y]
        mon = uy.groupby("ym").size()
        by[y] = {"W_ugc_rows": int(len(uy)),
                 "W_vtec_events": int(uy[["wfo", "vtec_year", "phenomena", "eventid"]].drop_duplicates().shape[0]),
                 "W_county_rows": int(len(cy)), "counties_with_any_W": int(cy.fips.nunique()),
                 "months_with_rows": int(len(mon)), "min_month_W_ugc_rows": int(mon.min()) if len(mon) else 0,
                 "max_month_W_ugc_rows": int(mon.max()) if len(mon) else 0,
                 "top_phenomena": uy.phenomena.value_counts().head(12).to_dict(),
                 "hurricane_HU_W_ugc_rows": int((uy.phenomena == "HU").sum()),
                 "tropical_storm_TR_W_ugc_rows": int((uy.phenomena == "TR").sum())}
    res["by_issue_year"] = by
    res["monthly_W_ugc_rows"] = u.groupby("ym").size().to_dict()
    # agreement with the Zenodo-derived file on its span (issue months 2021-12 .. 2022-12)
    z = pd.read_parquet(os.path.join(SCR, "warnings_W.parquet"))
    z = z[z.GTYPE == "C"]
    z["key"] = z.NWS_UGC + "|" + z.PHENOM + "|" + z.ISSUED.dt.strftime("%Y-%m-%d %H:%M")
    ii = u[(u.utc_issue >= "2021-12-01") & (u.utc_issue < "2023-01-01")].copy()
    ii["key"] = ii.ugc + "|" + ii.phenomena + "|" + ii.utc_issue.dt.strftime("%Y-%m-%d %H:%M")
    zk, ik = set(z.key), set(ii.key)
    z["ym"] = z.ISSUED.dt.to_period("M").astype(str)
    ii["ym"] = ii.utc_issue.dt.to_period("M").astype(str)
    res["zenodo_overlap_check"] = {
        "span": "issue 2021-12-01 .. 2022-12-31, significance W, county/zone UGC rows",
        "zenodo_rows": int(len(z)), "iem_rows": int(len(ii)),
        "share_zenodo_rows_found_in_iem": float(np.mean(z.key.isin(ik))),
        "share_iem_rows_found_in_zenodo": float(np.mean(ii.key.isin(zk))),
        "by_month_zenodo_vs_iem_rows": {m: [int((z.ym == m).sum()), int((ii.ym == m).sum())]
                                        for m in sorted(set(z.ym) | set(ii.ym))}}
    # known-event checks
    ke = []
    for k in KNOWN:
        if "at" in k:
            a = b = pd.Timestamp(k["at"])
        else:
            a, b = pd.Timestamp(k["window"][0]), pd.Timestamp(k["window"][1])
        act = active(c[c.phenomena.isin(k["ph"])], a, b)
        r = {"id": k["id"], "desc": k["desc"], "phenomena": k["ph"], "time_utc": k.get("at") or k["window"]}
        if k["fips"] is not None:
            hit = act[act.fips == k["fips"]]
            r.update({"fips": k["fips"], "found": bool(len(hit) > 0),
                      "matches": hit[["phenomena", "wfo", "eventid", "ugc", "utc_issue", "utc_expire", "status"]]
                      .astype(str).head(5).to_dict("records")})
            st = ST_FIPS[k["state"]]
            r["state_counties_with_phenomena_active"] = int(act[act.fips // 1000 == st].fips.nunique())
        else:
            r.update({"found": bool(len(act) > 0), "counties_with_phenomena_active": int(act.fips.nunique()),
                      "states_with_phenomena_active": int((act.fips // 1000).nunique()),
                      "by_phenomenon_counties": act.groupby("phenomena").fips.nunique().to_dict()})
        ke.append(r)
    res["known_event_checks"] = ke
    res["known_event_checks_all_found"] = bool(all(r["found"] for r in ke))
    res["secs"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(OUTD, "warnings-coverage.json"), "w"), indent=1, default=str)
    log(json.dumps({k: res[k] for k in ("months_downloaded", "known_event_checks_all_found")}),
        json.dumps(res["zenodo_overlap_check"], default=str)[:600])


# ---------------------------------------------------------------- S3
def classify(pv, epp, wc, hours=12):
    byc = {f: g for f, g in wc.groupby("fips")}
    nonw, why = [], {}
    for e in pv.itertuples():
        hit = []
        for r in epp[epp.event_id == e.event_id].itertuples():
            g = byc.get(r.fips)
            if g is None:
                continue
            a, b = r.onset - pd.Timedelta(hours=hours), r.onset + pd.Timedelta(hours=hours)
            m = (g.utc_issue <= b) & (g.utc_expire >= a)
            if m.any():
                hit += g.loc[m, "phenomena"].tolist()
        if hit:
            why[int(e.event_id)] = sorted(set(hit))
        else:
            nonw.append(int(e.event_id))
    return nonw, why


def assert_coverage(c, t0, t1):
    """Fail closed if any calendar month spanned by [t0, t1] has too few warning rows."""
    mon = c.groupby(c.utc_issue.dt.to_period("M")).size()
    need = pd.period_range(t0.to_period("M"), t1.to_period("M"), freq="M")
    got = mon.reindex(need, fill_value=0)
    thr = 0.25 * float(mon.median())
    bad = got[got < thr]
    if len(bad):
        raise AssertionError(f"warnings coverage gap: {bad.to_dict()} (threshold {thr:.0f} county rows/month)")
    return {"months_checked": int(len(need)), "min_county_rows_in_a_month": int(got.min()), "threshold": thr}


def s3():
    from estimate import INSTR, e1_block, load_events, panel_arrays, warnings_nonweather, window_rows
    t0 = time.time()
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    ep, ev = load_events()
    pilot_all = ev[ev.pilot]
    pv = pilot_all[pilot_all.event_id.isin(ar.event_id.unique())]
    assert pilot_all.year.between(2022, 2024).all() and ar.year.between(2022, 2024).all()
    ep_all = ep[ep.event_id.isin(pilot_all.event_id)]
    c = pd.read_parquet(CTY_OUT)
    cov = assert_coverage(c, ep_all.onset.min() - pd.Timedelta(hours=12), ep_all.onset.max() + pd.Timedelta(hours=12))
    wc = c[~c.never_active & c.fips.isin(ep_all.fips.unique())]
    nonw, why = classify(pv, ep_all, wc)
    nonw_all, why_all = classify(pilot_all, ep_all, wc)
    nonw_nofw, _ = classify(pv, ep_all, wc[wc.phenomena != "FW"])
    old_nonw, _ = warnings_nonweather(ar)
    res = {"definition": "non-weather = no episode county with an active NWS warning (VTEC significance W, any "
                         "phenomenon, county or zone UGC mapped to counties) overlapping onset +/- 12 h; population = "
                         "2022-2024 pilot events with >= 1 reporting-adequate outage-county window (as in the pilot)",
           "warnings_table": "scratch/warnings_full_W_county.parquet (IEM VTEC, warnings_full.py build)",
           "coverage_assertion": cov,
           "pilot_events_total": int(len(pilot_all)), "pilot_events_with_rows_population": int(len(pv)),
           "non_weather_events": int(len(nonw)), "non_weather_event_ids": nonw,
           "non_weather_events_by_year": pv[pv.event_id.isin(nonw)].groupby("year").size().to_dict(),
           "population_by_year": pv.groupby("year").size().to_dict(),
           "non_weather_among_all_226_pilot_events": int(len(nonw_all)),
           "sensitivity_non_weather_if_red_flag_FW_ignored": int(len(nonw_nofw)),
           "old_pilot_list_reproduced_n": int(len(old_nonw)),
           "old_pilot_nonweather_now_weather": int(len(set(old_nonw) - set(nonw))),
           "now_nonweather_not_in_old_list": sorted(set(nonw) - set(old_nonw))}
    ph = pd.Series([p for v in why.values() for p in v]).value_counts()
    res["weather_events_flagging_phenomena_event_counts"] = ph.to_dict()
    res["events_flagged_only_by_non_hydromet_TS_or_AF"] = sorted(e for e, v in why.items() if set(v) <= {"TS", "AF"})
    res["events_flagged_only_by_red_flag_FW"] = sorted(e for e, v in why.items() if set(v) == {"FW"})
    desc = pv.set_index("event_id").loc[nonw, ["start", "n_counties", "max_peak", "states", "year"]]
    res["non_weather_events"] = int(len(nonw))
    res["non_weather_event_table"] = desc.reset_index().astype(str).to_dict("records")
    kev = []
    for name, a, b, states in KNOWN_EVENTS:
        m = (pilot_all.start >= a) & (pilot_all.start < b)
        if states is not None:
            m &= pilot_all.states.apply(lambda s: bool(set(str(s).split(",")) & states))
        for e in pilot_all[m].itertuples():
            kev.append({"storm": name, "event_id": int(e.event_id), "start_utc": str(e.start), "states": e.states,
                        "has_rows": bool(e.event_id in set(pv.event_id)),
                        "old_label": "non-weather" if e.event_id in set(old_nonw) else ("weather" if e.event_id in set(pv.event_id) else "n/a"),
                        "new_label": "non-weather" if e.event_id in set(nonw_all) else "weather",
                        "phenomena": why_all.get(int(e.event_id), [])})
    res["known_storm_pilot_events"] = kev
    res["known_storm_events_all_weather_now"] = bool(all(k["new_label"] == "weather" for k in kev))
    # E1 on the non-weather events' rows (same construction as estimate.run)
    pn, pr, starts = panel_arrays(["y", "onset3", "stock"])
    idx, evv, fp = window_rows(ar, starts)
    mus = {k: pr["mu" + k].values.astype(float)[idx] for k in INSTR}
    mus["T"] = pr["muT"].values.astype(float)[idx]
    y = pn.y.values.astype(float)[idx]
    on, st = pn.onset3.values[idx].astype(float), pn.stock.values[idx].astype(float)
    ok = np.isfinite(on) & np.isfinite(st) & np.all([np.isfinite(mus[k]) for k in INSTR], axis=0)
    y, on, st, evv = y[ok], on[ok], st[ok], evv[ok]
    mus = {k: v[ok] for k, v in mus.items()}
    m3 = np.isin(evv, nonw)
    res["non_weather_events_with_rows"] = int(len(np.unique(evv[m3])))
    res["non_weather_rows"] = int(m3.sum())
    rng = np.random.default_rng(SEED)
    if m3.sum() > 0 and len(np.unique(evv[m3])) >= 2:
        E1 = e1_block(y[m3], {k: mus[k][m3] for k in INSTR}, on[m3], st[m3], evv[m3], rng)
        res["E1"] = E1
        lo, hi = E1["G"]["beta_on_ci95"]
        res["E1_primary_instrument"] = "G (pilot primary)"
        res["E1_G_beta_on"] = E1["G"]["beta_on"]
        res["E1_G_beta_on_ci95"] = [lo, hi]
        res["E1_observed_353_in_rows"] = float(y[m3].sum())
    mo = np.isin(evv, old_nonw)
    Xo = np.column_stack([np.ones(mo.sum()), on[mo] / 1e4, st[mo] / 1e4])
    res["old_list_point_estimate_G_beta_on_reproduced"] = float(np.linalg.lstsq(Xo, y[mo] - mus["G"][mo], rcond=None)[0][1])
    # fragility diagnostics (not decision inputs)
    ev3 = np.unique(evv[m3])
    loo = {}
    for e in ev3:
        mm = m3 & (evv != e)
        X = np.column_stack([np.ones(mm.sum()), on[mm] / 1e4, st[mm] / 1e4])
        loo[int(e)] = float(np.linalg.lstsq(X, y[mm] - mus["G"][mm], rcond=None)[0][1])
    per = pd.DataFrame({"ev": evv[m3], "y": y[m3], "ex": y[m3] - mus["G"][m3], "on": on[m3]}).groupby("ev").sum()
    res["S3_diagnostics_not_decision_inputs"] = {
        "events_with_any_353_in_rows": int((per.y > 0).sum()),
        "loo_G_beta_on_min_max": [min(loo.values()), max(loo.values())],
        "loo_G_beta_on_by_dropped_event": loo,
        "loo_events_whose_removal_moves_beta_on_most": sorted(loo, key=lambda k: abs(loo[k] - res["E1_G_beta_on"]))[::-1][:3],
        "per_event_observed_excess_G_onset3": per.reset_index().astype(float).round(3).to_dict("records")}
    wy = os.path.join(SCR, "warnings_full_WY_county.parquet")
    if os.path.exists(wy):
        cwy = pd.read_parquet(wy)
        cwy = cwy[~cwy.never_active & cwy.fips.isin(ep_all.fips.unique())]
        nonw_wy, why_wy = classify(pv, ep_all, cwy)
        res["S3_diagnostics_not_decision_inputs"]["non_weather_if_advisories_Y_also_count"] = {
            "n": int(len(nonw_wy)), "event_ids": nonw_wy,
            "advisory_phenomena_flagging_the_warning_free_events": pd.Series(
                [p for e in nonw if e in why_wy for p in why_wy[e]]).value_counts().to_dict()}
    n3 = res["non_weather_events_with_rows"]
    if n3 < 10:
        res["verdict"] = f"INSUFFICIENT (< 10 non-weather events; {n3} with rows). E1 is descriptive only."
    else:
        res["verdict"] = "CLAIM" if not (lo <= 0 <= hi) else "NO CLAIM (interval includes 0)"
    res["secs"] = round(time.time() - t0, 1)
    json.dump(res, open(os.path.join(OUTD, "S3-rerun.json"), "w"), indent=1, default=str)
    log(json.dumps({k: res.get(k) for k in ("non_weather_events", "non_weather_events_with_rows", "E1_G_beta_on",
                                            "E1_G_beta_on_ci95", "verdict", "old_pilot_list_reproduced_n")}, default=str))


if __name__ == "__main__":
    {"download": download, "download_reverse": lambda: download(True), "download_geo": download_geo,
     "download_chunked": download_chunked, "download_chunked_reverse": lambda: download_chunked(True),
     "build": build, "coverage": coverage,
     "build_wy": lambda: build(("W", "Y"), os.path.join(SCR, "warnings_full_WY_ugc.parquet"),
                               os.path.join(SCR, "warnings_full_WY_county.parquet"), "build_info_WY.json",
                               pd.period_range("2021-12", "2025-01", freq="M")),
     "s3": s3}[sys.argv[1]]()

"""CONFIRM-v2 C2 tasks 3-4: outage onsets and control onsets in the CAD counties (exposure and all-call totals only).

Reads EAGLE-I hourly exposure, the raw-file EAGLE-I null records (v2_c2_nulls), the NWS warnings tables, the audit's
usage spans and panel exposure flags, the Census dose shares (v2_c2_doses) and the CAD monthly ALL-call totals. No
elevator row is read.

Outage onsets (task 3, `onsets`). County x UTC-hour mean customers out (post_unseal_audit_city.hourly_city, 2014-11 ..
2025-12, gap hours carried forward). Episodes: strengthen.relaxed_episodes(abs_thr=5000, frac_thr=0, min_h=4), i.e.
>= 5,000 customers out for >= 4 consecutive hours; episodes of one county whose onsets lie within 24 h of the previous
onset are one onset (post_unseal_audit_city.cluster). Per onset: UTC and local onset hour, peak customers out (cluster
peak and peak in hours 0..+24), customer-hours in hours 0..+24 (UTC hours onset .. onset+24 inclusive), MCC customers,
and:
  (a) used/fresh exactly as post_unseal_audit_city (analysed NFIRS windows, item-6 321 intervals, development E1-FE
      county-years, G/L training/validation rows); CITY extended to the C2 counties incl. Ramsey and Snohomish.
  (b) clean pre-period: customers out < 1,000 at every UTC hour -24 .. -3.
  (c) CAD coverage: local hours from onset -24 h - 56 days (8 baseline weeks) to onset +72 h inside the source's
      label coverage (COVER).
  (d) EAGLE-I coverage: every calendar month overlapping that span has county EAGLE-I rows on >= 80% of its days
      (the audit's gaps: SF before 2018-06, Snohomish before 2019-07, Ramsey 2016-09..2017-03, New York and Richmond
      2017-11..2019-09, ...), and the county is not New York County 36061 (EAGLE-I never observes Manhattan-scale
      outages, audit section 3d).
  (e) all-call completeness: every calendar month overlapping that span has an all-call total >= 50% of the
      source's median month (NYC city-wide; Ramsey Medical/Fire rows; SF and Everett unit rows).
  (f) null-record rule: the county has no raw EAGLE-I record with null customers_out whose run_start_time lies in
      [onset - 24 h, onset + 25 h), i.e. UTC hours -24 .. +24 (raw 2014-2025 files, v2_c2_nulls).
Role: passes (b)-(f) -> C2-confirm if fresh, C2-dev otherwise; else excluded. Also per onset: the VTEC W phenomena
(red flag excluded, never-active dropped) active in the county within +/- 12 h of onset (issue <= onset + 12 h and
expire >= onset - 12 h, as confirm.window_warned), dose share s and D = peak x s (dose-shares.json), and an
informational overlap flag with the C1 2019 windows (derived/confirm-v2/C1/windows.csv; not a filter).

Control onsets (task 4, `controls`). NWS VTEC significance-W warnings except FW (red flag) mapped to the county,
never-active rows dropped: study table (scratch/warnings_full_W_county.parquet) from 2018-12-01, C2 extension
(scratch/confirm-v2/C2/warnings_W_county_2014_2018.parquet) before. Warning family of a county = the phenomena active
within +/- 12 h of one or more of that county's C2 outage onsets (C2-confirm or C2-dev, before the control split).
Only warnings of the county's family enter; first active hour = UTC issue (VTEC begin) floored to the hour; family
warnings of one county within 24 h of the previous one are one onset. Kept if no >= 5,000 episode onset (any
episode, before merging) lies within +/- 72 h, county customers out < 1,000 at every UTC hour -24 .. +24, filters
(c)-(e) as above and the null-record rule (f). Role by seeded hash: C2-dev-control if
int(sha256(f'{fips}|{local_onset_iso}'), 16) % 2 == 0 else C2-confirm-control, local_onset_iso = naive local onset
hour in ISO format (e.g. 2019-03-04T14:00:00). For accounting only, the same candidate and filter steps are also run
on all W warnings (no family restriction); counts go to controls-meta.json.

usage: v2_c2_onsets.py onsets    -> derived/confirm-v2/C2/onsets.csv, episodes_5k.csv, onsets-meta.json
       v2_c2_onsets.py controls  -> derived/confirm-v2/C2/controls.csv, controls-meta.json (needs onsets.csv)
"""
import gzip
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import post_unseal_audit_city as pua  # noqa: E402
import strengthen as S  # noqa: E402
from v2_c2_common import C2D, C2S, EXP, FIPS_SOURCE, SOURCES, load_sources, log, sha_file  # noqa: E402

C2_COUNTIES = {6075: "San Francisco CA", 53033: "King WA", 36005: "Bronx NY", 36047: "Kings (Brooklyn) NY",
               36061: "New York (Manhattan) NY", 36081: "Queens NY", 36085: "Richmond (Staten Island) NY",
               39061: "Hamilton OH", 24031: "Montgomery MD", 27123: "Ramsey MN", 53061: "Snohomish WA"}
# CAD label coverage (local wall clock, [start, end)); brief task 3(c), intersected with the snapshot spans in cad_cover()
COVER = {"seattle": ("2003-11-08", None), "sf": ("2000-04-13", None), "nyc": ("2019-08-16", "2026-07-01"),
         "cincinnati": ("2015-01-01", None), "montgomery": (None, None), "ramsey": ("2017-01-01", "2026-09-01"),
         "everett": ("2015-10-27", "2026-09-01")}
THR, MIN_H, MERGE_H = 5000.0, 4, 24
CLEAN_PRE, CLEAN_CTRL = 1000.0, 1000.0
BASE_WEEKS = 8
EAGLEI_DAY_SHARE = 0.80
ALLCALL_SHARE = 0.50
MANHATTAN = 36061
NULL_LO_H, NULL_HI_H = 24, 25
WARN_ACTIVE_H = 12
WARN_STUDY = os.path.join(common.SCR, "warnings_full_W_county.parquet")
WARN_EXT = os.path.join(C2S, "warnings_W_county_2014_2018.parquet")
WARN_SPLIT = pd.Timestamp("2018-12-01")
NULLS_PQ = os.path.join(C2S, "eaglei_null_records.parquet")
NULLS_JSON = os.path.join(C2D, "null-records.json")
DOSES = os.path.join(C2D, "dose-shares.json")
C1_WINDOWS = os.path.join(common.DERIVED, "confirm-v2", "C1", "windows.csv")
C2_ROLES = ("C2-confirm", "C2-dev")


def cad_cover():
    src = load_sources()
    out = {}
    for k, (a, b) in COVER.items():
        sp = src[k]["span_all_rows"]
        first = pd.Timestamp(sp["first"]).ceil("D")
        last = pd.Timestamp(sp["last"]).floor("D")
        a = max(pd.Timestamp(a), first) if a else first
        b = min(pd.Timestamp(b), last) if b else last
        out[k] = (a, b)
    return out


def monthly_all():
    """source -> {Period('M'): all-call total}; month flags (e) against 50% of the source's median month."""
    src = load_sources()
    tot, bad = {}, {}
    for k in SOURCES:
        with gzip.open(os.path.join(EXP, src[k]["monthly_all_file"]), "rt") as f:
            rows = json.load(f)
        d = pd.DataFrame(rows)
        if k == "ramsey":
            d = d[d.agency_type == "Medical/Fire"]
        d["m"] = pd.to_datetime(d.ym).dt.to_period("M")
        s = d.groupby("m").n.apply(lambda x: x.astype(float).sum())
        tot[k] = s
        bad[k] = set(s.index[s < ALLCALL_SHARE * s.median()])
    return tot, bad


def eaglei_month_share(h):
    h = h[["fips", "hour"]].copy()
    h["day"] = h.hour.dt.floor("D")
    h["m"] = h.hour.dt.to_period("M")
    d = h.groupby(["fips", "m"]).day.nunique()
    return {(int(f), m): n / m.days_in_month for (f, m), n in d.items()}


def span_months(a, b):
    return list(pd.period_range(a.to_period("M"), b.to_period("M"), freq="M"))


def filters_cde(fips, onset_local, cover, tot, bad, esh):
    key = FIPS_SOURCE[fips]
    a = onset_local - pd.Timedelta(hours=24) - pd.Timedelta(days=7 * BASE_WEEKS)
    b = onset_local + pd.Timedelta(hours=72)
    ca, cb = cover[key]
    c_ok = bool(a >= ca and b < cb + pd.Timedelta(days=1))
    months = span_months(a, b)
    ebad = [str(m) for m in months if esh.get((fips, m), 0.0) < EAGLEI_DAY_SHARE]
    d_ok = (len(ebad) == 0) and fips != MANHATTAN
    s = tot[key]
    abad = [str(m) for m in months if (m not in s.index) or (m in bad[key])]
    e_ok = len(abad) == 0
    return c_ok, d_ok, e_ok, ebad, abad


def null_counter():
    """(fips, onset_utc) -> (null records in [onset - 24 h, onset + 25 h), window inside the raw files' span)."""
    nr = pd.read_parquet(NULLS_PQ)
    by = {int(f): np.sort(g.run_start_time.values.astype("datetime64[m]")) for f, g in nr.groupby("fips")}
    meta = json.load(open(NULLS_JSON))
    first = min(pd.Timestamp(i["first_record"]) for i in meta["files"])
    last = max(pd.Timestamp(i["last_record"]) for i in meta["files"]) + pd.Timedelta(minutes=15)

    def count(f, o):
        o = pd.Timestamp(o)
        lo, hi = o - pd.Timedelta(hours=NULL_LO_H), o + pd.Timedelta(hours=NULL_HI_H)
        t = by.get(int(f))
        n = 0 if t is None else int(np.searchsorted(t, np.datetime64(hi, "m"), "left") -
                                    np.searchsorted(t, np.datetime64(lo, "m"), "left"))
        return n, bool(lo >= first and hi <= last)
    info = {"file": os.path.relpath(NULLS_PQ, EXP), "sha256": sha_file(NULLS_PQ), "records": int(len(nr)),
            "raw_span": [str(first), str(last)], "null_records_json_sha256": sha_file(NULLS_JSON)}
    return count, info


def dose_shares():
    d = json.load(open(DOSES))
    return {int(f): float(v["s"]) for f, v in d["shares"].items()}, sha_file(DOSES)


def c1_spans():
    w = pd.read_csv(C1_WINDOWS, parse_dates=["onset_local"])
    w = w[w.fips.isin(list(C2_COUNTIES))]
    return {int(f): list(zip(g.onset_local - pd.Timedelta(hours=24), g.onset_local + pd.Timedelta(hours=72), g.role))
            for f, g in w.groupby("fips")}


def c1_overlap(c1, f, ol):
    a, b = ol - pd.Timedelta(hours=24), ol + pd.Timedelta(hours=72)
    return ";".join(sorted({r for x, y, r in c1.get(int(f), []) if x <= b and y >= a}))


def hourly_series(h):
    return {int(f): g.set_index("hour").out for f, g in h.groupby("fips")}


def max_out(ser, a, b):
    s = ser.loc[a:b] if ser is not None else pd.Series(dtype=float)
    return float(s.max()) if len(s) else 0.0


def warnings_table():
    k = ["fips", "phenomena", "significance", "wfo", "eventid", "vtec_year", "ugc", "ukind", "utc_issue", "utc_expire",
         "never_active"]
    a = pd.read_parquet(WARN_EXT, columns=k)
    b = pd.read_parquet(WARN_STUDY, columns=k)
    a = a[a.utc_issue < WARN_SPLIT]
    b = b[b.utc_issue >= WARN_SPLIT]
    w = pd.concat([a, b], ignore_index=True)
    w = w[w.fips.isin(list(C2_COUNTIES)) & (w.significance == "W") & (w.phenomena != "FW") & ~w.never_active]
    return w.dropna(subset=["utc_issue"]).reset_index(drop=True)


def active_phenomena(w, f, o, hours=WARN_ACTIVE_H):
    g = w[w.fips == f]
    a, b = o - pd.Timedelta(hours=hours), o + pd.Timedelta(hours=hours)
    return sorted(set(g.phenomena[(g.utc_issue <= b) & (g.utc_expire >= a)]))


def load_common():
    t0 = time.time()
    pua.CITY = dict(C2_COUNTIES)
    cover = cover_ = cad_cover()
    tot, bad = monthly_all()
    h, gaps = pua.hourly_city()
    log("hourly loaded", len(h), round(time.time() - t0, 1), "s")
    cty = common.counties().set_index("fips")
    esh = eaglei_month_share(h)
    hs = hourly_series(h)
    nullc, ninfo = null_counter()
    return dict(cover=cover_, tot=tot, bad=bad, h=h, gaps=gaps, cty=cty, esh=esh, hs=hs, nullc=nullc, ninfo=ninfo,
                w=warnings_table(), c1=c1_spans()), cover


def outage_onsets(h, cust, cty, cover, tot, bad, esh, hs, nullc, w, s_by, c1):
    ep = S.relaxed_episodes(h, cust, abs_thr=THR, frac_thr=0.0, min_h=MIN_H)
    ep20 = S.relaxed_episodes(h, cust, abs_thr=20000.0, frac_thr=0.0, min_h=MIN_H)
    sp = pua.used_spans()
    el = pd.read_csv(os.path.join(common.SCR, "eligibility.csv"))
    elig = {(int(r.fips), int(r.year)): bool(r.eligible) for r in el.itertuples()}
    elig_all = dict(elig)
    elig_all.update({(int(r.fips), 2025): bool(r.eligible) for r in pd.read_csv(pua.ELIG25).itertuples()})
    on = pua.flag(pua.cluster(ep), cty, sp, elig)
    on["county_year_eligible"] = [elig_all.get((int(f), int(y))) if 2020 <= y <= 2025 else None
                                  for f, y in zip(on.fips, on.year)]
    on = pua.panel_flags(on)
    on["used_instruments"] = (on.instr_train_hours > 0) | (on.instr_val_hours > 0)
    on["fresh_window"] = ~on.used_window
    on["fresh"] = on.fresh & ~on.used_instruments
    rows = []
    for r in on.itertuples():
        f = int(r.fips)
        ser = hs.get(f)
        o = pd.Timestamp(r.onset)
        pre = max_out(ser, o - pd.Timedelta(hours=24), o - pd.Timedelta(hours=3))
        wv = ser.loc[o:o + pd.Timedelta(hours=24)] if ser is not None else pd.Series(dtype=float)
        c_ok, d_ok, e_ok, ebad, abad = filters_cde(f, r.onset_local, cover, tot, bad, esh)
        b_ok = pre < CLEAN_PRE
        nn, n_in = nullc(f, o)
        f_ok = nn == 0
        g20 = ep20[ep20.fips == f]
        why = [n for n, ok in (("b_pre_period_not_clean", b_ok), ("c_outside_cad_coverage", c_ok),
                               ("d_eaglei_coverage", d_ok), ("e_allcall_incomplete", e_ok),
                               ("f_null_records", f_ok)) if not ok]
        role = ("C2-confirm" if r.fresh else "C2-dev") if not why else "excluded"
        s = s_by[f]
        rows.append({"fips": f, "county": C2_COUNTIES[f], "source": FIPS_SOURCE[f], "onset_utc": o,
                     "onset_local": r.onset_local, "tz": cty.tzid[f], "end_utc": pd.Timestamp(r.end),
                     "n_episodes": int(r.n_episodes), "peak": float(r.peak),
                     "peak_0_24": float(wv.max()) if len(wv) else 0.0, "cust_hours_0_24": float(wv.sum()),
                     "mcc_customers": float(cust.get(f, np.nan)),
                     "ge20k_4h_within_72h": bool(((g20.onset >= o - pd.Timedelta(hours=24)) &
                                                  (g20.onset <= o + pd.Timedelta(hours=72))).any()),
                     "used_in": ";".join(r.used_in), "used_window": bool(r.used_window),
                     "used_321_interval": bool(r.used_321_interval), "dev_E1FE_all_hours": bool(r.dev_E1FE_all_hours),
                     "used_instruments": bool(r.used_instruments), "instr_train_hours": int(r.instr_train_hours),
                     "instr_val_hours": int(r.instr_val_hours), "t_lag_input_hours": int(r.t_lag_input_hours),
                     "county_year_eligible": r.county_year_eligible, "fresh": bool(r.fresh),
                     "max_out_pre_m24_m3": pre, "b_clean_pre": b_ok, "c_cad_coverage": c_ok, "d_eaglei_ok": d_ok,
                     "d_eaglei_bad_months": ";".join(ebad), "e_allcall_ok": e_ok, "e_allcall_bad_months": ";".join(abad),
                     "null_records_pm24": nn, "null_window_inside_raw": n_in, "f_null_ok": f_ok,
                     "w_phenomena_pm12": ",".join(active_phenomena(w, f, o)),
                     "overlaps_C1_window": c1_overlap(c1, f, r.onset_local),
                     "exclusion": ";".join(why), "role": role, "dose_share": s, "D": float(r.peak) * s})
    return pd.DataFrame(rows), ep


def families(on):
    c2 = on[on.role.isin(C2_ROLES)]
    fam = {}
    for f, g in c2.groupby("fips"):
        fam[int(f)] = sorted({p for x in g.w_phenomena_pm12.fillna("") for p in str(x).split(",") if p})
    return fam


def control_onsets(w, ep, cty, cover, tot, bad, esh, hs, nullc, c1, fam=None):
    if fam is not None:
        w = w[[p in fam.get(int(f), ()) for f, p in zip(w.fips, w.phenomena)]]
    w = w.assign(hour=w.utc_issue.dt.floor("h"))
    rows = []
    for f, g in w.groupby("fips"):
        f = int(f)
        g = g.sort_values("hour")
        new = (g.hour - g.hour.shift()) > pd.Timedelta(hours=MERGE_H)
        new.iloc[0] = True
        g = g.assign(cl=new.cumsum())
        eo = ep[ep.fips == f].onset.values
        ser = hs.get(f)
        for _, gg in g.groupby("cl"):
            o = gg.hour.min()
            near = bool(len(eo) and (np.abs((eo - o.to_datetime64()) / np.timedelta64(1, "h")) <= 72).any())
            mx = max_out(ser, o - pd.Timedelta(hours=24), o + pd.Timedelta(hours=24))
            ol = o.tz_localize("UTC").tz_convert(cty.tzid[f]).tz_localize(None).floor("h")
            c_ok, d_ok, e_ok, ebad, abad = filters_cde(f, ol, cover, tot, bad, esh)
            nn, n_in = nullc(f, o)
            why = [n for n, ok in (("outage_5k_onset_within_72h", not near), ("out_ge_1000_in_m24_p24", mx < CLEAN_CTRL),
                                   ("c_outside_cad_coverage", c_ok), ("d_eaglei_coverage", d_ok),
                                   ("e_allcall_incomplete", e_ok), ("f_null_records", nn == 0)) if not ok]
            key = f"{f}|{ol.isoformat()}"
            hv = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2
            role = ("C2-dev-control" if hv == 0 else "C2-confirm-control") if not why else "excluded"
            rows.append({"fips": f, "county": C2_COUNTIES[f], "source": FIPS_SOURCE[f], "onset_utc": o,
                         "onset_local": ol, "tz": cty.tzid[f], "n_warnings_merged": int(len(gg)),
                         "phenomena": ",".join(sorted(set(gg.phenomena))), "ugcs": ",".join(sorted(set(gg.ugc))),
                         "first_warning_phenomena": ",".join(sorted(set(gg[gg.hour == o].phenomena))),
                         "first_warning_ugcs": ",".join(sorted(set(gg[gg.hour == o].ugc))),
                         "county_family": ",".join(fam.get(f, ())) if fam is not None else "",
                         "last_warning_hour_utc": gg.hour.max(), "outage_5k_within_72h": near,
                         "max_out_m24_p24": mx, "c_cad_coverage": c_ok, "d_eaglei_ok": d_ok,
                         "d_eaglei_bad_months": ";".join(ebad), "e_allcall_ok": e_ok,
                         "e_allcall_bad_months": ";".join(abad), "null_records_pm24": nn,
                         "null_window_inside_raw": n_in, "f_null_ok": nn == 0,
                         "overlaps_C1_window": c1_overlap(c1, f, ol), "hash_key": key, "hash_mod2": hv,
                         "exclusion": ";".join(why), "role": role})
    return pd.DataFrame(rows)


def counts(df, by=("source", "fips", "role")):
    return df.groupby(list(by)).size().reset_index().astype(str).values.tolist()


def excl_counts(df):
    return df.exclusion[df.exclusion.fillna("") != ""].str.split(";").explode().value_counts().to_dict()


def run_onsets():
    t0 = time.time()
    X, cover = load_common()
    cust = common.mcc()
    s_by, s_sha = dose_shares()
    on, ep = outage_onsets(X["h"], cust, X["cty"], cover, X["tot"], X["bad"], X["esh"], X["hs"], X["nullc"], X["w"],
                           s_by, X["c1"])
    on.to_csv(os.path.join(C2D, "onsets.csv"), index=False)
    log("onsets", len(on), on.groupby(["source", "role"]).size().to_dict())
    ep.assign(source=ep.fips.map(FIPS_SOURCE)).to_csv(os.path.join(C2D, "episodes_5k.csv"), index=False)
    meta = {"label": "CONFIRM-v2 C2 task 3 (EAGLE-I exposure, raw null records, warnings, Census shares, CAD monthly "
                     "all-call totals; no elevator row read)",
            "definitions": __doc__, "cad_coverage_local": {k: [str(a), str(b)] for k, (a, b) in cover.items()},
            "allcall_bad_months": {k: sorted(str(m) for m in v) for k, v in X["bad"].items()},
            "allcall_median_month": {k: float(v.median()) for k, v in X["tot"].items()},
            "eaglei_gap_hours_by_year": X["gaps"],
            "eaglei_months_below_80pct_days": {str(f): sorted(str(m) for (ff, m), s in X["esh"].items()
                                                              if ff == f and s < EAGLEI_DAY_SHARE and m.year >= 2014)
                                               for f in C2_COUNTIES},
            "null_records": X["ninfo"], "dose_shares": {str(k): v for k, v in s_by.items()},
            "dose_shares_json_sha256": s_sha,
            "episodes_5k_total": int(len(ep)), "onsets_total": int(len(on)),
            "onset_roles": counts(on), "onset_exclusions": excl_counts(on),
            "onsets_overlapping_C1_windows": int((on.overlaps_C1_window.fillna("") != "").sum()),
            "onsets_null_window_partly_outside_raw": int((~on.null_window_inside_raw).sum()),
            "files": {"onsets.csv": sha_file(os.path.join(C2D, "onsets.csv")),
                      "episodes_5k.csv": sha_file(os.path.join(C2D, "episodes_5k.csv"))},
            "secs": round(time.time() - t0, 1)}
    json.dump(meta, open(os.path.join(C2D, "onsets-meta.json"), "w"), indent=1, default=str)
    log("done", meta["secs"], "s", "onsets.csv", meta["files"]["onsets.csv"])


def run_controls():
    t0 = time.time()
    X, cover = load_common()
    on = pd.read_csv(os.path.join(C2D, "onsets.csv"), keep_default_na=False)
    ep = pd.read_csv(os.path.join(C2D, "episodes_5k.csv"), parse_dates=["onset", "end"])
    fam = families(on)
    args = (ep, X["cty"], cover, X["tot"], X["bad"], X["esh"], X["hs"], X["nullc"], X["c1"])
    w = X["w"]
    ct = control_onsets(w, *args, fam=fam)
    ct.to_csv(os.path.join(C2D, "controls.csv"), index=False)
    log("controls", len(ct), ct.groupby(["source", "role"]).size().to_dict())
    ref = control_onsets(w, *args, fam=None)
    ref_keep = ref[ref.exclusion == ""]
    wf = w[[p in fam.get(int(f), ()) for f, p in zip(w.fips, w.phenomena)]]
    meta = {"label": "CONFIRM-v2 C2 task 4 (warnings, EAGLE-I exposure, raw null records, CAD monthly all-call totals; "
                     "no elevator row read)",
            "definitions": __doc__, "warn_active_hours": WARN_ACTIVE_H,
            "warning_family_by_county": {str(f): fam.get(f, []) for f in C2_COUNTIES},
            "warnings_rows_all_W": int(len(w)), "warnings_rows_family": int(len(wf)),
            "warnings_rows_by_county_all_family": {str(f): [int((w.fips == f).sum()), int((wf.fips == f).sum())]
                                                   for f in C2_COUNTIES},
            "warnings_sources": {"before_2018-12-01": os.path.relpath(WARN_EXT, EXP),
                                 "from_2018-12-01": os.path.relpath(WARN_STUDY, EXP)},
            "warnings_sha256": {"extension": sha_file(WARN_EXT), "study": sha_file(WARN_STUDY)},
            "controls_total": int(len(ct)), "control_roles": counts(ct), "control_exclusions": excl_counts(ct),
            "controls_overlapping_C1_windows": int((ct.overlaps_C1_window.fillna("") != "").sum()),
            "controls_null_window_partly_outside_raw": int((~ct.null_window_inside_raw).sum()) if len(ct) else 0,
            "accounting_all_W_no_family": {
                "candidates": int(len(ref)), "candidates_by_fips": ref.groupby("fips").size().astype(int)
                .rename(index=str).to_dict(),
                "passing_all_other_filters": int(len(ref_keep)),
                "passing_by_fips": ref_keep.groupby("fips").size().astype(int).rename(index=str).to_dict(),
                "passing_by_source_role": counts(ref_keep, ("source", "role")),
                "exclusions": excl_counts(ref)},
            "inputs": {"onsets.csv": sha_file(os.path.join(C2D, "onsets.csv")),
                       "episodes_5k.csv": sha_file(os.path.join(C2D, "episodes_5k.csv")),
                       "null_records": X["ninfo"]},
            "files": {"controls.csv": sha_file(os.path.join(C2D, "controls.csv"))},
            "secs": round(time.time() - t0, 1)}
    json.dump(meta, open(os.path.join(C2D, "controls-meta.json"), "w"), indent=1, default=str)
    log("done", meta["secs"], "s", "controls.csv", meta["files"]["controls.csv"])


if __name__ == "__main__":
    {"onsets": run_onsets, "controls": run_controls}[sys.argv[1]]()

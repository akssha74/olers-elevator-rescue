"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321): per-window flags for the revised preregistration
(research/confirmatory-preregistration-v2.md: null-record rule, secondary measures 1, 2, 3 and 9). Exposure, warnings
and model predictions only; no outcome is read.

  null records   raw EAGLE-I 2019 (raw/eaglei/eaglei_outages_2019.csv; 2018/2020 files only if a window reaches past
                 2019, which none does): a window is flagged if its county has >= 1 record with null customers_out
                 in UTC hours -24..+24 around the window's onset (onset hour floored; records with run_start_time in
                 [onset - 24 h, onset + 25 h)); also hours -6..+6 for context. An event survives if it keeps >= 1 outage
                 and >= 1 placebo window. The rule is primary if >= 25 C1 events survive, else a C1 sensitivity.
  file hash      sha256 of raw/nfirs/nfirs_353_2019.jsonl.gz against derived/pilot-result.json data_provenance.
  hazard match   Amendment A1.4 as confirm.hazard_matched: confirm.window_warned (any VTEC W, not never-active, in the
                 window's county overlapping onset +/- 12 h); an event is warned if any of its outage windows is;
                 a placebo window is kept if its status equals its event's. Coverage checked with confirm.warn_coverage.
                 (hazard_matched itself also fits the DiD on outcome arrays, so only its keep rule is run here.)
  clean onset    >= 1% of MCC customers out at any local hour k = -24..-3 (panel frac; windows.csv pre_peakfrac).
  placebo in time  the same county and window shifted 168 h earlier: muL finite at all k = -2..+1 (regenerated 2019
                 predictions), sum muL over k = -2..+1; overlap of the shifted k = -24..+72 with (a) any C1 candidate
                 outage window of the county (windows3, before DQ) and (b) any 2019 EAGLE-I episode window of the
                 county (frozen episodes, onset -24..+72); peak fraction out over the shifted k = -24..+72; touch of
                 New York County 2019-07-13 / 07-06.
  day / night    local onset hour 07:00-21:59 = day; window peak customers out (k = 0..72) from windows.csv.
Output: derived/confirm-v2/C1/windows-flags.csv (one row per window, keyed as windows.csv), flags-summary.json.
"""
import json
import os
import time

import numpy as np
import pandas as pd
import pyarrow.csv as pacsv

import v2_c1_common as V
import v2_c1_windows as W

C = V.C
S = C.S
RAW19 = os.path.join(C.RAW, "eaglei", "eaglei_outages_2019.csv")
NFIRS19 = os.path.join(C.RAW, "nfirs", "nfirs_353_2019.jsonl.gz")
MIN_EVENTS = 25


def load_windows():
    """windows.csv and the matching select3 frame (same order: window_id = row)."""
    win = pd.read_csv(os.path.join(V.OUT, "windows.csv"))
    S.set_block(**W.block(W.OUTW, W.XSW, W.e19))
    w3 = pd.read_parquet(os.path.join(W.XSW, "windows3.parquet"))
    ny = (w3.fips == W.NYC).values
    w3 = w3[~(ny & (W.touches(w3.t0.values, W.NYC_DAY) | W.touches(w3.t0_alt.values, W.NYC_DAY)))].reset_index(drop=True)
    ws = S.select3(w3)
    assert len(ws) == len(win) and (ws.event_id.values == win.event_id.values).all() and \
        (ws.fips.values == win.fips.values).all() and (ws.onset_local.values == win.onset_local.values).all()
    return win, ws, w3


def null_records(win):
    t0 = time.time()
    tbl = pacsv.read_csv(RAW19, convert_options=pacsv.ConvertOptions(
        column_types={"fips_code": "string", "customers_out": "float64"}, strings_can_be_null=True,
        include_columns=["fips_code", "customers_out", "run_start_time"]))
    df = tbl.to_pandas()
    n_rows = len(df)
    tmin, tmax = df.run_start_time.min(), df.run_start_time.max()
    nul = df[df.customers_out.isna()].copy()
    del df, tbl
    nul["fips"] = pd.to_numeric(nul.fips_code, errors="coerce")
    nul = nul.dropna(subset=["fips"])
    nul["fips"] = nul.fips.astype(int)
    by = {f: np.sort(g.run_start_time.values.astype("datetime64[m]")) for f, g in nul.groupby("fips")}
    on = pd.to_datetime(win.onset_utc).dt.floor("h").values.astype("datetime64[m]")
    out = {}
    for lab, a, b in (("pm24", -24, 25), ("pm6", -6, 7)):
        cnt = np.zeros(len(win), int)
        for i, (f, o) in enumerate(zip(win.fips.values, on)):
            t = by.get(int(f))
            if t is not None:
                lo, hi = o + np.timedelta64(a * 60, "m"), o + np.timedelta64(b * 60, "m")
                cnt[i] = int(np.searchsorted(t, hi, "left") - np.searchsorted(t, lo, "left"))
        out[lab] = cnt
    cover = (on - np.timedelta64(24 * 60, "m") >= np.datetime64(tmin, "m")) & \
            (on + np.timedelta64(24 * 60, "m") <= np.datetime64(tmax, "m"))
    info = {"file": V.rel(RAW19), "rows": int(n_rows), "null_customers_out_rows": int(len(nul)),
            "counties_with_null_rows": int(nul.fips.nunique()), "first_record_utc": str(tmin), "last_record_utc": str(tmax),
            "windows_fully_inside_file_pm24": int(cover.sum()), "secs": round(time.time() - t0, 1)}
    return out, cover, info


def survival(win, excl):
    keep = win[~excl]
    o = set(keep[keep.role == "outage"].event_id)
    p = set(keep[keep.role == "placebo"].event_id)
    ev = o & p
    k2 = keep[keep.event_id.isin(ev)]
    return {"windows_excluded": int(excl.sum()),
            "outage_windows_excluded": int((excl & (win.role == "outage")).sum()),
            "placebo_windows_excluded": int((excl & (win.role == "placebo")).sum()),
            "events_surviving": len(ev), "events_before": int(win.event_id.nunique()),
            "events_lost": sorted(int(e) for e in set(win.event_id) - ev),
            "outage_windows_surviving": int((k2.role == "outage").sum()),
            "placebo_windows_surviving": int((k2.role == "placebo").sum()),
            "customers_out_peak_sum_surviving_outage_windows": float(k2[k2.role == "outage"].peak_customers_out_k0_72.sum())}


def hazard(ws, win):
    c = C.load_warnings()
    on = pd.to_datetime(ws.onset_utc)
    cov = C.warn_coverage(c, on.min() - pd.Timedelta(hours=12), on.max() + pd.Timedelta(hours=12))
    wd = C.window_warned(ws.assign(onset_utc=on), c)
    isO = (ws.role == "O").values
    evw = pd.Series(wd[isO]).groupby(ws.event_id.values[isO]).any()
    ew = ws.event_id.map(evw).fillna(False).values.astype(bool)
    keep = isO | (wd == ew)
    P = ~isO
    kept = win[P & keep]
    res = {"coverage": cov, "events_warned": int(evw.sum()), "events_not_warned": int((~evw).sum()),
           "placebo_windows_total": int(P.sum()), "placebo_windows_warned": int((P & wd).sum()),
           "placebo_windows_kept": int((P & keep).sum()),
           "events_with_placebo_after_matching": int(kept.event_id.nunique()),
           "events_without_placebo_after_matching": int(len(evw) - kept.event_id.nunique())}
    return wd, ew, keep, res


def placebo_in_time(win, ws, w3):
    idx = json.load(open(os.path.join(V.OUT, "predictions-2019-index.json")))
    pr = pd.read_parquet(os.path.join(V.PANEL19_DIR, "predictions.parquet"), columns=["muL"])
    n, fl = idx["hours_per_county"], idx["counties"]
    muL = pr.muL.values.reshape(len(fl), n)
    cix = {f: i for i, f in enumerate(fl)}
    t0s = ws.t0.values.astype(int) - 168
    m = S.wmat(muL, ws.fips.map(cix).values.astype(int), t0s, ks=np.arange(-2, 2))
    fin = np.isfinite(m).all(1)
    ex = S.exposure(("frac",))
    pk = S.rowmax(S.wmat(ex["frac"], ws.ci.values, t0s, offset=S.H0))
    del ex
    cand = w3[w3.role == "O"]
    ep, _ = W.events_2019()
    ep = ep[(ep.onset >= pd.Timestamp("2018-12-01")) & (ep.onset < pd.Timestamp("2020-02-01"))]
    tz = C.counties().set_index("fips").tzid
    epi = {}
    for f, g in ep.groupby("fips"):
        f = int(f)
        if f in tz.index and isinstance(tz[f], str):
            epi[f] = np.array([S.local_index(o, tz[f]) for o in g.onset])
    ov_c1, ov_ep = np.zeros(len(ws), bool), np.zeros(len(ws), bool)
    for i, (f, t) in enumerate(zip(ws.fips.values, t0s)):
        c1 = cand.t0.values[cand.fips.values == f]
        ov_c1[i] = bool(np.any(np.abs(c1 - t) <= 96))
        e = epi.get(int(f))
        ov_ep[i] = bool(e is not None and np.any(np.abs(e - t) <= 96))
    nyc = (ws.fips.values == W.NYC) & (W.touches(t0s, W.NYC_DAY) | W.touches(t0s, W.PILOT_DAY2))
    return {"shift_t0": t0s, "muL_all_finite": fin, "sum_muL": np.where(fin, np.nansum(m, 1), np.nan),
            "n_finite": np.isfinite(m).sum(1), "peakfrac": pk, "ov_c1": ov_c1, "ov_ep": ov_ep, "nyc": nyc}


def main():
    t0 = time.time()
    win, ws, w3 = load_windows()
    rec = json.load(open(os.path.join(C.DERIVED, "pilot-result.json")))["data_provenance"]
    r19 = [r for r in rec if r.get("file") == V.rel(NFIRS19)]
    h_now = V.sha(NFIRS19)
    hash_chk = {"file": V.rel(NFIRS19), "sha256_now": h_now,
                "recorded": [{"where": "experiments/derived/pilot-result.json data_provenance[%d]" % rec.index(r),
                              "sha256": r.get("sha256"), **{k: v for k, v in r.items() if k not in ("file", "sha256")}}
                             for r in r19],
                "match": bool(r19) and all(r.get("sha256") == h_now for r in r19)}
    V.log("hash", hash_chk["match"])
    nul, cover, ninfo = null_records(win)
    V.log("null records", ninfo)
    wd, ew, keep, hz = hazard(ws, win)
    pit = placebo_in_time(win, ws, w3)
    isO = (win.role == "outage").values
    fl = pd.DataFrame({
        "window_id": win.window_id, "event_id": win.event_id, "fips": win.fips, "role": win.role,
        "onset_utc": win.onset_utc, "onset_local": win.onset_local,
        "null_records_utc_pm24": nul["pm24"], "null_flag_pm24": nul["pm24"] > 0,
        "null_records_utc_pm6": nul["pm6"], "null_flag_pm6": nul["pm6"] > 0,
        "raw_file_covers_pm24": cover,
        "warned_pm12h": wd, "event_warned": ew, "hazard_matched_keep": keep,
        "hazard_matched_placebo": (~isO) & keep,
        "pre_peakfrac_k-24_-3": win["pre_peakfrac_k-24_-3"],
        "clean_onset_violation_ge_1pct": win["pre_peakfrac_k-24_-3"].values >= 0.01,
        "local_onset_hour": win.hod, "day_onset_07_21": win.hod.between(7, 21),
        "peak_customers_out_k0_72": win.peak_customers_out_k0_72,
        "shift7d_t0_local_hour_index": pit["shift_t0"], "shift7d_onset_local": (pd.Timestamp("2019-01-01") + pd.to_timedelta(pit["shift_t0"], unit="h")).astype(str),
        "shift7d_muL_all_finite_k-2_+1": pit["muL_all_finite"], "shift7d_n_finite_muL_k-2_+1": pit["n_finite"],
        "shift7d_sum_muL_k-2_+1": pit["sum_muL"], "shift7d_peakfrac_k-24_72": pit["peakfrac"],
        "shift7d_overlaps_c1_outage_window_same_county": pit["ov_c1"],
        "shift7d_overlaps_2019_episode_window_same_county": pit["ov_ep"],
        "shift7d_touches_nyc_pilot_days": pit["nyc"]})
    fl.to_csv(os.path.join(V.OUT, "windows-flags.csv"), index=False)
    s24, s6 = survival(win, fl.null_flag_pm24.values), survival(win, fl.null_flag_pm6.values)
    status = "primary exclusion rule" if s24["events_surviving"] >= MIN_EVENTS else "C1 sensitivity analysis (fewer than 25 events survive)"
    P, O = ~isO, isO
    ok_shift = pit["muL_all_finite"]
    res = {"step": "v2_c1_flags", "method": " ".join(__doc__.split()), "nfirs_353_2019_hash": hash_chk,
           "null_record_rule": {"raw": ninfo, "hours_pm24": s24, "hours_pm6_context": s6,
                                "min_events_for_primary": MIN_EVENTS, "status": status,
                                "events_with_any_flagged_window_pm24": int(win[fl.null_flag_pm24].event_id.nunique())},
           "hazard_matched_placebo": hz,
           "clean_onset": {"outage_windows_violating": int((fl.clean_onset_violation_ge_1pct & O).sum()),
                           "outage_windows": int(O.sum()),
                           "events_keeping_an_outage_window": int(win[O & ~fl.clean_onset_violation_ge_1pct].event_id.nunique()),
                           "placebo_windows_violating": int((fl.clean_onset_violation_ge_1pct & P).sum())},
           "day_night": {"outage_day": int((fl.day_onset_07_21 & O).sum()), "outage_night": int((~fl.day_onset_07_21 & O).sum()),
                         "placebo_day": int((fl.day_onset_07_21 & P).sum()), "placebo_night": int((~fl.day_onset_07_21 & P).sum()),
                         "peak_customers_out_present_all_windows": bool(win.peak_customers_out_k0_72.notna().all())},
           "placebo_in_time": {
               "windows_with_muL_all_k-2_+1": {"outage": int((ok_shift & O).sum()), "placebo": int((ok_shift & P).sum()),
                                              "total": int(ok_shift.sum()), "of": int(len(win))},
               "sum_muL_k-2_+1": {"outage": float(np.nansum(pit["sum_muL"][O])), "placebo": float(np.nansum(pit["sum_muL"][P]))},
               "overlap_c1_outage_window_same_county": {"outage": int((pit["ov_c1"] & O).sum()), "placebo": int((pit["ov_c1"] & P).sum())},
               "overlap_2019_episode_window_same_county": {"outage": int((pit["ov_ep"] & O).sum()), "placebo": int((pit["ov_ep"] & P).sum())},
               "shifted_peakfrac_ge_1pct": {"outage": int((pit["peakfrac"][O] >= 0.01).sum()), "placebo": int((pit["peakfrac"][P] >= 0.01).sum())},
               "touches_nyc_pilot_days": int(pit["nyc"].sum()),
               "overlap_rule": "shifted k = -24..+72 overlaps another window's k = -24..+72 (|t0 difference| <= 96 h)"},
           "file": {"path": V.rel(os.path.join(V.OUT, "windows-flags.csv")), "sha256": V.sha(os.path.join(V.OUT, "windows-flags.csv"))},
           "secs": round(time.time() - t0, 1)}
    V.dump(res, "flags-summary.json")


if __name__ == "__main__":
    main()

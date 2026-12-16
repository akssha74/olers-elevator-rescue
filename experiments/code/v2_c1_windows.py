"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321), task 4: C1 events and windows (exposure only).

Code path of post_unseal_audit_2019_feasibility.py windows(): the frozen 2019-2024 events build (scratch/events via
estimate.load_events) with the B1 event rule applied to 2019 (event starts in 2019 and has a county >= 20,000
customers out); strengthen.build_windows3 through strengthen.set_block with confirm.block_cfg('B1') settings adapted
to 2019 (H0 = 0, NH3 = 2019 local hours, T2022 = P0 = 2019-01-01, YEARS = (2019,), T_END = 2020-01-01, development
panel exposure, frozen development share20 cut points), the DQ rule, the placebo rule and strengthen.select3. Changes
from the audit: eligibility = rule E19 (v2_c1_eligibility.py) in place of the audit scenarios, and PRED = None
(build_windows3 reads exposure only). Windows of New York County (36061) whose hours k = -24..+72 (primary or
event-start onset) touch local day 2019-07-13 are dropped before select3 (pilot execution-validity check 2).
Expected counts are sums of the regenerated 2019 muL, muG, muT, muTf (v2_c1_predict.py c1) over k = -2..+1 and
k = 0..+5: model predictions, not outcomes. No outcome column is read.
Outputs (derived/confirm-v2/C1): windows.csv, windows-expected.csv, windows-summary.json, windows-build/windows3.json;
scratch/confirm-v2/C1/windows-build/windows3.parquet (all candidate windows before select3).
"""
import json
import os
import time

import numpy as np
import pandas as pd

import v2_c1_common as V

C = V.C
S = C.S
OUTW = os.path.join(V.OUT, "windows-build")
XSW = os.path.join(V.XS, "windows-build")
NYC, NYC_DAY, PILOT_DAY2 = 36061, pd.Timestamp("2019-07-13"), pd.Timestamp("2019-07-06")
AUDIT_S2 = {"eligible_counties": 415, "events_with_dq_pass_outage_window": 27, "outage_windows_dq_pass": 66,
            "outage_counties": 56, "placebo_windows": 298, "events_with_placebo_window": 27,
            "outage_windows_lost_to_dq": 5, "customers_out_peak_sum_outage_windows": 3.03e6,
            "no_active_warning_events": 3, "no_active_warning_events_red_flag_ignored": 4}
LAG_EDGES = {"T_fewer_than_4_lag_weeks (before 2019-01-29)": "2019-01-29",
             "ai_lag7_zero_filled (before 2019-01-08)": "2019-01-08",
             "ai_lag7_7d_partly_zero (before 2019-01-14)": "2019-01-14",
             "ai_lag7_28d_partly_zero (before 2019-02-04)": "2019-02-04",
             "ai_lag7_28d_B2_path_vs_panel_difference (before 2019-01-04)": "2019-01-04"}


def events_2019():
    ep, ev = C.est.load_events()
    ev = ev.copy()
    ev["pilot"] = (ev.year == 2019) & (ev.max_peak >= 20000)
    return ep, ev


def e19():
    e = pd.read_csv(V.ELIG19)
    return {(int(r.fips), 2019): (bool(r.eligible), False) for r in e.itertuples()}, e


def touches(t0, day):
    d0 = C.nhours("2019-01-01", day)
    return (t0 - 24 < d0 + 24) & (t0 + 72 >= d0)


def predictions():
    idx = json.load(open(os.path.join(V.OUT, "predictions-2019-index.json")))
    pr = pd.read_parquet(os.path.join(V.PANEL19_DIR, "predictions.parquet"))
    n, fl = idx["hours_per_county"], idx["counties"]
    assert idx["first_local_hour"] == "2019-01-01 00:00:00" and len(pr) == n * len(fl)
    return {c: pr[c].values.reshape(len(fl), n) for c in ("muL", "muG", "muT", "muTf")}, {f: i for i, f in enumerate(fl)}


def block(out, xs, elig):
    return C.block_cfg("B1", out, xs, LABEL=V.LABEL, PRED=None, H0=0, NH3=V.N19, T2022=pd.Timestamp("2019-01-01"),
                       YEARS=(2019,), T_END=pd.Timestamp("2020-01-01"), P0=pd.Timestamp("2019-01-01"),
                       MED=os.path.join(xs, "med"), DRIFT=os.path.join(xs, "drift"),
                       DRIFT_DIRS=(os.path.join(xs, "drift"),), EVENTS=events_2019, ELIGIBILITY=elig)


def s2check():
    """Path check: this block configuration with the audit's S2 eligibility (2021 flags) must reproduce the audit's
    S2 windows (/tmp/post_unseal_audit/block2019/S2_flag2021/windows3.parquet) and its task-2 counts."""
    t0_ = time.time()
    el = pd.read_csv(os.path.join(C.SCR, "eligibility.csv"))
    e = el[el.year == 2021]
    ok = {int(r.fips): (bool(r.eligible), bool(r.eligible_v2)) for r in e.itertuples()}
    tab = pd.DataFrame([{"fips": f, "year": 2019, "eligible": v[0], "eligible_v2": v[1]} for f, v in ok.items()])
    d = os.path.join(V.XS, "windows-s2check")
    S.set_block(**block(d, d, lambda: ({(f, 2019): v for f, v in ok.items()}, tab)))
    S.build_windows3()
    w = pd.read_parquet(os.path.join(d, "windows3.parquet"))
    ref_p = "/tmp/post_unseal_audit/block2019/S2_flag2021/windows3.parquet"
    ref = pd.read_parquet(ref_p) if os.path.exists(ref_p) else None
    ws = S.select3(w)
    O, P = ws[ws.role == "O"], ws[ws.role == "P"]
    mine = {"eligible_counties_2019": int(sum(v[0] for v in ok.values())),
            "events_with_outage_window_any_dq": int(w[w.role == "O"].event_id.nunique()),
            "outage_windows_before_dq": int((w.role == "O").sum()), "outage_windows_dq_pass": int(len(O)),
            "events_with_dq_pass_outage_window": int(O.event_id.nunique()), "outage_counties": int(O.fips.nunique()),
            "placebo_windows_primary": int(len(P)), "events_with_placebo_window": int(P.event_id.nunique()),
            "customers_out_peak_sum_outage_windows": float(O.peak_out.sum())}
    aud = json.load(open(os.path.join(V.STUDY, "research", "next-test-2019-audit.json")))["task2"]["windows"]["S2_flag2021"]
    diff = {k: [v, aud[k]] for k, v in mine.items() if v != aud[k]}
    res = {"step": "v2_c1_windows s2check", "method": s2check.__doc__, "counts": mine, "count_mismatches_vs_audit": diff,
           "windows3_frame_equal_to_audit_parquet": None if ref is None else bool(w.equals(ref)),
           "audit_parquet": ref_p if ref is not None else "absent",
           "pass": bool(not diff and (ref is None or w.equals(ref))), "secs": round(time.time() - t0_, 1)}
    V.dump(res, "windows-path-check-S2.json")


def main():
    t0_ = time.time()
    S.set_block(**block(OUTW, XSW, e19))
    S.build_windows3()
    w = pd.read_parquet(os.path.join(XSW, "windows3.parquet"))
    wj = json.load(open(os.path.join(OUTW, "windows3.json")))
    ny = (w.fips == NYC).values
    drop = ny & (touches(w.t0.values, NYC_DAY) | touches(w.t0_alt.values, NYC_DAY))
    ny_day2 = ny & ~drop & (touches(w.t0.values, PILOT_DAY2) | touches(w.t0_alt.values, PILOT_DAY2))
    excl = w[drop][["event_id", "fips", "role", "onset_local", "t0", "t0_alt"]].astype(str).to_dict("records")
    wx = w[~drop].reset_index(drop=True)
    ws = S.select3(wx)
    ex = S.exposure(("frac",))
    ws["pre_peakfrac_k-24_-3"] = S.rowmax(S.wmat(ex["frac"], ws.ci.values, ws.t0.values, ks=np.arange(-24, -2), offset=S.H0))
    del ex
    ep, ev = events_2019()
    evi = ev.set_index("event_id")
    cty = C.counties().set_index("fips")
    win = pd.DataFrame({
        "window_id": np.arange(len(ws)), "event_id": ws.event_id.values, "fips": ws.fips.values,
        "county": ws.fips.map(cty.name).values, "state": ws.fips.map(cty.state_abbr).values,
        "role": np.where(ws.role == "O", "outage", "placebo"), "tz": ws.fips.map(cty.tzid).values,
        "onset_utc": ws.onset_utc.astype(str).values, "onset_local": ws.onset_local.values,
        "t0_local_hour_index_from_2019_01_01": ws.t0.values, "hod": ws.hod.values,
        "peak_customers_out_k0_72": ws.peak_out.values, "peak_frac_out_k-24_72": ws.peakfrac.values,
        "customers_out_k0": ws.out0.values, "newly_out_k-6_72": ws.newly_out.values,
        "pre_peakfrac_k-24_-3": ws["pre_peakfrac_k-24_-3"].values,
        "dist_km_to_event": ws.dist_km.values, "nearest_outage_fips": ws.nearest_fips.values,
        "share20": ws.share20.values, "tier": ws.tier.values, "d10": ws.d10.values, "dq_pass": ws.dq_pass.values,
        "event_start_utc": ws.event_id.map(evi.start).astype(str).values,
        "event_max_peak_customers": ws.event_id.map(evi.max_peak).values,
        "event_states": ws.event_id.map(evi.states).values})
    win.to_csv(os.path.join(V.OUT, "windows.csv"), index=False)
    mu, cix = predictions()
    ci1 = ws.fips.map(cix).values.astype(int)
    t0 = ws.t0.values.astype(int)
    E = win[["window_id", "event_id", "fips", "role", "onset_local"]].copy()
    for tag, ks in (("k-2_+1", np.arange(-2, 2)), ("k0_+5", np.arange(0, 6))):
        for c in ("muL", "muG", "muT", "muTf"):
            m = S.wmat(mu[c], ci1, t0, ks=ks)
            fin = np.isfinite(m)
            E[f"E_{c[2:]}_{tag}"] = np.where(fin.all(1), np.nansum(m, 1), np.nan)
            E[f"n_finite_{c[2:]}_{tag}"] = fin.sum(1)
    base = np.datetime64("2019-01-01T00", "h")
    hr = base + (t0[:, None] + np.arange(-2, 2)[None, :]).astype("timedelta64[h]")
    hr_full = base + (t0[:, None] + S.KS[None, :]).astype("timedelta64[h]")
    lag = {}
    for name, edge in LAG_EDGES.items():
        a = hr < np.datetime64(edge + "T00", "h")
        b = hr_full < np.datetime64(edge + "T00", "h")
        E[f"hours_k-2_+1_{name.split(' ')[0]}"] = a.sum(1)
        lag[name] = {"window_hours_k-2_+1": int(a.sum()), "windows_k-2_+1": int(a.any(1).sum()),
                     "window_hours_k-24_+72": int(b.sum()), "windows_k-24_+72": int(b.any(1).sum())}
    E.to_csv(os.path.join(V.OUT, "windows-expected.csv"), index=False)
    O, P = ws[ws.role == "O"], ws[ws.role == "P"]
    isO = (E.role == "outage").values
    c = C.load_warnings()
    wb = C.warning_block(wx, ep, c)
    el, _ = e19()
    tot = {}
    for col in [k for k in E.columns if k.startswith("E_")]:
        tot[col] = {"outage": float(E.loc[isO, col].sum()), "placebo": float(E.loc[~isO, col].sum()),
                    "outage_windows_nan": int(E.loc[isO, col].isna().sum()),
                    "placebo_windows_nan": int(E.loc[~isO, col].isna().sum())}
    eL = E["E_L_k-2_+1"]
    rows = {"eligible_counties": int(sum(ok for ok, _ in el.values())),
            "events_pilot_definition_2019": int(ev[ev.pilot].shape[0]),
            "events_with_outage_window_any_dq": int(wx[wx.role == "O"].event_id.nunique()),
            "events_with_dq_pass_outage_window": int(O.event_id.nunique()),
            "outage_windows_dq_pass": int(len(O)), "outage_counties": int(O.fips.nunique()),
            "placebo_windows": int(len(P)), "events_with_placebo_window": int(P.event_id.nunique()),
            "placebo_counties": int(P.fips.nunique()),
            "outage_windows_lost_to_dq": int(((wx.role == "O") & ~wx.dq_pass).sum()),
            "customers_out_peak_sum_outage_windows": float(O.peak_out.sum()),
            "no_active_warning_events": wb["n_no_active_warning"],
            "no_active_warning_events_red_flag_ignored": wb["A1_9_red_flag_ignored"]["n_no_active_warning"]}
    res = {"step": "v2_c1_windows", "method": " ".join(__doc__.split()),
           "cutpoints_frozen_from_development": C.dev_cut(), "summary_rows_audit_table_2a": rows,
           "audit_S2_flag2021_reference": AUDIT_S2,
           "difference_vs_audit_S2": {k: (rows[k] - v if isinstance(v, int) else round(rows[k] - v, 0))
                                      for k, v in AUDIT_S2.items()},
           "windows3_json": {k: wj[k] for k in ("dq_rule", "n_outage_windows_dq", "n_events_with_outage_dq",
                                                "n_placebo_windows_dq", "n_events_with_placebo_dq",
                                                "placebo_rejected_peakfrac_ge_1pct")},
           "new_york_county_exclusion": {"rule": "drop windows of 36061 whose k = -24..+72 touch local 2019-07-13",
                                         "candidate_windows_of_36061": int(ny.sum()), "dropped": excl,
                                         "remaining_36061_windows_touching_2019_07_06": int(ny_day2.sum()),
                                         "selected_windows_of_36061": int((ws.fips == NYC).sum())},
           "events": {"outage_events": sorted(int(e) for e in O.event_id.unique()),
                      "by_month_of_event_start": {int(k): int(v) for k, v in
                                                  pd.to_datetime(O.drop_duplicates("event_id").event_id.map(evi.start))
                                                  .dt.month.value_counts().sort_index().items()},
                      "no_active_warning_events": wb["no_active_warning_events"],
                      "no_active_warning_events_red_flag_ignored": wb["A1_9_red_flag_ignored"]["no_active_warning_events"],
                      "warnings_coverage": wb["coverage"]},
           "expected_counts_totals": tot,
           "E_L_k-2_+1_per_window": {"outage_quantiles_0_10_50_90_100": [float(q) for q in eL[isO].quantile([0, .1, .5, .9, 1])],
                                     "placebo_quantiles_0_10_50_90_100": [float(q) for q in eL[~isO].quantile([0, .1, .5, .9, 1])],
                                     "windows_below_floor": {str(F): {"outage": int((eL[isO] < F).sum()),
                                                                      "placebo": int((eL[~isO] < F).sum())}
                                                             for F in (0.01, 0.02, 0.05)}},
           "january_2019_lag_edges": lag,
           "clean_onset_flag": {"outage_windows_pre_peakfrac_ge_1pct": int((O["pre_peakfrac_k-24_-3"] >= 0.01).sum()),
                                "placebo_windows_pre_peakfrac_ge_1pct": int((P["pre_peakfrac_k-24_-3"] >= 0.01).sum())},
           "files": {n: {"path": V.rel(os.path.join(V.OUT, n)), "sha256": V.sha(os.path.join(V.OUT, n))}
                     for n in ("windows.csv", "windows-expected.csv")},
           "secs": round(time.time() - t0_, 1)}
    V.dump(res, "windows-summary.json")


if __name__ == "__main__":
    import sys
    s2check() if sys.argv[1:] == ["s2check"] else main()

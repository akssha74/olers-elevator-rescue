"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321), task 5: prep-summary.json and prep-summary.md.

Collects the step outputs (weather-2019.json, predict-check-2024.json, predict-frozen-inputs-2019.json,
predictions-2019.json, eligibility-E19.json, windows-summary.json), sha256 of every C1 file, the NFIRS access-log
entries of the C1 prep (purpose prefix), the v2_c1 ledger records, and the integrity of the frozen files (code and
derived/confirm) against the hashes taken before the C1 prep started and against derived/confirm/code-freeze.json.
Reads no outcome.
"""
import glob
import json
import os
import time

import v2_c1_common as V

C = V.C


def load(name):
    p = os.path.join(V.OUT, name)
    return json.load(open(p)) if os.path.exists(p) else None


def shalist(path):
    out = {}
    for line in open(path):
        h, p = line.rstrip("\n").split("  ", 1)
        out[p] = h
    return out


def access():
    recs = [json.loads(line) for line in open(C.nfirs.LOG)]
    mine = [r for r in recs if str(r.get("purpose", "")).startswith(V.PURPOSE)]
    near = [r for r in recs if "C1" in str(r.get("purpose", "")) and "CONFIRM-v2" in str(r.get("purpose", ""))
            and r not in mine]
    kinds = {}
    for r in mine:
        k = f"layer {r.get('layer')} {r.get('kind')} where={r.get('where')} groupby={r.get('groupby')}"
        kinds[k] = kinds.get(k, 0) + 1
    return {"log": V.rel(C.nfirs.LOG), "entries_total": len(recs), "c1_prep_entries": len(mine),
            "c1_prep_by_form": kinds, "c1_prep_row_pulls": sum(r.get("kind") == "rows" for r in mine),
            "c1_prep_non_2019_layer": sum(r.get("layer") != 2019 for r in mine),
            "c1_prep_where_not_excluding_321_353": sum(r.get("where") != C.EXCL_WHERE for r in mine),
            "first_utc": mine[0]["t_utc"] if mine else None, "last_utc": mine[-1]["t_utc"] if mine else None,
            "other_CONFIRM-v2_C1_entries_without_the_prefix": len(near)}


def integrity():
    base_code = shalist(os.path.join(V.XS, "baseline-frozen-code.sha256"))
    base_der = shalist(os.path.join(V.XS, "baseline-derived-confirm.sha256"))
    code_now = {f"code/{n}": V.sha(os.path.join(V.HERE, n)) for n in V.FROZEN_CODE}
    freeze = json.load(open(C.FREEZE))["scripts"]
    der_now = {os.path.relpath(p, V.EXP): V.sha(p) for p in sorted(glob.glob(os.path.join(C.OUTC, "**", "*"), recursive=True))
               if os.path.isfile(p)}
    return {"frozen_code_changed_since_baseline": sorted(k for k, h in code_now.items() if base_code.get(k) != h),
            "frozen_code_differs_from_code_freeze_json": sorted(k for k, h in code_now.items()
                                                                if k[5:] in freeze and freeze[k[5:]] != h),
            "frozen_code_checked": sorted(code_now),
            "derived_confirm_files_baseline": len(base_der), "derived_confirm_files_now": len(der_now),
            "derived_confirm_changed_or_added": sorted(k for k, h in der_now.items() if base_der.get(k) != h),
            "derived_confirm_removed": sorted(set(base_der) - set(der_now))}


def ledger():
    out = []
    for line in open(os.path.join(V.EXP, "run-ledger.jsonl")):
        r = json.loads(line)
        if r.get("run_id", "").startswith("v2_c1_"):
            out.append({k: r.get(k) for k in ("run_id", "status", "exit_code", "started_utc", "completed_utc", "log_path")})
    return out


def files():
    out = {}
    for p in sorted(glob.glob(os.path.join(V.OUT, "**", "*"), recursive=True)):
        if os.path.isfile(p) and not os.path.basename(p).startswith("prep-summary"):
            out[V.rel(p)] = {"sha256": V.sha(p), "bytes": os.path.getsize(p)}
    for p in [V.WEATHER19] + [os.path.join(V.PANEL19_DIR, n) for n in ("predictions.parquet", "exposure.parquet", "pred_G.parquet")] \
            + [os.path.join(V.XS, "windows-build", "windows3.parquet"), os.path.join(V.XS, "windows-build", "med_intervals.parquet")]:
        if os.path.exists(p):
            out[V.rel(p)] = {"sha256": V.sha(p), "bytes": os.path.getsize(p)}
    return out


def outcome_columns():
    """Column names of every parquet and csv written by the C1 prep; flags any outcome-like column."""
    import pyarrow.parquet as pq
    bad_names = {"y", "y353", "n353", "count353", "O", "obs", "y321"}
    out = {}
    for root in (V.OUT, V.XS):
        for p in sorted(glob.glob(os.path.join(root, "**", "*"), recursive=True)):
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            if p.endswith(".parquet"):
                cols = pq.read_schema(p).names
            elif p.endswith(".csv"):
                cols = open(p).readline().rstrip("\n").split(",")
            else:
                continue
            out[V.rel(p)] = sorted(c for c in cols if c in bad_names)
    return {"files_checked": len(out), "files_with_outcome_columns": {k: v for k, v in out.items() if v},
            "y_symlinks_left": sorted(V.rel(p) for p in glob.glob(os.path.join(V.XS, "**", "panel.parquet"), recursive=True))}


def nyc_tlag_check():
    """New York County's 2019 non-outage mask is True through the 13 Jul 2019 blackout (no EAGLE-I exposure), so T
    (and L through T) can carry type-353 counts of the pilot's check-2 days. Counts the T lag hours (1-4 weeks, and the
    12-week fallback) of every selected 36061 window hour that fall on local 2019-07-13 or 2019-07-06 (hour arithmetic
    only; no count is read)."""
    import numpy as np
    import pandas as pd
    w = pd.read_csv(os.path.join(V.OUT, "windows.csv"))
    ny = w[w.fips == 36061]
    out = {"method": " ".join(nyc_tlag_check.__doc__.split()), "windows": ny[["window_id", "event_id", "role", "onset_local"]]
           .to_dict("records"), "lag_hours_on_day": {}}
    for day in ("2019-07-13", "2019-07-06"):
        d0 = C.nhours("2019-01-01", day)
        for lab, ks in (("k-2_+1", np.arange(-2, 2)), ("k-24_+72", np.arange(-24, 73))):
            h = ny.t0_local_hour_index_from_2019_01_01.values[:, None] + ks[None, :]
            lag = h[:, :, None] - 168 * np.arange(1, 13)[None, None, :]
            on = (lag >= d0) & (lag < d0 + 24)
            out["lag_hours_on_day"][f"{day} {lab}"] = {"4_week_lags": int(on[:, :, :4].sum()), "12_week_fallback": int(on.sum())}
    out["pass"] = all(v["12_week_fallback"] == 0 for v in out["lag_hours_on_day"].values())
    return out


def notes(el, win, f19, c24):
    rows = win["summary_rows_audit_table_2a"]
    s2 = win["audit_S2_flag2021_reference"]
    lag = win["january_2019_lag_edges"]
    exp = win["expected_counts_totals"]
    dev = [
        f"Eligibility: E19 gives {el['eligible_2019']} eligible counties (audit S2 stand-in {s2['eligible_counties']}); "
        f"{el['comparison_audit_scenarios']['E19_not_S2']} counties are E19-only and {el['comparison_audit_scenarios']['S2_not_E19']} "
        f"S2-only. {el['queries_needed']} county queries as the audit expected; {el['queries_needed'] - el['pass_a_among_queried']} "
        f"queried counties fail (a) (lowest day share {el['day_share_among_queried']['min']:.3f}).",
        f"Events: {rows['events_with_dq_pass_outage_window']} C1 events with a DQ-pass outage window, one fewer than audit S2 "
        f"({s2['events_with_dq_pass_outage_window']}) and below the audit's 27-36 range; {rows['outage_windows_dq_pass']} outage "
        f"windows in {rows['outage_counties']} counties (S2 {s2['outage_windows_dq_pass']} in {s2['outage_counties']}); "
        f"{rows['placebo_windows']} placebo windows (S2 {s2['placebo_windows']}); {rows['outage_windows_lost_to_dq']} outage "
        f"windows lost to DQ (S2 {s2['outage_windows_lost_to_dq']}); peak customers out {rows['customers_out_peak_sum_outage_windows'] / 1e6:.2f} M "
        f"(S2 3.03 M); no-active-warning events {rows['no_active_warning_events']} "
        f"({rows['no_active_warning_events_red_flag_ignored']} red flag ignored), as S2.",
        "The window path itself reproduces the audit: with S2 eligibility it returns the audit's windows3.parquet frame "
        "exactly (windows-path-check-S2.json), so every C1 difference comes from rule E19.",
        "B2 path vs development panel on 2019 hours: every exposure, calendar, weather, T and lag column and muT, muTf, muG "
        "agree; ai_lag7_28d differs on local 2019-01-01..03 (panel.py NaN, confirm.ai_features 0: both zero-fill the absent "
        f"2018 days), which moves muL on those 72 hours only; {lag['ai_lag7_28d_B2_path_vs_panel_difference (before 2019-01-04)']['window_hours_k-24_+72']} "
        "window hours fall there. From 2019-01-04 the frozen-input predictions are bitwise equal (muG <= 1.2e-7).",
        f"January 2019 lags (frozen behaviour kept): {lag['T_fewer_than_4_lag_weeks (before 2019-01-29)']['windows_k-2_+1']} windows "
        f"(event 1, 12 Jan 2019: 1 outage, 4 placebo) have {lag['T_fewer_than_4_lag_weeks (before 2019-01-29)']['window_hours_k-2_+1']} "
        "hours in k = -2..+1 with T built from fewer than 4 lag weeks and partly zero-filled 7- and 28-day all-incident means "
        f"({lag['T_fewer_than_4_lag_weeks (before 2019-01-29)']['window_hours_k-24_+72']} hours over k = -24..+72); no window hour "
        "uses a fully zero-filled ai_lag7 (before 2019-01-08).",
        f"muT/muTf are missing in k = -2..+1 for {exp['E_T_k-2_+1']['outage_windows_nan']} outage window (no non-outage lag "
        "hours); muL and muG are finite in every window hour.",
        "Weather: the frozen weather table's 2019-12-31 row is a partial day (UTC hours from 2020 only); C1 uses the full "
        "local day. 6 panel counties have no ERA5-Land temperature cell (tmin/tmax NaN, as in 2020-2024).",
        "Failed runs (ledger): v2_c1_eligibility (one NFIRS query failed after 6 SSL attempts during the concurrent weather "
        "download; 10 county files kept, rerun r2); v2_c1_predict_check2024 (my float32 cmean assertion; rerun r2); "
        "v2_c1_windows (timedelta arithmetic after windows.csv was written; reruns r2 and r3 give identical files)."]
    risk = [
        "T is the frozen design: 2019 type-353 counts at non-outage hours 1-12 weeks earlier, which can include hours of "
        "placebo windows (placebo counties are mostly non-outage). build_b2_panel held those counts in memory to build T; "
        "its y panel file was a symlink to /dev/null, and y was never summarised. L carries T as a feature.",
        "L's ai_lag7* features use the 2019 daily all-incident pulls (include 353 and 321; lag >= 7 days): the frozen "
        "feature definition.",
        "The E19 query results (scratch/confirm-v2/C1/e19/county/*.json) are 2019 daily incident counts excluding 321 and "
        "353, window days included; outcome-blind by rule, but they should not be combined with other files to infer 353.",
        "nfirs.py logs only successful requests: the failed query of run v2_c1_eligibility (6 SSL attempts, no data "
        "returned) is not in the access log; the r2 retry wrapper recorded no failures.",
        "New York County: no C1 window touches local 2019-07-13 (none dropped) or 2019-07-06; 4 placebo windows of 36061 "
        "remain and none of their T lag hours (4-week or 12-week fallback) falls on either pilot check-2 day.",
        "As the audit states, the seal is procedural: the full 2019 type-353 record set is on disk (raw file, "
        "rows_353.parquet, panel.parquet y). Nothing here read those in a window; the C1 unseal must read them once.",
        "Other workstreams (v2c2-*, v2cal-sim) ran concurrently and write to the same access log and ledger; the C1 "
        "counts use the C1 purpose prefix only."]
    return dev, risk


def main():
    t0 = time.time()
    wx, c24, f19, p19, el, win = (load(n) for n in ("weather-2019.json", "predict-check-2024.json",
                                                   "predict-frozen-inputs-2019.json", "predictions-2019.json",
                                                   "eligibility-E19.json", "windows-summary.json"))
    res = {"step": "v2_c1_summary", "written_utc": V.now(),
           "inputs": {"weather": wx is not None, "check2024": c24 is not None, "frozen2019": f19 is not None,
                      "predictions": p19 is not None, "eligibility": el is not None, "windows": win is not None},
           "nfirs_access": access(), "frozen_integrity": integrity(), "outcome_column_scan": outcome_columns(),
           "ledger_v2_c1": ledger(), "files": files()}
    s2 = load("windows-path-check-S2.json")
    if s2:
        res["windows_path_check_S2"] = {k: s2[k] for k in ("pass", "windows3_frame_equal_to_audit_parquet",
                                                          "count_mismatches_vs_audit")}
    if wx:
        res["weather"] = {"pass": wx["check_daily_2020_01_vs_weather_daily_parquet"]["pass"],
                          "raw_2020_bitwise": {k: v["bitwise_equal"] for k, v in wx["check_raw_2020_vs_frozen_cache"].items()},
                          "daily_2020_01_mismatches": {k: v["mismatches"] for k, v in
                                                       wx["check_daily_2020_01_vs_weather_daily_parquet"]["columns"].items()},
                          "counties": wx["counties"], "rows": wx["rows"], "missing_share_2019": wx["missing_share_2019"],
                          "counties_with_missing_tmin_2019": wx["counties_with_missing_tmin_2019"]}
    if c24:
        res["check2024"] = {"pass": c24["pass"], "counties": c24["counties_compared"], "window": c24["window_local_hours"],
                            "check_window": c24["check_window"]}
    if f19:
        res["frozen_inputs_2019"] = {k: f19[k] for k in ("pass_all_2019_hours", "pass_from_2019_01_04",
                                                         "predictions_vs_predictions_parquet_2019",
                                                         "predictions_vs_predictions_parquet_2019_from_01_04")}
        res["frozen_inputs_2019"]["feature_mismatches"] = {k: v for k, v in f19["features_vs_panel_parquet_2019"].items()
                                                           if v["mismatches"]}
    if p19:
        res["predictions_2019"] = {k: p19[k] for k in ("finite_share_2019", "weather_missing_share_2019_hours",
                                                       "change_vs_frozen_2019_predictions")}
    if el:
        res["eligibility_E19"] = {k: el[k] for k in ("panel_counties", "pass_b", "queries_needed", "pass_a_among_queried",
                                                     "eligible_2019", "day_share_among_queried", "comparison_audit_scenarios",
                                                     "empty_results")}
    if win:
        res["windows"] = {k: win[k] for k in ("summary_rows_audit_table_2a", "audit_S2_flag2021_reference",
                                              "difference_vs_audit_S2", "new_york_county_exclusion",
                                              "january_2019_lag_edges", "clean_onset_flag", "E_L_k-2_+1_per_window")}
        res["windows"]["expected_k-2_+1"] = {k: v for k, v in win["expected_counts_totals"].items() if "k-2_+1" in k}
        res["windows"]["expected_k0_+5"] = {k: v for k, v in win["expected_counts_totals"].items() if "k0_+5" in k}
        res["windows"]["no_active_warning_events"] = win["events"]["no_active_warning_events"]
        res["nyc_pilot_day_tlag_check"] = nyc_tlag_check()
    if el and win and f19 and c24:
        res["deviations_from_audit_expectations"], res["risks_to_sealing"] = notes(el, win, f19, c24)
    res["secs"] = round(time.time() - t0, 1)
    V.dump(res, "prep-summary.json")


if __name__ == "__main__":
    main()

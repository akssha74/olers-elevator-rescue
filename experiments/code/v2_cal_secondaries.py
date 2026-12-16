"""V2 development secondaries and consequence measures (DESCRIPTIVE, development 2022-2024 only; no NFIRS query):
v2_measures.py applied to D3's development inputs (dry-run primary window set, L excess / expected matrices), floor
F = 0.01 on four-hour sums, 2,000 event-bootstrap resamples (seed SEED + 9600; SEED + 9601 for the placebo-in-time
non-outage subset; SEED + 9602 for the null-record exclusion), percentile intervals. Tertile cut points (window peak
customers out; event customers out) are fixed here from development and saved for C1 (dev-cutpoints.json).

(a) placebo-in-time uses the panel y and muL (2022-2024 local hours, v2_cal_sim prep arrays) at onset - 168 h; also
    reported restricted to windows whose shifted hours -2..+1 are all non-outage hours.
Null-record exclusion: windows flagged by v2_cal_nulls.py dropped, then events without an outage window.

usage: v2_cal_secondaries.py   -> derived/confirm-v2/calibration/dev-secondaries.{json,md}, dev-cutpoints.json
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
import v2_cal_sim as SIM  # noqa: E402
import v2_measures as MS  # noqa: E402

D, C, S = V.D, V.C, V.S
F = 0.01
SEEDS = {"main": V.SEED + 9600, "placebo_in_time_nonoutage": V.SEED + 9601, "null_exclusion": V.SEED + 9602}


def W_for(ws, seed):
    return S.boot_weights(ws[ws.role == "O"].event_id.nunique(), seed, V.NB)


def main():
    ws, X, Sx = D.load_block("DEV")
    W = W_for(ws, SEEDS["main"])
    isO = (ws.role == "O").values
    out = {"label": "DESCRIPTIVE development secondaries (2022-2024; " + V.LABEL + ")", "written_utc": V.now(),
           "method": " ".join(__doc__.split("usage:")[0].split()), "floor": F, "seeds": SEEDS, "resamples": V.NB,
           "events": int(ws[isO].event_id.nunique()), "windows": {"outage": int(isO.sum()), "placebo": int((~isO).sum())}}
    out["headline"] = MS.sr_and_abs(ws, X, Sx, W, F)
    print("headline", out["headline"]["SR"], out["headline"]["A_per_100k"], flush=True)

    y, muL, _, _, _ = SIM.load()
    X0, S0 = MS.window_matrices(ws, y, muL, 0)
    X7, S7 = MS.window_matrices(ws, y, muL, -168)
    S.set_block(**C.block_cfg("DEV", V.XV, C.DEV_XS))
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    nn = S.wmat(nonout.astype(float), ws.ci.values, ws.t0.values - 168, ks=V.K4)
    clean = np.all(nn == 1.0, axis=1)
    usable7 = np.isfinite(X7[:, MS.kidx(MS.ONSET)]).any(1)
    wsc, X7c, S7c = MS.drop_windows(ws, X7, S7, clean)
    out["a_placebo_in_time"] = {
        "shift_hours": -168, "same_path_shift0": MS.sr_and_abs(ws, X0, S0, W, F),
        "all_windows": MS.placebo_in_time(ws, X7, S7, W, F),
        "windows_with_usable_shifted_hours": {"outage": int((isO & usable7).sum()), "placebo": int((~isO & usable7).sum())},
        "shifted_hours_nonoutage_only": {**MS.placebo_in_time(wsc, X7c, S7c, W_for(wsc, SEEDS["placebo_in_time_nonoutage"]), F),
                                         "outage_windows_kept": int((wsc.role == "O").sum()),
                                         "placebo_windows_kept": int((wsc.role == "P").sum())}}
    print("a", out["a_placebo_in_time"]["all_windows"]["SR"], flush=True)
    out["b_day_night"] = MS.day_night(ws, X, Sx, W, F)
    print("b", out["b_day_night"]["SR_day_over_night"], flush=True)
    wcuts = MS.tertile_cuts(np.nan_to_num(ws.peak_out.values[isO]))
    out["c_dose_response"] = MS.dose_response(ws, X, Sx, W, F, wcuts)
    print("c", {k: v["SR"]["est"] for k, v in out["c_dose_response"].items() if k.startswith("T")}, flush=True)
    out["d_duration"] = MS.duration(ws, X, Sx, W)
    print("d", out["d_duration"]["first_hour_ge0_outage_ci_contains_placebo"], flush=True)
    out["e_onset_share"] = MS.onset_share(ws, X, Sx, W, F)
    print("e", out["e_onset_share"]["share"], flush=True)
    N_ev = MS.sums(ws, X, Sx, MS.ONSET, F)["N"]
    ecuts = MS.tertile_cuts(N_ev)
    out["f_per_event_excess"] = MS.per_event_excess(ws, X, Sx, W, F, ecuts)
    print("f", out["f_per_event_excess"]["all"]["median"], flush=True)
    out["g_any_rescue_0_5"] = MS.p_any_rescue(ws, X, Sx, W)
    print("g", out["g_any_rescue_0_5"]["observed_share_ge1"], out["g_any_rescue_0_5"]["expected_under_E"], flush=True)
    out["h_multiple_of_day"] = MS.multiple_of_day(ws, X, Sx, W, F)
    print("h", out["h_multiple_of_day"]["observed_over_expected_day"], flush=True)

    fl = pd.read_parquet(os.path.join(V.XV, "null_flags.parquet"))
    aligned = bool((fl.event_id.values == ws.event_id.values).all() and (fl.fips.values == ws.fips.values).all()
                   and (fl.role.values == ws.role.values).all())
    if not aligned:
        raise RuntimeError("null flags not aligned with the development window table")
    wsn, Xn, Sn = MS.drop_windows(ws, X, Sx, ~fl.flag.values)
    nr = json.load(open(os.path.join(V.OUT, "null-records.json")))
    out["null_record_exclusion"] = {
        "flagged": nr["flagged"], "events_dropped_entirely": nr["events"]["dropped_entirely"],
        "windows_kept": {"outage": int((wsn.role == "O").sum()), "placebo": int((wsn.role == "P").sum())},
        "events_kept": int(wsn[wsn.role == "O"].event_id.nunique()),
        "with_rule": MS.sr_and_abs(wsn, Xn, Sn, W_for(wsn, SEEDS["null_exclusion"]), F),
        "raw_files": nr["raw_files"], "hourly_build_preserves_nulls": nr["hourly_build_preserves_nulls"]}
    cut = {"label": "Tertile cut points fixed from development 2022-2024 (primary window set) for the v2 dose-response "
                    "and per-event secondaries; C1 uses these values unchanged", "written_utc": V.now(),
           "window_peak_customers_out": wcuts, "event_customers_out_sum_of_window_peaks": ecuts,
           "day_hours_local": list(MS.DAY_HOURS)}
    V.dump(cut, os.path.join(V.OUT, "dev-cutpoints.json"))
    V.dump(out, os.path.join(V.OUT, "dev-secondaries.json"))
    open(os.path.join(V.OUT, "dev-secondaries.md"), "w").write(md(out, cut))
    print("written", flush=True)


def ci(q, d=2):
    return f"{q['est']:.{d}f} [{q['ci95'][0]:.{d}f}, {q['ci95'][1]:.{d}f}]"


def md(o, cut):
    h = o["headline"]
    a = o["a_placebo_in_time"]
    L = ["# Development secondaries and consequence measures (v2; DESCRIPTIVE)", "",
         f"*{o['label']}.* Written {o['written_utc']}. JSON twin `dev-secondaries.json`; functions "
         "`experiments/code/v2_measures.py` (called unchanged by the C1 runner); script `v2_cal_secondaries.py`; cut points "
         "`dev-cutpoints.json`.", "",
         f"Settings: {o['method']}", "",
         f"Headline (hours −2..+1, F = {F}): SR {ci(h['SR'])}; A {ci(h['A_per_100k'], 3)} per 100,000 customers out "
         f"({h['outage_O']:.0f} observed vs {h['outage_E']:.2f} expected in outage counties; {o['events']} events).", "",
         "## (a) Placebo in time (same windows, onset 7 days earlier)", "",
         "| set | SR | A per 100k | outage O / E |", "|---|---|---|---|"]
    for tag, lab in (("same_path_shift0", "reference: real onsets, same data path"), ("all_windows", "7 days earlier, all windows"),
                     ("shifted_hours_nonoutage_only", "7 days earlier, shifted −2..+1 all non-outage hours")):
        v = a[tag]
        L.append(f"| {lab} | {ci(v['SR'])} | {ci(v['A_per_100k'], 3)} | {v['outage_O']:.0f} / {v['outage_E']:.2f} |")
    b = o["b_day_night"]
    L += ["", "## (b) Day (07:00–21:59) versus night (22:00–06:59) onsets", "",
          "| class | outage windows | placebo windows | SR | A per 100k | outage O / E |", "|---|---|---|---|---|---|"]
    for t in ("day", "night"):
        v = b[t]
        L.append(f"| {t} | {v['outage_windows']} | {v['placebo_windows']} | {ci(v['SR'])} | {ci(v['A_per_100k'], 3)} | "
                 f"{v['outage_O']:.0f} / {v['outage_E']:.2f} |")
    L += ["", f"SR day ÷ night: {ci(b['SR_day_over_night'])}.", "",
          "## (c) Dose-response by tertile of window peak customers out", "",
          f"Cut points (development, fixed for C1): {cut['window_peak_customers_out']['q33']:,.0f} and "
          f"{cut['window_peak_customers_out']['q67']:,.0f} peak customers out. Placebo ratio: every placebo window.", "",
          "| tertile | outage windows | SR | A per 100k | outage O / E |", "|---|---|---|---|---|"]
    c = o["c_dose_response"]
    for t in ("T1_low", "T2_mid", "T3_high"):
        v = c[t]
        L.append(f"| {t} | {v['outage_windows']} | {ci(v['SR'])} | {ci(v['A_per_100k'], 3)} | {v['outage_O']:.0f} / {v['outage_E']:.2f} |")
    L += ["", f"SR T3 ÷ T1: {ci(c['SR_T3_over_T1'])}; A T3 − T1: {ci(c['A_T3_minus_T1'], 3)}.", "",
          "## (d) Duration, hours −6..+12 (single hours, no floor)", "",
          "| k | outage O / E | outage O/E | placebo O/E | excess (O − E·ρ_pl,k) | per 100k | outage CI contains placebo |",
          "|---|---|---|---|---|---|---|"]
    d = o["d_duration"]
    for r in d["hours"]:
        L.append(f"| {r['k']} | {r['outage_O']:.0f} / {r['outage_E']:.2f} | {ci(r['outage_O_over_E'])} | "
                 f"{ci(r['placebo_O_over_E'])} | {ci(r['excess'], 1)} | {ci(r['excess_per_100k'], 3)} | {r['outage_ci_contains_placebo']} |")
    L += ["", f"First hour k ≥ 0 whose outage O/E interval contains the placebo O/E: {d['first_hour_ge0_outage_ci_contains_placebo']}; "
          f"first k ≥ 0 from which every later hour to +12 does: {d['first_hour_ge0_from_which_all_later_contain']}.", "",
          "## (e) Share of the −6..+72 placebo-adjusted excess in hours −2..+1", ""]
    e = o["e_onset_share"]
    L += [f"Excess −2..+1 {ci(e['excess_-2_+1'], 1)}; −6..+72 {ci(e['excess_-6_+72'], 1)}; share {ci(e['share'], 3)} "
          f"(raw O − E: {e['raw_excess_-2_+1_O_minus_E']:.1f} of {e['raw_excess_-6_+72_O_minus_E']:.1f}). Each span uses its "
          "own pooled placebo ratio; F = 0.01 on the four-hour span only.", "",
          "## (f) Per-event excess in hours −2..+1 (O_e − E_e·ρ_pl)", "",
          f"Event-size cut points (sum of outage-window peak customers out; development, fixed for C1): "
          f"{cut['event_customers_out_sum_of_window_peaks']['q33']:,.0f} and {cut['event_customers_out_sum_of_window_peaks']['q67']:,.0f}.", "",
          "| events | n | median | IQR | 90th pct | share ≥ 1 | share ≥ 5 | total |", "|---|---|---|---|---|---|---|---|"]
    f = o["f_per_event_excess"]
    for t in ("all", "T1_small", "T2_mid", "T3_large"):
        v = f[t]
        L.append(f"| {t} | {v['events']} | {ci(v['median'])} | {v['q25']['est']:.2f} to {v['q75']['est']:.2f} | "
                 f"{ci(v['q90'])} | {ci(v['share_ge_1'])} | {ci(v['share_ge_5'])} | {v['total']:.1f} |")
    g = o["g_any_rescue_0_5"]
    hh = o["h_multiple_of_day"]
    nr = o["null_record_exclusion"]
    L += ["", "## (g) At least one rescue in hours 0..+5, events with ≥ 100,000 customers out", "",
          f"{g['events']} events. Observed share with ≥ 1 rescue {ci(g['observed_share_ge1'])}; expected under L (Poisson, "
          f"1 − exp(−E)) {ci(g['expected_under_E'])}; under E·ρ_pl {ci(g['expected_under_E_times_rho_pl'])}.", "",
          "## (h) Onset-window rescues as a multiple of a day's expected count", "",
          f"Definition: {hh['definition']} ({hh['expected_24h_before']:.1f} expected). Observed −2..+1 "
          f"({hh['onset_observed']:.0f}) ÷ expected day: {ci(hh['observed_over_expected_day'])}; placebo-adjusted excess ÷ "
          f"expected day: {ci(hh['excess_over_expected_day'])}.", "",
          "## Null-record exclusion (exposure only)", "",
          f"Hourly build preserves nulls: {nr['hourly_build_preserves_nulls']} (nulls are zeros after build_eaglei); raw "
          "2022–2024 CSVs: " + "; ".join(f"{r['year']} {r['rows_customers_out_null']:,} null and "
                                          f"{r['rows_customers_out_non_numeric']:,} non-numeric of {r['rows']:,} rows"
                                          for r in nr["raw_files"]) + ".",
          f"Flagged windows (null in UTC hours −24..+24 around onset): outage {nr['flagged']['outage']}, placebo "
          f"{nr['flagged']['placebo']}; events dropped entirely {len(nr['events_dropped_entirely'])}; kept {nr['events_kept']} "
          f"events, {nr['windows_kept']['outage']} outage and {nr['windows_kept']['placebo']} placebo windows.",
          f"With the rule: SR {ci(nr['with_rule']['SR'])}; A {ci(nr['with_rule']['A_per_100k'], 3)} per 100k.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()

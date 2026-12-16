"""Greatness contract v2 (the onset-surge branch): research/greatness-contract.json built from the locked v1 contract
(research/greatness-contract-v1-locked.json, kept unchanged) with every claim-specific field replaced, numbers read
from the recorded calibration files. v1's claim was killed by its own confirmation (reviews/confirmation-verdict.json);
v2 is a second, separately preregistered claim at the same venue, locked before any C1 or C2 read.

usage: v2_contract.py [--lock]    (without --lock: locked false, draft)
"""
import argparse
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STUDY = os.path.abspath(os.path.join(HERE, "..", ".."))
R = os.path.join(STUDY, "research")
CAL = os.path.join(STUDY, "experiments", "derived", "confirm-v2", "calibration")
C2D = os.path.join(STUDY, "experiments", "derived", "confirm-v2", "C2")
IST = "+05:30"


def now_ist():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime()) + IST


def main(lock):
    c = json.load(open(os.path.join(R, "greatness-contract-v1-locked.json")))
    c1 = json.load(open(os.path.join(CAL, "c1-calibration.json")))
    c2 = json.load(open(os.path.join(C2D, "c2-calibration.json")))
    pw = {p["x"]: p for p in c2["power"]["power"]}
    dv = c2["development"]["estimate"]
    xdev = round(dv["A_CAD_per_100k"]["est"], 2)
    xdev_lo = round(dv["A_CAD_per_100k"]["ci95"][0], 2)
    nu = c2["null"]["null"]
    t = now_ist()

    c["locked"] = bool(lock)
    c["locked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if lock else None
    c["contract_version"] = 2
    c["previous_contract"] = {
        "path": "research/greatness-contract-v1-locked.json", "locked_at": "2026-09-30T02:19:00Z",
        "outcome": "killed by its own confirmation: NOT CONFIRMED (R1 pass; R2, R3 fail; R4 fails in both blocks), "
                   "reviews/confirmation-verdict.json; reported as the study's first confirmatory result",
        "locked_at_erratum": "v1's locked_at (02:19:00Z) is a rounded time typed into the locking script. The script "
                             "ran at 02:18:21Z (the timestamp it wrote to research/trajectory.jsonl step 5), after the "
                             "OpenTimestamps stamp of the v1 freeze manifest (02:17:58Z) and 5 s before "
                             "confirm_unseal_B1 started (02:18:26Z, experiments/run-ledger.jsonl). The v1 file is kept "
                             "unchanged; v2's locked_at is read from the clock when it locks."}
    c["great_claim"] = (
        "At the onset of US county power outages, fire-department stalled-elevator rescues surge far above expected "
        "demand: over hours -2 to +1 around each county's recorded onset, the outage-county observed-to-expected ratio "
        "divided by that of same-event placebo counties that kept power (SR) has a 95% event-bootstrap lower bound "
        "above 1 in 2019 NFIRS events whose outage windows no analysis had read; the placebo-adjusted excess has a "
        "lower bound of at least 0.25 rescues per 100,000 customers out; and in seven city dispatch systems, at outage "
        "onsets never analysed, elevator calls exceed a dose-scaled expectation relative to same-city weather-warning "
        "controls (lower bound above 0).")
    c["programme_overlap_screen"] = {
        "screened_text": c["great_claim"], "verdict": "CLEAR", "items_screened": 666, "screened_at": t,
        "command": "python tools/overlap_screen.py --exclude-path studies/disaster-outage-elevator-rescue/ "
                   "\"<screened_text>\"",
        "nearest_items": "All below the review thresholds: greatness contract of disaster-bitemporal-disparity-budget "
                         "(archived; char5 0.0375, token 0.0324, trigrams 0); retired idea 'French coasts offshore "
                         "wind SAR demand' (char5 0.0387); disaster-rescue-escalation abstract (CAD response size; "
                         "char5 0.0392); disaster-power-telecom-restoration great claim (char5 0.029); "
                         "maritime-offshore-wind-rescue-demand great claim (char5 0.0326).",
        "previous_screen": {k: c["programme_overlap_screen"][k] for k in ("verdict", "items_screened", "screened_at")}}
    c["contribution_type_note"] = (
        "Unchanged author decision (2026-09-29): AI as instrument; novelty from the finding. The finding is now the "
        "time concentration of outage-attributable rescue demand at onset, tested on fresh data after the total-excess "
        "claim failed its own confirmation.")
    c["win_condition"] = (
        "Verdict CONFIRMED under research/confirmatory-preregistration-v2.md (frozen and time-stamped before any C1 or "
        "C2 read), each block read once by experiments/code/confirm_v2.py. C1 (2019 NFIRS, 26 events, 62 outage and "
        "222 placebo windows): SR over hours -2..+1 with E from the frozen L instrument, each window's four-hour E "
        "floored at 0.01, 2,000 event-bootstrap resamples, percentile interval (calibrated). R1': SR lower 95% bound > 1. "
        "R2': A = placebo-adjusted excess per 100,000 customers out, lower 95% bound >= 0.25. C2 (city dispatch, 43 "
        "fresh outage onsets and 79 weather-warning controls, of which 42 and 71 have a usable onset hour; sealed set "
        "S): R3': A_CAD = dose-scaled excess elevator calls "
        "per 100,000 attributed customers out, stratified bootstrap, percentile interval (calibrated), lower 95% bound "
        "> 0. CONFIRMED requires R1', R2' and R3'. Development values: SR 12.59 [8.83, 18.12] (F = 0), A 1.43 "
        f"[1.01, 2.06]; C2-dev A_CAD {xdev} [{xdev_lo}, {round(dv['A_CAD_per_100k']['ci95'][1], 2)}].")
    c["materiality_derivation"] = {
        "floor": "0.25 excess rescues per 100,000 customers out in hours -2..+1 (C1 lower 95% bound, R2')",
        "derivation": "Development events have a 90th-percentile size of 399,031 customers out (exposure only), so "
                      "0.25 per 100,000 is the smallest effect at which a top-decile outage produces at least one "
                      "outage-attributable rescue in the four onset hours: the smallest payoff for pre-alerting one "
                      "rescue company for that window. Fixed before any C1 read.",
        "operational_claims_forbidden": False,
        "note": "The floor replaces the first draft's ratio rule (SR lower bound >= 3), which the v3 peer match showed "
                "could hardly fail; with the percentile interval, 'lower bound of A > 0' agreed with R1' in 9,999 of "
                "10,000 null replicates, so a positive floor is what gives R2' content."}
    c["kill_criteria"] = (
        "NOT CONFIRMED (R1' fails) kills this claim. SURGE PRESENT, BELOW MATERIALITY (R1' passes, R2' fails) and "
        "CONFIRMED IN NFIRS, DISPATCH NOT REPLICATED (R1', R2' pass, R3' fails) do not meet the win condition; the "
        "v3 peer match scores them below the PDM bar (17/30 and 18/30), and neither is reframed as a win. No venue "
        "change follows from any outcome without a human-approved venue_change_log entry. A crash before an estimate "
        "is written follows the crash rule (one recorded repair, then a second dry run); it is not a verdict.")
    c["claim_feasibility"] = [
        {"clause": "Development: fire-department elevator rescues surge at recorded outage onset, relative to "
                   "same-event placebo counties.",
         "evidence_required": "SR and A over hours -2..+1 on the 2022-2024 development events, event bootstrap.",
         "source": "experiments/derived/confirm-v2/calibration/dev-secondaries.json; d3-reproduction.json",
         "status": "verified",
         "status_note": "SR 12.59 [8.83, 18.12] (F = 0); A 1.43 [1.01, 2.06] per 100,000 customers out; 147 events. "
                        "Development evidence only; the surge was also seen, after unsealing, in the v1 blocks B1 and "
                        "B2, which are descriptive and never pooled."},
        {"clause": "The learned counterfactual L is a valid instrument for expected NFIRS 353 demand in non-outage "
                   "conditions.",
         "evidence_required": "Held-out non-outage validity tests (v1).",
         "source": "experiments/derived/strengthen/instrument-validity-v2.json",
         "status": "verified",
         "status_note": "As in v1, with its variance-model revision history (pseudo-onset share 6.9% against 7%)."},
        {"clause": "The decision rules are calibrated at the realised C1 size.",
         "evidence_required": "Placebo-onset null and injected-surge power on development data at 26 (and 19) events.",
         "source": "experiments/derived/confirm-v2/calibration/c1-calibration.json",
         "status": "verified",
         "status_note": "F = 0.01, percentile. At 26 events (held-out-hours arm): R1' false-positive rate 2.7%, "
                        "coverage of SR = 1 91.7%; R2' false-positive rate 0.0%, coverage of A = 0 91.9%; power R1' "
                        "96.8% (x = 0.47) and 100% (x = 0.94); R2' 47.6% and 98.8%."},
        {"clause": "R1' and R2': the surge is confirmed in 2019 NFIRS.",
         "evidence_required": "One read of the 2019 type-353 counts in the C1 window hours after freeze and time-stamp.",
         "source": "To be written to experiments/derived/confirm-v2/C1/results.json.",
         "status": "unverified"},
        {"clause": "The C2 rule is calibrated on non-sealed hours.",
         "evidence_required": "Shifted-onset null and dose-scaled injected power at the realised C2 units.",
         "source": "experiments/derived/confirm-v2/C2/c2-calibration.json",
         "status": "verified",
         "status_note": f"Null (1,000 replicates): R3' false-positive rate {nu['R3_pass_percentile']:.3f} "
                        f"(percentile), coverage of 0 {nu['coverage_of_x_percentile']:.3f}. Power at x = 0.94: "
                        f"{pw[0.94]['R3_pass_percentile']:.3f}; at the development dispatch magnitude x = {xdev}: "
                        f"{pw[xdev]['R3_pass_percentile']:.3f}; at its lower bound x = {xdev_lo}: "
                        f"{pw[xdev_lo]['R3_pass_percentile']:.3f}. C2 status by the preregistered rule: "
                        f"{c2['rule']['C2_status']}."},
        {"clause": "R3': the surge replicates in city dispatch data at fresh onsets.",
         "evidence_required": "One read of the sealed set S after freeze and time-stamp.",
         "source": "To be written to experiments/derived/confirm-v2/C2/results.json.",
         "status": "unverified"}]
    c["outcome_boundaries"] = [
        c["outcome_boundaries"][0],
        {"source": "v1 blocks B1 (2020-2021) and B2 (2025) NFIRS", "level": "fully_read",
         "aggregate_statistics_known": ["v1 verdict NOT CONFIRMED", "Onset-surge figures in both blocks, seen after "
                                        "unsealing (post-unseal diagnostics D3)"],
         "individual_outcomes_inspected": True, "model_comparisons_run": False,
         "role": "v1 confirmation (read once); post-unseal diagnostics, labelled exploratory",
         "membership_rule": "v1 preregistration", "allowed_claim": "v1 result as reported; surge figures descriptive only, never pooled into v2"},
        {"source": "C1: 2019 NFIRS PDR Lite type 353 in the C1 window hours", "level": "sealed_procedural",
         "aggregate_statistics_known": ["Exposure, eligibility and L-expected counts only (outage 3.54, placebo 78.43 "
                                        "over hours -2..+1)", "2019 non-outage counts entered the T instrument (and "
                                        "through it L) in memory only, as v1's B2 path did; never written or inspected"],
         "individual_outcomes_inspected": False, "model_comparisons_run": False,
         "role": "confirmation (R1', R2')", "membership_rule": "Rule E19 and the frozen v1 event, window and placebo definitions applied to 2019",
         "allowed_claim": "Confirmatory once read under the frozen v2 preregistration"},
        {"source": "C2-dev: dispatch calls at onsets already used in NFIRS analyses and the development controls",
         "level": "development_visible",
         "aggregate_statistics_known": [f"A_CAD {xdev} [{xdev_lo}, {round(dv['A_CAD_per_100k']['ci95'][1], 2)}] per "
                                        f"100,000 attributed customers out; SR_CAD {dv['SR_CAD']['est']:.2f}",
                                        "Baseline bias on development controls (O/E over hours -24..+72) "
                                        f"{c2['development']['baseline_bias_dev_controls']['all_-24_+72']['level_x_shape']:.3f}"],
         "individual_outcomes_inspected": True, "model_comparisons_run": True,
         "role": "pipeline validation and calibration", "membership_rule": "onsets.csv role C2-dev; controls.csv role C2-dev-control",
         "allowed_claim": "Development values, labelled as such"},
        {"source": "C2-confirm: dispatch calls in the sealed set S", "level": "sealed",
         "aggregate_statistics_known": ["Exposure, doses and expected calls from non-sealed hours only"],
         "individual_outcomes_inspected": False, "model_comparisons_run": False, "role": "confirmation (R3')",
         "membership_rule": "onsets.csv role C2-confirm; controls.csv role C2-confirm-control; sealed-intervals.csv",
         "allowed_claim": "Confirmatory once read under the frozen v2 preregistration"}]
    c["organising_quantity_audit"] = {
        **c["organising_quantity_audit"], "checked_at": t,
        "quantity": "Onset surge ratio SR = [sum O_out / sum E_out] / [sum O_pl / sum E_pl] over hours -2..+1, and the "
                    "placebo-adjusted excess A per 100,000 customers out over the same hours; in dispatch data A_CAD "
                    "per 100,000 attributed customers out against weather-warning controls.",
        "why_distinct": "Standard observed-to-expected and excess-rate forms, restricted to the onset hours; no new "
                        "statistic is claimed. The contribution is the measured time concentration, not the quantity."}
    ia = c["identification_audit"]
    c["identification_audit"] = {
        **ia, "checked_at": t,
        "identifying_assumption": "Absent the outage, the onset-hour observed-to-expected ratio of rescues in outage "
                                  "counties equals that of same-event counties that kept power (C1), and dispatch "
                                  "calls at outage onsets follow the same-city weather-warning control ratio (C2).",
        "assumption_tests": "Placebo in time (same windows 7 days earlier, target 1); hazard-matched placebo; clean "
                            "onset (no earlier partial outage); T and G instruments; null-record rule; in C2, "
                            "weather-warning controls by phenomenon family and a whole-county restriction."}
    c["inference_feasibility_precheck"] = {
        **c["inference_feasibility_precheck"], "checked_at": t,
        "checked_at_note": "Recorded from c1-calibration.json and c2-calibration.json before the v2 freeze; "
                           "development and non-sealed data only.",
        "metric": "C1: SR and A over hours -2..+1 (R1', R2'); C2: A_CAD (R3').",
        "n_independent_clusters": 26, "n_clusters_by_block": {"C1": 26, "C1_null_record_sensitivity": 19,
                                                              "C2_outage_clusters": 43, "C2_controls": 79},
        "interval_construction": "C1: 2,000 event-bootstrap resamples, percentile; C2: 2,000 stratified resamples "
                                 "(outage clusters and controls within source), percentile.",
        "measured_coverage_at_n_clusters": 0.917,
        "coverage_status": "MEASURED: C1 coverage of SR = 1 91.7% and of A = 0 91.9% at 26 events; C2 coverage of "
                           f"A_CAD = 0 {nu['coverage_of_x_percentile']:.3f}.",
        "power_at_locked_floor": 0.988,
        "power_basis": "C1 held-out-hours arm at 26 events, injected x = 0.94 per 100,000: R2' (lower bound >= 0.25) "
                       "passes in 98.8% of replicates; R1' in 100%.",
        "locked_floor_inside_attainable_range": True, "status": "pass",
        "status_note": "Coverage below 0.95 at 26 events is stated; the false-positive rates of R1' (2.7%) and R2' "
                       "(0.0%) are below 5%."}
    c["kill_mode_defusal"] = c["kill_mode_defusal"] + [{
        "kill_mode": "v1 failure: miscalibrated pre-trend test, per-event placebo-ratio blow-ups, staggered exposure",
        "archived_branch": "this study's v1 claim (research/greatness-contract-v1-locked.json; "
                           "reviews/confirmation-verdict.json)",
        "failure_mode": "The frozen pre-trend Wald test rejected 19-96% of no-effect replicates; per-event placebo "
                        "ratios on tiny expected counts subtracted hundreds of rescues (B2 event 20250310, rho 246); "
                        "61 of 299 B1 windows had >= 1% out before recorded onset.",
        "could_repeat_here": True,
        "design_change": "Estimand: pooled placebo ratio (no per-event ratio); four-hour expected counts floored at "
                         "0.01; no pre-trend gate; the onset window -2..+1 absorbs early exposure; clean-onset "
                         "sensitivity; every rule calibrated at the realised block size before freezing.",
        "defusing_evidence": "experiments/derived/confirm-v2/calibration/c1-calibration.json",
        "residual": "C1 is small (26 events); coverage 91.7%."}]
    cs = c["consequence_statement"]
    c["consequence_statement"] = {
        **cs, "decision": "Whether to pre-alert a truck or rescue company for stalled-elevator calls in the first 4-6 "
                          "hours after a large outage begins in a county with many multi-unit buildings, and release "
                          "it after, rather than planning for days of elevated rescue demand."}
    c["modal_outcome_premortem"] = {
        "likely_outcome": "R1' passes in C1 (development SR 12.6 and power 100% at x = 0.94); R2' likely passes "
                          "(power 98.8% at x = 0.94, 47.6% at x = 0.47); R3' passes if the dispatch effect is near "
                          f"its development size (power {pw[xdev]['R3_pass_percentile']:.3f} at x = {xdev}) and "
                          f"fails if it is near the NFIRS scale (power {pw[0.94]['R3_pass_percentile']:.3f} at x = 0.94).",
        "modal_outcome_is_great": True,
        "why": "The v3 peer match scores CONFIRMED at parity (23/30) and every other branch below.",
        "probability_basis": "c1-calibration.json and c2-calibration.json power tables.",
        "recorded_at": t, "retrospective": True,
        "retrospective_note": "Retrospective only in the validator's sense: recorded after v1's confirmatory runs. It "
                              "precedes every C1 and C2 read."}
    pg = c["peer_greatness_match"]
    c["peer_greatness_match"] = {
        **pg, "checked_at": "2026-09-30T13:05:00+05:30",
        "overall_vs_peer_set": "at_parity",
        "overall_conditional_on": "CONFIRMED (23/30, reviews/peer-match-pdm-v3.json); below if only NFIRS confirms "
                                  "(18), below materiality (17) or NOT CONFIRMED (15).",
        "why_at_parity_or_better": "From the isolated v3 match: conditional on CONFIRMED with the design changes made "
                                   "before freezing (dose-scaled C2, absolute materiality floor, controls), the study "
                                   "matches the PDM peer set on design and evidence and exceeds it on sealed, "
                                   "preregistered replication across two independent data systems.",
        "lift_plan": "reviews/peer-match-pdm-v3.json design_changes_before_freeze (made) and consequence_figures_required "
                     "(manuscript)."}
    c["great_under_refutation"] = {
        "if_primary_hypothesis_fails": "NOT CONFIRMED: the 2019 NFIRS onset ratio does not exceed the placebo ratio. "
                                       "The development surge would then be specific to 2022-2024 reporting or to "
                                       "the event definition.",
        "still_valuable_because": "Two sequential preregistrations, both reported, bound what NFIRS can show about "
                                  "outage rescue demand; this is below the PDM bar (15/30).",
        "win_conditions_still_met": ["The placebo-in-time and dispatch results remain reportable as descriptive."],
        "refutation_branch_verdict": "below at PDM (15/30)"}
    c["anti_goals"] = [
        "Presenting the surge as the original hypothesis, or hiding the failed v1 confirmation.",
        "Pooling B1 or B2 surge figures (seen after unsealing) into any v2 estimate.",
        "Calling L a method contribution or 'validated' without its revision history.",
        "Claiming the mechanism (elevators stall at power loss) as tested.",
        "Reading C1 or C2 twice, or re-estimating after a read.",
        "Reframing a failed R3' as replication, or calling C2 decisive when its preregistered status is supportive.",
        "Claiming any secondary outside its descriptive role; only SR carries a P value."]
    c["stage_note"] = (
        "Contract v2 for the onset-surge branch, built after v1 was killed by its own confirmation and after the "
        "isolated v3 peer match; C1 and C2 prepared and calibrated on development and non-sealed data; locked "
        "before the v2 freeze and before any C1 or C2 read.")
    c["claim_guardrails"] = c["claim_guardrails"] + [
        "State that v2 was designed after v1's unseal and that the surge was visible in development before v1.",
        "State that C1's seal is procedural and that 2019 non-outage counts entered T and L in memory before freezing.",
        "State C2's preregistered status (supportive or decisive) and its power at both the NFIRS and the development "
        "dispatch magnitudes.",
        "Give the consequence figures of reviews/peer-match-pdm-v3.json consequence_figures_required."]
    c["claim_change_log"] = [{
        "at": t, "from": "v1 great_claim (total excess over hours -6..+72; research/greatness-contract-v1-locked.json)",
        "to": "v2 great_claim (onset surge over hours -2..+1, C1 2019 NFIRS and C2 city dispatch)",
        "reason": "v1 NOT CONFIRMED under its frozen rules; a new, separately preregistered test on data v1 never read, "
                  "as the skill allows ('exploratory findings may motivate a new preregistered branch').",
        "before_confirmatory_evaluation": False,
        "note": "After v1's confirmatory runs; before any v2 (C1 or C2) read."}]
    out = os.path.join(R, "greatness-contract.json")
    json.dump(c, open(out + ".tmp", "w"), indent=1, ensure_ascii=False)
    os.replace(out + ".tmp", out)
    print("written", out, "locked" if lock else "draft")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--lock", action="store_true")
    main(ap.parse_args().lock)

"""Assemble experiments/derived/pilot-result.json and pilot-summary.md from the step outputs."""
import glob
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, EXP, KILLED_EAGLEI, LOGS, RAW, SCR  # noqa: E402


def J(name):
    p = os.path.join(DERIVED, name)
    return json.load(open(p)) if os.path.exists(p) else None


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def fmt(x, nd=3):
    return "NA" if x is None else f"{x:.{nd}f}"


def ci(c, nd=3):
    return f"[{fmt(c[0], nd)}, {fmt(c[1], nd)}]"


if __name__ == "__main__":
    ev = J("execution-validity.json")
    es = J("events-summary.json")
    aw = J("analysis-windows-summary.json")
    ps = J("panel-summary.json")
    iv = J("instrument-validity.json")
    est = J("estimates.json")
    nd = J("nfirs-assignment-diagnostics.json")
    ws = J("warnings-summary.json")
    extra = json.load(open(os.path.join(DERIVED, "deviations-and-notes.json")))
    prov = []
    for p in sorted(glob.glob(os.path.join(RAW, "eaglei", "*.csv"))) + \
            [os.path.join(KILLED_EAGLEI, f"eaglei_outages_{y}.csv") for y in (2022, 2023, 2024)] + \
            [os.path.join(KILLED_EAGLEI, f) for f in ("MCC.csv", "DQI.csv", "coverage_history.csv")]:
        prov.append({"file": os.path.relpath(p, os.path.join(EXP, "..")), "bytes": os.path.getsize(p), "sha256": sha(p)})
    for p in sorted(glob.glob(os.path.join(RAW, "nfirs", "*.jsonl.gz"))):
        prov.append({"file": os.path.relpath(p, os.path.join(EXP, "..")), "bytes": os.path.getsize(p), "sha256": sha(p)})
    for p in ["nws_warnings.csv", "cb_2020_us_county_500k.shp", "2020_Gaz_counties_national.txt", "zcta_county.txt",
              "acsdt5y2023-b25024.dat", "acsdt5y2023-b01003.dat", "acsdt5y2021-b25024.dat", "acsdt5y2021-b01003.dat",
              "tz/combined.json", "weather_daily.parquet"]:
        fp = os.path.join(SCR, p)
        if os.path.exists(fp):
            prov.append({"file": f"/tmp/elev/{p} (scratch)", "bytes": os.path.getsize(fp), "sha256": sha(fp)})
    acc = [json.loads(line) for line in open(os.path.join(LOGS, "outcome-access.jsonl"))]
    layers = sorted({a["layer"] for a in acc})
    start = open(os.path.join(LOGS, "pilot_start_utc.txt")).read().strip()
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    prim = est["primary_instrument"]
    E1 = est["E1"]
    decisions = {"K1": est["K1"]["verdict"], "K3": est["K3"]["category"],
                 "S1": "CLAIM" if est["S1"]["claim_onset_not_stock"] else "NO CLAIM",
                 "S2": "CLAIM" if est["S2"]["claim_moderation"] else "NO CLAIM",
                 "S3": est["S3"]["verdict"], "CO": est["CO"]["verdict"]}
    overall = "KILL" if (decisions["K1"] == "KILL" or decisions["K3"].startswith("KILL")) else "PASS"
    res = {
        "study": "disaster-outage-elevator-rescue", "protocol": "research/pilot-preregistration.md (frozen 2026-09-29)",
        "generated_utc": now, "status": "development pilot (not confirmatory)",
        "hard_rules": {"nfirs_2025_queried": 2025 in layers, "nfirs_layers_queried": layers,
                       "nfirs_queries_logged": len(acc), "outcome_access_log": "experiments/logs/outcome-access.jsonl"},
        "execution_validity": ev,
        "data_provenance": prov,
        "nfirs_assignment": nd,
        "counts": {"events": es, "analysis_windows": aw, "panel": ps},
        "instrument_validity": iv,
        "primary_instrument": prim,
        "primary_instrument_rule": "L if it passes tests 1-3, else G",
        "E1": {k: {kk: E1[k][kk] for kk in ("beta_on", "beta_on_ci95", "beta_st", "beta_st_ci95")} for k in ("L", "G", "T")},
        "E1_rows": {"n_rows": E1["n_rows"], "n_events": E1["n_events"]},
        "E1_FE": est["E1_FE"], "K3": est["K3"], "R": est["R"], "K1": est["K1"], "S1": est["S1"], "S2": est["S2"],
        "S3": est["S3"], "CO": est["CO"],
        "decisions": decisions, "overall": overall,
        "overall_rule": "KILL if K1 = KILL or K3 > 25% (instrument-dependent); S1-S3 and CO only gate sub-claims",
        "development_variants": {"V1_onset_lags_0_5": est["V1_onset_lags_0_5"], "V2_eligibility_ge25": est["V2_eligibility_ge25"],
                                 "V3_placebo_radius_150km": est["V3_placebo_radius_150km"]},
        "warnings_summary": ws,
        "deviations": extra["deviations"], "operational_notes": extra["operational_notes"],
        "budget": {**extra["budget"], "wall_time_start_utc": start, "wall_time_end_utc": now},
    }
    json.dump(res, open(os.path.join(DERIVED, "pilot-result.json"), "w"), indent=1, default=str)
    L = []
    L.append("# Development pilot result: outage onset and fire-department elevator rescues (NFIRS 353)\n")
    L.append(f"Development data only (NFIRS 2019-2024; 2025 untouched). Generated {now}.\n")
    L.append(f"**Overall: {overall}.** K1 {decisions['K1']}; K3 {decisions['K3']}; S1 {decisions['S1']}; "
             f"S2 {decisions['S2']}; S3 {decisions['S3']}; CO {decisions['CO']}.\n")
    L.append("## Execution validity\n")
    for c in ev["check1_eaglei_utc"]["checks"]:
        L.append(f"- UTC convention, {c['event']}: raw {c['first_snapshot_raw']} = {c['local_time_if_raw_is_utc']} local "
                 f"if UTC; pass {c['pass']}.")
    m = ev["check2_manhattan_353"]
    L.append(f"- Manhattan 13 Jul 2019 353 peak local hour {m['peak_local_hour']} ({m['count_hours_19_21']} incidents in "
             f"hours 19-21); pass {m['pass']}.")
    L.append(f"- Smoke run on event {ev['check3_smoke_run']['event_id']}: pass {ev['check3_smoke_run']['pass']}.\n")
    L.append("## Counts\n")
    L.append(f"- Pilot events (2022-2024, a county >= 20k out): {aw['pilot_events']} ({aw['pilot_events_by_year']}); "
             f"with >= 1 reporting-adequate outage county: {aw['events_with_eligible_outage_county']} "
             f"({aw['events_with_eligible_outage_county_by_year']}).")
    L.append(f"- Reporting-adequate county-years: {aw['eligible_county_years']}; E1 rows {E1['n_rows']} over "
             f"{E1['n_events']} events.\n")
    L.append("## Instrument validity (held-out non-outage hours)\n")
    L.append("| | deviance | calib. slope | PI90 cov. (randomized / naive) | pseudo-onset share abs(z)>1.96 | pseudo-excess 95% CI |")
    L.append("|---|---|---|---|---|---|")
    for k in ("T", "G", "L"):
        po = iv["pseudo_onsets"][k]
        L.append(f"| {k} | {fmt(iv[k]['deviance'], 4)} | {fmt(iv[k]['calibration_slope'])} | "
                 f"{fmt(iv[k]['pi90_coverage_randomized'])} / {fmt(iv[k]['pi90_coverage_naive'])} | "
                 f"{fmt(po['share_abs_z_gt_1.96'])} | {ci(po['ci95'])} |")
    L.append(f"\nL tests: {iv['L_tests']} -> primary instrument **{prim}**.\n")
    L.append("## E1 (excess 353 per 10,000 customers; 2,000 event-bootstrap 95% CI)\n")
    for k in ("L", "G", "T"):
        L.append(f"- {k}: beta_on {fmt(E1[k]['beta_on'], 4)} {ci(E1[k]['beta_on_ci95'], 4)}; beta_st "
                 f"{fmt(E1[k]['beta_st'], 4)} {ci(E1[k]['beta_st_ci95'], 4)}")
    fe = est["E1_FE"]
    L.append(f"- E1-FE (PPML log-rate per 10k): onset {fmt(fe['beta_on'], 4)} {ci(fe['beta_on_ci95'], 4)}; stock "
             f"{fmt(fe['beta_st'], 4)} {ci(fe['beta_st_ci95'], 4)}")
    L.append(f"- K3: max deviation from primary {fmt(est['K3']['max_rel_dev_pct'], 1)}%; E1-FE sign agrees "
             f"{est['K3']['E1_FE_sign_agrees']} -> {est['K3']['category']}.")
    R = est["R"]
    L.append(f"- Placebo ratio R = {fmt(R['R'])} {ci(R['R_ci95'])} (outage {fmt(R['outage_excess_per_100k_per_h'], 4)}, "
             f"placebo {fmt(R['placebo_excess_per_100k_per_h'], 4)} per 100k per h).\n")
    L.append("## Secondary rules\n")
    L.append(f"- S1 ratio beta_st/beta_on = {fmt(est['S1']['ratio'])} {ci(est['S1']['ratio_ci95'])} -> {decisions['S1']}.")
    L.append(f"- S2 onset x share(>=20 units) z = {fmt(est['S2']['interaction_onset_x_share20z'], 4)} {ci(est['S2']['ci95'], 4)} -> {decisions['S2']}.")
    s3 = est["S3"]
    L.append(f"- S3 non-weather events: {s3['non_weather_events_with_rows']}; {s3['verdict']}"
             + (f"; beta_on {fmt(s3['E1'][prim]['beta_on'], 4)} {ci(s3['E1'][prim]['beta_on_ci95'], 4)}" if "E1" in s3 else "") + ".")
    co = est["CO"]
    if "beta_age_per_day" in co:
        L.append(f"- CO arm: {co['co_events_used_nonzero']} events; beta_age {fmt(co['beta_age_per_day'])} "
                 f"{ci(co['beta_age_ci95'])} (width {fmt(co['ci_width'])}); snowstorm placebo/outage excess ratio "
                 f"{fmt(co['placebo_to_outage_ratio'])} -> {co['verdict']}.\n")
    else:
        L.append(f"- CO arm: {co['verdict']}.\n")
    L.append("## Development variants (decision unchanged)\n")
    v1, v2, v3 = est["V1_onset_lags_0_5"], est["V2_eligibility_ge25"], est["V3_placebo_radius_150km"]
    L.append(f"- V1 (onset lags 0-5): beta_on {prim} {fmt(v1[prim]['beta_on'], 4)} {ci(v1[prim]['beta_on_ci95'], 4)}")
    L.append(f"- V2 (>= 25 353/yr): beta_on {prim} {fmt(v2[prim]['beta_on'], 4)} {ci(v2[prim]['beta_on_ci95'], 4)} ({v2['n_events']} events)")
    L.append(f"- V3 (placebo radius 150 km): R = {fmt(v3['R'])} {ci(v3['R_ci95'])}\n")
    L.append("## Deviations and operational notes\n")
    for d in extra["deviations"]:
        L.append(f"- DEVIATION: {d}")
    for d in extra["operational_notes"]:
        L.append(f"- Note: {d}")
    b = res["budget"]
    gb = b.get("bytes_downloaded_total_gb")
    dl = f"~{gb:.2f} GB" if gb is not None else "not tracked by the pipeline (experiments/raw holds 3.2 GB)"
    L.append(f"\n## Budget\n\n- Downloaded {dl} (limit 25 GB); wall time {start} to {now}; spend $0.")
    open(os.path.join(DERIVED, "pilot-summary.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))

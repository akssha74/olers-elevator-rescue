"""Write experiments/tree.jsonl from experiments/run-ledger.jsonl: one node per stage of the study, recorded
retrospectively (the tree was not kept during the work; every run id, time and status comes from the ledger).
Failed attempts stay attached to their node. Both confirmation nodes are marked confirmatory.

usage: build_tree.py [--check]   (--check: list unassigned run ids and exit)
"""
import json
import os
import re
import subprocess
import sys
import time

EXP = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
STUDY = os.path.dirname(EXP)

NODES = [
    dict(node_id="n001", parent_id=None, stage="preliminary",
         match=r"^(dl_eaglei|pull_nfirs|build_eaglei|geo|ev_check[12]|nfirs_county|events_prov|pull_allinc|"
               r"warnings_prep|events_final|prep_windows|weather_om)",
         hypothesis="Public EAGLE-I county outage records and NFIRS PDR Lite type-353 incidents can be joined at the "
                    "county-hour to define outage events, onset windows and same-event placebo counties that kept "
                    "power.",
         controlled_change="Root: data acquisition, geocoding, event and window definitions (exposure only).",
         artifacts=["experiments/derived/pilot-events.csv", "experiments/derived/events-summary.json", "research/pilot-preregistration.md"],
         decision="continue", reason="Events and windows built from exposure data only."),
    dict(node_id="n002", parent_id="n001", stage="preliminary",
         match=r"^(panel|instruments|ev_check3|estimates|assemble)",
         hypothesis="Development pilot (2022-2024): outage counties show excess type-353 rescues over hours -6..+72 "
                    "relative to expected counts and same-event placebo counties (K1/K3/S1-S3 rules).",
         controlled_change="Adds the hourly panel, the T, G and L expected-count instruments and the pilot estimates.",
         artifacts=["experiments/derived/pilot-result.json"],
         decision="continue", reason="Pilot PASS under its frozen rules."),
    dict(node_id="n003", parent_id="n002", stage="preliminary",
         match=r"^exploratory_",
         hypothesis="Exploratory X1-X7 on development data: timing, dose, building and robustness patterns of the "
                    "outage excess.",
         controlled_change="Exploratory analyses of the pilot data (labelled exploratory).",
         artifacts=["experiments/derived/exploratory"],
         decision="continue", reason="Motivated the v1 confirmatory design; exploratory only."),
    dict(node_id="n004", parent_id="n003", stage="tuning",
         match=r"^strengthen_",
         hypothesis="Instrument validity, difference-in-differences, dense and robust variants and power support a "
                    "confirmatory test of total outage-attributable excess.",
         controlled_change="Strengthening items 1-8 on development data.",
         artifacts=["experiments/derived/strengthen"],
         decision="continue", reason="v1 confirmatory preregistration frozen."),
    dict(node_id="n005", parent_id="n004", stage="tuning",
         match=r"^confirm_(prep|dryrun|rehearsal|freeze|a18|manifest)",
         hypothesis="The v1 runner reproduces development exactly, passes a synthetic rehearsal and is frozen and "
                    "time-stamped before any block is read.",
         controlled_change="v1 confirmation preparation (A1, A2), dry run, rehearsal, freeze, manifest.",
         artifacts=["experiments/derived/confirm/dry-run.json", "experiments/derived/confirm/timestamp-record.json"],
         decision="continue", reason="Dry run exact; manifest time-stamped 02:17:58Z."),
    dict(node_id="n006", parent_id="n005", stage="confirmation", confirmatory=True, contract_version=1,
         match=r"^confirm_(unseal|pooled)",
         hypothesis="v1: total outage-attributable excess over hours -6..+72 is confirmed in B1 (2020-2021) and B2 "
                    "(2025) NFIRS blocks and pooled (R1-R4).",
         controlled_change="One read of the sealed v1 blocks under the frozen v1 preregistration.",
         artifacts=["reviews/confirmation-verdict.json", "experiments/derived/confirm/pooled.json"],
         metrics={"verdict": "NOT CONFIRMED", "R1": "pass", "R2": "fail", "R3": "fail", "R4": "fail"},
         decision="kill v1 claim", reason="NOT CONFIRMED under the frozen rules; reported, not reframed."),
    dict(node_id="n007", parent_id="n006", stage="analysis",
         match=r"^post_unseal",
         hypothesis="Exploratory post-unseal diagnostics: why v1 failed (pre-trend test calibration, per-event "
                    "placebo leverage, staggered exposure) and whether untouched data exist for a new test.",
         controlled_change="Labelled exploratory diagnostics; cannot change the v1 verdict.",
         artifacts=["experiments/derived/post-unseal/diagnostics.json"],
         unledgered_runs=[{
             "what": "post-unseal diagnostics D1-D4 (experiments/code/post_unseal_diag_d1.py ... d4.py)",
             "evidence": "D1-D3 section files written 2026-09-30T05:20:02Z-05:21:51Z (file times; no log); D4 ran "
                         "05:09:23Z-05:32:04Z (experiments/logs/post_unseal_diag_d4.status and d4 logs)",
             "outputs": ["experiments/derived/post-unseal/diagnostics.json", "experiments/derived/post-unseal/sections/"],
             "note": "Not wrapped by ledger.py. They used the first test's saved block outputs; "
                     "experiments/logs/outcome-access.jsonl holds no outcome query between 02:44:57Z and 05:48:38Z."}],
         decision="new preregistered branch", reason="Onset surge seen in every block; 2019 NFIRS and city dispatch "
                                                    "data untouched."),
    dict(node_id="n008", parent_id="n007", stage="tuning",
         match=r"^v2_(c1|cal|c2)",
         hypothesis="The onset surge (hours -2..+1) can be tested on 2019 NFIRS (C1) and city dispatch (C2) with "
                    "rules calibrated on development and non-sealed data before any read.",
         controlled_change="v2 exposure, eligibility, windows, dispatch seal, baselines and calibration.",
         artifacts=["experiments/derived/confirm-v2/calibration/c1-calibration.json",
                    "experiments/derived/confirm-v2/C2/c2-calibration.json"],
         decision="continue", reason="C1 calibrated (F = 0.01, percentile); C2 supportive by rule."),
    dict(node_id="n009", parent_id="n008", stage="tuning",
         match=r"^confirm_v2_(dryrun|rehearsal|freeze|manifest)",
         hypothesis="The v2 runner reproduces development exactly, passes synthetic rehearsals for C1 and C2 and is "
                    "frozen and time-stamped before either block is read.",
         controlled_change="v2 dry run, rehearsals, freeze (65 files), manifest.",
         artifacts=["experiments/derived/confirm-v2/dryrun/dryrun-c1.json",
                    "experiments/derived/confirm-v2/rehearsal/rehearsal-c2.json",
                    "experiments/derived/confirm-v2/timestamp-record.json"],
         decision="continue", reason="Contract v2 locked 09:16:33Z; manifest time-stamped 09:18:14Z."),
    dict(node_id="n010", parent_id="n009", stage="confirmation", confirmatory=True, contract_version=2,
         match=r"^confirm_v2_(unseal|verdict)",
         hypothesis="v2: at outage onset, fire-department elevator rescues surge above the placebo-adjusted "
                    "expectation (R1': SR lower bound > 1; R2': A lower bound >= 0.25 per 100,000) in 2019 NFIRS, "
                    "and dispatch elevator calls exceed a dose-scaled expectation (R3': A_CAD lower bound > 0).",
         controlled_change="One read of C1 and of C2 under the frozen v2 preregistration.",
         artifacts=["reviews/confirmation-verdict-v2.json", "experiments/derived/confirm-v2/verdict-v2.json",
                    "experiments/derived/confirm-v2/C1/results.json", "experiments/derived/confirm-v2/C2/results.json"],
         metrics={"verdict": "CONFIRMED", "SR": "13.20 [8.36, 17.37]", "A_per_100k": "2.692 [0.973, 5.872]",
                  "A_CAD_per_100k": "15.91 [8.33, 25.56]"},
         decision="v2 claim confirmed", reason="R1', R2' and R3' pass."),
    dict(node_id="n011", parent_id="n010", stage="analysis",
         match=r"^v2_post_unseal",
         hypothesis="Exploratory execution checks: the v2 estimates reproduce, align at onset and are not driven by "
                    "duplicate records or a single event or city.",
         controlled_change="Labelled post-unseal checks; cannot change the v2 verdict.",
         artifacts=["experiments/derived/confirm-v2/post-unseal/checks.json"],
         decision="continue", reason="Exact reproduction; leave-one-out estimates stay above the rule thresholds."),
]


def main(check):
    runs = [json.loads(l) for l in open(os.path.join(EXP, "run-ledger.jsonl"))]
    assigned, rows = set(), []
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=STUDY, capture_output=True, text=True).stdout.strip()
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for nd in NODES:
        rr = [r for r in runs if re.match(nd["match"], r["run_id"]) and not (
            nd["node_id"] == "n005" and r["run_id"].startswith("confirm_v2_"))]
        rr = [r for r in rr if not (nd["node_id"] in ("n006",) and r["run_id"].startswith("confirm_v2_"))]
        assigned |= {id(r) for r in rr}
        ok = [r for r in rr if r.get("exit_code") == 0]
        secs = 0.0
        for r in rr:
            try:
                t0 = time.mktime(time.strptime(r["started_utc"], "%Y-%m-%dT%H:%M:%SZ"))
                t1 = time.mktime(time.strptime(r["completed_utc"], "%Y-%m-%dT%H:%M:%SZ"))
                secs += max(0.0, t1 - t0)
            except (KeyError, TypeError, ValueError):
                pass
        node = {k: v for k, v in nd.items() if k not in ("match", "metrics", "decision", "reason")}
        node.update({
            "commands": sorted({r["command"] for r in rr}),
            "config": "research/confirmatory-preregistration-v2.md" if nd["node_id"] in ("n009", "n010")
            else ("research/confirmatory-preregistration.md" if nd["node_id"] in ("n005", "n006") else None),
            "started_at": min(r["started_utc"] for r in rr) if rr else None,
            "finished_at": max(r.get("completed_utc") or r["started_utc"] for r in rr) if rr else None,
            "status": "succeeded" if ok else "failed",
            "run_ids": list(dict.fromkeys(r["run_id"] for r in rr)),
            "runs_total": len(rr), "runs_failed": len(rr) - len(ok),
            "log_sha256": {r["run_id"]: r.get("log_sha256") for r in ok},
            "metrics": nd.get("metrics", {}),
            "artifacts": nd["artifacts"],
            "cost": {"gpu_hours": 0, "api_usd": 0, "cpu_wall_hours": round(secs / 3600, 2)},
            "score": None, "decision": nd["decision"], "reason": nd["reason"],
            "repository_commit_at_recording": commit, "environment": "<HOME>/Projects/paper-activities/.venv (Python)",
            "recorded_at": now, "recorded_retrospectively": True,
            "recording_note": "Tree reconstructed from experiments/run-ledger.jsonl after the v2 confirmation; run ids, "
                              "times and statuses are the ledger's."})
        rows.append(node)
    left = [r["run_id"] for r in runs if id(r) not in assigned and not r["run_id"].startswith("build_tree")]
    if check or left:
        print("unassigned:", left)
        if left:
            sys.exit(1)
    missing = [(n["node_id"], a) for n in rows for a in n["artifacts"] if not os.path.exists(os.path.join(STUDY, a))]
    if missing:
        print("missing artifacts:", missing)
        sys.exit(1)
    if check:
        return
    with open(os.path.join(EXP, "tree.jsonl"), "w") as f:
        for n in rows:
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    for n in rows:
        print(n["node_id"], n["stage"], n["status"], n["runs_total"], n["runs_failed"], n["started_at"], n["finished_at"])


if __name__ == "__main__":
    main("--check" in sys.argv)

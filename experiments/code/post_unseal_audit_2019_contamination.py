"""POST-UNSEAL AUDIT, task 1: every earlier read or analysis that touched 2019 NFIRS data.

Metadata only. Sources: logs/outcome-access.jsonl (every NFIRS request), run-ledger.jsonl, code/*.py, derived/**/*.json
and *.md, file listings of raw/ and scratch/, and exposure-only columns (window timestamps, EAGLE-I-derived 'nonout',
'out'). No NFIRS record, count or panel outcome column (y) is opened. Snippets quoted from derived files have every
number other than a four-digit year masked as '#', so no earlier 2019 outcome value is copied into the audit.

Writes the "task1" section of research/next-test-2019-audit.json.
"""
import glob
import json
import os
import re
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DERIVED, EXP, LOGS, RAW, SCR  # noqa: E402

STUDY = os.path.abspath(os.path.join(EXP, ".."))
AUDIT_JSON = os.path.join(STUDY, "research", "next-test-2019-audit.json")
YR = re.compile(r"(?<![\d.])2019(?![\d])")
LABEL = "POST-UNSEAL AUDIT (metadata and exposure only; no NFIRS outcome read or computed)"


def rel(p):
    return os.path.relpath(p, STUDY)


def mask(s, n=180):
    s = re.sub(r"(?<![\w.])(?!(?:19|20)\d\d(?![\d.]))\d[\d,.]*", "#", s)
    return s[:n]


def update_audit(section, obj):
    d = json.load(open(AUDIT_JSON)) if os.path.exists(AUDIT_JSON) else {"label": LABEL}
    d[section] = obj
    with open(AUDIT_JSON + ".tmp", "w") as f:
        json.dump(d, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    os.replace(AUDIT_JSON + ".tmp", AUDIT_JSON)


def outcome_class(r):
    w = r.get("where") or ""
    if r["kind"] == "rows" and "353" in w:
        return "353 incident rows (full year, all counties, geocoded)"
    if r["kind"] == "stats" and w == "1=1":
        return "daily or annual all-incident counts (include 353 and 321)"
    if r["kind"] == "stats" and "321" in w:
        return "annual 311/321 totals"
    return "other"


def access_log():
    rows = [json.loads(line) for line in open(os.path.join(LOGS, "outcome-access.jsonl"))]
    r19 = [r for r in rows if r.get("layer") == 2019]
    groups = defaultdict(list)
    for r in r19:
        p = re.sub(r"county \d+", "county <fips>", r["purpose"])
        groups[(p, r["kind"], r.get("where"), r.get("groupby"))].append(r)
    out = []
    for (p, kind, where, gb), g in sorted(groups.items(), key=lambda kv: kv[1][0]["t_utc"]):
        counties = sorted({int(m.group(1)) for r in g for m in [re.search(r"county (\d+)", r["purpose"])] if m})
        out.append({"purpose": p, "kind": kind, "where": where, "groupby": gb, "queries": len(g),
                    "counties": len(counties) or None, "outcome_content": outcome_class(g[0]),
                    "first_utc": g[0]["t_utc"], "last_utc": g[-1]["t_utc"],
                    "geometry_filter": bool(g[0].get("geometry_filter") or g[0].get("geometry"))})
    time_filtered = [r for r in r19 if re.search(r"ALARM|INC_DATE\s*[<>]", r.get("where") or "")]
    corrections_2019 = [r for r in rows if r.get("kind") == "correction" and (r.get("corrects") or {}).get("layer") == 2019]
    return {"entries_total": len(rows), "entries_layer_2019": len(r19),
            "layer_2019_by_purpose": out,
            "layer_2019_queries_with_time_window_filter": len(time_filtered),
            "layer_2019_correction_records": len(corrections_2019),
            "layer_2019_first_utc": min(r["t_utc"] for r in r19), "layer_2019_last_utc": max(r["t_utc"] for r in r19)}


def code_refs():
    out = {}
    for p in sorted(glob.glob(os.path.join(HERE, "*.py")) + glob.glob(os.path.join(HERE, "*.sh"))):
        if os.path.basename(p).startswith("post_unseal_audit_"):
            continue
        hits = [(i + 1, line.strip()[:200]) for i, line in enumerate(open(p)) if YR.search(line)]
        if hits:
            out[os.path.basename(p)] = [{"line": i, "text": t} for i, t in hits]
    return out


def json_paths(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            p = f"{path}/{k}"
            if YR.search(str(k)):
                yield p, "key"
            yield from json_paths(v, p)
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from json_paths(v, f"{path}[{i}]")
    elif isinstance(o, str) and YR.search(o):
        yield path, "string"
    elif isinstance(o, (int, float)) and not isinstance(o, bool) and o == 2019:
        yield path, "value"


def derived_refs():
    out = {}
    files = sorted(glob.glob(os.path.join(DERIVED, "**", "*.json"), recursive=True) +
                   glob.glob(os.path.join(DERIVED, "**", "*.md"), recursive=True))
    for p in files:
        if p.endswith(".json"):
            try:
                paths = sorted({re.sub(r"\[\d+\]", "[]", q) for q, _ in json_paths(json.load(open(p)))})
            except json.JSONDecodeError:
                continue
            if paths:
                out[rel(p)] = {"n_paths": len(paths), "paths": paths[:25]}
        else:
            hits = [{"line": i + 1, "text_numbers_masked": mask(line.strip())}
                    for i, line in enumerate(open(p)) if YR.search(line)]
            if hits:
                out[rel(p)] = {"n_lines": len(hits), "lines": hits[:25]}
    return out


def ledger_refs():
    keys = ("manhattan", "2019", "pull_nfirs_rows", "nfirs_county", "pull_allinc", "panel", "instruments", "drift",
            "strengthen_pull", "unseal_B1")
    out = []
    for line in open(os.path.join(EXP, "run-ledger.jsonl")):
        r = json.loads(line)
        s = (r.get("run_id", "") + " " + r.get("command", "") + " " + r.get("purpose", "")).lower()
        if any(k in s for k in keys) and not r.get("run_id", "").startswith("post_unseal_audit"):
            out.append({"run_id": r.get("run_id"), "started_utc": r.get("started_utc"), "exit_code": r.get("exit_code"),
                        "purpose": (r.get("purpose") or "")[:220]})
    return out


def artifacts():
    """File listing only (names, sizes); contents are not opened."""
    def size(p):
        return os.path.getsize(p) if os.path.exists(p) else None
    a = {"raw/nfirs/nfirs_353_2019.jsonl.gz (all 2019 INC_TYPE 353 rows)": size(os.path.join(RAW, "nfirs", "nfirs_353_2019.jsonl.gz")),
         "scratch/nfirs/rows_353.parquet (assigned 353 rows 2019-2024, incl. 2019)": size(os.path.join(SCR, "nfirs", "rows_353.parquet")),
         "scratch/panel/panel.parquet (y column spans local hours 2019-01-01 .. 2024-12-31)": size(os.path.join(SCR, "panel", "panel.parquet")),
         "scratch/nfirs/candidates.csv (>= 12 type-353 in any of 2019-2023)": size(os.path.join(SCR, "nfirs", "candidates.csv")),
         "scratch/eligibility.csv (year-2020 rows derived from 2019 aggregates)": size(os.path.join(SCR, "eligibility.csv"))}
    a["scratch/allinc/*_2019.json (daily all-incident counts, files)"] = len(glob.glob(os.path.join(SCR, "allinc", "*_2019.json")))
    a["scratch/strengthen/drift/*_2019.json (annual 311/321 totals, files)"] = len(glob.glob(os.path.join(SCR, "strengthen", "drift", "*2019*")))
    a["scratch/confirm/B1/block/drift/*_2019.json (files)"] = len(glob.glob(os.path.join(SCR, "confirm", "B1", "block", "drift", "*2019*")))
    return a


def window_checks():
    """Exposure-side proof that no estimation window includes a 2019 hour (timestamps and indices only)."""
    res = {}
    ev = pd.read_parquet(os.path.join(SCR, "events", "events.parquet"))
    res["events_2019_build"] = {"events_starting_2019": int((ev.year == 2019).sum()),
                                "pilot_flag_true_in_2019": int((ev.pilot & (ev.year == 2019)).sum())}
    el = pd.read_csv(os.path.join(SCR, "eligibility.csv"))
    res["eligibility_years"] = sorted(int(y) for y in el.year.unique())
    aw = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    res["pilot_E1_windows"] = {"n": int(len(aw)), "event_years": sorted(int(y) for y in aw.year.unique()),
                               "earliest_window_start_local": str(pd.Timestamp("2019-01-01") + pd.Timedelta(hours=int(aw.w0.min())))}
    for lab, p, start in (("dev_item3_windows3", os.path.join(SCR, "strengthen", "windows3.parquet"), "2022-01-01"),
                          ("B1_windows3", os.path.join(SCR, "confirm", "prep", "B1", "windows3.parquet"), "2020-01-01"),
                          ("B2_windows3", os.path.join(SCR, "confirm", "prep", "B2", "windows3.parquet"), "2025-01-01"),
                          ("dev_item4_windows4", os.path.join(SCR, "strengthen", "windows4.parquet"), "2022-01-01")):
        w = pd.read_parquet(p)
        s = pd.Timestamp(start)
        k24 = s + pd.to_timedelta(w.t0.astype(int) - 24, unit="h")
        res[lab] = {"n": int(len(w)), "event_years": sorted(int(y) for y in w.year.unique()),
                    "earliest_onset_local": str(s + pd.Timedelta(hours=int(w.t0.min()))),
                    "windows_whose_k-24_precedes_block_start": int((k24 < s).sum()),
                    "note": "outcome arrays start at the block's first local hour; earlier window hours are NaN (strengthen.wmat)"}
    for lab, p in (("dev_item6_intervals", os.path.join(SCR, "strengthen", "med_intervals.parquet")),
                   ("B1_item6_intervals", os.path.join(SCR, "confirm", "prep", "B1", "med_intervals.parquet"))):
        iv = pd.read_parquet(p)
        res[lab] = {"n": int(len(iv)), "years": sorted(int(y) for y in iv.year.unique()), "earliest_a": str(iv.a.min())}
    return res


def ny_county_nonout():
    """Exposure-only: EAGLE-I-derived 'nonout' and 'out' for New York County around the 13 Jul 2019 blackout.
    If 'nonout' is True there, the blackout hours' 353 counts entered T's lagged means (panel.py) for later weeks."""
    f = pq.read_table(os.path.join(SCR, "panel", "panel.parquet"), columns=["fips"]).column("fips").to_numpy()
    uf, first = np.unique(f, return_index=True)
    res = {"new_york_county_in_panel": bool(36061 in set(uf.tolist()))}
    if not res["new_york_county_in_panel"]:
        return res
    i0 = int(first[list(uf).index(36061)])
    h = pd.date_range("2019-01-01", periods=52608, freq="h")
    a, b = h.get_loc(pd.Timestamp("2019-07-13 18:00")), h.get_loc(pd.Timestamp("2019-07-14 06:00"))
    t = pq.read_table(os.path.join(SCR, "panel", "panel.parquet"), columns=["nonout", "out"]).slice(i0, 52608)
    nonout, out = t.column("nonout").to_numpy(zero_copy_only=False), t.column("out").to_numpy()
    y19 = h.year == 2019
    res.update({"blackout_hours_local": ["2019-07-13 18:00", "2019-07-14 06:00"],
                "nonout_true_share_blackout_hours": float(np.mean(nonout[a:b + 1])),
                "eaglei_out_max_blackout_hours": float(np.nanmax(out[a:b + 1])),
                "nonout_true_share_all_2019_hours": float(np.mean(nonout[y19])),
                "eaglei_out_max_2019": float(np.nanmax(out[y19])),
                "t_lag_reach": "T at hour h averages y over non-outage hours 1-4 (fallback 12) weeks earlier, so "
                               "blackout-hour y classed non-outage feeds T for New York County until about 2019-10-05"})
    return res


def main():
    res = {"label": LABEL, "access_log": access_log(), "ledger_runs": ledger_refs(), "code_refs_2019": code_refs(),
           "derived_refs_2019": derived_refs(), "artifacts_holding_2019_nfirs": artifacts(),
           "window_checks": window_checks(), "new_york_county_2019_exposure": ny_county_nonout()}
    ev = json.load(open(os.path.join(DERIVED, "execution-validity.json")))
    c2 = ev.get("check2_manhattan_353", {})
    res["execution_validity_manhattan_2019"] = {
        "present": bool(c2), "keys": sorted(c2.keys()),
        "content": "hourly AID-filtered type-353 counts (by ALARM local hour) in 7 Con Ed blackout ZIPs on 2019-07-13 "
                   "(blackout day) and 2019-07-06 (reference), peak hour, hours 19-21 total, pass flag; values not "
                   "copied here", "also_in": ["derived/pilot-result.json", "derived/pilot-summary.md (line 11)"]}
    update_audit("task1", res)
    print(json.dumps({k: v for k, v in res.items() if k in ("access_log", "window_checks", "new_york_county_2019_exposure",
                                                           "artifacts_holding_2019_nfirs")}, indent=1, default=str))
    print("code files:", {k: len(v) for k, v in res["code_refs_2019"].items()})
    print("derived files:", len(res["derived_refs_2019"]))


if __name__ == "__main__":
    main()

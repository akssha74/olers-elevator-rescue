"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321), task 3: outcome-blind 2019 eligibility, rule E19
(research/confirmatory-preregistration-v2.md; research/next-test-2019-audit.md section 2b).

A development-panel county is eligible in 2019 if
  (a) in 2019 at least 95% of days have at least one NFIRS incident, counting only incidents with INC_TYPE not in
      ('321','353') or null: one county-polygon statistics query on the 2019 layer, grouped by INC_DATE, with
      confirm.EXCL_WHERE (the A1.1 completeness query form, confirm._excl_job); days counted by confirm._alldays (the
      pilot's count of days with >= 1 incident), over 365 days; and
  (b) it had at least 12 AID-filtered type-353 incidents in 2020 (scratch/eligibility.csv, year-2021 rows, prev_n353).
Queries: every panel county passing (b) (the audit's full table, 422). Counties failing (b) are ineligible without a
query. No national query. Output: derived/confirm-v2/C1/eligibility-E19.csv and eligibility-E19.json.
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import v2_c1_common as V

C = V.C
AUDIT_FULL_QUERIES = 422


def access_count():
    n = 0
    with open(C.nfirs.LOG) as f:
        for line in f:
            if V.PURPOSE in line:
                n += json.loads(line).get("purpose", "").startswith(V.PURPOSE)
    return n


FAILED = []


def job(a, tries=4):
    """confirm._excl_job, retried after a pause when nfirs._post gives up (its failed attempts are not logged)."""
    for i in range(tries):
        try:
            return C._excl_job(a)
        except RuntimeError as e:
            FAILED.append({"fips": a[0], "attempt": i + 1, "error": str(e)[:200], "t_utc": V.now()})
            V.log("query failed, retrying", a[0], str(e)[:120])
            time.sleep(60 * (i + 1))
    raise RuntimeError(f"E19(a) query for county {a[0]} failed {tries} times")


def main():
    t0 = time.time()
    n_before = access_count()
    el = pd.read_csv(os.path.join(C.SCR, "eligibility.csv"))
    n20 = el[el.year == 2021].set_index("fips").prev_n353
    pf = [int(f) for f in C.dev_panel_fips()]
    b_ok = sorted(f for f in pf if f in n20.index and n20[f] >= 12)
    assert len(b_ok) == AUDIT_FULL_QUERIES, f"{len(b_ok)} panel counties pass E19(b), audit expected {AUDIT_FULL_QUERIES}"
    gm = C.sp.geoms()
    os.makedirs(V.E19_DIR, exist_ok=True)
    jobs = [(f, 2019, C.pull_allinc.esri(gm[f]), os.path.join(V.E19_DIR, f"{f}_2019.json"),
             f"{V.PURPOSE} rule E19(a), daily incident counts excluding INC_TYPE 321 and 353, county {f}, 2019")
            for f in b_ok]
    got = {}
    with ThreadPoolExecutor(4) as ex:
        for i, (f, r) in enumerate(ex.map(job, jobs)):
            got[f] = r
            if (i + 1) % 25 == 0 or i + 1 == len(jobs):
                V.log("E19(a) queries", i + 1, "of", len(jobs), round(time.time() - t0), "s")
    cty = C.counties().set_index("fips")
    recs = []
    for f in pf:
        pb = f in b_ok
        path = os.path.join(V.E19_DIR, f"{f}_2019.json")
        days = C._alldays(path, 2019) if pb else None
        recs.append({"fips": f, "county": cty.name.get(f), "state": cty.state_abbr.get(f),
                     "n353_2020_aid_filtered": float(n20[f]) if f in n20.index else np.nan, "pass_b": pb,
                     "queried_2019": pb, "days_with_incident_excl_321_353_2019": days,
                     "day_share_2019": days / 365 if pb else np.nan,
                     "pass_a": bool(pb and days / 365 >= 0.95)})
    tab = pd.DataFrame(recs)
    tab["eligible"] = tab.pass_a & tab.pass_b
    tab["year"] = 2019
    tab.to_csv(V.ELIG19, index=False)
    n_after = access_count()
    s2 = el[(el.year == 2021) & el.eligible].fips.astype(int)
    s1 = el[(el.year == 2020) & el.eligible].fips.astype(int)
    e = set(tab[tab.eligible].fips)
    q = tab[tab.queried_2019]
    res = {"step": "v2_c1_eligibility", "method": " ".join(__doc__.split()),
           "rule": "E19: (a) >= 95% of 2019 days with >= 1 NFIRS incident excluding INC_TYPE 321 and 353 (null kept); "
                   "(b) >= 12 AID-filtered type-353 incidents in 2020",
           "where_clause": C.EXCL_WHERE, "groupby": "INC_DATE", "layer": 2019, "geometry": "county polygon (pull_allinc.esri)",
           "panel_counties": len(pf), "pass_b": len(b_ok), "queries_needed": len(jobs),
           "queries_logged_this_run": n_after - n_before, "query_files_reused": int(sum(1 for v in got.values() if v == "exists")),
           "failed_query_attempts_this_run (not logged by nfirs.py)": FAILED,
           "empty_results": sorted(int(f) for f, v in got.items() if v == 0),
           "pass_a_among_queried": int(q.pass_a.sum()), "eligible_2019": int(tab.eligible.sum()),
           "day_share_among_queried": {"min": float(q.day_share_2019.min()), "median": float(q.day_share_2019.median()),
                                       "n_below_0.95": int((q.day_share_2019 < 0.95).sum())},
           "comparison_audit_scenarios": {
               "S2_flag2021_eligible_panel": int(len(set(s2) & set(pf))), "E19_and_S2": len(e & set(s2)),
               "E19_not_S2": len(e - set(s2)), "S2_not_E19": len((set(s2) & set(pf)) - e),
               "S1_flag2020_eligible_panel": int(len(set(s1) & set(pf))), "E19_and_S1": len(e & set(s1))},
           "file": V.rel(V.ELIG19), "sha256": V.sha(V.ELIG19), "query_dir": V.rel(V.E19_DIR),
           "secs": round(time.time() - t0, 1)}
    V.dump(res, "eligibility-E19.json")


if __name__ == "__main__":
    main()

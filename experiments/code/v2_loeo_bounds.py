"""POST HOC (exploratory; requested in review cycle 01): leave-one-event-out 95% percentile bounds of SR and A for C1.

Reads no outcome file. Input is the committed per-event table of derived/confirm-v2/post-unseal/checks.json
(C1.per_event.table: outage and comparison observed and floored expected sums over hours -2..+1, customers out),
which v2_post_unseal_checks.py wrote from the frozen path. SR and A intervals use the frozen functions
(v2_measures.sr_stats / abs_stats), the frozen main seed and 2,000 event resamples, as in confirm_v2.c1_analysis.
The table's expected sums and customer counts are rounded to 4 decimals, so the full-sample interval is recomputed
first and compared with results.json before any leave-one-out interval is reported.

Output: derived/confirm-v2/post-unseal/loeo-bounds.json
"""
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
import v2_measures as MS  # noqa: E402

C, S = V.C, V.S
OUT = os.path.join(C.DERIVED, "confirm-v2", "post-unseal")
R1_BOUND, R2_BOUND = 1.0, 0.25
TOL = 0.01


def stats(t, seed):
    s = {"oo": t[:, 0], "eo": t[:, 1], "op": t[:, 2], "ep": t[:, 3], "N": t[:, 4]}
    W = S.boot_weights(len(t), seed, V.NB)
    r, a = MS.sr_stats(s, W, bca=False), MS.abs_stats(s, W, bca=False)
    return {"SR": r["est"], "SR_ci95": r["pct"], "A": a["est"], "A_ci95": a["pct"]}


def main():
    res = json.load(open(os.path.join(C.DERIVED, "confirm-v2", "C1", "results.json")))
    chk = json.load(open(os.path.join(OUT, "checks.json")))
    rows = sorted(chk["C1"]["per_event"]["table"], key=lambda r: int(r["event_id"]))
    ev = [str(r["event_id"]) for r in rows]
    t = np.array([[r["outage_O"], r["outage_E"], r["placebo_O"], r["placebo_E"], r["customers_out"]] for r in rows])
    seed = res["seeds"]["main"]

    full = stats(t, seed)
    pr = res["primary"]
    ref = {"SR": pr["SR"]["est"], "SR_ci95": pr["SR"]["ci95"], "A": pr["A_per_100k"]["est"],
           "A_ci95": pr["A_per_100k"]["ci95"]}
    diff = max(abs(full["SR"] - ref["SR"]), abs(full["A"] - ref["A"]),
               *(abs(x - y) for k in ("SR_ci95", "A_ci95") for x, y in zip(full[k], ref[k])))
    if diff > TOL:
        raise SystemExit(f"full-sample recomputation differs from results.json by {diff:.4f} (> {TOL}); stop")

    loo = []
    for j in range(len(t)):
        st = stats(np.delete(t, j, axis=0), seed)
        st.update({"event_id": ev[j], "R1_prime_met": st["SR_ci95"][0] > R1_BOUND,
                   "R2_prime_met": st["A_ci95"][0] >= R2_BOUND})
        loo.append(st)

    out = {"label": "POST HOC (exploratory; review cycle 01): leave-one-event-out bounds; confirmatory estimates "
                    "and verdict unchanged",
           "written_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "input": "derived/confirm-v2/post-unseal/checks.json C1.per_event.table (no outcome file read)",
           "method": "frozen v2_measures.sr_stats/abs_stats, percentile, 2,000 event resamples, main seed "
                     f"{seed}; the left-out event's row is removed before resampling",
           "full_sample_check": {"recomputed": full, "results_json": ref, "max_abs_diff": diff, "tolerance": TOL},
           "summary": {"events": len(loo),
                       "SR_lower_min": min(r["SR_ci95"][0] for r in loo),
                       "SR_lower_min_event": min(loo, key=lambda r: r["SR_ci95"][0])["event_id"],
                       "A_lower_min": min(r["A_ci95"][0] for r in loo),
                       "A_lower_min_event": min(loo, key=lambda r: r["A_ci95"][0])["event_id"],
                       "all_R1_prime_met": all(r["R1_prime_met"] for r in loo),
                       "all_R2_prime_met": all(r["R2_prime_met"] for r in loo),
                       "n_R2_prime_met": sum(r["R2_prime_met"] for r in loo)},
           "all": loo}
    with open(os.path.join(OUT, "loeo-bounds.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(json.dumps({"full_sample_check": out["full_sample_check"], "summary": out["summary"]}, indent=1))


if __name__ == "__main__":
    main()

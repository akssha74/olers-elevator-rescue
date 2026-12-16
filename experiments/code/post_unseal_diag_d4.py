"""EXPLORATORY, post-unseal; cannot change the verdict. D4: false-rejection rate of the frozen joint pre-trend Wald
test (strengthen.pretrend: hours -24..-7, 18 df, bootstrap covariance, alpha 0.05) under the development
placebo-onset null of Amendment A1.8.

Machinery reused unchanged from confirm.py: _full_ok, _event_shifts and the replicate sampler of _cal_arm (same
seeds SEED + 800 + n for the main arm and SEED + 850 + n for the validation-hours arm, and the same random-number
stream, including the unused Poisson injection draw, so replicate r is A1.8's null replicate r). Per replicate the
frozen profile fit (strengthen.profile_fit, event_rho, L) and strengthen.pretrend are applied to the null data
Y - muL on the pseudo-onset windows, with 2,000 event-bootstrap resamples (the frozen test's covariance source).

usage: post_unseal_diag_d4.py run main|validation_hours [REPS]   (writes scratch partial/final per arm)
       post_unseal_diag_d4.py write                              (D4 section of diagnostics.json / .md)
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post_unseal_diag_common as D  # noqa: E402

C, S = D.C, D.S
SIZES = (47, 90, 147)
XD4 = os.path.join(D.XPOST, "d4")
SEEDS = {"main": D.SEED + 800, "validation_hours": D.SEED + 850}


def setup():
    S.set_block(**C.block_cfg("DEV", XD4, C.DEV_XS))
    fips = S.panel_fips()
    y = S.outcome353(fips)
    muL = S.preds(("muL",))["muL"].astype(np.float64)
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    ws = S.select3(pd.read_parquet(os.path.join(C.DEV_XS, "windows3.parquet"))).reset_index(drop=True)
    x3 = json.load(open(os.path.join(C.DEV_OUT, "item3_did.json")))
    rate = x3[C.PRIM_MODE]["pooled"][C.PRIM_INSTR]["per_100k_customers_out"]["est"]
    pr = np.array([max(0.0, x3[C.PRIM_MODE]["profile"][str(k)][C.PRIM_INSTR]["delta"]) if k >= -6 else 0.0 for k in S.KS])
    prof = pr / pr.sum()
    return ws, y, muL, nonout, rate, prof


def shifts_for(arm, ws, nonout):
    if arm == "main":
        ok = C._full_ok(nonout)
    else:
        hw = pq.read_table(C.PANEL_DEV, columns=["heldout_week"]).column("heldout_week").to_numpy(
            zero_copy_only=False).reshape(-1, S.NHP)[:, S.H0:S.H0 + S.NH3]
        yr24 = (pd.date_range(S.T2022, periods=S.NH3, freq="h").year == 2024)[None, :]
        ok = C._full_ok(nonout & (hw | yr24))
    sh, lv = C._event_shifts(ws, ok, S.NH3)
    return sh, lv


def run(arm, reps):
    os.makedirs(XD4, exist_ok=True)
    t0_ = time.time()
    ws, y, muL, nonout, rate, prof = setup()
    shifts, lv = shifts_for(arm, ws, nonout)
    ev = np.array(sorted(ws[ws.role == "O"].event_id.unique()))
    ev = np.array([e for e in ev if len(shifts[int(e)][0])])
    iP = [S.SEGN.index(s) for s in S.POST]
    res = {"arm": arm, "seed_base": SEEDS[arm], "events_with_valid_shift": int(len(ev)), "sizes": {}}
    part = os.path.join(XD4, f"{arm}.partial.json")
    for n in SIZES:
        rng = np.random.default_rng(SEEDS[arm] + n)
        rows = []
        t1 = time.time()
        for r in range(reps):
            sel = ev if n >= len(ev) else rng.choice(ev, n, replace=False)
            parts = []
            for e in sel:
                Dd, V, ix = shifts[int(e)]
                j = int(rng.integers(len(Dd)))
                p = ws.loc[ix[V[:, j]]].copy()
                p["t0"] = p.t0.values + Dd[j]
                parts.append(p)
            wr = pd.concat(parts, ignore_index=True)
            ci_, t0 = wr.ci.values, wr.t0.values
            Y, M = S.wmat(y, ci_, t0), S.wmat(muL, ci_, t0)
            okr = np.isfinite(Y) & np.isfinite(M)
            isO = (wr.role == "O").values
            lam = rate * 1e-5 * np.nan_to_num(wr.peak_out.values)[:, None] * prof[None, :] * isO[:, None]
            rng.poisson(lam)
            W = S.boot_weights(len(sel), int(rng.integers(2 ** 31)), D.NB)
            X = {"L": np.where(okr, Y - M, np.nan)}
            Sx = {"L": np.where(okr, M, np.nan)}
            full, boot, _, _ = S.profile_fit(wr, X, Sx, W)
            pt = S.pretrend(full, boot, 0)
            f = S.did_fit(wr, X, Sx, W[:1])
            est = 1e5 * float(f["full"][0, iP, 0].sum()) / float(f["N"][:, 0].sum())
            rows.append((pt["joint_wald_p"], pt["joint_wald_chi2_18"], pt["pass"], pt["sum_-24_-7"]["ci95"][0],
                         pt["sum_-24_-7"]["ci95"][1], est))
            if (r + 1) % 100 == 0:
                res["sizes"][str(n)] = summarise(rows, n, len(ev), time.time() - t1)
                json.dump(D.jsonable(res), open(part + ".tmp", "w"), indent=1)
                os.replace(part + ".tmp", part)
                print(time.strftime("%H:%M:%S"), arm, n, r + 1, "reject", res["sizes"][str(n)]["wald_p_lt_0.05"]["rate"],
                      flush=True)
        res["sizes"][str(n)] = summarise(rows, n, len(ev), time.time() - t1)
        np.save(os.path.join(XD4, f"{arm}_{n}_replicates.npy"), np.array(rows, float))
    res["secs"] = round(time.time() - t0_, 1)
    res["completed_utc"] = D.now()
    json.dump(D.jsonable(res), open(os.path.join(XD4, f"{arm}.json"), "w"), indent=1)
    if os.path.exists(part):
        os.remove(part)


def summarise(rows, n, n_ev, secs):
    a = np.array(rows, float)
    p, chi, ps, lo, hi, est = a.T
    k = len(a)

    def rate(x):
        q = float(np.mean(x))
        return {"rate": q, "mc_se": float(np.sqrt(q * (1 - q) / k)), "count": int(np.sum(x))}
    return {"events": int(min(n, n_ev)), "replicates": k, "bootstrap_resamples": D.NB, "secs": round(secs, 1),
            "wald_p_lt_0.05": rate(p < 0.05),
            "frozen_R4_pass_false": rate(ps < 0.5),
            "sum_-24_-7_ci_excludes_0": rate((lo > 0) | (hi < 0)),
            "wald_p_quantiles": {str(q): float(np.quantile(p, q)) for q in (0.05, 0.25, 0.5)},
            "mean_chi2_18": float(chi.mean()),
            "null_primary_estimate_mean": float(est.mean())}


def write():
    a18 = json.load(open(C.A18))
    arms = {}
    for arm in ("main", "validation_hours"):
        p = os.path.join(XD4, f"{arm}.json")
        if os.path.exists(p):
            arms[arm] = json.load(open(p))
    ref = {"main": "main", "validation_hours": "sensitivity_validation_hours"}
    for arm, r in arms.items():
        for n, s in r["sizes"].items():
            s["a18_null_mean_estimate_same_size"] = a18[ref[arm]].get(n, {}).get("null", {}).get("mean_estimate")
    obj = {"question": "False-rejection rate of the frozen joint pre-trend Wald test (-24..-7 h, 18 df, alpha 0.05) "
                       "under the A1.8 development placebo-onset null (no outage, so no true pre-trend).",
           "method": " ".join(__doc__.split("usage:")[0].split()),
           "nominal_alpha": 0.05, "arms": arms,
           "observed_blocks": {"B1_joint_wald_p": 6.15e-06, "B2_rule_joint_wald_p": 1.43e-06,
                               "B2_norule_joint_wald_p": 2.88e-05,
                               "source": "experiments/derived/confirm/results-digest.md section 3"}}
    L = ["## D4. False-rejection rate of the frozen pre-trend Wald test under the placebo-onset null", "",
         f"*{D.LABEL}.*", "",
         "Placebo-onset null of A1.8 on development 2022–2024 (each event moved by whole days to non-outage hours; "
         "replicate r is A1.8's null replicate r). Frozen `strengthen.pretrend` on the frozen `profile_fit` "
         "(event_rho, L), 2,000 event-bootstrap resamples per replicate. Rate = share of replicates with joint "
         "Wald p < 0.05; nominal 0.05. MC SE in parentheses.", "",
         "| arm | events | replicates | Wald p < 0.05 | frozen R4 `pass` = false (Wald or sum CI) | sum −24..−7 CI excludes 0 |",
         "|---|---|---|---|---|---|"]
    for arm, r in arms.items():
        for n, s in r["sizes"].items():
            w_, p_, c_ = s["wald_p_lt_0.05"], s["frozen_R4_pass_false"], s["sum_-24_-7_ci_excludes_0"]
            L.append(f"| {arm} | {s['events']} | {s['replicates']} | {w_['rate']:.3f} ({w_['mc_se']:.3f}) | "
                     f"{p_['rate']:.3f} ({p_['mc_se']:.3f}) | {c_['rate']:.3f} ({c_['mc_se']:.3f}) |")
    L += ["", "Machinery check: mean null primary estimate per size (this run vs A1.8's): " + "; ".join(
        f"{arm} {n}: {s['null_primary_estimate_mean']:.3f} vs {s['a18_null_mean_estimate_same_size']:.3f}"
        for arm, r in arms.items() for n, s in r["sizes"].items()) + ".",
          f"Events with a valid shift: " + ", ".join(f"{a} {r['events_with_valid_shift']}" for a, r in arms.items())
          + " (so the 147 size uses every such event).", ""]
    D.write_section("D4", obj, "\n".join(L))


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1000)
    else:
        write()

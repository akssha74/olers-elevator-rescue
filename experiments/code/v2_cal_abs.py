"""V2 CALIBRATION, absolute materiality rule (development 2022-2024 only; no NFIRS query).

New R2' (peer match v3, replaces SR >= 3): A = 1e5 * (sum O_out - sum E_out * rho_pl) / sum N over hours -2..+1,
rho_pl = sum O_pl / sum E_pl over the block's placebo windows, E floored at F = 0.01 per window (the selected floor),
N = outage-window peak customers out (D3's denominator); R2' passes if the lower 95% bound of A >= 0.25; also the rule
'lower bound of A > 0'. Computed by v2_measures.abs_stats.

dev: A on D3's development inputs and bootstrap (seed SEED + 7300, 2,000 event resamples), F = 0.01 (and F = 0).
run: the same null replicates, bootstrap weights and injected counts as v2_cal_sim.py (identical random streams:
     v2_cal_sim.designs and default_rng([SEED + 9400, arm index, n, r]) drawn in the same order), A at F = 0.01, 0,
     0.02 and 0.05 (runs before the C1 sizes 26 and 19: 0.01 and 0 only) with percentile and BCa intervals; SR at F = 0.01 is recomputed and checked against the saved SR replicates.
     Injected target: 1e5 * sum(injection means) / sum N = x * sum(peak_out * usable hours / 4) / sum(peak_out).

usage: v2_cal_abs.py dev | run ARM N [REPS] | all [REPS]
"""
import json
import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
import v2_cal_sim as SIM  # noqa: E402
import v2_measures as MS  # noqa: E402
import ledger  # noqa: E402

D, C, S = V.D, V.C, V.S
FA = (0.01, 0.0, 0.02, 0.05)
A_MIN = 0.25
FIELDS = ("est", "pct_lo", "pct_hi", "bca_lo", "bca_hi", "target")
ABS_DIR = os.path.join(SIM.RUN_ROOT, "abs")


def dev():
    ws, XL, SL = D.load_block("DEV")
    W = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), V.SEED + 7300, V.NB)
    out = {"label": V.LABEL, "written_utc": V.now(), "bootstrap_seed": V.SEED + 7300, "resamples": V.NB, "by_floor": {}}
    for F in FA:
        s = MS.sums(ws, XL, SL, MS.ONSET, F)
        a, r = MS.abs_stats(s, W), MS.sr_stats(s, W)
        out["by_floor"][str(F)] = {"A_per_100k": {"est": a["est"], "ci95_percentile": a["pct"], "ci95_bca": a["bca"]},
                                   "A_per_million": {"est": 10 * a["est"], "ci95_percentile": [10 * v for v in a["pct"]]},
                                   "rho_pl": a["rho_pl"], "SR": {"est": r["est"], "ci95_percentile": r["pct"]},
                                   "customers_out": float(s["N"].sum())}
        print(F, json.dumps(out["by_floor"][str(F)]), flush=True)
    V.dump(out, os.path.join(ABS_DIR, "dev-A.json"))


def run(arm, n, reps=1000):
    t0_ = time.time()
    y, muL, ws, shifts, meta = SIM.load()
    rate, prof = meta["rate_a18_stream"], np.array(meta["prof_a18_stream"])
    ci_all, eid_all, isO_all = ws.ci.values, ws.event_id.values, (ws.role == "O").values
    peak_all = np.nan_to_num(ws.peak_out.values)
    R = np.full((reps, len(SIM.CONDS), len(FA), len(FIELDS)), np.nan)
    SRchk = np.full(reps, np.nan)
    tag = f"{arm}_n{n}"
    os.makedirs(os.path.join(ABS_DIR, "partial"), exist_ok=True)
    for r, sel, rows, t0, bseed in SIM.designs(ws, shifts[arm], rate, prof, SIM.D4.SEEDS[arm], n, reps):
        W = S.boot_weights(len(sel), bseed, V.NB)
        evs = np.sort(sel)
        ei = np.searchsorted(evs, eid_all[rows])
        isO, ci_, peak = isO_all[rows], ci_all[rows], peak_all[rows]
        Y4, M4 = S.wmat(y, ci_, t0, ks=V.K4), S.wmat(muL, ci_, t0, ks=V.K4)
        ok = np.isfinite(Y4) & np.isfinite(M4)
        es = V.event_sums(np.where(ok, Y4 - M4, np.nan), np.where(ok, M4, np.nan), ei, isO, len(evs))
        irng = np.random.default_rng([SIM.INJ_SEED, SIM.ARMS.index(arm), n, r])
        mu_w = 1e-5 * peak * isO * ok.sum(1) / 4.0
        inj = [np.bincount(ei, irng.poisson(x * mu_w), len(evs)) for x in SIM.XS]
        N = np.bincount(ei[isO], peak[isO], len(evs))
        tg = [0.0] + [1e5 * x * mu_w.sum() / N.sum() for x in SIM.XS]
        for f, F in enumerate(FA):
            eo, ep = V.floored(es, ei, isO, len(evs), F)
            for c, oo in enumerate([es["oo"]] + [es["oo"] + d for d in inj]):
                a = MS.abs_stats({"oo": oo, "eo": eo, "op": es["op"], "ep": ep, "N": N}, W)
                R[r, c, f] = (a["est"], *a["pct"], *a["bca"], tg[c])
            if F == 0.01:
                SRchk[r] = V.sr_stats(es["oo"], eo, es["op"], ep, W, bca=False)["est"]
        if (r + 1) % 100 == 0 or r + 1 == reps:
            sm = summarise(R[: r + 1], arm, n, round(time.time() - t0_, 1))
            sm["partial"] = r + 1 < reps
            V.dump(sm, os.path.join(ABS_DIR, "partial", tag + ".json"))
            q = sm["conds"]["null"]["0.01"]
            print(time.strftime("%H:%M:%S"), tag, r + 1, "lower>0 pct", q["percentile"]["lower_gt_0"]["rate"],
                  "bca", q["bca"]["lower_gt_0"]["rate"], flush=True)
    saved = np.load(os.path.join(SIM.RUN_ROOT, "replicates", tag + ".npz"))
    fi = list(saved["floors"]).index(0.01)
    d = np.abs(SRchk - saved["R"][:reps, 0, fi, 0])
    sm = summarise(R, arm, n, round(time.time() - t0_, 1))
    sm["same_replicates_check"] = {"max_abs_diff_SR_F0.01_vs_v2_cal_sim": float(np.nanmax(d)),
                                   "identical": bool(np.nanmax(d) == 0.0)}
    sm["completed_utc"] = V.now()
    os.makedirs(os.path.join(ABS_DIR, "replicates"), exist_ok=True)
    os.makedirs(os.path.join(ABS_DIR, "runs"), exist_ok=True)
    np.savez_compressed(os.path.join(ABS_DIR, "replicates", tag + ".npz"), R=R, SR_F001=SRchk,
                        conds=np.array(SIM.CONDS), floors=np.array(FA), fields=np.array(FIELDS))
    V.dump(sm, os.path.join(ABS_DIR, "runs", tag + ".json"))
    p = os.path.join(ABS_DIR, "partial", tag + ".json")
    if os.path.exists(p):
        os.remove(p)
    print("done", tag, sm["secs"], sm["same_replicates_check"], flush=True)


def summarise(R, arm, n, secs):
    k = R.shape[0]
    res = {"arm": arm, "events": int(n), "replicates": int(k), "bootstrap_resamples": V.NB, "secs": secs, "conds": {}}
    for c, cond in enumerate(SIM.CONDS):
        oc = {}
        for f, F in enumerate(FA):
            est, tg = R[:, c, f, 0], R[:, c, f, 5]
            fe = est[np.isfinite(est)]
            o = {"A_mean": float(fe.mean()), "A_mean_mc_se": float(fe.std(ddof=1) / np.sqrt(len(fe))),
                 "A_sd": float(fe.std(ddof=1)), "A_median": float(np.median(fe)), "A_median_mc_se": SIM.med_se(fe),
                 "target_mean": float(np.mean(tg))}
            for iv, (li, hi) in (("percentile", (1, 2)), ("bca", (3, 4))):
                lo, up = R[:, c, f, li], R[:, c, f, hi]
                fin = np.isfinite(lo) & np.isfinite(up)
                lo_ = np.where(fin, lo, -np.inf)
                q = {"finite_intervals": int(fin.sum()), "lower_gt_0": SIM.rate_(lo_ > 0),
                     "lower_ge_0.25": SIM.rate_(lo_ >= A_MIN), "upper_lt_0": SIM.rate_(fin & (up < 0)),
                     "coverage_of_target": SIM.rate_(fin & (lo <= tg) & (up >= tg)),
                     "mean_lower": float(np.nanmean(lo)), "mean_width": float(np.nanmean(up - lo))}
                o[iv] = q
            oc[str(F)] = o
        res["conds"][cond] = oc
    return res


def all_(reps=1000, sizes=SIM.SIZES):
    jobs = [(a, n) for a in SIM.ARMS for n in sizes]
    env = {**os.environ, "OMP_NUM_THREADS": "4", "OPENBLAS_NUM_THREADS": "4", "MKL_NUM_THREADS": "4",
           "VECLIB_MAXIMUM_THREADS": "4", "PYTHONUNBUFFERED": "1"}
    running, codes = [], {}
    while jobs or running:
        while jobs and len(running) < SIM.MAX_WORKERS:
            a, n = jobs.pop(0)
            log = os.path.join(SIM.EXP, "logs", f"v2_cal_abs_{a}_n{n}.log")
            cmd = [SIM.PY, "-u", os.path.join(V.HERE, "v2_cal_abs.py"), "run", a, str(n), str(reps)]
            fh = open(log, "w")
            running.append((a, n, log, cmd, V.now(), subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=SIM.EXP), fh))
        time.sleep(5)
        for item in list(running):
            a, n, log, cmd, started, p, fh = item
            if p.poll() is not None:
                fh.close()
                ledger.record(f"v2_cal_abs_{a}_n{n}", log,
                              f"V2 CALIBRATION absolute R2' (development 2022-2024 only; no NFIRS query): A per 100k in "
                              f"hours -2..+1 (F = 0.01, and 0) on the v2_cal_sim null replicates ({a}, {n} events, "
                              f"{reps} replicates x 2,000 resamples; percentile and BCa) and injected x = {SIM.XS}",
                              started, V.now(), p.returncode, " ".join(cmd[1:]))
                codes[f"{a}_n{n}"] = p.returncode
                print(V.now(), "finished", a, n, "exit", p.returncode, flush=True)
                running.remove(item)
    print("all done", codes, flush=True)
    sys.exit(0 if all(v == 0 for v in codes.values()) else 1)


if __name__ == "__main__":
    c = sys.argv[1]
    if c == "dev":
        dev()
    elif c == "run":
        run(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 1000)
    elif c == "all":
        all_(int(sys.argv[2]) if len(sys.argv) > 2 else 1000,
             tuple(int(v) for v in sys.argv[3].split(",")) if len(sys.argv) > 3 else SIM.SIZES)
    else:
        raise SystemExit(__doc__)

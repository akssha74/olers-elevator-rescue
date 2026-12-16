"""V2 CALIBRATION tasks 2 and 4 (development 2022-2024 only): the C1 surge-ratio rules R1' (lower 95% bound of SR > 1)
and R2' (lower bound >= 3) under the A1.8 placebo-onset null and under an injected onset surge.

Null (task 2). Machinery of Amendment A1.8 reused unchanged from confirm.py: _full_ok, _event_shifts (through
post_unseal_diag_d4.shifts_for) and the replicate sampler of _cal_arm, with A1.8's seeds (main SEED + 800 + n,
validation_hours SEED + 850 + n) and its full random-number stream (event draw, per-event whole-day shift, the unused
A1.8 Poisson injection draw, bootstrap seed), so replicate r at size n is A1.8's (and D4's) null replicate r at that
size. Each sampled development event is moved by whole days (keeping local hour of day) so that its windows (outage
and placebo counties together, hours -24..+72) lie in non-outage hours: main arm, any non-outage 2022-2024 hour (mostly
L's training rows); validation_hours arm, non-outage hours in L's held-out weeks or 2024 (outside L's training rows,
as 2019 is for C1). True surge: none (SR = 1). O = NFIRS 353 (panel y), E = muL, usable hours where both are finite.

Per replicate: SR over hours -2..+1 at each floor F (v2_cal_common), percentile and BCa 95% intervals from 2,000
event-bootstrap resamples (A1.8's bootstrap seed of the replicate, columns = events in sorted id order).

Injected surge (task 4), same replicates and bootstrap weights: Poisson counts added to outage windows only, hours
-2..+1, mean x per 100,000 customers out over the four hours, allocated to windows in proportion to D3's
customers-out measure (peak customers out of the window, the denominator of D3's excess per 100k; per usable hour
x * 1e-5 * peak_out / 4). x = 0.47, 0.94, 1.43 (half of B1, B1, development D3 excess per 100k, O - E). Draws from
a separate generator per replicate, default_rng([SEED + 9400, arm index, n, r]), so the null stream is untouched;
the same injected counts serve every F and interval type.

usage: v2_cal_sim.py prep               development arrays, window set and per-arm shifts -> scratch
       v2_cal_sim.py check              replicate stream equals D4 / A1.8 (n = 47) and shift-0 data path equals D3
       v2_cal_sim.py run ARM N [REPS]   one arm and size (partial files every 100 replicates)
       v2_cal_sim.py all [REPS] [N,N..] every arm x size, up to 10 worker processes, one ledger record each
       (env V2CAL_RUN_ROOT: directory for runs/, replicates/, partial/; default the calibration directory)
"""
import json
import os
import pickle
import subprocess
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
import post_unseal_diag_d4 as D4  # noqa: E402
import ledger  # noqa: E402

D, C, S = V.D, V.C, V.S
ARMS = ("main", "validation_hours")
SIZES = (27, 30, 33, 36, 46)
XS = (0.47, 0.94, 1.43)
CONDS = ("null",) + tuple(f"x{x}" for x in XS)
FIELDS = ("est", "pct_lo", "pct_hi", "bca_lo", "bca_hi", "nonfinite_boot")
INJ_SEED = V.SEED + 9400
MAX_WORKERS = 10
RUN_ROOT = os.environ.get("V2CAL_RUN_ROOT", V.OUT)
PREP = os.path.join(V.XV, "prep")
EXP = os.path.abspath(os.path.join(V.HERE, ".."))
PY = sys.executable


def prep():
    os.makedirs(PREP, exist_ok=True)
    S.set_block(**C.block_cfg("DEV", V.XV, C.DEV_XS))
    fips = S.panel_fips()
    y = S.outcome353(fips)
    muL = S.preds(("muL",))["muL"].astype(np.float64)
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    ws = S.select3(pd.read_parquet(os.path.join(C.DEV_XS, "windows3.parquet"))).reset_index(drop=True)
    x3 = json.load(open(os.path.join(C.DEV_OUT, "item3_did.json")))
    rate = x3[C.PRIM_MODE]["pooled"][C.PRIM_INSTR]["per_100k_customers_out"]["est"]
    pr = np.array([max(0.0, x3[C.PRIM_MODE]["profile"][str(k)][C.PRIM_INSTR]["delta"]) if k >= -6 else 0.0 for k in S.KS])
    prof = pr / pr.sum()
    shifts, levels = {}, {}
    for arm in ARMS:
        shifts[arm], levels[arm] = D4.shifts_for(arm, ws, nonout)
    np.save(os.path.join(PREP, "y.npy"), y)
    np.save(os.path.join(PREP, "muL.npy"), muL)
    ws.to_parquet(os.path.join(PREP, "windows.parquet"), index=False)
    with open(os.path.join(PREP, "shifts.pkl"), "wb") as f:
        pickle.dump(shifts, f)
    a18 = json.load(open(C.A18))
    lvc = lambda lv: {str(k): int(v) for k, v in pd.Series(lv).value_counts().sort_index().items()}  # noqa: E731
    meta = {"label": V.LABEL, "written_utc": V.now(), "rate_a18_stream": rate, "prof_a18_stream": prof.tolist(),
            "counties": int(len(fips)), "hours": int(S.NH3), "windows": int(len(ws)),
            "events": int(ws[ws.role == "O"].event_id.nunique()),
            "events_by_shift_level": {a: lvc(levels[a]) for a in ARMS},
            "a18_events_by_shift_level": {"main": a18["events_by_shift_level"]["main"],
                                          "validation_hours": a18["events_by_shift_level"]["validation_hours"]},
            "median_eligible_shifts": {a: float(np.median([len(v[0]) for v in shifts[a].values()])) for a in ARMS},
            "a18_median_eligible_shifts": a18["median_eligible_shifts_per_event"],
            "outcome_rows_read": "panel y, local hours 2022-01-01 .. 2024-12-31 only (strengthen.outcome353 row filter)"}
    meta["machinery_matches_a18"] = bool(meta["events_by_shift_level"] == meta["a18_events_by_shift_level"]
                                         and meta["median_eligible_shifts"] == meta["a18_median_eligible_shifts"])
    V.dump(meta, os.path.join(PREP, "meta.json"))
    print(json.dumps(meta, indent=1), flush=True)


def load():
    y = np.load(os.path.join(PREP, "y.npy"))
    muL = np.load(os.path.join(PREP, "muL.npy"))
    ws = pd.read_parquet(os.path.join(PREP, "windows.parquet"))
    shifts = pickle.load(open(os.path.join(PREP, "shifts.pkl"), "rb"))
    meta = json.load(open(os.path.join(PREP, "meta.json")))
    return y, muL, ws, shifts, meta


def designs(ws, shifts, rate, prof, seed, n, reps):
    """A1.8 _cal_arm replicate sampler, draw for draw: yields (r, window rows, shifted t0, bootstrap seed)."""
    ev = np.array(sorted(ws[ws.role == "O"].event_id.unique()))
    ev = np.array([e for e in ev if len(shifts[int(e)][0])])
    t0_all, isO_all, peak_all = ws.t0.values, (ws.role == "O").values, ws.peak_out.values
    rng = np.random.default_rng(seed + n)
    for r in range(reps):
        sel = ev if n >= len(ev) else rng.choice(ev, n, replace=False)
        rows, t0s = [], []
        for e in sel:
            Dd, Vv, ix = shifts[int(e)]
            j = int(rng.integers(len(Dd)))
            rr = ix[Vv[:, j]]
            rows.append(rr)
            t0s.append(t0_all[rr] + Dd[j])
        rows, t0 = np.concatenate(rows), np.concatenate(t0s)
        isO = isO_all[rows]
        lam = rate * 1e-5 * np.nan_to_num(peak_all[rows])[:, None] * prof[None, :] * isO[:, None]
        rng.poisson(lam)
        yield r, sel, rows, t0, int(rng.integers(2 ** 31))


def check(k=5):
    """(a) Replicate stream: the frozen primary estimate (event_rho, L, per 100k) and the D4 pre-trend Wald P value
    of the first k replicates at n = 47 equal D4's saved replicates. (b) Shift-0 data path: SR at the real development
    onsets from panel y and muL (the simulation's inputs) against D3."""
    y, muL, ws, shifts, meta = load()
    rate, prof = meta["rate_a18_stream"], np.array(meta["prof_a18_stream"])
    iP = [S.SEGN.index(s) for s in S.POST]
    out = {"label": V.LABEL, "written_utc": V.now(), "method": " ".join(check.__doc__.split()), "stream": {}}
    ok_all = True
    for arm in ARMS:
        ref = np.load(os.path.join(D4.XD4, f"{arm}_47_replicates.npy"))
        rows_ = []
        for r, sel, rows, t0, bseed in designs(ws, shifts[arm], rate, prof, D4.SEEDS[arm], 47, k):
            wr = ws.iloc[rows].copy()
            wr["t0"] = t0
            wr = wr.reset_index(drop=True)
            Y, M = S.wmat(y, wr.ci.values, t0), S.wmat(muL, wr.ci.values, t0)
            okr = np.isfinite(Y) & np.isfinite(M)
            X, Sx = {"L": np.where(okr, Y - M, np.nan)}, {"L": np.where(okr, M, np.nan)}
            W = S.boot_weights(len(sel), bseed, V.NB)
            f = S.did_fit(wr, X, Sx, W[:1])
            est = 1e5 * float(f["full"][0, iP, 0].sum()) / float(f["N"][:, 0].sum())
            full, boot, _, _ = S.profile_fit(wr, X, Sx, W)
            p = S.pretrend(full, boot, 0)["joint_wald_p"]
            rows_.append({"r": r, "primary_est": est, "d4_primary_est": float(ref[r, 5]), "wald_p": p,
                          "d4_wald_p": float(ref[r, 0]), "exact": bool(est == ref[r, 5] and p == ref[r, 0])})
            ok_all &= rows_[-1]["exact"]
            print(arm, rows_[-1], flush=True)
        out["stream"][arm] = rows_
    isO = (ws.role == "O").values
    ev = np.array(sorted(ws.event_id[isO].unique()))
    ei = np.searchsorted(ev, ws.event_id.values)
    Y4, M4 = S.wmat(y, ws.ci.values, ws.t0.values, ks=V.K4), S.wmat(muL, ws.ci.values, ws.t0.values, ks=V.K4)
    ok = np.isfinite(Y4) & np.isfinite(M4)
    es = V.event_sums(np.where(ok, Y4 - M4, np.nan), np.where(ok, M4, np.nan), ei, isO, len(ev))
    W = S.boot_weights(len(ev), V.SEED + 7300, V.NB)
    st = V.sr_stats(es["oo"], es["eo"], es["op"], es["ep"], W)
    d3 = json.load(open(os.path.join(V.OUT, "d3-reproduction.json")))["comparison"]["ratio_outage_OE_over_placebo_OE"]["d3"]
    out["shift0_data_path"] = {"SR": st["est"], "ci95_percentile": st["pct"], "totals_O_E_Opl_Epl": st["totals"],
                               "d3_SR": d3["est"], "d3_ci95": d3["ci95"], "abs_diff_SR": abs(st["est"] - d3["est"]),
                               "note": "usable hours here need only y and muL finite (A1.8 convention); D3's matrices "
                                       "need T, G and L finite"}
    out["stream_reproduces_d4_a18"] = bool(ok_all)
    print(json.dumps(out["shift0_data_path"]), "stream exact:", ok_all, flush=True)
    V.dump(out, os.path.join(V.OUT, "machinery-check.json"))


def rate_(x):
    x = np.asarray(x, bool)
    q = float(x.mean())
    return {"rate": q, "mc_se": float(np.sqrt(q * (1 - q) / len(x))), "count": int(x.sum())}


def med_se(v, seed=V.SEED + 9500, B=1000):
    rng = np.random.default_rng(seed)
    return float(np.std([np.median(v[rng.integers(len(v), size=len(v))]) for _ in range(B)], ddof=1))


def summarise(R, A, arm, n, secs=None):
    """Rates over all replicates (a non-finite bound counts as the rule failing and as not covering)."""
    k = R.shape[0]
    res = {"arm": arm, "events": int(n), "replicates": int(k), "bootstrap_resamples": V.NB, "secs": secs, "conds": {}}
    Eo = A["E_out"]
    for c, cond in enumerate(CONDS):
        oc = {}
        for f, F in enumerate(V.FLOORS):
            est = R[:, c, f, 0]
            fe = est[np.isfinite(est)]
            o = {"SR_mean": float(fe.mean()), "SR_mean_mc_se": float(fe.std(ddof=1) / np.sqrt(len(fe))),
                 "SR_median": float(np.median(fe)), "SR_median_mc_se": med_se(fe), "SR_finite": int(len(fe)),
                 "nonfinite_boot_resamples_total": int(R[:, c, f, 5].sum())}
            for iv, (li, hi) in (("percentile", (1, 2)), ("bca", (3, 4))):
                lo, up = R[:, c, f, li], R[:, c, f, hi]
                fin = np.isfinite(lo) & np.isfinite(up)
                q = {"finite_intervals": int(fin.sum()),
                     "R1_pass": rate_(np.where(fin, lo, -np.inf) > V.R1_BOUND),
                     "R2_pass": rate_(np.where(fin, lo, -np.inf) >= V.R2_BOUND),
                     "mean_lower": float(np.nanmean(lo)), "mean_width": float(np.nanmean(up - lo))}
                if cond == "null":
                    q["coverage_of_1"] = rate_(fin & (lo <= 1.0) & (up >= 1.0))
                    q["upper_below_1"] = rate_(fin & (up < 1.0))
                o[iv] = q
            oc[str(F)] = o
        if cond != "null":
            x = XS[c - 1]
            inj = A[f"inj_{x}"]
            oc["injection"] = {"x_per_100k_customers_out": x, "mean_injected_count": float(inj.mean()),
                               "mean_injected_per_100k": float(1e5 * (inj / A["N"]).mean()),
                               "mean_outage_OE_null": float((A["O_out"] / Eo).mean()),
                               "mean_outage_OE_injected_F0": float(((A["O_out"] + inj) / Eo).mean()),
                               "median_outage_OE_injected_F0": float(np.median((A["O_out"] + inj) / Eo))}
        res["conds"][cond] = oc
    res["replicate_totals_mean"] = {k_: float(np.mean(v)) for k_, v in A.items() if k_ != "bseed"}
    return res


def run(arm, n, reps=1000):
    t0_ = time.time()
    y, muL, ws, shifts, meta = load()
    rate, prof = meta["rate_a18_stream"], np.array(meta["prof_a18_stream"])
    ci_all, eid_all, isO_all = ws.ci.values, ws.event_id.values, (ws.role == "O").values
    peak_all = np.nan_to_num(ws.peak_out.values)
    R = np.full((reps, len(CONDS), len(V.FLOORS), len(FIELDS)), np.nan)
    akeys = (["n_windows_out", "n_windows_pl", "windows_no_usable_hour", "O_out", "E_out", "O_pl", "E_pl", "N", "bseed"]
             + [f"inj_{x}" for x in XS] + [f"floored_{r_}_{F}" for F in V.FLOORS[1:] for r_ in ("out", "pl")])
    A = {k: np.full(reps, np.nan) for k in akeys}
    part = os.path.join(V.XV, "partial")
    os.makedirs(part, exist_ok=True)
    os.makedirs(os.path.join(RUN_ROOT, "partial"), exist_ok=True)
    tag = f"{arm}_n{n}"
    for r, sel, rows, t0, bseed in designs(ws, shifts[arm], rate, prof, D4.SEEDS[arm], n, reps):
        W = S.boot_weights(len(sel), bseed, V.NB)
        evs = np.sort(sel)
        ei = np.searchsorted(evs, eid_all[rows])
        isO, ci_, peak = isO_all[rows], ci_all[rows], peak_all[rows]
        Y4, M4 = S.wmat(y, ci_, t0, ks=V.K4), S.wmat(muL, ci_, t0, ks=V.K4)
        ok = np.isfinite(Y4) & np.isfinite(M4)
        es = V.event_sums(np.where(ok, Y4 - M4, np.nan), np.where(ok, M4, np.nan), ei, isO, len(evs))
        irng = np.random.default_rng([INJ_SEED, ARMS.index(arm), n, r])
        mu_w = 1e-5 * peak * isO * ok.sum(1) / 4.0
        inj = [np.bincount(ei, irng.poisson(x * mu_w), len(evs)) for x in XS]
        for f, F in enumerate(V.FLOORS):
            eo, ep = V.floored(es, ei, isO, len(evs), F)
            for c, oo in enumerate([es["oo"]] + [es["oo"] + d for d in inj]):
                st = V.sr_stats(oo, eo, es["op"], ep, W)
                R[r, c, f] = (st["est"], *st["pct"], *st["bca"], st["nonfinite_boot"])
            if F > 0:
                A[f"floored_out_{F}"][r], A[f"floored_pl_{F}"][r] = V.n_floored(es, isO, F)
        tot = V.sr_stats(es["oo"], es["eo"], es["op"], es["ep"], W[:1], bca=False)["totals"]
        vals = {"n_windows_out": isO.sum(), "n_windows_pl": (~isO).sum(), "windows_no_usable_hour": (~es["has"]).sum(),
                "O_out": tot[0], "E_out": tot[1], "O_pl": tot[2], "E_pl": tot[3], "N": peak[isO].sum(), "bseed": bseed,
                **{f"inj_{x}": d.sum() for x, d in zip(XS, inj)}}
        for k_, v in vals.items():
            A[k_][r] = v
        if (r + 1) % 100 == 0 or r + 1 == reps:
            k = r + 1
            sm = summarise(R[:k], {k_: v[:k] for k_, v in A.items()}, arm, n, round(time.time() - t0_, 1))
            sm["partial"] = k < reps
            np.savez_compressed(os.path.join(part, tag + ".tmp.npz"), R=R[:k], **{k_: v[:k] for k_, v in A.items()})
            os.replace(os.path.join(part, tag + ".tmp.npz"), os.path.join(part, tag + ".npz"))
            V.dump(sm, os.path.join(RUN_ROOT, "partial", tag + ".json"))
            nl = sm["conds"]["null"]
            print(time.strftime("%H:%M:%S"), tag, k, "FPR pct", {F: nl[str(F)]["percentile"]["R1_pass"]["rate"] for F in V.FLOORS},
                  "bca", {F: nl[str(F)]["bca"]["R1_pass"]["rate"] for F in V.FLOORS}, flush=True)
    sm = summarise(R, A, arm, n, round(time.time() - t0_, 1))
    sm.update({"seed_null_stream": D4.SEEDS[arm] + n, "seed_injection": f"default_rng([{INJ_SEED}, {ARMS.index(arm)}, {n}, r])",
               "completed_utc": V.now()})
    os.makedirs(os.path.join(RUN_ROOT, "replicates"), exist_ok=True)
    os.makedirs(os.path.join(RUN_ROOT, "runs"), exist_ok=True)
    np.savez_compressed(os.path.join(RUN_ROOT, "replicates", tag + ".npz"), R=R, conds=np.array(CONDS),
                        floors=np.array(V.FLOORS), fields=np.array(FIELDS), **A)
    V.dump(sm, os.path.join(RUN_ROOT, "runs", tag + ".json"))
    for p in (os.path.join(RUN_ROOT, "partial", tag + ".json"), os.path.join(part, tag + ".npz")):
        if os.path.exists(p):
            os.remove(p)
    print("done", tag, sm["secs"], "s", flush=True)


def all_(reps=1000, sizes=SIZES):
    """Every arm x size as its own process (at most MAX_WORKERS at once), each recorded in the run ledger."""
    jobs = [(a, n) for a in ARMS for n in sizes]
    env = {**os.environ, "OMP_NUM_THREADS": "4", "OPENBLAS_NUM_THREADS": "4", "MKL_NUM_THREADS": "4",
           "VECLIB_MAXIMUM_THREADS": "4", "PYTHONUNBUFFERED": "1"}
    running, codes = [], {}
    while jobs or running:
        while jobs and len(running) < MAX_WORKERS:
            a, n = jobs.pop(0)
            log = os.path.join(EXP, "logs", f"v2_cal_sim_{a}_n{n}.log")
            cmd = [PY, "-u", os.path.join(V.HERE, "v2_cal_sim.py"), "run", a, str(n), str(reps)]
            fh = open(log, "w")
            running.append((a, n, log, cmd, V.now(), subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=EXP), fh))
            print(V.now(), "started", a, n, flush=True)
        time.sleep(5)
        for item in list(running):
            a, n, log, cmd, started, p, fh = item
            if p.poll() is not None:
                fh.close()
                rec = ledger.record(f"v2_cal_sim_{a}_n{n}", log,
                                    f"V2 CALIBRATION tasks 2+4 (development 2022-2024 only; no NFIRS query): C1 SR rules "
                                    f"R1'/R2' under the A1.8 placebo-onset null ({a} arm, {n} events, {reps} replicates x "
                                    f"2,000 event resamples; floors {V.FLOORS}; percentile and BCa) and injected surge "
                                    f"x = {XS} per 100k customers out", started, V.now(), p.returncode,
                                    " ".join(cmd[1:]))
                codes[f"{a}_n{n}"] = p.returncode
                print(V.now(), "finished", a, n, "exit", p.returncode, rec["log_sha256"], flush=True)
                running.remove(item)
    print("all done", codes, flush=True)
    sys.exit(0 if all(v == 0 for v in codes.values()) else 1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "prep":
        prep()
    elif cmd == "check":
        check()
    elif cmd == "run":
        run(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 1000)
    elif cmd == "all":
        all_(int(sys.argv[2]) if len(sys.argv) > 2 else 1000,
             tuple(int(v) for v in sys.argv[3].split(",")) if len(sys.argv) > 3 else SIZES)
    else:
        raise SystemExit(__doc__)

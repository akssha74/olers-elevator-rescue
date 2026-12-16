"""CONFIRM-v2 runner: the onset-surge preregistration (research/confirmatory-preregistration-v2.md).

Steps (argv[1]):
  dryrun_c1     the C1 analysis (c1_analysis) on the development block 2022-2024 with the development seeds; every value
                must equal derived/confirm-v2/calibration/dev-secondaries.json and d3-reproduction.json exactly.
  rehearsal_c1  the sealed C1 path end to end on the real C1 windows with SYNTHETIC outcomes (Poisson(muL), with and
                without an injected surge); the real 2019 outcome readers are replaced by functions that raise.
  freeze_v2     sha256 of every file the confirmation depends on -> derived/confirm-v2/code-freeze.json.
  manifest_v2   derived/confirm-v2/freeze-manifest-v2.txt (sha256 and path) for OpenTimestamps.
  unseal_C1     guarded (--unseal, freeze verified, one run only): 2019 AID-filtered type-353 counts for the C1 window
                hours (confirm.dev_rows_since + confirm.b2_y, the path that built the 2019 T instrument), then
                c1_analysis with the C1 seeds -> derived/confirm-v2/C1/results.{json,md}.
  rehearsal_c2  the C2 path on the C2-confirm units with synthetic outcomes (null; injected at the development A_CAD);
                the CAD readers are replaced by functions that raise.
  unseal_C2     guarded (--unseal, freeze verified, one run only): elevator calls at the C2-confirm units' hours
                (sealed set S) -> v2_c2_analysis with the calibrated interval -> derived/confirm-v2/C2/results.*.
  verdict_v2    the preregistered verdict label from R1', R2' (C1) and R3' (C2) -> derived/confirm-v2/verdict-v2.json.

C1 analysis (preregistration 'C1 endpoints', 'Decision rules', 'Secondary and consequence measures' 1-9): every
measure is a v2_measures.py function, called unchanged; F = 0.01 on four-hour expected sums; 2,000 event resamples;
percentile intervals (the calibrated choice); SR P value by test inversion of the percentile interval at SR = 1
(confirm.p_values, the A1.11 method).
"""
import argparse
import builtins
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import v2_c2_analysis as A2  # noqa: E402
import v2_c2_baseline as B2  # noqa: E402
import v2_c2_calls as XC  # noqa: E402
import v2_cal_common as V  # noqa: E402
import v2_measures as MS  # noqa: E402
from v2_c2_common import C2D, C2S, SOURCES as C2SRC, TZ as C2TZ  # noqa: E402

D, C, S = V.D, V.C, V.S
F = 0.01
R1_BOUND, R2_BOUND = 1.0, 0.25
STUDY = C.STUDY
EXP = C.EXP
OUT = os.path.join(C.DERIVED, "confirm-v2")
XS = os.path.join(C.SCR, "confirm-v2")
C1D, C1X = os.path.join(OUT, "C1"), os.path.join(XS, "C1")
CAL = os.path.join(OUT, "calibration")
PREREG = os.path.join(STUDY, "research", "confirmatory-preregistration-v2.md")
FREEZE = os.path.join(OUT, "code-freeze.json")
MANIFEST = os.path.join(OUT, "freeze-manifest-v2.txt")
ACCESS = os.path.join(EXP, "logs", "outcome-access.jsonl")
RAW19 = os.path.join(C.RAW, "nfirs", "nfirs_353_2019.jsonl.gz")
H19 = pd.date_range("2019-01-01 00:00", periods=8928, freq="h")

DEV_SEEDS = {"main": V.SEED + 9600, "placebo_in_time_nonoutage": V.SEED + 9601, "null_exclusion": V.SEED + 9602}
C1_SEEDS = {"main": V.SEED + 19000, "placebo_in_time_nonoutage": V.SEED + 19001, "null_exclusion": V.SEED + 19002,
            "hazard_matched": V.SEED + 19003, "clean_onset": V.SEED + 19004}
C2_SEED = V.SEED + 29500
REHEARSAL_SEED = V.SEED + 19900
LABEL_C1 = ("CONFIRM-v2 C1 (2019 NFIRS), read once under research/confirmatory-preregistration-v2.md "
            "(frozen, time-stamped)")
LABEL_C2 = ("CONFIRM-v2 C2 (city dispatch, sealed set S), read once under research/confirmatory-preregistration-v2.md "
            "(frozen, time-stamped)")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(p):
    return os.path.relpath(p, STUDY)


def W_for(ws, seed):
    return S.boot_weights(ws[ws.role == "O"].event_id.nunique(), seed, V.NB)


def fci(q, d=2):
    lo, hi = q["ci95"]
    f = lambda v: "NA" if v is None or not np.isfinite(v) else f"{v:.{d}f}"  # noqa: E731
    return f"{f(q['est'])} [{f(lo)}, {f(hi)}]"


# ------------------------------------------------------------------------------------------------ the C1 analysis
def c1_analysis(ws, X, Sx, y, mu, nonout, cuts, seeds, flags=None):
    """Primary (SR), materiality (A), rules R1' and R2', secondaries 1-8 and the C1 sensitivities of item 9.
    ws, X, Sx: windows and L excess / expected matrices (k = -24..+72); y, mu['L'] (and 'T', 'G' when given),
    nonout: hourly arrays aligned with ws.ci / ws.t0; cuts: development tertile cut points; flags: C1 window flags
    (None on development)."""
    isO = (ws.role == "O").values
    W = W_for(ws, seeds["main"])
    out = {"floor": F, "resamples": V.NB, "seeds": seeds, "events": int(ws[isO].event_id.nunique()),
           "windows": {"outage": int(isO.sum()), "placebo": int((~isO).sum())}}
    s = MS.sums(ws, X, Sx, MS.ONSET, F)
    r, a = MS.sr_stats(s, W), MS.abs_stats(s, W)
    p_sr = C.p_values(r["boot"], None, None, null=R1_BOUND)[0]
    ev, ei, _ = MS.events(ws)
    k4 = MS.kidx(MS.ONSET)
    n_fl = V.n_floored(V.event_sums(X[:, k4], Sx[:, k4], ei, isO, len(ev)), isO, F)
    out["headline"] = MS.sr_and_abs(ws, X, Sx, W, F)
    out["primary"] = {"SR": {"est": r["est"], "ci95": r["pct"], "ci95_bca": r["bca"], "p_two_sided_SR_eq_1": p_sr,
                             "nonfinite_boot": r["nonfinite_boot"]},
                      "A_per_100k": {"est": a["est"], "ci95": a["pct"], "ci95_bca": a["bca"], "rho_pl": a["rho_pl"],
                                     "nonfinite_boot": a["nonfinite_boot"]},
                      "outage_O": r["totals"][0], "outage_E": r["totals"][1], "placebo_O": r["totals"][2],
                      "placebo_E": r["totals"][3], "customers_out": float(s["N"].sum()),
                      "windows_floored": {"outage": n_fl[0], "placebo": n_fl[1]}}
    lo_sr, lo_a = r["pct"][0], a["pct"][0]
    out["rules"] = {"R1_SR_lower_gt_1": bool(lo_sr is not None and lo_sr > R1_BOUND),
                    "R2_A_lower_ge_0.25": bool(lo_a is not None and lo_a >= R2_BOUND),
                    "interval": "percentile, 2,000 event resamples (calibrated choice)"}

    X0, S0 = MS.window_matrices(ws, y, mu["L"], 0)
    X7, S7 = MS.window_matrices(ws, y, mu["L"], -168)
    nn = S.wmat(nonout.astype(float), ws.ci.values, ws.t0.values - 168, ks=V.K4)
    clean = np.all(nn == 1.0, axis=1)
    usable7 = np.isfinite(X7[:, MS.kidx(MS.ONSET)]).any(1)
    wsc, X7c, S7c = MS.drop_windows(ws, X7, S7, clean)
    out["a_placebo_in_time"] = {
        "shift_hours": -168, "same_path_shift0": MS.sr_and_abs(ws, X0, S0, W, F),
        "all_windows": MS.placebo_in_time(ws, X7, S7, W, F),
        "windows_with_usable_shifted_hours": {"outage": int((isO & usable7).sum()), "placebo": int((~isO & usable7).sum())},
        "shifted_hours_nonoutage_only": {**MS.placebo_in_time(wsc, X7c, S7c, W_for(wsc, seeds["placebo_in_time_nonoutage"]), F),
                                         "outage_windows_kept": int((wsc.role == "O").sum()),
                                         "placebo_windows_kept": int((wsc.role == "P").sum())}}
    out["b_day_night"] = MS.day_night(ws, X, Sx, W, F)
    out["c_dose_response"] = MS.dose_response(ws, X, Sx, W, F, cuts["window_peak_customers_out"])
    out["d_duration"] = MS.duration(ws, X, Sx, W)
    out["e_onset_share"] = MS.onset_share(ws, X, Sx, W, F)
    out["f_per_event_excess"] = MS.per_event_excess(ws, X, Sx, W, F, cuts["event_customers_out_sum_of_window_peaks"])
    out["g_any_rescue_0_5"] = MS.p_any_rescue(ws, X, Sx, W)
    out["h_multiple_of_day"] = MS.multiple_of_day(ws, X, Sx, W, F)

    if flags is not None:
        sens = {}
        for tag, keep in (("null_record_rule_pm24", ~flags["null_flag_pm24"]),
                          ("hazard_matched_placebo", flags["hazard_matched_keep"]),
                          ("clean_onset", ~(isO & flags["clean_onset_violation_ge_1pct"]))):
            wk, Xk, Sk = MS.drop_windows(ws, X, Sx, keep)
            seed = seeds[{"null_record_rule_pm24": "null_exclusion", "hazard_matched_placebo": "hazard_matched",
                          "clean_onset": "clean_onset"}[tag]]
            sens[tag] = {**MS.sr_and_abs(wk, Xk, Sk, W_for(wk, seed), F),
                         "outage_windows": int((wk.role == "O").sum()), "placebo_windows": int((wk.role == "P").sum())}
        for inst in ("T", "G"):
            if inst in mu:
                Xi, Si = MS.window_matrices(ws, y, mu[inst], 0)
                sens[f"instrument_{inst}"] = MS.sr_and_abs(ws, Xi, Si, W, F)
        out["i_sensitivities"] = sens
    return out


# ------------------------------------------------------------------------------------------------ inputs
def dev_inputs():
    import v2_cal_sim as SIM
    ws, X, Sx = D.load_block("DEV")
    y, muL, _, _, _ = SIM.load()
    S.set_block(**C.block_cfg("DEV", V.XV, C.DEV_XS))
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    return ws, X, Sx, y, {"L": muL}, nonout


def c1_windows():
    idx = json.load(open(os.path.join(C1D, "predictions-2019-index.json")))
    fl = [int(f) for f in idx["counties"]]
    assert idx["first_local_hour"] == str(H19[0]) and idx["hours_per_county"] == len(H19)
    w = pd.read_csv(os.path.join(C1D, "windows.csv"))
    fg = pd.read_csv(os.path.join(C1D, "windows-flags.csv"))
    assert (fg.window_id.values == w.window_id.values).all() and (fg.fips.values == w.fips.values).all()
    cix = {f: i for i, f in enumerate(fl)}
    ws = pd.DataFrame({"event_id": w.event_id.values, "fips": w.fips.values,
                       "role": np.where(w.role == "outage", "O", "P"), "ci": w.fips.map(cix).values.astype(int),
                       "t0": w["t0_local_hour_index_from_2019_01_01"].values.astype(int), "hod": w.hod.values,
                       "peak_out": w["peak_customers_out_k0_72"].values.astype(float), "onset_utc": w.onset_utc.values})
    flags = {k: fg[k].values.astype(bool) for k in ("null_flag_pm24", "hazard_matched_keep",
                                                     "clean_onset_violation_ge_1pct")}
    return ws, fl, flags


def c1_mu(fl):
    pr = pd.read_parquet(os.path.join(C1X, "panel_2019", "predictions.parquet"))
    n = len(H19)
    assert len(pr) == n * len(fl)
    mu = {c[2:]: pr[c].values.reshape(len(fl), n).astype(np.float64) for c in ("muL", "muT", "muG")}
    ex = pd.read_parquet(os.path.join(C1X, "panel_2019", "exposure.parquet"), columns=["fips", "hour", "nonout"])
    assert (ex.fips.values.reshape(len(fl), n)[:, 0] == np.array(fl)).all()
    assert pd.Timestamp(ex.hour.iloc[0]) == H19[0]
    return mu, ex.nonout.values.reshape(len(fl), n)


def cuts():
    return json.load(open(os.path.join(CAL, "dev-cutpoints.json")))


def c1_y(fl):
    """2019 AID-filtered type-353 counts per county x local hour: the rows and assignment that built the 2019 T
    instrument (confirm.build_b2_panel with B2_P0 = 2019-01-01, via v2_c1_predict)."""
    return C.b2_y(fl, H19, C.dev_rows_since(H19[0])).astype(np.float64)


# ------------------------------------------------------------------------------------------------ comparison
def leaves(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from leaves(v, f"{p}/{k}")
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            yield from leaves(v, f"{p}[{i}]")
    else:
        yield p, o


def compare(mine, ref, skip=("boot",)):
    a, b = dict(leaves(mine)), dict(leaves(ref))
    diffs, n = [], 0
    for k, v in b.items():
        if any(s in k for s in skip) or not isinstance(v, (int, float)) or isinstance(v, bool):
            continue
        u = a.get(k)
        if not isinstance(u, (int, float)) or isinstance(u, bool):
            diffs.append([k, u, v])
            continue
        n += 1
        if not ((np.isnan(u) and np.isnan(v)) or abs(u - v) <= 1e-9 * max(1.0, abs(v))):
            diffs.append([k, u, v])
    return {"numbers_compared": n, "mismatches": diffs, "pass": not diffs and n > 0}


# ------------------------------------------------------------------------------------------------ steps
def dryrun_c1():
    t = time.time()
    ws, X, Sx, y, mu, nonout = dev_inputs()
    res = c1_analysis(ws, X, Sx, y, mu, nonout, cuts(), DEV_SEEDS)
    ref = json.load(open(os.path.join(CAL, "dev-secondaries.json")))
    checks = {k: compare(res[k], ref[k]) for k in ("headline", "a_placebo_in_time", "b_day_night", "c_dose_response",
                                                  "d_duration", "e_onset_share", "f_per_event_excess",
                                                  "g_any_rescue_0_5", "h_multiple_of_day")}
    d3 = json.load(open(os.path.join(CAL, "d3-reproduction.json")))
    W3 = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), d3["bootstrap"]["seed"], V.NB)
    r0 = MS.sr_stats(MS.sums(ws, X, Sx, MS.ONSET, 0.0), W3, bca=False)
    checks["d3_SR_F0"] = compare({"est": r0["est"], "ci95": r0["pct"]},
                                 d3["comparison"]["ratio_outage_OE_over_placebo_OE"]["d3"])
    ok = all(c["pass"] for c in checks.values())
    out = {"label": "DRY RUN (development 2022-2024; the C1 analysis with the development seeds)", "written_utc": now(),
           "pass": ok, "checks": checks, "secs": round(time.time() - t, 1),
           "primary_dev": res["primary"], "rules_dev": res["rules"]}
    V.dump(out, os.path.join(OUT, "dryrun", "dryrun-c1.json"))
    print(json.dumps({k: (v["pass"], v.get("numbers_compared"), len(v.get("mismatches", [])))
                      for k, v in checks.items()}, indent=1))
    print("DRY RUN", "PASS" if ok else "FAIL", out["secs"], "s")
    if not ok:
        raise SystemExit(1)


class _Refuse:
    def __init__(self, what):
        self.what = what

    def __call__(self, *a, **k):
        raise RuntimeError(f"rehearsal must not read real outcomes ({self.what})")


def rehearsal_c1():
    """Synthetic outcomes only: y ~ Poisson(muL) on every C1 county-hour (NaN muL -> 0), plus an injected surge of
    x = 0.94 per 100,000 customers out in outage windows, hours -2..+1 (x * 1e-5 * peak_out / 4 per hour)."""
    t = time.time()
    C.dev_rows_since, C.b2_y = _Refuse("dev_rows_since"), _Refuse("b2_y")
    real_open, real_rp = builtins.open, pd.read_parquet
    banned = ("rows_353", os.path.join("panel", "panel.parquet"), "nfirs_353_2019")

    def guard_open(p, *a, **k):
        if isinstance(p, (str, os.PathLike)) and any(b in str(p) for b in banned):
            raise RuntimeError(f"rehearsal must not open {p}")
        return real_open(p, *a, **k)

    def guard_rp(p, *a, **k):
        if any(b in str(p) for b in banned):
            raise RuntimeError(f"rehearsal must not read {p}")
        return real_rp(p, *a, **k)

    builtins.open, pd.read_parquet = guard_open, guard_rp
    try:
        ws, fl, flags = c1_windows()
        mu, nonout = c1_mu(fl)
        rng = np.random.default_rng(REHEARSAL_SEED)
        base = rng.poisson(np.nan_to_num(mu["L"])).astype(np.float64)
        res = {}
        for tag, x in (("null", 0.0), ("injected_x0.94", 0.94)):
            y = base.copy()
            if x:
                isO = (ws.role == "O").values
                for ci, t0, pk in zip(ws.ci.values[isO], ws.t0.values[isO], ws.peak_out.values[isO]):
                    for k in MS.ONSET:
                        y[ci, t0 + k] += rng.poisson(x * 1e-5 * pk / 4.0)
            X, Sx = MS.window_matrices(ws, y, mu["L"], 0)
            r = c1_analysis(ws, X, Sx, y, mu, nonout, cuts(), C1_SEEDS, flags)
            res[tag] = {"primary": r["primary"], "rules": r["rules"],
                        "placebo_in_time_SR": r["a_placebo_in_time"]["all_windows"]["SR"],
                        "sensitivities": {k: v["SR"] for k, v in r["i_sensitivities"].items()}}
        ok = (not res["null"]["rules"]["R2_A_lower_ge_0.25"]) and res["injected_x0.94"]["rules"]["R1_SR_lower_gt_1"]
        lo, hi = res["injected_x0.94"]["primary"]["A_per_100k"]["ci95"]
        out = {"label": "REHEARSAL (C1 windows, synthetic outcomes; real 2019 outcome readers disabled)",
               "written_utc": now(), "seed": REHEARSAL_SEED, "results": res,
               "injected_x_within_A_interval": bool(lo <= 0.94 <= hi), "pass": bool(ok), "secs": round(time.time() - t, 1)}
    finally:
        builtins.open, pd.read_parquet = real_open, real_rp
    V.dump(out, os.path.join(OUT, "rehearsal", "rehearsal-c1.json"))
    for k, v in res.items():
        print(k, fci(v["primary"]["SR"]), fci(v["primary"]["A_per_100k"], 3), v["rules"])
    print("REHEARSAL", "PASS" if out["pass"] else "FAIL", "injected x in A interval:", out["injected_x_within_A_interval"])
    if not out["pass"]:
        raise SystemExit(1)


def frozen_files():
    code = ["confirm_v2.py", "run_confirm_v2.sh", "v2_measures.py", "v2_cal_common.py", "v2_cal_sim.py",
            "post_unseal_diag_common.py", "confirm.py", "strengthen.py", "common.py", "ledger.py",
            "v2_c2_common.py", "v2_c2_calls.py", "v2_c2_baseline.py", "v2_c2_analysis.py", "v2_c2_calibrate.py"]
    files = [PREREG, os.path.join(STUDY, "research", "greatness-contract-v2-locked.json")]
    files += [os.path.join(HERE, f) for f in code] + [os.path.join(HERE, "v2_contract.py")]
    files += [os.path.join(C1D, f) for f in ("windows.csv", "windows-flags.csv", "windows-expected.csv",
                                             "predictions-2019-index.json", "eligibility-E19.csv")]
    files += [os.path.join(C1X, "panel_2019", f) for f in ("predictions.parquet", "exposure.parquet")]
    files += [os.path.join(CAL, f) for f in ("c1-calibration.json", "dev-cutpoints.json", "dev-secondaries.json",
                                             "d3-reproduction.json")]
    files += [C.L_MODEL, os.path.join(C.INSTR, "instrument_L_cmean.csv"), C.G_FROZEN, RAW19, C.ROWS353_DEV]
    c2 = os.path.join(OUT, "C2")
    files += [os.path.join(c2, f) for f in ("onsets.csv", "controls.csv", "sealed-intervals.csv", "crosswalk.json",
                                            "dose-shares.json", "cad-sources.json", "c2-calibration.json",
                                            "confirm-expected.csv", "onsets-meta.json", "episodes_5k.csv")]
    shp = os.path.dirname(XC.SEATTLE_PLACE)
    files += [os.path.join(shp, f) for f in sorted(os.listdir(shp))]
    raw_cad = os.path.join(C.RAW, "cad")
    if os.path.isdir(raw_cad):
        for src in sorted(os.listdir(raw_cad)):
            for fn in sorted(os.listdir(os.path.join(raw_cad, src))):
                files.append(os.path.join(raw_cad, src, fn))
    return files


def freeze_v2():
    missing = [rel(f) for f in frozen_files() if not os.path.exists(f)]
    if missing:
        raise SystemExit(f"cannot freeze; missing: {missing}")
    fz = {"label": "CONFIRM-v2 CODE FREEZE", "written_utc": now(),
          "files": {rel(f): sha(f) for f in frozen_files()}}
    V.dump(fz, FREEZE)
    print(len(fz["files"]), "files frozen ->", rel(FREEZE), sha(FREEZE))


def manifest_v2():
    fz = json.load(open(FREEZE))
    lines = [f"{h}  {p}" for p, h in sorted(fz["files"].items())] + [f"{sha(FREEZE)}  {rel(FREEZE)}"]
    with open(MANIFEST, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(rel(MANIFEST), sha(MANIFEST))


def verify_freeze():
    fz = json.load(open(FREEZE))
    bad = [p for p, h in fz["files"].items() if not os.path.exists(os.path.join(STUDY, p))
           or sha(os.path.join(STUDY, p)) != h]
    if bad:
        raise SystemExit(f"freeze mismatch: {bad}")
    return len(fz["files"])


def lock(block):
    p = os.path.join(OUT, block, "unseal.lock")
    if os.path.exists(p):
        raise SystemExit(f"{block} was already unsealed ({rel(p)}); one read only")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump({"block": block, "started_utc": now(), "freeze_sha256": sha(FREEZE)}, open(p, "w"), indent=1)
    return p


def pilot_hash_2019():
    pr = json.load(open(os.path.join(C.DERIVED, "pilot-result.json")))
    for rec in pr["data_provenance"]:
        if "nfirs_353_2019" in json.dumps(rec):
            for k in ("sha256", "sha", "hash"):
                if k in rec:
                    return rec[k]
    raise SystemExit("pilot hash of the 2019 file not found")


def log_access(purpose):
    with open(ACCESS, "a") as f:
        f.write(json.dumps({"layer": 2019, "kind": "local", "source": rel(C.ROWS353_DEV), "purpose": purpose,
                            "t_utc": now()}) + "\n")


def unseal_c1(args):
    if not args.unseal:
        raise SystemExit("unseal_C1 needs --unseal")
    n = verify_freeze()
    ref = pilot_hash_2019()
    got = sha(RAW19)
    if got != ref:
        raise SystemExit(f"2019 file hash {got} differs from the pilot record {ref}")
    lk = lock("C1")
    t = time.time()
    ws, fl, flags = c1_windows()
    mu, nonout = c1_mu(fl)
    log_access("CONFIRM-v2 UNSEAL C1: 2019 AID-filtered type-353 counts per county x local hour for the C1 windows "
               "(read once under the frozen v2 preregistration)")
    y = c1_y(fl)
    X, Sx = MS.window_matrices(ws, y, mu["L"], 0)
    res = c1_analysis(ws, X, Sx, y, mu, nonout, cuts(), C1_SEEDS, flags)
    out = {"label": LABEL_C1, "written_utc": now(), "freeze_files_verified": n, "raw_2019_sha256": got,
           "secs": round(time.time() - t, 1), **res}
    V.dump(out, os.path.join(C1D, "results.json"))
    open(os.path.join(C1D, "results.md"), "w").write(md_c1(out))
    json.dump({**json.load(open(lk)), "completed_utc": now(), "ok": True}, open(lk, "w"), indent=1)
    print(open(os.path.join(C1D, "results.md")).read())


# ------------------------------------------------------------------------------------------------ C2
def c2_cal():
    return json.load(open(os.path.join(C2D, "c2-calibration.json")))


def c2_expected():
    e = pd.read_csv(os.path.join(C2D, "confirm-expected.csv"), parse_dates=["onset_local", "hour_local"])
    if "O" in e.columns or not set(e.role) <= {"C2-confirm", "C2-confirm-control"}:
        raise SystemExit("confirm-expected.csv must hold E only, for C2-confirm units")
    return e


def _strip(st):
    st = dict(st)
    st.pop("_boot", None)
    return st


def c2_analysis(hourly, cal, seed):
    """R3' and secondaries 10 (SR_CAD, whole-county dispatch areas, per city) from per-hour O and E of the
    C2-confirm units; interval type and decisive/supportive status from c2-calibration.json."""
    on, ct = A2.split_units(A2.unit_sums(hourly))
    st = _strip(A2.stats(on, ct, seed))
    iv = cal["rule"]["interval"]
    lo = st["A_CAD_per_100k"]["ci95" if iv == "percentile" else "ci95_bca"][0]
    wc = on[on.dose_share >= 1.0].reset_index(drop=True)
    sec = {"SR_CAD": st["SR_CAD"],
           "whole_county_dispatch_areas": _strip(A2.stats(wc, ct, seed + 1, bca=False)) if len(wc) else None,
           "per_city": {s: _strip(A2.stats(on[on.source == s].reset_index(drop=True), ct, seed + 2 + i, bca=False))
                        for i, s in enumerate(sorted(on.source.unique()))}}
    return {"interval": iv, "status": cal["rule"]["C2_status"], "power_at_0.94": cal["rule"]["R3_power_at_0.94"],
            "primary": st, "rules": {"R3_A_CAD_lower_gt_0": bool(lo is not None and np.isfinite(lo) and lo > 0)},
            "secondaries": sec}


def c2_observed(e, classes=("primary",)):
    """Observed calls at the C2-confirm units' hours, sealed hours included (DST-dropped hours and incomplete
    all-call months stay missing): the one read of S."""
    meta = json.load(open(os.path.join(C2D, "onsets-meta.json")))
    parts = []
    for key in C2SRC:
        ek = e[e.source == key]
        if ek.empty:
            continue
        d = XC.prepared(key, classes)
        a, b = (pd.Timestamp(x) for x in meta["cad_coverage_local"][key])
        hours = pd.date_range(a, b + pd.Timedelta(hours=23), freq="h")
        for f, g in ek.groupby("fips"):
            f = int(f)
            masked = XC.dst_bad_hours(C2TZ[f], hours[0], hours[-1] + pd.Timedelta(hours=1)).union(
                B2.unusable_hours(key, hours[0], hours[-1]))
            cnt = XC.bin_counts(d, f, hours, masked)
            parts.append(g.assign(O=cnt.reindex(pd.DatetimeIndex(g.hour_local)).values))
    return pd.concat(parts, ignore_index=True)


def c2_extras(e, obs, seed):
    """Secondaries 10 needing labels or another class: Montgomery sick-person share of onset-window calls (vs the
    source's non-sealed calls); NYC unoccupied-elevator class A_CAD and SR_CAD (E from its own level x shape)."""
    out = {}
    m = XC.prepared("montgomery")
    sick = m.label.str.contains("SICK PERSON", regex=False)
    mo = obs[(obs.source == "montgomery") & (obs.kind == "outage") & obs.k.isin(A2.ONSET)]
    inwin = np.zeros(len(m), bool)
    for r in mo.itertuples():
        inwin |= ((m.fips == r.fips) & (m.hour == r.hour_local)).values
    seal = XC.load_seal()
    outside = ~m.hour.isin(XC.sealed_hours(seal, 24031)).values
    out["montgomery_sick_person_share"] = {
        "onset_window_calls": int(inwin.sum()), "onset_window_sick": int((inwin & sick.values).sum()),
        "non_sealed_calls": int(outside.sum()), "non_sealed_sick": int((outside & sick.values).sum())}
    ny = e[e.source == "nyc"].copy()
    src = B2.Source("nyc", classes=("unoccupied",))
    E = {oid: src.expected(int(g.fips.iloc[0]), g.onset_local.iloc[0])[0] for oid, g in ny.groupby("onset_id")}
    ny["E"] = [E[oid][int(k) + 24] for oid, k in zip(ny.onset_id, ny.k)]
    ny = c2_observed(ny.drop(columns=["O"], errors="ignore"), classes=("unoccupied",))
    on, ct = A2.split_units(A2.unit_sums(ny))
    out["nyc_unoccupied_class"] = _strip(A2.stats(on, ct, seed, bca=False)) if len(on) and len(ct) else None
    return out


def dev_path_check(cal):
    """The unseal readers (c2_observed, c2_extras) on the C2-dev units, with every call inside S removed before
    counting: observed counts must equal dev_hourly.parquet's at every hour outside S."""
    real = XC.prepared
    seal = XC.load_seal()
    XC.prepared = lambda key, classes=("primary",): XC.drop_sealed(real(key, classes), seal)
    try:
        h = pd.read_parquet(os.path.join(C2S, "dev_hourly.parquet"))
        e = h.drop(columns=["O", "in_S"])
        obs = c2_observed(e)
        obs = obs.merge(h[["onset_id", "k", "in_S"]], on=["onset_id", "k"])
        obs.loc[obs.in_S.values, "O"] = np.nan
        obs = obs.drop(columns="in_S")
        m = h.merge(obs[["onset_id", "k", "O"]], on=["onset_id", "k"], suffixes=("_dev", "_unseal"))
        keep = ~m.in_S.values
        a, b = m.O_dev.values[keep], m.O_unseal.values[keep]
        same = bool(len(m) == len(h) and np.array_equal(np.isnan(a), np.isnan(b))
                    and np.array_equal(a[~np.isnan(a)], b[~np.isnan(b)]))
        ext = c2_extras(e, obs, C2_SEED + 50)
        res = c2_analysis(obs, cal, C2_SEED)
        ref = cal["development"]["estimate"]["A_CAD_per_100k"]["est"]
    finally:
        XC.prepared = real
    return {"hours_compared": int(keep.sum()), "observed_equal_outside_S": same,
            "A_CAD_dev_via_unseal_path": res["primary"]["A_CAD_per_100k"]["est"], "A_CAD_dev_calibration": ref,
            "A_CAD_equal": bool(abs(res["primary"]["A_CAD_per_100k"]["est"] - ref) <= 1e-9 * max(1, abs(ref))),
            "extras_ran": sorted(ext), "montgomery_sick_person_share_dev": ext["montgomery_sick_person_share"]}


def rehearsal_c2():
    """(1) dev_path_check; (2) synthetic outcomes on the C2-confirm units: O ~ Poisson(E) (null) and with
    Poisson(x 1e-5 D / 4) added per onset hour at x = the development A_CAD estimate, with the CAD readers replaced by
    functions that raise."""
    t = time.time()
    e, cal = c2_expected(), c2_cal()
    dpc = dev_path_check(cal)
    print("dev path check", json.dumps(dpc, default=str))
    XC.prepared, XC.calls = _Refuse("prepared"), _Refuse("calls")
    xdev = cal["development"]["estimate"]["A_CAD_per_100k"]["est"]
    dz = A2.doses()
    rng = np.random.default_rng(REHEARSAL_SEED + 1)
    res = {}
    for tag, x in (("null", 0.0), (f"injected_x{xdev:.2f}", xdev)):
        E = e.E.values
        O = np.where(np.isfinite(E), rng.poisson(np.nan_to_num(E)), np.nan).astype(float)
        if x:
            lam = x * 1e-5 * e.onset_id.map(dz.D).fillna(0).values / 4.0
            add = (e.kind.values == "outage") & e.k.isin(A2.ONSET).values & np.isfinite(O)
            O[add] += rng.poisson(lam[add])
        r = c2_analysis(e.assign(O=O), cal, C2_SEED)
        res[tag] = {"primary": {k: r["primary"][k] for k in ("A_CAD_per_100k", "SR_CAD", "outage_onsets", "controls",
                                                             "sum_D", "rho_groups")},
                    "rules": r["rules"], "per_city_A": {s: v["A_CAD_per_100k"]["est"]
                                                        for s, v in r["secondaries"]["per_city"].items()}}
    ok = (res[f"injected_x{xdev:.2f}"]["rules"]["R3_A_CAD_lower_gt_0"] and dpc["observed_equal_outside_S"]
          and dpc["A_CAD_equal"])
    out = {"label": "REHEARSAL C2 (dev-path check with sealed calls removed; C2-confirm units with synthetic "
                    "outcomes, CAD readers disabled)", "written_utc": now(),
           "seed": REHEARSAL_SEED + 1, "dev_path_check": dpc, "results": res, "pass": bool(ok),
           "secs": round(time.time() - t, 1)}
    V.dump(out, os.path.join(OUT, "rehearsal", "rehearsal-c2.json"))
    for k, v in res.items():
        print(k, fci(v["primary"]["A_CAD_per_100k"], 3), fci(v["primary"]["SR_CAD"]), v["rules"])
    print("REHEARSAL C2", "PASS" if ok else "FAIL")
    if not ok:
        raise SystemExit(1)


def unseal_c2(args):
    if not args.unseal:
        raise SystemExit("unseal_C2 needs --unseal")
    n = verify_freeze()
    lk = lock("C2")
    t = time.time()
    e, cal = c2_expected(), c2_cal()
    with open(ACCESS, "a") as f:
        f.write(json.dumps({"layer": "CAD", "kind": "local", "source": "experiments/raw/cad/*/elev_rows_20260930.csv.gz",
                            "purpose": "CONFIRM-v2 UNSEAL C2: elevator calls in the sealed set S (C2-confirm onsets and "
                                       "controls, hours -24..+72), read once under the frozen v2 preregistration",
                            "t_utc": now()}) + "\n")
    obs = c2_observed(e)
    obs.to_csv(os.path.join(C2D, "confirm-hourly.csv"), index=False)
    res = c2_analysis(obs, cal, C2_SEED)
    res["secondaries"].update(c2_extras(e, obs, C2_SEED + 50))
    out = {"label": LABEL_C2, "written_utc": now(), "freeze_files_verified": n, "secs": round(time.time() - t, 1),
           "seed": C2_SEED, **res}
    V.dump(out, os.path.join(C2D, "results.json"))
    open(os.path.join(C2D, "results.md"), "w").write(md_c2(out))
    json.dump({**json.load(open(lk)), "completed_utc": now(), "ok": True}, open(lk, "w"), indent=1)
    print(open(os.path.join(C2D, "results.md")).read())


def md_c2(o):
    p, s = o["primary"], o["secondaries"]
    L = ["# C2 (city dispatch) results: dose-scaled onset excess", "",
         f"*{o['label']}.* Written {o['written_utc']}; {o['freeze_files_verified']} frozen files verified. C2 status: "
         f"{o['status']} (power at x = 0.94: {o['power_at_0.94']:.3f}); interval {o['interval']}.", "",
         f"{p['outage_onsets']} outage onsets ({p['outage_clusters']} clusters), {p['controls']} controls, attributed "
         f"customers out {p['sum_D']:,.0f}. Outage O/E {p['outage_O']:.0f}/{p['outage_E']:.2f}; control O/E "
         f"{p['control_O']:.0f}/{p['control_E']:.2f}.", "",
         f"- A_CAD: {fci(p['A_CAD_per_100k'], 3)} per 100,000 attributed customers out (BCa "
         f"{p['A_CAD_per_100k'].get('ci95_bca')}).",
         f"- SR_CAD: {fci(p['SR_CAD'])}.",
         f"- R3′ (A_CAD lower bound > 0): **{'PASS' if o['rules']['R3_A_CAD_lower_gt_0'] else 'FAIL'}**.", "",
         "## Secondaries (descriptive)", ""]
    if s.get("whole_county_dispatch_areas"):
        L.append(f"- Whole-county dispatch areas: A_CAD {fci(s['whole_county_dispatch_areas']['A_CAD_per_100k'], 3)}.")
    for c, v in s["per_city"].items():
        L.append(f"- {c}: {v['outage_onsets']} onsets; A_CAD {fci(v['A_CAD_per_100k'], 3)}; SR_CAD {fci(v['SR_CAD'])}.")
    if "montgomery_sick_person_share" in s:
        L.append(f"- Montgomery sick-person share: {json.dumps(s['montgomery_sick_person_share'])}.")
    if s.get("nyc_unoccupied_class"):
        v = s["nyc_unoccupied_class"]
        L.append(f"- NYC unoccupied class: A_CAD {fci(v['A_CAD_per_100k'], 3)}; SR_CAD {fci(v['SR_CAD'])}.")
    return "\n".join(L) + "\n"


def verdict_v2():
    c1 = json.load(open(os.path.join(C1D, "results.json")))
    c2 = json.load(open(os.path.join(C2D, "results.json")))
    r1, r2 = c1["rules"]["R1_SR_lower_gt_1"], c1["rules"]["R2_A_lower_ge_0.25"]
    r3 = c2["rules"]["R3_A_CAD_lower_gt_0"]
    if not r1:
        lab = "NOT CONFIRMED"
    elif not r2:
        lab = "SURGE PRESENT, BELOW MATERIALITY"
    elif r3:
        lab = "CONFIRMED"
    else:
        lab = "CONFIRMED IN NFIRS, DISPATCH NOT REPLICATED"
        if c2["status"] == "supportive":
            lab += " (C2 supportive, not decisive: its power at x = 0.94 was below 0.80)"
    out = {"label": "CONFIRM-v2 VERDICT", "written_utc": now(), "verdict": lab,
           "rules": {"R1": r1, "R2": r2, "R3": r3}, "C2_status": c2["status"],
           "C1": {"SR": c1["primary"]["SR"], "A_per_100k": c1["primary"]["A_per_100k"]},
           "C2": {"A_CAD_per_100k": c2["primary"]["A_CAD_per_100k"], "SR_CAD": c2["primary"]["SR_CAD"]},
           "sources": {"C1": rel(os.path.join(C1D, "results.json")), "C2": rel(os.path.join(C2D, "results.json"))}}
    V.dump(out, os.path.join(OUT, "verdict-v2.json"))
    print(json.dumps(out, indent=1, default=str))


def md_c1(o):
    p, r = o["primary"], o["rules"]
    L = [f"# C1 (2019 NFIRS) results: onset surge", "", f"*{o['label']}.* Written {o['written_utc']}; "
         f"{o['freeze_files_verified']} frozen files verified.", "",
         f"Events {o['events']}; outage windows {o['windows']['outage']}; placebo windows {o['windows']['placebo']}.", "",
         f"- SR (hours −2 to +1, F = {o['floor']}): {fci(p['SR'])}; P = {p['SR']['p_two_sided_SR_eq_1']:.4g} "
         f"(test inversion at SR = 1). Outage O/E {p['outage_O']:.0f}/{p['outage_E']:.2f}; placebo O/E "
         f"{p['placebo_O']:.0f}/{p['placebo_E']:.2f}.",
         f"- A: {fci(p['A_per_100k'], 3)} excess rescues per 100,000 customers out (ρ_pl {p['A_per_100k']['rho_pl']:.3f}).",
         f"- R1′ (SR lower bound > 1): **{'PASS' if r['R1_SR_lower_gt_1'] else 'FAIL'}**; "
         f"R2′ (A lower bound ≥ 0.25): **{'PASS' if r['R2_A_lower_ge_0.25'] else 'FAIL'}**.", "",
         "## Secondaries (descriptive)", "",
         f"- (1) Placebo in time: SR {fci(o['a_placebo_in_time']['all_windows']['SR'])}; shifted hours non-outage only "
         f"{fci(o['a_placebo_in_time']['shifted_hours_nonoutage_only']['SR'])}.",
         f"- (2) Day ÷ night SR: {fci(o['b_day_night']['SR_day_over_night'])}.",
         "- (3) Dose tertiles SR: " + ", ".join(f"{k} {fci(v['SR'])}" for k, v in o["c_dose_response"].items()
                                                if k.startswith("T")) + ".",
         f"- (4) Duration: first hour ≥ 0 at the placebo level {o['d_duration']['first_hour_ge0_outage_ci_contains_placebo']}.",
         f"- (5) Share of the −6..+72 excess in −2..+1: {fci(o['e_onset_share']['share'], 3)}.",
         f"- (6) Per-event excess median {fci(o['f_per_event_excess']['all']['median'])}; share ≥ 1 "
         f"{fci(o['f_per_event_excess']['all']['share_ge_1'])}.",
         f"- (7) P(≥ 1 rescue, hours 0..+5 | ≥ 100,000 out): {fci(o['g_any_rescue_0_5']['observed_share_ge1'])} vs "
         f"{fci(o['g_any_rescue_0_5']['expected_under_E'])} expected.",
         f"- (8) Onset-window rescues ÷ expected 24 h: {fci(o['h_multiple_of_day']['observed_over_expected_day'])}.", "",
         "## Sensitivities (item 9)", ""]
    for k, v in o.get("i_sensitivities", {}).items():
        L.append(f"- {k}: SR {fci(v['SR'])}; A {fci(v['A_per_100k'], 3)}.")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step")
    ap.add_argument("--unseal", action="store_true")
    a = ap.parse_args()
    steps = {"dryrun_c1": dryrun_c1, "rehearsal_c1": rehearsal_c1, "rehearsal_c2": rehearsal_c2,
             "freeze_v2": freeze_v2, "manifest_v2": manifest_v2, "unseal_C1": lambda: unseal_c1(a),
             "unseal_C2": lambda: unseal_c2(a), "verdict_v2": verdict_v2}
    if a.step not in steps:
        raise SystemExit(f"unknown or not yet implemented step {a.step}")
    steps[a.step]()

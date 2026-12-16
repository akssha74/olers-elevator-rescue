"""V2 C2 CALIBRATION (C2-dev units and non-sealed hours only; no hour of S is counted): development check, no-effect
null and power of R3' (A_CAD lower 95% bound > 0) for the DRAFT research/confirmatory-preregistration-v2.md.

  dev        development values: A_CAD and SR_CAD for C2-dev outage onsets against C2-dev controls (level x shape
             baseline, v2_c2_analysis.stats, seed SEED + 29000); baseline bias on C2-dev controls (sum O / sum E over
             hours -24..+72 and by hour block; level x shape and the earlier cell mean); hourly O/E of C2-dev onsets.
  positions  every C2-confirm onset and control moved by whole weeks (m = +/-1..+/-52): admissible if its hours
             -24..+72 hold no hour of S and no hour within +/- 72 h of a >= 5,000 onset, its four onset hours have
             counts and its E is finite; O and E over hours -2..+1 at each admissible shift (non-sealed hours only).
  null       1,000 replicates: every unit (onsets keep their source, dose D and cluster) at one random admissible shift;
             A_CAD with 2,000 stratified resamples; false-positive rate of R3' and coverage of A = 0, percentile and BCa.
  power      the same replicates with an injected surge: Poisson(x * 1e-5 * D) extra calls per onset over hours
             -2..+1, x in {0.47, 0.94, 1.43} (preregistered; x = 0.94 sets the decisive/supportive status) and, as
             descriptive only, {2.86, 4.7, 9.4} and the development A_CAD lower bound and estimate.

usage: v2_c2_calibrate.py dev|positions|null|power|write  -> derived/confirm-v2/C2/c2-calibration.{json,md}
"""
import json
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_c2_analysis as A  # noqa: E402
import v2_c2_baseline as B  # noqa: E402
import v2_cal_common as V  # noqa: E402
from v2_c2_common import C2D, C2S, SOURCES, log  # noqa: E402

SEED = V.SEED
SEED_DEV, SEED_SHIFT, SEED_BOOT, SEED_INJ = SEED + 29000, SEED + 29100, SEED + 29200, SEED + 29300
REPS = 1000
WEEKS = [m for m in range(-52, 53) if m != 0]
X_PREREG = (0.47, 0.94, 1.43)
X_DESC = (2.86, 4.7, 9.4)
POS = os.path.join(C2S, "calibration-positions.pkl")
PARTS = os.path.join(C2S, "calibration")
OUTJ = os.path.join(C2D, "c2-calibration.json")
LABEL = ("V2 C2 CALIBRATION (C2-dev units and non-sealed hours only; no hour of S counted); fixes the C2 interval type "
         "and the decisive/supportive status of R3' before freezing")


# ------------------------------------------------------------------------------------------------ dev
def dev():
    h = pd.read_parquet(os.path.join(C2S, "dev_hourly.parquet"))
    assert set(h.role) <= set(B.DEV_ROLES)
    on, ct = A.split_units(A.unit_sums(h))
    res = A.stats(on, ct, SEED_DEV)
    res.pop("_boot")
    c = h[h.kind == "control"]
    ok = np.isfinite(c.O) & np.isfinite(c.E)
    okc = np.isfinite(c.O) & np.isfinite(c.E_cell)
    blocks = {"-24..-3": (-24, -3), "-2..+1": (-2, 1), "+2..+24": (2, 24), "+25..+72": (25, 72)}
    bias = {"all_-24_+72": {"level_x_shape": float(c.O[ok].sum() / c.E[ok].sum()),
                            "cell_mean": float(c.O[okc].sum() / c.E_cell[okc].sum()),
                            "O": float(c.O[ok].sum()), "E": float(c.E[ok].sum())}}
    for lab, (a, b) in blocks.items():
        m = ok & c.k.between(a, b)
        mc = okc & c.k.between(a, b)
        bias[lab] = {"level_x_shape": float(c.O[m].sum() / c.E[m].sum()),
                     "cell_mean": float(c.O[mc].sum() / c.E_cell[mc].sum()), "O": float(c.O[m].sum()),
                     "E": float(c.E[m].sum())}
    o = h[h.kind == "outage"]
    ok = np.isfinite(o.O) & np.isfinite(o.E)
    prof = o[ok].groupby("k")[["O", "E"]].sum()
    per_src = {}
    for s in sorted(on.source.unique()):
        oo = on[on.source == s]
        per_src[s] = {"onsets": int(len(oo)), "O": float(oo.O4.sum()), "E": float(oo.E4.sum()),
                      "D": float(oo.D.sum()), "controls": int((ct.source == s).sum()),
                      "control_O": float(ct[ct.source == s].O4.sum()), "control_E": float(ct[ct.source == s].E4.sum())}
    u = A.unit_sums(h)
    out = {"label": "DEVELOPMENT (C2-dev onsets and controls; " + LABEL + ")", "written_utc": V.now(), "estimate": res,
           "baseline_bias_dev_controls": bias, "per_source": per_src,
           "units_dropped_no_usable_onset_hour": {"outage": int(((u.kind == "outage") & (u.n4 == 0)).sum()),
                                                  "control": int(((u.kind == "control") & (u.n4 == 0)).sum())},
           "hourly_O_over_E_dev_onsets": {int(k): [float(r.O), float(r.E)] for k, r in prof.iterrows()}}
    V.dump(out, os.path.join(PARTS, "dev.json"))
    a = res["A_CAD_per_100k"]
    log("dev A_CAD", round(a["est"], 3), a["ci95"], "SR_CAD", round(res["SR_CAD"]["est"], 3), res["SR_CAD"]["ci95"])
    log("dev control bias", json.dumps(bias))


# ------------------------------------------------------------------------------------------------ positions
def confirm_units():
    e = pd.read_csv(os.path.join(C2D, "confirm-expected.csv"), parse_dates=["onset_local"])
    assert set(e.role) <= set(B.CONFIRM_ROLES) and "O" not in e.columns
    u = e.groupby(["onset_id", "kind", "role", "source", "fips", "onset_local"], as_index=False).size()
    return u


def positions():
    t0 = time.time()
    u = confirm_units()
    ks = np.array(A.ONSET)
    rec = []
    for key in SOURCES:
        uk = u[u.source == key]
        if uk.empty:
            continue
        src = B.Source(key)
        for f, g in uk.groupby("fips"):
            f = int(f)
            cnt = src.cnt[f]
            h0 = cnt.index[0]
            bad = np.isin(cnt.index.values, pd.DatetimeIndex(src.excl[f]).values)
            val = cnt.values
            for r in g.itertuples():
                for m in WEEKS:
                    o = pd.Timestamp(r.onset_local) + pd.Timedelta(days=7 * m)
                    p = int((o - h0) / pd.Timedelta(hours=1))
                    if p - 24 < 0 or p + 73 > len(val) or bad[p - 24:p + 73].any():
                        continue
                    ob = val[p + ks]
                    if not np.isfinite(ob).all():
                        continue
                    e, n, _ = src.expected(f, o, ks)
                    if not np.isfinite(e).all():
                        continue
                    rec.append((r.onset_id, m, float(ob.sum()), float(e.sum())))
        log(key, "units", len(uk), "positions so far", len(rec))
    pos = pd.DataFrame(rec, columns=["onset_id", "shift_weeks", "O4", "E4"])
    cnt = pos.groupby("onset_id").size().reindex(u.onset_id, fill_value=0)
    os.makedirs(C2S, exist_ok=True)
    pickle.dump({"units": u, "positions": pos}, open(POS, "wb"))
    log("positions", len(pos), "units with none", int((cnt == 0).sum()), "min", int(cnt.min()), "median",
        float(cnt.median()), round(time.time() - t0, 1), "s")


# ------------------------------------------------------------------------------------------------ null and power
def replicate_tables():
    d = pickle.load(open(POS, "rb"))
    u, pos = d["units"], d["positions"]
    has = set(pos.onset_id)
    u = u[u.onset_id.isin(has)].reset_index(drop=True)
    g = {k: v[["O4", "E4"]].values for k, v in pos.groupby("onset_id")}
    rng = np.random.default_rng(SEED_SHIFT)
    O = np.zeros((REPS, len(u)))
    E = np.zeros((REPS, len(u)))
    for j, oid in enumerate(u.onset_id):
        a = g[oid]
        pick = rng.integers(0, len(a), REPS)
        O[:, j], E[:, j] = a[pick, 0], a[pick, 1]
    return u, O, E


def run_reps(xs):
    u, O, E = replicate_tables()
    isO = (u.kind == "outage").values
    on0 = u[isO].join(A.doses(), on="onset_id").reset_index(drop=True)
    ct0 = u[~isO].reset_index(drop=True)
    rng = np.random.default_rng(SEED_INJ)
    inj = {x: rng.poisson(x * 1e-5 * on0.D.values[None, :], size=(REPS, len(on0))) for x in xs if x > 0}
    res = {x: [] for x in xs}
    t0 = time.time()
    for r in range(REPS):
        ct = ct0.assign(O4=O[r, ~isO], E4=E[r, ~isO])
        for x in xs:
            on = on0.assign(O4=O[r, isO] + (inj[x][r] if x > 0 else 0), E4=E[r, isO])
            s = A.stats(on, ct, SEED_BOOT + r)
            a = s["A_CAD_per_100k"]
            res[x].append([a["est"], *a["ci95"], *a["ci95_bca"], s["SR_CAD"]["est"], s["outage_E"], s["control_E"]])
        if r % 100 == 99:
            log("rep", r + 1, round(time.time() - t0, 1), "s")
    cols = ["A", "lo", "hi", "lo_bca", "hi_bca", "SR", "outage_E", "control_E"]
    return {x: pd.DataFrame(v, columns=cols) for x, v in res.items()}, len(on0), len(ct0), float(on0.D.sum())


def summarise(df, x):
    return {"x": x, "reps": int(len(df)), "R3_pass_percentile": float((df.lo > 0).mean()),
            "R3_pass_bca": float((df.lo_bca > 0).mean()),
            "coverage_of_x_percentile": float(((df.lo <= x) & (x <= df.hi)).mean()),
            "coverage_of_x_bca": float(((df.lo_bca <= x) & (x <= df.hi_bca)).mean()),
            "A_mean": float(df.A.mean()), "A_median": float(df.A.median()), "A_sd": float(df.A.std()),
            "median_interval_width": float((df.hi - df.lo).median()),
            "outage_E_median": float(df.outage_E.median()), "control_E_median": float(df.control_E.median())}


def null():
    t0 = time.time()
    res, n_on, n_ct, sd = run_reps((0.0,))
    res[0.0].to_csv(os.path.join(PARTS, "null.csv"), index=False)
    out = {"null": summarise(res[0.0], 0.0), "outage_units": n_on, "control_units": n_ct, "sum_D": sd,
           "secs": round(time.time() - t0, 1)}
    V.dump(out, os.path.join(PARTS, "null.json"))
    log("null", json.dumps(out["null"]))


def power():
    t0 = time.time()
    a = json.load(open(os.path.join(PARTS, "dev.json")))["estimate"]["A_CAD_per_100k"]
    xs = X_PREREG + X_DESC + (round(a["ci95"][0], 2), round(a["est"], 2))
    res, n_on, n_ct, sd = run_reps(xs)
    out = {"power": [summarise(res[x], x) for x in xs], "outage_units": n_on, "control_units": n_ct, "sum_D": sd,
           "secs": round(time.time() - t0, 1)}
    V.dump(out, os.path.join(PARTS, "power.json"))
    for p in out["power"]:
        log("power x", p["x"], "R3 pct", p["R3_pass_percentile"], "bca", p["R3_pass_bca"], "A mean", round(p["A_mean"], 3))


# ------------------------------------------------------------------------------------------------ write
def write():
    dv = json.load(open(os.path.join(PARTS, "dev.json")))
    nu = json.load(open(os.path.join(PARTS, "null.json")))
    pw = json.load(open(os.path.join(PARTS, "power.json")))
    d = pickle.load(open(POS, "rb"))
    cnt = d["positions"].groupby("onset_id").size().reindex(d["units"].onset_id, fill_value=0)
    fpr_p, fpr_b = nu["null"]["R3_pass_percentile"], nu["null"]["R3_pass_bca"]
    interval = "percentile" if fpr_p <= V.FPR_MAX or fpr_b > V.FPR_MAX else "bca"
    p094 = next(p for p in pw["power"] if p["x"] == 0.94)
    pw094 = p094["R3_pass_percentile" if interval == "percentile" else "R3_pass_bca"]
    out = {"label": LABEL, "written_utc": V.now(), "method": " ".join(__doc__.split("usage:")[0].split()),
           "seeds": {"dev": SEED_DEV, "shift": SEED_SHIFT, "bootstrap": f"{SEED_BOOT} + replicate",
                     "injection": SEED_INJ},
           "development": dv,
           "positions": {"units": int(len(cnt)), "units_without_admissible_shift": int((cnt == 0).sum()),
                         "admissible_shifts_min": int(cnt.min()), "admissible_shifts_median": float(cnt.median())},
           "null": nu, "power": pw,
           "rule": {"interval": interval, "fpr_max": V.FPR_MAX, "R3_power_at_0.94": pw094,
                    "C2_status": "decisive" if pw094 >= 0.80 else "supportive"}}
    V.dump(out, OUTJ)
    log("written", OUTJ, json.dumps(out["rule"]))


if __name__ == "__main__":
    {"dev": dev, "positions": positions, "null": null, "power": power, "write": write}[sys.argv[1]]()

"""Post hoc calibration audit and empirical-null sensitivity (plan: PLAN.md, written before this script ran).

Reads the saved null and injected-effect replicate records of the frozen study (read-only; no frozen code is
imported) and writes, next to this script: results.json, audit_null_calibration.csv, power_injected.csv,
calibrated_rules.csv, heldout_checks.csv, test1_audit.csv and inputs.json.

Nothing here changes an original rule, interval or decision. Calibrated quantities are sensitivity analyses of
the placebo-shift null only; they are never narrower than the original interval.

usage (from the study root):
    ../../.venv/bin/python -B paper-icccit/revision/inference-check/run.py [--study-root PATH]
"""
import argparse
import csv
import hashlib
import json
import math
import platform
import sys
import time
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
SEED = 20261215
ALPHA = 0.025                      # one-sided tail level (two-sided nominal 95%)
Z95 = 1.959964
B_BOOT = 5000                      # bootstrap resamples of the null replicates
N_SPLITS = 200                     # random 50/50 splits
FLOOR = 0.01                       # C1 primary expected-count floor
XS = (0.47, 0.94, 1.43)            # C1 injected excess per 100,000 customers out
ARMS = ("validation_hours", "main")
N_SMALL, N_ORIG = (19, 26), (27, 30, 33, 36, 46)
CAL = "experiments/derived/confirm-v2/calibration/"
FIELDS = ("est", "pct_lo", "pct_hi", "bca_lo", "bca_hi")
TOL = 1e-9
SCHEMA_VERSION = 1
QUALIFIERS = [
    "Post hoc sensitivity analysis written after every outcome was known; separate from, and not a replacement for, the frozen "
    "decision rules and decisions.",
    "Calibrated only against the placebo-shift null (C1: 26 of 147 development-year events moved by whole days; C2: the same 42 outage "
    "and 73 control units moved by whole weeks); not against the real 2019, 2025 or other-region data.",
    "Does not account for the four-hour onset window (hours -2 to +1) having been chosen after inspecting Test 1, nor for any other "
    "data-dependent analytic choice; the placebo null uses the same window.",
    "Held-out, cross-arm, cross-size and effect-size checks reuse one simulation pool: simulation held-out coverage is not independent "
    "data validation and is not transport to other years or regions.",
    "Does not repair observational bias, confounding, selection, reporting gaps or the unverifiable first-access chronology.",
    "No general corrected-95%-coverage claim: calibrated intervals are sensitivity intervals, never narrower than the original ones.",
    "Test 1 intervals were not recalibrated: per-replicate interval limits were not saved.",
    "Power statements interpolate only inside the tested effect sizes and are not a sample-size determination for any future study.",
]


# ------------------------------------------------------------------------------------------ input registry
class Inputs:
    """Opens inputs read-only and fingerprints each file once (study-relative paths only)."""

    def __init__(self, root):
        self.root, self.entries = Path(root), {}

    def _note(self, rel, role):
        p = self.root / rel
        if rel not in self.entries:
            h = hashlib.sha256()
            with p.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            self.entries[rel] = {"path": rel, "bytes": p.stat().st_size, "sha256": h.hexdigest(), "role": role}
        return p

    def json(self, rel, role):
        with self._note(rel, role).open() as f:
            return json.load(f)

    def npz(self, rel, role):
        with np.load(self._note(rel, role), allow_pickle=False) as z:
            return {k: z[k] for k in z.files}

    def npy(self, rel, role):
        return np.load(self._note(rel, role), allow_pickle=False)

    def csv_table(self, rel, role):
        return np.genfromtxt(self._note(rel, role), delimiter=",", names=True)


# ------------------------------------------------------------------------------------------ small statistics
def cp_interval(k, n, conf=0.95):
    if n == 0:
        return [float("nan")] * 2
    a = 1 - conf
    lo = 0.0 if k == 0 else float(stats.beta.ppf(a / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(stats.beta.ppf(1 - a / 2, k + 1, n - k))
    return [lo, hi]


def rate_dict(mask):
    mask = np.asarray(mask, bool)
    n, k = int(mask.size), int(mask.sum())
    p = k / n if n else float("nan")
    return {"rate": p, "count": k, "n": n, "ci95": cp_interval(k, n),
            "mc_se": math.sqrt(p * (1 - p) / n) if n else float("nan")}


def tail_j(r):
    return max(int(math.floor(ALPHA * r + 1e-9)), 1)


def upper_os(v):
    """(R - j + 1)-th smallest: at most j - 1 of R values lie above it (24 of 1,000)."""
    v = np.sort(np.asarray(v, float))
    return float(v[len(v) - tail_j(len(v))]) if len(v) else float("nan")


def lower_os(v):
    """j-th smallest: at most j - 1 of R values lie below it."""
    v = np.sort(np.asarray(v, float))
    return float(v[tail_j(len(v)) - 1]) if len(v) else float("nan")


def upper_os_fast(v):
    r = len(v)
    idx = r - tail_j(r)
    return float(np.partition(v, idx)[idx])


def lower_os_fast(v):
    idx = tail_j(len(v)) - 1
    return float(np.partition(v, idx)[idx])


def pcts(v, qs=(2.5, 50, 97.5)):
    return {f"p{q:g}": float(np.percentile(v, q)) for q in qs}


# ------------------------------------------------------------------------------------------ interval handling
def finite_iv(est, lo, hi):
    return np.isfinite(lo) & np.isfinite(hi)


def eval_interval(lo, hi, truth):
    """Coverage and tail misses of intervals (non-finite intervals count as not covering, as in the originals)."""
    fin = np.isfinite(lo) & np.isfinite(hi)
    lo_, hi_ = np.where(fin, lo, np.nan), np.where(fin, hi, np.nan)
    lower = fin & (lo_ > truth)
    upper = fin & (hi_ < truth)
    cover = fin & (lo_ <= truth) & (hi_ >= truth)
    return cover, lower, upper, fin


def arm_pivots(est, lo, hi, th0):
    """z_lo, z_hi: the multiplier above which the null replicate stops being a lower / upper tail miss."""
    est, lo, hi = (np.asarray(v, float) for v in (est, lo, hi))
    ok = np.isfinite(est) & np.isfinite(lo) & np.isfinite(hi)
    a, b = est - lo, hi - est
    zl, zh = np.full(est.shape, -np.inf), np.full(est.shape, -np.inf)
    with np.errstate(divide="ignore", invalid="ignore"):
        m = ok & (est > th0) & (a > 0)
        zl[m] = (est[m] - th0) / a[m]
        zl[ok & (est > th0) & (a <= 0)] = np.inf
        m = ok & (est < th0) & (b > 0)
        zh[m] = (th0 - est[m]) / b[m]
        zh[ok & (est < th0) & (b <= 0)] = np.inf
    return zl, zh


def pivot_t(est, lo, hi, th0):
    est, lo, hi = (np.asarray(v, float) for v in (est, lo, hi))
    s = (hi - lo) / (2 * Z95)
    ok = np.isfinite(est) & np.isfinite(lo) & np.isfinite(hi) & (s > 0)
    t = np.full(est.shape, np.nan)
    t[ok] = (est[ok] - th0) / s[ok]
    return t


def fit_arm(est, lo, hi, th0):
    zl, zh = arm_pivots(est, lo, hi, th0)
    return {"k_lo_raw": upper_os(zl), "k_hi_raw": upper_os(zh)}


def fit_pivot(est, lo, hi, th0):
    t = pivot_t(est, lo, hi, th0)
    v = t[np.isfinite(t)]
    return {"c_hi_raw": upper_os(v), "c_lo_raw": lower_os(v), "excluded": int(len(t) - len(v))}


def apply_arm(est, lo, hi, p):
    """Calibrated limits [min(L, e - k_lo a+), max(U, e + k_hi b+)]; a zero-length arm stays zero for any k (k x 0 = 0)."""
    k_lo, k_hi = max(1.0, p["k_lo_raw"]), max(1.0, p["k_hi_raw"])
    est, lo, hi = (np.asarray(v, float) for v in (est, lo, hi))
    a, b = np.maximum(est - lo, 0), np.maximum(hi - est, 0)
    ka, kb = np.zeros_like(a), np.zeros_like(b)
    ma, mb = a > 0, b > 0
    ka[ma], kb[mb] = k_lo * a[ma], k_hi * b[mb]
    return np.minimum(lo, est - ka), np.maximum(hi, est + kb)


def apply_pivot(est, lo, hi, p, clip=True):
    est, lo, hi = (np.asarray(v, float) for v in (est, lo, hi))
    s = (hi - lo) / (2 * Z95)
    ok = np.isfinite(est) & np.isfinite(lo) & np.isfinite(hi) & (s > 0)
    with np.errstate(invalid="ignore"):
        l_new, u_new = est - p["c_hi_raw"] * s, est - p["c_lo_raw"] * s
    if clip:
        l_new, u_new = np.minimum(lo, l_new), np.maximum(hi, u_new)
    return np.where(ok, l_new, lo), np.where(ok, u_new, hi)


METHODS = {"arm_multiplier": (fit_arm, apply_arm), "studentized_pivot": (fit_pivot, apply_pivot)}


def metrics(lo, hi, truth, extra_thresholds=()):
    cover, lower, upper, fin = eval_interval(lo, hi, truth)
    out = {"coverage": float(cover.mean()), "lower_tail_miss": float(lower.mean()),
           "upper_tail_miss": float(upper.mean()), "n": int(len(lo)), "nonfinite": int((~fin).sum())}
    for name, thr in extra_thresholds:
        out[name] = float((fin & (np.where(fin, lo, np.nan) >= thr)).mean())
    return out


# ------------------------------------------------------------------------------------------ data loading
def c1_paths(arm, n):
    small = n in N_SMALL
    sr = CAL + ("c1n/replicates/" if small else "replicates/") + f"{arm}_n{n}.npz"
    ab = CAL + ("c1n/abs/replicates/" if small else "abs/replicates/") + f"{arm}_n{n}.npz"
    return sr, ab


def unpack(z, field_names):
    conds = [str(c) for c in z["conds"]]
    flo = [float(f) for f in z["floors"]]
    fi = [i for i, f in enumerate(flo) if abs(f - FLOOR) < 1e-12]
    assert len(fi) == 1, "floor 0.01 not found"
    names = [str(f) for f in z["fields"]]
    return {c: {f: z["R"][:, ci, fi[0], names.index(f)] for f in field_names} for ci, c in enumerate(conds)}


def load_c1(inp):
    cells = {}
    for arm in ARMS:
        for n in N_SMALL + N_ORIG:
            sr, ab = c1_paths(arm, n)
            zs = inp.npz(sr, "C1 SR null and injected-effect replicates (saved by the original calibration)")
            za = inp.npz(ab, "C1 A null and injected-effect replicates (saved by the original calibration)")
            cell = {"SR": unpack(zs, FIELDS), "A": unpack(za, FIELDS + ("target",)),
                    "totals": {k: zs[k] for k in ("O_out", "E_out", "O_pl", "E_pl", "N")}}
            cell["reps"] = int(zs["R"].shape[0])
            cells[(arm, n)] = cell
    return cells


def iv(cell, est_name, cond, kind):
    d = cell[est_name][cond]
    return d["est"], d["pct_lo" if kind == "pct" else "bca_lo"], d["pct_hi" if kind == "pct" else "bca_hi"]


def pool_arrays(cells, members, est_name, cond="null", kind="pct"):
    parts = [iv(cells[m], est_name, cond, kind) for m in members]
    return tuple(np.concatenate([p[i] for p in parts]) for i in range(3))


# ------------------------------------------------------------------------------------------ verification gate
def verification(inp, cells, c2, c2pub):
    pub = inp.json(CAL + "c1-calibration.json", "published C1 calibration (verification target)")
    rows = []

    def add(name, published, recomputed, tol=TOL):
        rows.append({"name": name, "published": published, "recomputed": recomputed,
                     "abs_diff": abs(published - recomputed), "ok": bool(abs(published - recomputed) <= tol)})

    base = pub["c1_realised_counts"]["at_primary_setting"]["26"]
    for arm in ARMS:
        est, lo, hi = iv(cells[(arm, 26)], "SR", "null", "pct")
        cov, lower, upper, _ = eval_interval(lo, hi, 1.0)
        nl = base[arm]["null"]
        add(f"C1 n=26 {arm} coverage_of_SR_1", nl["coverage_of_SR_1"]["rate"], float(cov.mean()))
        add(f"C1 n=26 {arm} R1' false positive", nl["R1_false_positive"]["rate"], float(lower.mean()))
        add(f"C1 n=26 {arm} upper_below_1", nl["upper_below_1"]["rate"], float(upper.mean()))
        ea, la, ha = iv(cells[(arm, 26)], "A", "null", "pct")
        cov, lower, upper, _ = eval_interval(la, ha, 0.0)
        add(f"C1 n=26 {arm} A lower > 0", nl["A_lower_gt_0"]["rate"], float(lower.mean()))
        add(f"C1 n=26 {arm} coverage_of_A_0", nl["coverage_of_A_0"]["rate"], float(cov.mean()))
        add(f"C1 n=26 {arm} R2' false positive (A lower >= 0.25)", nl["R2_false_positive"]["rate"],
            float((np.where(np.isfinite(la), la, -np.inf) >= 0.25).mean()))
        for x in XS:
            c = f"x{x}"
            pw = base[arm]["power"][c]
            e1, l1, h1 = iv(cells[(arm, 26)], "SR", c, "pct")
            e2, l2, h2 = iv(cells[(arm, 26)], "A", c, "pct")
            add(f"C1 n=26 {arm} {c} R1' pass", pw["R1"]["rate"], float((np.where(np.isfinite(l1), l1, -np.inf) > 1).mean()))
            add(f"C1 n=26 {arm} {c} R2' pass", pw["R2"]["rate"], float((np.where(np.isfinite(l2), l2, -np.inf) >= 0.25).mean()))
            add(f"C1 n=26 {arm} {c} A lower > 0", pw["A_lower_gt_0"]["rate"], float((np.where(np.isfinite(l2), l2, -np.inf) > 0).mean()))
    for n in N_ORIG:
        est, lo, hi = iv(cells[("validation_hours", n)], "SR", "null", "pct")
        _, lower, _, _ = eval_interval(lo, hi, 1.0)
        add(f"C1 n={n} validation_hours R1' false positive (selection table)",
            pub["selection"][str(n)]["fpr_by_floor"]["0.01"]["percentile"], float(lower.mean()))
    nl = c2pub["null"]["null"]
    cov, lower, upper, _ = eval_interval(c2["lo"], c2["hi"], 0.0)
    add("C2 null R3' pass (percentile)", nl["R3_pass_percentile"], float(lower.mean()))
    add("C2 null coverage of 0 (percentile)", nl["coverage_of_x_percentile"], float(cov.mean()))
    cov, lower, upper, _ = eval_interval(c2["lo_bca"], c2["hi_bca"], 0.0)
    add("C2 null R3' pass (BCa)", nl["R3_pass_bca"], float(lower.mean()))
    add("C2 null coverage of 0 (BCa)", nl["coverage_of_x_bca"], float(cov.mean()))
    add("C2 null mean A", nl["A_mean"], float(c2["A"].mean()), 1e-9)
    add("C2 null SD A", nl["A_sd"], float(c2["A"].std(ddof=1)), 1e-9)
    add("C2 null median interval width", nl["median_interval_width"], float(np.median(c2["hi"] - c2["lo"])), 1e-9)
    return {"rows": rows, "all_ok": bool(all(r["ok"] for r in rows)), "tolerance": TOL}


# ------------------------------------------------------------------------------------------ audit
def audit_cell(study, estimand, arm, n, kind, est, lo, hi, th0, a_rule=False):
    cover, lower, upper, fin = eval_interval(lo, hi, th0)
    e = est[np.isfinite(est)] - th0
    row = {"study": study, "estimand": estimand, "arm": arm, "n_events": n, "interval": kind, "truth": th0,
           "reps": int(len(est)), "finite_intervals": int(fin.sum()), "nonfinite_intervals": int((~fin).sum()),
           "coverage": rate_dict(cover), "lower_tail_miss": rate_dict(lower), "upper_tail_miss": rate_dict(upper),
           "lower_tail_ratio_to_nominal_2.5pct": float(lower.mean() / ALPHA),
           "two_sided_miss": float(1 - cover.mean()), "two_sided_miss_ratio_to_nominal_5pct": float((1 - cover.mean()) / 0.05),
           "null_est_mean": float(e.mean()), "null_est_median": float(np.median(e)), "null_est_sd": float(e.std(ddof=1)),
           "null_est_mc_se": float(e.std(ddof=1) / math.sqrt(len(e))),
           "median_width": float(np.nanmedian(hi - lo))}
    if a_rule:
        row["r2_lower_ge_0.25"] = rate_dict(fin & (np.where(fin, lo, np.nan) >= 0.25))
    return row


def build_audit(cells, c2):
    rows = []
    for arm in ARMS:
        for n in N_SMALL + N_ORIG:
            for kind in ("pct", "bca"):
                e, lo, hi = iv(cells[(arm, n)], "SR", "null", kind)
                rows.append(audit_cell("C1", "SR", arm, n, "percentile" if kind == "pct" else "bca", e, lo, hi, 1.0))
                e, lo, hi = iv(cells[(arm, n)], "A", "null", kind)
                rows.append(audit_cell("C1", "A", arm, n, "percentile" if kind == "pct" else "bca", e, lo, hi, 0.0, True))
    for kind, lo, hi in (("percentile", c2["lo"], c2["hi"]), ("bca", c2["lo_bca"], c2["hi_bca"])):
        rows.append(audit_cell("C2", "A_CAD", "placebo_week_shift", 42, kind, c2["A"], lo, hi, 0.0))
    return rows


# ------------------------------------------------------------------------------------------ power
def build_power(cells, c2pub):
    rows = []
    for arm in ARMS:
        for n in N_SMALL + N_ORIG:
            cell = cells[(arm, n)]
            for c in ("null",) + tuple(f"x{x}" for x in XS):
                tgt = cell["A"][c]["target"]
                for kind in ("pct", "bca"):
                    es, ls, hs = iv(cell, "SR", c, kind)
                    ea, la, ha = iv(cell, "A", c, kind)
                    for rule, lo, thr, ge in (("R1_SR_lower_gt_1", ls, 1.0, False), ("R2_A_lower_ge_0.25", la, 0.25, True),
                                              ("A_lower_gt_0", la, 0.0, False)):
                        lo_ = np.where(np.isfinite(lo), lo, -np.inf)
                        m = (lo_ >= thr) if ge else (lo_ > thr)
                        rd = rate_dict(m)
                        rows.append({"study": "C1", "arm": arm, "n_events": n, "condition": c,
                                     "injected_x_per_100k": 0.0 if c == "null" else float(c[1:]),
                                     "mean_A_target_per_100k": float(np.mean(tgt)), "interval": "percentile" if kind == "pct" else "bca",
                                     "rule": rule, "pass_rate": rd["rate"], "count": rd["count"], "nrep": rd["n"],
                                     "ci95_lo": rd["ci95"][0], "ci95_hi": rd["ci95"][1], "mc_se": rd["mc_se"],
                                     "median_SR_estimate": float(np.nanmedian(es)), "median_A_estimate": float(np.nanmedian(ea)),
                                     "calibrated_arm_pass_rate": None, "calibrated_pivot_pass_rate": None})
    for p in c2pub["power"]["power"]:
        for kind, key in (("percentile", "R3_pass_percentile"), ("bca", "R3_pass_bca")):
            k = int(round(p[key] * p["reps"]))
            assert abs(k / p["reps"] - p[key]) < 1e-12
            cov_key = "coverage_of_x_percentile" if kind == "percentile" else "coverage_of_x_bca"
            rows.append({"study": "C2", "arm": "placebo_week_shift", "n_events": 42, "condition": f"x{p['x']}",
                         "injected_x_per_100k": p["x"], "mean_A_target_per_100k": p["x"], "interval": kind,
                         "rule": "R3_A_CAD_lower_gt_0", "pass_rate": p[key], "count": k, "nrep": p["reps"],
                         "ci95_lo": cp_interval(k, p["reps"])[0], "ci95_hi": cp_interval(k, p["reps"])[1],
                         "mc_se": math.sqrt(p[key] * (1 - p[key]) / p["reps"]),
                         "median_SR_estimate": None, "median_A_estimate": p["A_median"],
                         "calibrated_arm_pass_rate": None, "calibrated_pivot_pass_rate": None,
                         "coverage_of_injected_x": p[cov_key], "median_interval_width": p["median_interval_width"]})
    nl = c2pub["null"]["null"]
    k = int(round(nl["R3_pass_percentile"] * nl["reps"]))
    rows.append({"study": "C2", "arm": "placebo_week_shift", "n_events": 42, "condition": "null", "injected_x_per_100k": 0.0,
                 "mean_A_target_per_100k": 0.0, "interval": "percentile", "rule": "R3_A_CAD_lower_gt_0",
                 "pass_rate": nl["R3_pass_percentile"], "count": k, "nrep": nl["reps"], "ci95_lo": cp_interval(k, nl["reps"])[0],
                 "ci95_hi": cp_interval(k, nl["reps"])[1], "mc_se": math.sqrt(nl["R3_pass_percentile"] * (1 - nl["R3_pass_percentile"]) / nl["reps"]),
                 "median_SR_estimate": None, "median_A_estimate": nl["A_median"], "calibrated_arm_pass_rate": None,
                 "calibrated_pivot_pass_rate": None, "coverage_of_injected_x": nl["coverage_of_x_percentile"],
                 "median_interval_width": nl["median_interval_width"]})
    return rows


def c2_mde(c2pub):
    """Bracket (and interpolate within) the tested effects for 80% power of R3'. Never extrapolates."""
    pts = sorted((p["x"], p["R3_pass_percentile"]) for p in c2pub["power"]["power"])
    xs, ps = np.array([a for a, _ in pts]), np.array([b for _, b in pts])
    out = {"target_power": 0.80, "tested_range_x": [float(xs.min()), float(xs.max())],
           "simulated_points": [{"x": float(a), "power": float(b)} for a, b in pts]}
    i = int(np.argmax(ps >= 0.80)) if (ps >= 0.80).any() else None
    if i is None:
        out["linear_bracket"] = None
    elif i == 0:
        out["linear_bracket"] = None
    else:
        x0, x1, p0, p1 = xs[i - 1], xs[i], ps[i - 1], ps[i]
        out["linear_bracket"] = {"x_low": float(x0), "power_low": float(p0), "x_high": float(x1), "power_high": float(p1),
                                 "x80_interpolated": float(x0 + (0.80 - p0) / (p1 - p0) * (x1 - x0))}
    sel = (ps >= 0.05) & (ps <= 0.95)
    beta, alpha = np.polyfit(xs[sel], stats.norm.ppf(ps[sel]), 1)
    x80 = float((stats.norm.ppf(0.80) - alpha) / beta)
    inside = bool(xs[sel].min() <= x80 <= xs[sel].max())
    out["probit_least_squares"] = {"points_used": [float(v) for v in xs[sel]], "intercept": float(alpha), "slope": float(beta),
                                   "x80_interpolated": x80 if inside else None,
                                   "inside_fitted_range": inside}
    out["note"] = ("approximate interpolation within the tested effect sizes (1,000 replicates each); nothing is extrapolated "
                   "and this is not a sample-size calculation for any future study")
    return out


def c1_x80(cells, arm, n=26):
    """Interval bracketing the injected effect with 80% power for the C1 rules, from the three tested effects only.

    Linear interpolation is reported only between two tested effects; below the lowest or above the highest tested
    effect nothing is extrapolated. This is a description of the simulation, not a sample-size calculation.
    """
    cell = cells[(arm, n)]
    out = {}
    for rule, est_name, thr, ge in (("R1_SR_lower_gt_1", "SR", 1.0, False), ("R2_A_lower_ge_0.25", "A", 0.25, True),
                                    ("A_lower_gt_0", "A", 0.0, False)):
        pts = []
        for x in XS:
            e, lo, hi = iv(cell, est_name, f"x{x}", "pct")
            lo_ = np.where(np.isfinite(lo), lo, -np.inf)
            pts.append((float(np.mean(cell["A"][f"x{x}"]["target"])), float(((lo_ >= thr) if ge else (lo_ > thr)).mean())))
        first = next((i for i, (_, p) in enumerate(pts) if p >= 0.80), None)
        d = {"tested_points_target_A_and_power": pts, "tested_range_target_A": [pts[0][0], pts[-1][0]]}
        if first is None:
            d["x80"] = None
            d["note"] = "80% power not reached within the tested range; nothing extrapolated"
        elif first == 0:
            d["x80"] = None
            d["note"] = (f"power {pts[0][1]:.3f} already at the lowest tested effect ({pts[0][0]:.3f}); the 80% point lies below the tested "
                         "range and is not determined; nothing extrapolated")
        else:
            (xa, pa), (xb, pb) = pts[first - 1], pts[first]
            d["bracket_target_A"] = [xa, xb]
            d["bracket_power"] = [pa, pb]
            d["x80_interpolated"] = xa + (0.80 - pa) / (pb - pa) * (xb - xa)
            d["note"] = "linear interpolation between two tested effects (approximate); not a sample-size calculation"
        out[rule] = d
    return out


# ------------------------------------------------------------------------------------------ calibration
def bootstrap_variant(fit_name, est, lo, hi, th0, obs, rng, thr, ge):
    """Resample replicates, re-estimate the multipliers, apply them to the frozen observed interval."""
    R = len(est)
    zl, zh = arm_pivots(est, lo, hi, th0)
    t = pivot_t(est, lo, hi, th0)
    valid = np.isfinite(t)
    tv = t[valid]
    e0, l0, u0 = obs["est"], obs["lo"], obs["hi"]
    a0, b0 = max(e0 - l0, 0.0), max(u0 - e0, 0.0)
    s0 = (u0 - l0) / (2 * Z95)
    lbs, ubs, k1, k2 = np.empty(B_BOOT), np.empty(B_BOOT), np.empty(B_BOOT), np.empty(B_BOOT)
    for b in range(B_BOOT):
        if fit_name == "arm_multiplier":
            idx = rng.integers(0, R, R)
            kl, kh = upper_os_fast(zl[idx]), upper_os_fast(zh[idx])
            k1[b], k2[b] = kl, kh
            lbs[b], ubs[b] = min(l0, e0 - max(1.0, kl) * a0), max(u0, e0 + max(1.0, kh) * b0)
        else:
            idx = rng.integers(0, len(tv), len(tv))
            ch, cl = upper_os_fast(tv[idx]), lower_os_fast(tv[idx])
            k1[b], k2[b] = ch, cl
            lbs[b], ubs[b] = min(l0, e0 - ch * s0), max(u0, e0 - cl * s0)
    met = (lbs >= thr) if ge else (lbs > thr)
    return {"B": B_BOOT, "multiplier_1": pcts(k1), "multiplier_2": pcts(k2), "calibrated_lower": pcts(lbs),
            "calibrated_upper": pcts(ubs), "share_original_rule_still_met": float(met.mean())}


def calibrate_observed(method, params, obs, thr, ge):
    est, lo, hi = np.array([obs["est"]]), np.array([obs["lo"]]), np.array([obs["hi"]])
    l, u = METHODS[method][1](est, lo, hi, params)
    l, u = float(l[0]), float(u[0])
    rule_met_orig = bool(obs["lo"] >= thr if ge else obs["lo"] > thr)
    rule_met_cal = bool(l >= thr if ge else l > thr)
    out = {"original_interval": [obs["lo"], obs["hi"]], "calibrated_interval": [l, u],
           "calibrated_lower_vs_original_lower": l - obs["lo"], "width_ratio": (u - l) / (obs["hi"] - obs["lo"]),
           "rule_threshold": thr, "rule_is_ge": ge, "original_rule_met": rule_met_orig, "calibrated_rule_met": rule_met_cal}
    if method == "studentized_pivot":
        l2, u2 = apply_pivot(est, lo, hi, params, clip=False)
        out["unclipped_pivot_interval"] = [float(l2[0]), float(u2[0])]
    return out


def heldout_splits(est, lo, hi, th0, method, rng, extra=()):
    R = len(est)
    fit, app = METHODS[method]
    rows = {"orig": [], "cal": []}
    n_inf = 0
    for _ in range(N_SPLITS):
        perm = rng.permutation(R)
        ca, ev = perm[: R // 2], perm[R // 2:]
        p = fit(est[ca], lo[ca], hi[ca], th0)
        n_inf += int(not all(math.isfinite(v) for k, v in p.items() if k != "excluded"))
        l, u = app(est[ev], lo[ev], hi[ev], p)
        rows["orig"].append(metrics(lo[ev], hi[ev], th0, extra))
        rows["cal"].append(metrics(l, u, th0, extra))
    out = {"splits": N_SPLITS, "n_fit": R // 2, "n_eval": R - R // 2, "splits_with_infinite_multiplier": n_inf}
    for which in ("orig", "cal"):
        out[which] = {}
        for key in rows[which][0]:
            if key in ("n", "nonfinite"):
                continue
            v = np.array([r[key] for r in rows[which]])
            out[which][key] = {"mean": float(v.mean()), "p2.5": float(np.percentile(v, 2.5)), "p97.5": float(np.percentile(v, 97.5))}
    return out


def transport(fit_set, eval_set, method, th0, truth=None, extra=()):
    """Fit multipliers on fit_set=(est, lo, hi); evaluate original and calibrated intervals on eval_set."""
    fit, app = METHODS[method]
    p = fit(*fit_set, th0)
    e, lo, hi = eval_set
    l, u = app(e, lo, hi, p)
    tr = th0 if truth is None else truth
    return {"params": p, "orig": metrics(lo, hi, tr, extra), "cal": metrics(l, u, tr, extra)}


def label_checks(items, cov_min, tail_max):
    failed = [i["id"] for i in items if not (i["cal"]["coverage"] >= cov_min and i["cal"]["lower_tail_miss"] <= tail_max
                                             and i["cal"]["upper_tail_miss"] <= tail_max)]
    return {"ok": not failed, "failed_checks": failed, "n_checks": len(items), "coverage_min": cov_min, "tail_max": tail_max}


def build_calibration(cells, c1res, c2, c2res):
    """All calibration variants, held-out and transport checks. Returns (calibration dict, flat csv rows)."""
    out = {"definition": {
        "alpha_one_sided": ALPHA, "order_statistic": "(R - j + 1)-th smallest, j = floor(alpha R): at most j - 1 of R beyond",
        "applied_multiplier": "max(1, raw): every calibrated interval contains the original interval",
        "arm_multiplier": "limits [min(L, e - k_lo a+), max(U, e + k_hi b+)], a = e - L, b = U - e; k_lo*, k_hi* = upper order "
                          "statistics of the placebo pivots (e - theta0)/a and (theta0 - e)/b",
        "studentized_pivot": "s = (U - L)/(2 x 1.959964); t = (e - theta0)/s; limits [min(L, e - c_hi s), max(U, e - c_lo s)]",
        "bootstrap_resamples": B_BOOT, "splits": N_SPLITS, "seed": SEED}, "estimands": {}}
    csv_rows, heldout_rows = [], []
    specs = [("C1_SR", "SR", 1.0, 1.0, False, c1res["SR"]), ("C1_A", "A", 0.0, 0.25, True, c1res["A"])]
    pools = {"validation_hours_n26": [("validation_hours", 26)], "main_n26": [("main", 26)],
             "validation_hours_n27to46": [("validation_hours", n) for n in N_ORIG],
             "main_n27to46": [("main", n) for n in N_ORIG]}
    cell_counter = 0
    for name, est_name, th0, thr, ge, obs in specs:
        res = {"truth": th0, "rule_threshold": thr, "rule_is_ge": ge, "observed": obs, "variants": {}, "heldout": {}, "transport": []}
        for pool, members in pools.items():
            e, lo, hi = pool_arrays(cells, members, est_name)
            for method in METHODS:
                cell_counter += 1
                params = METHODS[method][0](e, lo, hi, th0)
                v = {"pool": pool, "method": method, "n_replicates": int(len(e)), "params": params,
                     "observed": calibrate_observed(method, params, obs, thr, ge),
                     "in_sample_null": {"orig": metrics(lo, hi, th0), "cal": metrics(*METHODS[method][1](e, lo, hi, params), th0)}}
                v["bootstrap"] = bootstrap_variant(method, e, lo, hi, th0, obs,
                                                   np.random.default_rng([SEED, 2, cell_counter]), thr, ge)
                hs = heldout_splits(e, lo, hi, th0, method, np.random.default_rng([SEED, 1, cell_counter]))
                v["heldout_h1"] = hs
                res["variants"][f"{pool}|{method}"] = v
                heldout_rows.append({"check": "H1_random_split", "estimand": name, "fit_set": pool, "eval_set": pool + " (held-out half)",
                                     "method": method, "n_fit": hs["n_fit"], "n_eval": hs["n_eval"], "splits": N_SPLITS,
                                     "splits_with_infinite_multiplier": hs["splits_with_infinite_multiplier"],
                                     "orig_coverage": hs["orig"]["coverage"]["mean"], "orig_lower_miss": hs["orig"]["lower_tail_miss"]["mean"],
                                     "orig_upper_miss": hs["orig"]["upper_tail_miss"]["mean"],
                                     "cal_coverage": hs["cal"]["coverage"]["mean"], "cal_lower_miss": hs["cal"]["lower_tail_miss"]["mean"],
                                     "cal_upper_miss": hs["cal"]["upper_tail_miss"]["mean"],
                                     "cal_coverage_p2.5": hs["cal"]["coverage"]["p2.5"], "cal_coverage_p97.5": hs["cal"]["coverage"]["p97.5"],
                                     "cal_lower_miss_p97.5": hs["cal"]["lower_tail_miss"]["p97.5"],
                                     "cal_upper_miss_p97.5": hs["cal"]["upper_tail_miss"]["p97.5"]})
        # transport checks (H2, H3, H4) for every method
        for method in METHODS:
            items = []
            val26 = pool_arrays(cells, [("validation_hours", 26)], est_name)
            main26 = pool_arrays(cells, [("main", 26)], est_name)
            for fit_name, fit_set, eval_name, eval_set in (("main_n26", main26, "validation_hours_n26", val26),
                                                          ("validation_hours_n26", val26, "main_n26", main26)):
                t = transport(fit_set, eval_set, method, th0)
                t.update({"id": f"H2 fit {fit_name} -> eval {eval_name}", "check": "H2_cross_arm", "fit": fit_name, "eval": eval_name})
                items.append(t)
            for arm in ARMS:
                pooled = pool_arrays(cells, [(arm, n) for n in N_ORIG], est_name)
                one = pool_arrays(cells, [(arm, 26)], est_name)
                t = transport(pooled, one, method, th0)
                t.update({"id": f"H3 fit {arm}_n27to46 -> eval {arm}_n26", "check": "H3_cross_size", "fit": f"{arm}_n27to46", "eval": f"{arm}_n26"})
                items.append(t)
                for n in N_ORIG:
                    t = transport(one, pool_arrays(cells, [(arm, n)], est_name), method, th0)
                    t.update({"id": f"H3 fit {arm}_n26 -> eval {arm}_n{n}", "check": "H3_cross_size", "fit": f"{arm}_n26", "eval": f"{arm}_n{n}"})
                    items.append(t)
            if est_name == "A":
                for arm in ARMS:
                    one = pool_arrays(cells, [(arm, 26)], "A")
                    for x in XS:
                        e, lo, hi = iv(cells[(arm, 26)], "A", f"x{x}", "pct")
                        tgt = cells[(arm, 26)]["A"][f"x{x}"]["target"]
                        t = transport(one, (e, lo, hi), method, th0, truth=tgt)
                        t.update({"id": f"H4 fit {arm}_n26 null -> coverage of injected target x={x}", "check": "H4_effect_size",
                                  "fit": f"{arm}_n26_null", "eval": f"{arm}_n26_x{x}"})
                        items.append(t)
            for t in items:
                heldout_rows.append({"check": t["check"], "estimand": name, "fit_set": t["fit"], "eval_set": t["eval"], "method": method,
                                     "n_fit": None, "n_eval": t["cal"]["n"], "splits": 1,
                                     "orig_coverage": t["orig"]["coverage"], "orig_lower_miss": t["orig"]["lower_tail_miss"],
                                     "orig_upper_miss": t["orig"]["upper_tail_miss"], "cal_coverage": t["cal"]["coverage"],
                                     "cal_lower_miss": t["cal"]["lower_tail_miss"], "cal_upper_miss": t["cal"]["upper_tail_miss"],
                                     "cal_coverage_p2.5": None, "cal_coverage_p97.5": None, "cal_lower_miss_p97.5": None, "cal_upper_miss_p97.5": None})
            res["transport"].append({"method": method, "items": [{k: v for k, v in t.items()} for t in items],
                                     "label": label_checks(items, 0.93, 0.04)})
        # labels
        for method in METHODS:
            h1 = res["variants"][f"validation_hours_n26|{method}"]["heldout_h1"]["cal"]
            res["heldout"][method] = {
                "validated_within_simulation": bool(h1["coverage"]["mean"] >= 0.94 and h1["lower_tail_miss"]["mean"] <= 0.035
                                                    and h1["upper_tail_miss"]["mean"] <= 0.035),
                "h1_mean_coverage_calibrated": h1["coverage"]["mean"],
                "h1_mean_lower_miss_calibrated": h1["lower_tail_miss"]["mean"],
                "h1_mean_upper_miss_calibrated": h1["upper_tail_miss"]["mean"],
                "h1_mean_coverage_original": res["variants"][f"validation_hours_n26|{method}"]["heldout_h1"]["orig"]["coverage"]["mean"],
                "transport_checked": next(t["label"]["ok"] for t in res["transport"] if t["method"] == method),
                "transport_failed_checks": next(t["label"]["failed_checks"] for t in res["transport"] if t["method"] == method)}
        # decision survival over variants
        res["decision_survival"] = survival(res["variants"])
        # empirical-null location (primary pool)
        e, lo, hi = pool_arrays(cells, pools["validation_hours_n26"], est_name)
        res["empirical_null"] = empirical_null(e, lo, hi, th0, obs)
        out["estimands"][name] = res
    # C2
    obs = c2res
    e, lo, hi = c2["A"], c2["lo"], c2["hi"]
    res = {"truth": 0.0, "rule_threshold": 0.0, "rule_is_ge": False, "observed": obs, "variants": {}, "heldout": {}, "transport": []}
    for method in METHODS:
        cell_counter += 1
        params = METHODS[method][0](e, lo, hi, 0.0)
        v = {"pool": "c2_placebo_week_shift", "method": method, "n_replicates": int(len(e)), "params": params,
             "observed": calibrate_observed(method, params, obs, 0.0, False),
             "in_sample_null": {"orig": metrics(lo, hi, 0.0), "cal": metrics(*METHODS[method][1](e, lo, hi, params), 0.0)}}
        v["bootstrap"] = bootstrap_variant(method, e, lo, hi, 0.0, obs, np.random.default_rng([SEED, 2, cell_counter]), 0.0, False)
        v["heldout_h1"] = heldout_splits(e, lo, hi, 0.0, method, np.random.default_rng([SEED, 1, cell_counter]))
        res["variants"][f"c2_placebo_week_shift|{method}"] = v
        hs = v["heldout_h1"]
        heldout_rows.append({"check": "H1_random_split", "estimand": "C2_A_CAD", "fit_set": "c2_placebo_week_shift",
                             "eval_set": "c2_placebo_week_shift (held-out half)", "method": method, "n_fit": hs["n_fit"],
                             "n_eval": hs["n_eval"], "splits": N_SPLITS, "splits_with_infinite_multiplier": hs["splits_with_infinite_multiplier"],
                             "orig_coverage": hs["orig"]["coverage"]["mean"], "orig_lower_miss": hs["orig"]["lower_tail_miss"]["mean"],
                             "orig_upper_miss": hs["orig"]["upper_tail_miss"]["mean"],
                             "cal_coverage": hs["cal"]["coverage"]["mean"], "cal_lower_miss": hs["cal"]["lower_tail_miss"]["mean"],
                             "cal_upper_miss": hs["cal"]["upper_tail_miss"]["mean"],
                             "cal_coverage_p2.5": hs["cal"]["coverage"]["p2.5"], "cal_coverage_p97.5": hs["cal"]["coverage"]["p97.5"],
                             "cal_lower_miss_p97.5": hs["cal"]["lower_tail_miss"]["p97.5"],
                             "cal_upper_miss_p97.5": hs["cal"]["upper_tail_miss"]["p97.5"]})
        h1 = hs["cal"]
        res["heldout"][method] = {
            "validated_within_simulation": bool(h1["coverage"]["mean"] >= 0.94 and h1["lower_tail_miss"]["mean"] <= 0.035
                                                and h1["upper_tail_miss"]["mean"] <= 0.035),
            "h1_mean_coverage_calibrated": h1["coverage"]["mean"], "h1_mean_lower_miss_calibrated": h1["lower_tail_miss"]["mean"],
            "h1_mean_upper_miss_calibrated": h1["upper_tail_miss"]["mean"], "h1_mean_coverage_original": hs["orig"]["coverage"]["mean"],
            "transport_checked": None, "transport_failed_checks": [],
            "transport_note": "not assessable: a single placebo pool; replicate-level injected-effect data were not saved"}
    res["decision_survival"] = survival(res["variants"])
    res["empirical_null"] = empirical_null(e, lo, hi, 0.0, obs)
    out["estimands"]["C2_A_CAD"] = res
    return out, heldout_rows


def survival(variants):
    mets = {k: v["observed"]["calibrated_rule_met"] for k, v in variants.items()}
    lows = {k: v["observed"]["calibrated_interval"][0] for k, v in variants.items()}
    shares = {k: v["bootstrap"]["share_original_rule_still_met"] for k, v in variants.items()}
    p25 = {k: v["bootstrap"]["calibrated_lower"]["p2.5"] for k, v in variants.items()}
    worst = min(lows, key=lows.get)
    worst_p = min(p25, key=p25.get)
    return {"original_decision_unchanged_as_published": True, "all_variants_rule_still_met": bool(all(mets.values())),
            "n_variants": len(mets), "least_favourable_variant": worst, "least_favourable_calibrated_lower": lows[worst],
            "least_favourable_bootstrap_p2.5_variant": worst_p, "least_favourable_bootstrap_p2.5_lower": p25[worst_p],
            "min_share_resamples_rule_still_met": min(shares.values()), "calibrated_lower_by_variant": lows,
            "share_rule_met_by_variant": shares}


def empirical_null(est, lo, hi, th0, obs):
    t = pivot_t(est, lo, hi, th0)
    tv = t[np.isfinite(t)]
    s_obs = (obs["hi"] - obs["lo"]) / (2 * Z95)
    t_obs = (obs["est"] - th0) / s_obs
    ev = est[np.isfinite(est)]
    width = (hi - lo)[np.isfinite(hi - lo)]
    return {"t_observed": float(t_obs), "null_t_max": float(tv.max()), "null_t_p99": float(np.percentile(tv, 99)),
            "p_studentized": float((1 + (tv >= t_obs).sum()) / (len(tv) + 1)), "p_resolution_floor": float(1 / (len(tv) + 1)),
            "p_unstudentized": float((1 + (ev >= obs["est"]).sum()) / (len(ev) + 1)), "null_est_max": float(ev.max()),
            "observed_est": obs["est"], "observed_est_over_null_max": float(obs["est"] / ev.max()) if ev.max() > 0 else None,
            "observed_width": float(obs["hi"] - obs["lo"]), "null_width_median": float(np.median(width)),
            "null_width_p95": float(np.percentile(width, 95)),
            "observed_width_over_null_median": float((obs["hi"] - obs["lo"]) / np.median(width)),
            "note": "p is limited by the number of replicates; widths grow with a real effect, so a ratio above 1 is expected"}


def power_calibrated(cells, calib, rows):
    """H5: size-corrected pass rates of the calibrated rules under injected effects (n = 26, each arm's own null)."""
    out = []
    for arm in ARMS:
        cell = cells[(arm, 26)]
        for est_name, rule, th0, thr, ge in (("SR", "R1_SR_lower_gt_1", 1.0, 1.0, False), ("A", "R2_A_lower_ge_0.25", 0.0, 0.25, True),
                                             ("A", "A_lower_gt_0", 0.0, 0.0, False)):
            e0, l0, h0 = iv(cell, est_name, "null", "pct")
            fits = {m: METHODS[m][0](e0, l0, h0, th0) for m in METHODS}
            for c in ("null",) + tuple(f"x{x}" for x in XS):
                e, lo, hi = iv(cell, est_name, c, "pct")
                row = {"arm": arm, "rule": rule, "condition": c, "mean_A_target_per_100k": float(np.mean(cell["A"][c]["target"]))}
                lo_ = np.where(np.isfinite(lo), lo, -np.inf)
                row["original_pass_rate"] = float(((lo_ >= thr) if ge else (lo_ > thr)).mean())
                for m in METHODS:
                    l, u = METHODS[m][1](e, lo, hi, fits[m])
                    l_ = np.where(np.isfinite(l), l, -np.inf)
                    row[f"calibrated_{m}_pass_rate"] = float(((l_ >= thr) if ge else (l_ > thr)).mean())
                out.append(row)
                for r in rows:
                    if (r["study"] == "C1" and r["arm"] == arm and r["n_events"] == 26 and r["condition"] == c
                            and r["rule"] == rule and r["interval"] == "percentile"):
                        r["calibrated_arm_pass_rate"] = row["calibrated_arm_multiplier_pass_rate"]
                        r["calibrated_pivot_pass_rate"] = row["calibrated_studentized_pivot_pass_rate"]
    return out


# ------------------------------------------------------------------------------------------ pool comparability
def c1_comparability(cells, c1obs):
    cell = cells[("validation_hours", 26)]
    tot = cell["totals"]
    res = {}
    obs = {"E_out": c1obs["outage_E"], "E_pl": c1obs["placebo_E"], "N": c1obs["customers_out"],
           "rho_pl": c1obs["placebo_O"] / c1obs["placebo_E"], "O_out": c1obs["outage_O"]}
    null = {"E_out": tot["E_out"], "E_pl": tot["E_pl"], "N": tot["N"], "rho_pl": tot["O_pl"] / tot["E_pl"], "O_out": tot["O_out"]}
    for k in obs:
        v = null[k][np.isfinite(null[k])]
        res[k] = {"observed": float(obs[k]), "null_median": float(np.median(v)), "null_p2.5": float(np.percentile(v, 2.5)),
                  "null_p97.5": float(np.percentile(v, 97.5)), "observed_percentile_in_null": float((v <= obs[k]).mean() * 100)}
    res["note"] = ("C1 placebo replicates draw 26 of 147 development-year (2022-2024) events with whole-day shifts; "
                   "the observed 2019 comparison windows ran above their baseline (rho_pl) far outside the placebo range")
    return res


def c2_comparability(c2, c2obs, c2pub):
    res = {}
    for k, name in (("outage_E", "outage_E"), ("control_E", "control_E")):
        v = c2[name]
        res[k] = {"observed": float(c2obs[k]), "null_median": float(np.median(v)), "null_p2.5": float(np.percentile(v, 2.5)),
                  "null_p97.5": float(np.percentile(v, 97.5)), "observed_percentile_in_null": float((v <= c2obs[k]).mean() * 100)}
    res["note"] = "C2 placebo replicates move the same 42 outage and 73 control units by whole weeks"
    return res


# ------------------------------------------------------------------------------------------ Test 1 audit
def build_test1(inp):
    a18 = inp.json("experiments/derived/confirm/a1_8-calibration.json", "published Test 1 calibration (A1.8)")
    pooled = inp.json("experiments/derived/confirm/pooled.json", "frozen Test 1 results")
    rows = []
    for arm_key, arm_label in (("main", "main (L in-sample pseudo-windows)"), ("sensitivity_validation_hours", "validation_hours (L out of sample)")):
        for n_key, v in a18[arm_key].items():
            if not isinstance(v, dict) or "null" not in v:
                continue
            reps = v["replicates"]
            for kind in ("percentile", "bca"):
                nl, inj = v["null"][kind], v["injected"][kind]
                lg = int(round(nl["share_lower_gt_0"] * reps))
                ex = int(round(nl["share_interval_excludes_0"] * reps))
                cv = int(round(nl["coverage_of_target"] * reps))
                pw = int(round(inj["share_lower_gt_0"] * reps))
                rows.append({"arm": arm_label, "n_events": int(n_key), "reps": reps, "interval": kind,
                             "fpr_lower_gt_0": nl["share_lower_gt_0"], "fpr_lower_gt_0_ci95": cp_interval(lg, reps),
                             "fpr_interval_excludes_0": nl["share_interval_excludes_0"], "fpr_excludes_0_ci95": cp_interval(ex, reps),
                             "coverage_of_0": nl["coverage_of_target"], "coverage_ci95": cp_interval(cv, reps),
                             "mean_width": nl["mean_width"], "null_mean_estimate": v["null"]["mean_estimate"],
                             "null_sd_estimate": v["null"]["sd_estimate"],
                             "power_lower_gt_0_at_injected_2.80": inj["share_lower_gt_0"], "power_ci95": cp_interval(pw, reps),
                             "coverage_of_injected_target": inj["coverage_of_target"],
                             "coverage_of_injected_target_ci95": cp_interval(int(round(inj["coverage_of_target"] * reps)), reps),
                             "injected_target_mean": v["injected"]["mean_target"]})
    dec = a18["switch_rule"]["decisions"]
    blocks = {}
    for blk, key in (("B1", "B1"), ("B2", "B2")):
        pb = pooled["per_block"][key]
        obs_pct = pb["primary_ci95_percentile"]
        blocks[blk] = {"n_events": pb["n_events"], "estimate_unshifted": pb["primary_event_rho_L_per_100k_customers_out"]["est"],
                       "interval_used": pb["primary_interval_method"], "ci95_used_after_shift": pb["primary_ci95_used"],
                       "offset_shift": pb["primary_offset_shift_A2_2"], "observed_percentile_width": obs_pct[1] - obs_pct[0],
                       "rule_lower_bound_gt_0": pb["lower_bound_gt_0"], "R4_wald_p": pb["R4_pretrend_joint_wald_p_-24_-7"],
                       "calibration_A2_3": pb["calibration_A2_3"]}
    pp = pooled["primary_pooled_A1"]
    blocks["pooled"] = {"estimate_unshifted": pp["est"], "interval_used": pp["interval_method"], "ci95_used_after_shift": pp["ci95"],
                        "offset_shift": pp["offset_shift"], "observed_percentile_width": pp["ci95_percentile"][1] - pp["ci95_percentile"][0],
                        "observed_bca_width": pp["ci95_bca"][1] - pp["ci95_bca"][0]}
    # observed width against the placebo mean width at the block's own size and arm
    def null_width(arm_key, n_key, kind):
        return a18[arm_key][n_key]["null"][kind]["mean_width"]
    blocks["B1"]["placebo_mean_width_used_interval_n90_main"] = null_width("main", "90", "bca")
    blocks["B1"]["observed_bca_width"] = pooled["per_block"]["B1"]["primary_ci95_bca"][1] - pooled["per_block"]["B1"]["primary_ci95_bca"][0]
    blocks["B2"]["placebo_mean_width_percentile_n46_47_validation_hours"] = [null_width("sensitivity_validation_hours", "46", "percentile"),
                                                                             null_width("sensitivity_validation_hours", "47", "percentile")]
    blocks["pooled"]["placebo_mean_width_bca_n136_137_main"] = [null_width("main", "136", "bca"), null_width("main", "137", "bca")]
    blocks["B1"]["observed_over_placebo_width"] = blocks["B1"]["observed_bca_width"] / blocks["B1"]["placebo_mean_width_used_interval_n90_main"]
    blocks["B2"]["observed_over_placebo_width"] = [blocks["B2"]["observed_percentile_width"] / w
                                                   for w in blocks["B2"]["placebo_mean_width_percentile_n46_47_validation_hours"]]
    blocks["pooled"]["observed_over_placebo_width"] = [blocks["pooled"]["observed_bca_width"] / w
                                                       for w in blocks["pooled"]["placebo_mean_width_bca_n136_137_main"]]
    # D4 pre-trend Wald test under the placebo null
    d4 = {}
    base = "experiments/scratch/post-unseal/d4/"
    for arm in ARMS:
        js = inp.json(base + f"{arm}.json", "D4 placebo pre-trend summary")
        for n in (47, 90, 147):
            sj = js["sizes"][str(n)]
            arr = inp.npy(base + f"{arm}_{n}_replicates.npy", "D4 placebo pre-trend replicates")
            p = arr[:, 0]
            d4[f"{arm}_n{n}"] = {"replicates": int(len(p)), "wald_p_lt_0.05": rate_dict(p < 0.05),
                                 "frozen_R4_pass_false": sj["frozen_R4_pass_false"], "mean_chi2_18_df": sj["mean_chi2_18"],
                                 "null_p_quantiles_5_25_50": [float(np.percentile(p, q)) for q in (5, 25, 50)],
                                 "null_primary_estimate_mean": float(arr[:, 5].mean()), "null_primary_estimate_sd": float(arr[:, 5].std(ddof=1))}
    for blk, n, p_obs in (("B1", 90, blocks["B1"]["R4_wald_p"]), ("B2", 47, blocks["B2"]["R4_wald_p"])):
        for arm in ARMS:
            arr = inp.npy(base + f"{arm}_{n}_replicates.npy", "D4 placebo pre-trend replicates")
            p = arr[:, 0]
            d4[f"{blk}_observed_vs_{arm}_n{n}"] = {"observed_wald_p": p_obs, "empirical_p": float((1 + (p <= p_obs).sum()) / (len(p) + 1)),
                                                   "null_replicates_at_or_below_observed": int((p <= p_obs).sum()), "replicates": int(len(p)),
                                                   "caveat": ("B2 had 39 events against the 47-event placebo arrays; this unmatched-size empirical P is descriptive, "
                                                              "not a calibrated P value for B2, and its error direction is not established" if blk == "B2" else "matched size")}
    return {"a18_rows": rows, "switch_rule_decisions": dec, "blocks": blocks, "d4_pretrend": d4,
            "recalibration": {"performed": False,
                              "reason": ("per-replicate interval limits of the A1.8 and D4 placebo runs were not saved (only aggregate rates and the "
                                         "D4 estimate and Wald P arrays), so no studentized or multiplier calibration of the Test 1 intervals can be "
                                         "computed from existing records; it would require rerunning that machinery with limits saved"),
                              "direction_note": ("widening outcome intervals cannot make failed R2 or R3 pass; it could change the positive R1 decision. "
                                                 "R4 is a separate, poorly calibrated Wald test and is not recalibrated here"),
                              "reported_12_4_pct_is": ("the BCa two-sided false-positive rate at n = 90 in the main arm for the UNSHIFTED interval; the "
                                                      "shifted rule that decided R1 (offset 0.189) cannot be re-evaluated from saved data")}}


# ------------------------------------------------------------------------------------------ output helpers
def clean(o):
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return v if math.isfinite(v) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def write_csv(path, rows, cols=None):
    cols = cols or list(rows[0].keys())
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow(["" if r.get(c) is None else (repr(r[c]) if isinstance(r[c], float) else r[c]) for c in cols])


def sha256_file(p):
    h = hashlib.sha256()
    with Path(p).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def pct(x, d=1):
    return f"{round(100 * x, d + 6):.{d}f}%"


def ci_str(iv_, d=1):
    return f"[{iv_[0]:.{d}f}, {iv_[1]:.{d}f}]"


# ------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--study-root", default=None, help="study root (default: three levels above this script)")
    args = ap.parse_args()
    t_start = time.time()
    root = Path(args.study_root).resolve() if args.study_root else HERE.parents[2]
    if not (root / "experiments" / "derived").is_dir():
        sys.exit("study root not found (needs experiments/derived); pass --study-root")
    inp = Inputs(root)

    cells = load_c1(inp)
    c2 = inp.csv_table("experiments/scratch/confirm-v2/C2/calibration/null.csv", "C2 placebo-week-shift null replicates (saved)")
    c2pub = {"null": None, "power": None}
    c2cal = inp.json("experiments/derived/confirm-v2/C2/c2-calibration.json", "published C2 calibration (null, power)")
    c2pub["null"], c2pub["power"] = c2cal["null"], c2cal["power"]
    c1fr = inp.json("experiments/derived/confirm-v2/C1/results.json", "frozen C1 results")
    c2fr = inp.json("experiments/derived/confirm-v2/C2/results.json", "frozen C2 results")

    ver = verification(inp, cells, c2, c2pub)
    print(f"verification: {sum(r['ok'] for r in ver['rows'])}/{len(ver['rows'])} published values reproduced")
    if not ver["all_ok"]:
        for r in ver["rows"]:
            if not r["ok"]:
                print("MISMATCH", r)
        sys.exit("verification gate failed: saved arrays do not reproduce the published calibration summaries")

    prim = c1fr["primary"]
    c1res = {"SR": {"est": prim["SR"]["est"], "lo": prim["SR"]["ci95"][0], "hi": prim["SR"]["ci95"][1]},
             "A": {"est": prim["A_per_100k"]["est"], "lo": prim["A_per_100k"]["ci95"][0], "hi": prim["A_per_100k"]["ci95"][1]}}
    c1obs_tot = {k: prim[k] for k in ("outage_O", "outage_E", "placebo_O", "placebo_E", "customers_out")}
    p2 = c2fr["primary"]
    c2res = {"est": p2["A_CAD_per_100k"]["est"], "lo": p2["A_CAD_per_100k"]["ci95"][0], "hi": p2["A_CAD_per_100k"]["ci95"][1]}
    c2obs_tot = {"outage_E": p2["outage_E"], "control_E": p2["control_E"]}
    original_rules = {"C1": c1fr["rules"], "C2": c2fr["rules"], "Test1": inp.json("experiments/derived/confirm/pooled.json", "frozen Test 1 results")["decision_rules"]}

    audit = build_audit(cells, c2)
    power = build_power(cells, c2pub)
    calib, heldout_rows = build_calibration(cells, c1res, c2, c2res)
    h5 = power_calibrated(cells, calib, power)
    test1 = build_test1(inp)
    comp = {"C1": c1_comparability(cells, c1obs_tot), "C2": c2_comparability(c2, c2obs_tot, c2pub)}
    pool_events = int(inp.json("experiments/scratch/post-unseal/d4/validation_hours.json", "D4 placebo pre-trend summary")["events_with_valid_shift"])
    mde = {"C2_R3_percentile": c2_mde(c2pub), "C1_n26_validation_hours": c1_x80(cells, "validation_hours"), "C1_n26_main": c1_x80(cells, "main")}

    # ---- csv tables
    def flat_audit(r):
        d = {k: r[k] for k in ("study", "estimand", "arm", "n_events", "interval", "truth", "reps", "finite_intervals", "nonfinite_intervals")}
        for key in ("coverage", "lower_tail_miss", "upper_tail_miss"):
            d[key] = r[key]["rate"]
            d[key + "_ci95_lo"], d[key + "_ci95_hi"] = r[key]["ci95"]
        for key in ("lower_tail_ratio_to_nominal_2.5pct", "two_sided_miss", "two_sided_miss_ratio_to_nominal_5pct", "null_est_mean",
                    "null_est_median", "null_est_sd", "null_est_mc_se", "median_width"):
            d[key] = r[key]
        if "r2_lower_ge_0.25" in r:
            d["r2_lower_ge_0.25_rate"] = r["r2_lower_ge_0.25"]["rate"]
            d["r2_lower_ge_0.25_ci95_lo"], d["r2_lower_ge_0.25_ci95_hi"] = r["r2_lower_ge_0.25"]["ci95"]
        return d

    audit_rows = [flat_audit(r) for r in audit]
    cols = []
    for r in audit_rows:
        for c in r:
            if c not in cols:
                cols.append(c)
    write_csv(HERE / "audit_null_calibration.csv", audit_rows, cols)
    pcols = ["study", "arm", "n_events", "condition", "injected_x_per_100k", "mean_A_target_per_100k", "interval", "rule", "pass_rate",
             "count", "nrep", "ci95_lo", "ci95_hi", "mc_se", "median_SR_estimate", "median_A_estimate", "calibrated_arm_pass_rate",
             "calibrated_pivot_pass_rate", "coverage_of_injected_x", "median_interval_width"]
    write_csv(HERE / "power_injected.csv", power, pcols)

    cal_rows = []
    for name, res in calib["estimands"].items():
        for key, v in res["variants"].items():
            o = v["observed"]
            bs = v["bootstrap"]
            p = v["params"]
            cal_rows.append({
                "estimand": name, "pool": v["pool"], "method": v["method"], "n_replicates": v["n_replicates"],
                "k_lo_raw": p.get("k_lo_raw"), "k_hi_raw": p.get("k_hi_raw"), "c_hi_raw": p.get("c_hi_raw"), "c_lo_raw": p.get("c_lo_raw"),
                "original_lower": o["original_interval"][0], "original_upper": o["original_interval"][1], "estimate": res["observed"]["est"],
                "calibrated_lower": o["calibrated_interval"][0], "calibrated_upper": o["calibrated_interval"][1],
                "width_ratio": o["width_ratio"], "rule_threshold": o["rule_threshold"], "original_rule_met": o["original_rule_met"],
                "calibrated_rule_met": o["calibrated_rule_met"], "boot_lower_p2.5": bs["calibrated_lower"]["p2.5"],
                "boot_lower_p50": bs["calibrated_lower"]["p50"], "boot_lower_p97.5": bs["calibrated_lower"]["p97.5"],
                "boot_upper_p2.5": bs["calibrated_upper"]["p2.5"], "boot_upper_p97.5": bs["calibrated_upper"]["p97.5"],
                "share_resamples_rule_met": bs["share_original_rule_still_met"],
                "in_sample_null_orig_coverage": v["in_sample_null"]["orig"]["coverage"], "in_sample_null_cal_coverage": v["in_sample_null"]["cal"]["coverage"],
                "in_sample_null_orig_lower_miss": v["in_sample_null"]["orig"]["lower_tail_miss"], "in_sample_null_cal_lower_miss": v["in_sample_null"]["cal"]["lower_tail_miss"],
                "heldout_h1_cal_coverage_mean": v["heldout_h1"]["cal"]["coverage"]["mean"],
                "heldout_h1_cal_lower_miss_mean": v["heldout_h1"]["cal"]["lower_tail_miss"]["mean"],
                "heldout_h1_cal_upper_miss_mean": v["heldout_h1"]["cal"]["upper_tail_miss"]["mean"],
                "empirical_null_p_studentized": res["empirical_null"]["p_studentized"]})
    write_csv(HERE / "calibrated_rules.csv", cal_rows)
    write_csv(HERE / "heldout_checks.csv", heldout_rows)
    t1rows = []
    for r in test1["a18_rows"]:
        t1rows.append({k: (v if not isinstance(v, list) else None) for k, v in r.items()}
                      | {"fpr_lower_gt_0_ci95_lo": r["fpr_lower_gt_0_ci95"][0], "fpr_lower_gt_0_ci95_hi": r["fpr_lower_gt_0_ci95"][1],
                         "fpr_excludes_0_ci95_lo": r["fpr_excludes_0_ci95"][0], "fpr_excludes_0_ci95_hi": r["fpr_excludes_0_ci95"][1],
                         "coverage_ci95_lo": r["coverage_ci95"][0], "coverage_ci95_hi": r["coverage_ci95"][1],
                         "power_ci95_lo": r["power_ci95"][0], "power_ci95_hi": r["power_ci95"][1],
                         "coverage_of_injected_target_ci95_lo": r["coverage_of_injected_target_ci95"][0],
                         "coverage_of_injected_target_ci95_hi": r["coverage_of_injected_target_ci95"][1]})
    write_csv(HERE / "test1_audit.csv", t1rows)

    # ---- summary (stable keys for the manuscript generator)
    summary = build_summary(audit, power, calib, ver, test1, mde, c1res, c2res, comp)
    limitations = build_limitations(calib, test1, comp, pool_events)

    payload = {
        "meta": {"schema_version": SCHEMA_VERSION, "kind": "post hoc calibration audit and empirical-null sensitivity",
                 "posthoc": True, "date": "2026-12-15", "original_decisions_unchanged": True, "original_rules_and_decisions": original_rules,
                 "seed": SEED, "alpha_one_sided": ALPHA, "bootstrap_resamples": B_BOOT, "splits": N_SPLITS,
                 "c1_floor": FLOOR, "primary_c1_cell": "validation_hours, n = 26", "primary_method": "arm_multiplier",
                 "c1_placebo_pool_events": pool_events,
                 "labels": "calibrated_* quantities are null-calibrated sensitivity intervals, never narrower than the original",
                 "qualifiers_required_with_any_citation": QUALIFIERS},
        "verification": ver, "audit": audit, "power": {"rows": power, "mde": mde, "c1_calibrated_power_h5": h5},
        "calibration": calib, "comparability": comp, "test1": test1, "summary": summary, "limitations": limitations}
    plan_p, script_p = HERE / "PLAN.md", Path(__file__).resolve()
    prov = {"script": "paper-icccit/revision/inference-check/run.py", "script_sha256": sha256_file(script_p),
            "plan": "paper-icccit/revision/inference-check/PLAN.md", "plan_sha256": sha256_file(plan_p) if plan_p.exists() else None,
            "inputs_manifest": "inputs.json", "inputs_count": len(inp.entries), "python": platform.python_version(),
            "numpy": np.__version__, "scipy": __import__("scipy").__version__,
            "command": "../../.venv/bin/python -B paper-icccit/revision/inference-check/run.py"}
    body = clean(payload)
    prov["payload_sha256"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    body["provenance"] = prov
    body["meta"]["generated_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    body["meta"]["runtime_seconds"] = round(time.time() - t_start, 1)
    with (HERE / "results.json").open("w") as f:
        json.dump(body, f, indent=1, sort_keys=False)
    with (HERE / "inputs.json").open("w") as f:
        json.dump({"note": "every input is read-only; paths are relative to the study root; many are untracked local records",
                   "inputs": [inp.entries[k] for k in sorted(inp.entries)]}, f, indent=1)
    print(f"wrote results.json and 5 tables in {body['meta']['runtime_seconds']} s; {len(inp.entries)} inputs fingerprinted")


def build_summary(audit, power, calib, ver, test1, mde, c1res, c2res, comp):
    def arow(study, estimand, arm, n, kind="percentile"):
        return next(r for r in audit if r["study"] == study and r["estimand"] == estimand and r["arm"] == arm and r["n_events"] == n and r["interval"] == kind)

    def rd(r):
        return {"value": r["rate"], "ci95": r["ci95"], "count": r["count"], "n": r["n"]}

    s = {"status": {"posthoc": True, "date": "2026-12-15", "original_decisions_unchanged": True,
                    "verification_all_ok": ver["all_ok"], "verification_rows": len(ver["rows"])}}
    fm = {}
    for study, est_key, arm, n, calib_key in (("C1", "SR", "validation_hours", 26, "C1_SR"), ("C1", "A", "validation_hours", 26, "C1_A"),
                                              ("C2", "A_CAD", "placebo_week_shift", 42, "C2_A_CAD")):
        a = arow(study, est_key, arm, n)
        ab = arow(study, est_key, arm, n, "bca")
        c = calib["estimands"][calib_key]
        prim_key = ("validation_hours_n26" if study == "C1" else "c2_placebo_week_shift") + "|arm_multiplier"
        piv_key = prim_key.replace("arm_multiplier", "studentized_pivot")
        v, vp = c["variants"][prim_key], c["variants"][piv_key]
        d = {"nrep": a["reps"], "arm": arm, "n_events": 26 if study == "C1" else None,
             "original": {"coverage": rd(a["coverage"]), "lower_tail_miss_rule_false_positive": rd(a["lower_tail_miss"]),
                          "upper_tail_miss": rd(a["upper_tail_miss"]), "lower_tail_ratio_to_nominal": a["lower_tail_ratio_to_nominal_2.5pct"],
                          "bca_coverage": rd(ab["coverage"]), "bca_lower_tail_miss": rd(ab["lower_tail_miss"]),
                          "null_est_mean": a["null_est_mean"], "null_est_median": a["null_est_median"], "null_est_sd": a["null_est_sd"]},
             "observed": {"estimate": c["observed"]["est"], "original_ci95": [c["observed"]["lo"], c["observed"]["hi"]]},
             "calibration": {"primary_method": "arm_multiplier", "primary_pool": v["pool"],
                             "k_lo_applied": max(1.0, v["params"]["k_lo_raw"]), "k_hi_applied": max(1.0, v["params"]["k_hi_raw"]),
                             "k_lo_raw": v["params"]["k_lo_raw"], "k_hi_raw": v["params"]["k_hi_raw"],
                             "calibrated_ci95_primary": v["observed"]["calibrated_interval"], "width_ratio": v["observed"]["width_ratio"],
                             "calibrated_lower_bootstrap": v["bootstrap"]["calibrated_lower"],
                             "share_resamples_original_rule_met": v["bootstrap"]["share_original_rule_still_met"],
                             "pivot_calibrated_ci95": vp["observed"]["calibrated_interval"],
                             "pivot_c_hi_raw": vp["params"]["c_hi_raw"], "pivot_c_lo_raw": vp["params"]["c_lo_raw"],
                             "rule_threshold": c["rule_threshold"], "rule_is_ge": c["rule_is_ge"],
                             "original_rule_met": v["observed"]["original_rule_met"],
                             "calibrated_rule_met_primary": v["observed"]["calibrated_rule_met"],
                             "decision_survival": c["decision_survival"], "empirical_null": c["empirical_null"]},
             "heldout": c["heldout"]}
        key = {"C1_SR": ("c1", "SR"), "C1_A": ("c1", "A"), "C2_A_CAD": ("c2", "A_CAD")}[calib_key]
        s.setdefault(key[0], {})[key[1]] = d
        thr_txt = ">= " if c["rule_is_ge"] else "> "
        fm[f"{key[0]}.{key[1]}.original_coverage"] = pct(a["coverage"]["rate"])
        fm[f"{key[0]}.{key[1]}.original_coverage_ci95"] = ci_str([100 * x for x in a["coverage"]["ci95"]]) + "%"
        fm[f"{key[0]}.{key[1]}.original_lower_tail_miss"] = pct(a["lower_tail_miss"]["rate"])
        fm[f"{key[0]}.{key[1]}.original_upper_tail_miss"] = pct(a["upper_tail_miss"]["rate"])
        fm[f"{key[0]}.{key[1]}.original_ci95"] = ci_str(d["observed"]["original_ci95"], 2)
        fm[f"{key[0]}.{key[1]}.calibrated_ci95"] = ci_str(d["calibration"]["calibrated_ci95_primary"], 2)
        fm[f"{key[0]}.{key[1]}.k_lo_hi_applied"] = f"{d['calibration']['k_lo_applied']:.2f} / {d['calibration']['k_hi_applied']:.2f}"
        fm[f"{key[0]}.{key[1]}.rule"] = f"calibrated lower bound {thr_txt}{c['rule_threshold']:g}"
        fm[f"{key[0]}.{key[1]}.decision_survival_share"] = pct(d["calibration"]["share_resamples_original_rule_met"])
    s["c1"]["n_events"] = 26
    s["c2"]["n_onsets"], s["c2"]["n_controls"] = 42, 71

    # power
    def prow(study, arm, n, cond, interval, rule):
        return next(r for r in power if r["study"] == study and r["arm"] == arm and r["n_events"] == n and r["condition"] == cond
                    and r["interval"] == interval and r["rule"] == rule)

    pw = {"c2": {"table": [], "prereg_decisive_criterion": 0.80, "prereg_x": 0.94}, "c1": {}}
    for x in (0.47, 0.94, 1.43, 2.86, 4.7, 9.4, 6.84, 11.77):
        rp, rb = prow("C2", "placebo_week_shift", 42, f"x{x}", "percentile", "R3_A_CAD_lower_gt_0"), prow("C2", "placebo_week_shift", 42, f"x{x}", "bca", "R3_A_CAD_lower_gt_0")
        pw["c2"]["table"].append({"x_per_100k": x, "percentile": {"value": rp["pass_rate"], "ci95": [rp["ci95_lo"], rp["ci95_hi"]], "nrep": rp["nrep"]},
                                  "bca": {"value": rb["pass_rate"], "ci95": [rb["ci95_lo"], rb["ci95_hi"]], "nrep": rb["nrep"]},
                                  "coverage_of_injected_x_percentile": rp["coverage_of_injected_x"]})
    p94 = next(t for t in pw["c2"]["table"] if t["x_per_100k"] == 0.94)
    pw["c2"]["x0.94"] = p94
    pw["c2"]["prereg_status"] = "supportive" if p94["percentile"]["value"] < 0.80 else "decisive"
    pw["c2"]["null_false_positive_percentile"] = arow("C2", "A_CAD", "placebo_week_shift", 42)["lower_tail_miss"]["rate"]
    pw["c2"]["x80_interpolated"] = {"linear_bracket": mde["C2_R3_percentile"].get("linear_bracket", {}).get("x80_interpolated"),
                                    "probit_least_squares": mde["C2_R3_percentile"]["probit_least_squares"]["x80_interpolated"],
                                    "label": "approximate interpolation between simulated effects"}
    for arm in ARMS:
        d = {}
        for rule in ("R1_SR_lower_gt_1", "R2_A_lower_ge_0.25", "A_lower_gt_0"):
            d[rule] = {}
            for c in ("null", "x0.47", "x0.94", "x1.43"):
                r = prow("C1", arm, 26, c, "percentile", rule)
                rb = prow("C1", arm, 26, c, "bca", rule)
                d[rule][c] = {"mean_A_target_per_100k": r["mean_A_target_per_100k"], "percentile": {"value": r["pass_rate"], "ci95": [r["ci95_lo"], r["ci95_hi"]]},
                              "bca": {"value": rb["pass_rate"], "ci95": [rb["ci95_lo"], rb["ci95_hi"]]},
                              "calibrated_arm_multiplier": r["calibrated_arm_pass_rate"], "calibrated_studentized_pivot": r["calibrated_pivot_pass_rate"],
                              "nrep": r["nrep"]}
        d["x80_interpolated"] = mde[f"C1_n26_{arm}"]
        pw["c1"][arm] = d
    s["power"] = pw

    # Test 1
    b = test1["blocks"]
    a18 = {(r["arm"][:4], r["n_events"], r["interval"]): r for r in test1["a18_rows"]}
    t = {"recalibrated": False, "reason": test1["recalibration"]["reason"], "b1": {}, "b2": {}, "pooled": {}, "r4": {}}
    r90 = a18[("main", 90, "bca")]
    t["b1"] = {"interval_used": "bca", "placebo_arm": "main n = 90", "fpr_excludes_0_two_sided": r90["fpr_interval_excludes_0"],
               "fpr_excludes_0_ci95": r90["fpr_excludes_0_ci95"], "fpr_lower_gt_0_one_sided": r90["fpr_lower_gt_0"],
               "coverage": r90["coverage_of_0"], "null_mean_estimate": r90["null_mean_estimate"], "offset_shift_applied": b["B1"]["offset_shift"],
               "validation_hours_arm_n90_bca_fpr_excludes_0": a18[("vali", 90, "bca")]["fpr_interval_excludes_0"],
               "validation_hours_arm_n90_bca_coverage": a18[("vali", 90, "bca")]["coverage_of_0"],
               "observed_over_placebo_width": b["B1"]["observed_over_placebo_width"], "interval_reported_is_unshifted_fpr": True}
    r46 = a18[("vali", 46, "percentile")]
    t["b2"] = {"interval_used": "percentile", "placebo_arm": "validation_hours n = 46, 47",
               "fpr_excludes_0_two_sided": [a18[("vali", 46, "percentile")]["fpr_interval_excludes_0"], a18[("vali", 47, "percentile")]["fpr_interval_excludes_0"]],
               "coverage": [a18[("vali", 46, "percentile")]["coverage_of_0"], a18[("vali", 47, "percentile")]["coverage_of_0"]],
               "observed_over_placebo_width": b["B2"]["observed_over_placebo_width"]}
    t["pooled"] = {"interval_used": "bca", "placebo_arm": "main n = 136, 137",
                   "fpr_excludes_0_two_sided": [a18[("main", 136, "bca")]["fpr_interval_excludes_0"], a18[("main", 137, "bca")]["fpr_interval_excludes_0"]],
                   "coverage": [a18[("main", 136, "bca")]["coverage_of_0"], a18[("main", 137, "bca")]["coverage_of_0"]],
                   "offset_shift_applied": b["pooled"]["offset_shift"], "observed_over_placebo_width": b["pooled"]["observed_over_placebo_width"]}
    d4 = test1["d4_pretrend"]
    t["r4"] = {"nominal_false_rejection": 0.05,
               "false_rejection_main": {n: d4[f"main_n{n}"]["wald_p_lt_0.05"] for n in (47, 90, 147)},
               "false_rejection_validation_hours": {n: d4[f"validation_hours_n{n}"]["wald_p_lt_0.05"] for n in (47, 90, 147)},
               "observed_B1_wald_p": b["B1"]["R4_wald_p"], "observed_B2_wald_p": b["B2"]["R4_wald_p"],
               "empirical_p_B1": {a: d4[f"B1_observed_vs_{a}_n90"]["empirical_p"] for a in ARMS},
               "empirical_p_B2_unmatched_size": {a: d4[f"B2_observed_vs_{a}_n47"]["empirical_p"] for a in ARMS}}
    t["decision_direction_note"] = test1["recalibration"]["direction_note"]
    t["b1"]["coverage_of_injected_effect_bca_main_n90"] = r90["coverage_of_injected_target"]
    s["test1"] = t
    s["comparability"] = comp
    s["headline_flags"] = headline_flags(calib)
    s["required_qualifiers"] = QUALIFIERS

    # ---- ready-rounded strings for the manuscript generator
    def ci_pct(c):
        return f"[{100 * c[0]:.1f}%, {100 * c[1]:.1f}%]"

    def pr(r):
        return f"{pct(r.get('value', r.get('rate')))} {ci_pct(r['ci95'])}"

    for tag in ("c1", "c2"):
        for est, d in s[tag].items():
            if not isinstance(d, dict) or "heldout" not in d:
                continue
            pm = d["heldout"]["arm_multiplier"]
            fm[f"{tag}.{est}.heldout_h1_coverage_calibrated_vs_original"] = f"{pct(pm['h1_mean_coverage_calibrated'])} vs {pct(pm['h1_mean_coverage_original'])}"
            fm[f"{tag}.{est}.heldout_h1_tail_misses_calibrated"] = (f"{pct(pm['h1_mean_lower_miss_calibrated'])} lower, "
                                                                   f"{pct(pm['h1_mean_upper_miss_calibrated'])} upper")
            fm[f"{tag}.{est}.validated_within_simulation"] = {True: "yes", False: "no"}[pm["validated_within_simulation"]]
            fm[f"{tag}.{est}.transport_checked"] = {True: "yes", False: "no", None: "not assessable"}[pm["transport_checked"]]
            ds = d["calibration"]["decision_survival"]
            fm[f"{tag}.{est}.least_favourable_calibrated_lower"] = f"{ds['least_favourable_calibrated_lower']:.2f}"
            fm[f"{tag}.{est}.decision_survival_all_variants"] = {True: "yes", False: "no"}[ds["all_variants_rule_still_met"]]
            fm[f"{tag}.{est}.min_share_resamples_rule_met"] = pct(ds["min_share_resamples_rule_still_met"])
            en = d["calibration"]["empirical_null"]
            fm[f"{tag}.{est}.empirical_null_p_studentized"] = (f"{en['p_studentized']:.3f}" if en["p_studentized"] > en["p_resolution_floor"] + 1e-12
                                                               else f"<= {en['p_resolution_floor']:.3f} (resolution floor)")
    t94 = pw["c2"]["x0.94"]
    fm["power.c2.x0.94.percentile"] = pr(t94["percentile"])
    fm["power.c2.x0.94.bca"] = pr(t94["bca"])
    fm["power.c2.nrep"] = f"{t94['percentile']['nrep']:,}"
    fm["power.c2.null_false_positive"] = pct(pw["c2"]["null_false_positive_percentile"])
    fm["power.c2.prereg_status"] = pw["c2"]["prereg_status"]
    br = mde["C2_R3_percentile"]["linear_bracket"]
    fm["power.c2.x80_bracket"] = (f"80% power lies between the tested effects {br['x_low']:g} (power {pct(br['power_low'])}) and {br['x_high']:g} "
                                  f"(power {pct(br['power_high'])}) per 100,000; linear interpolation about {br['x80_interpolated']:.1f} (approximate)")
    for xk in ("0.47", "0.94", "1.43"):
        for rule, nm in (("R1_SR_lower_gt_1", "R1"), ("R2_A_lower_ge_0.25", "R2"), ("A_lower_gt_0", "A_gt_0")):
            r = pw["c1"]["validation_hours"][rule][f"x{xk}"]
            fm[f"power.c1.{nm}.x{xk}"] = pr(r["percentile"])
    r2 = mde["C1_n26_validation_hours"]["R2_A_lower_ge_0.25"]
    fm["power.c1.R2.x80"] = (f"80% power for R2' lies between the tested effects {r2['bracket_target_A'][0]:.2f} and {r2['bracket_target_A'][1]:.2f} "
                             f"per 100,000; linear interpolation about {r2['x80_interpolated']:.2f} (approximate); R1' and A > 0 already exceed 80% "
                             "at the lowest tested effect, so their 80% point is not determined")
    fm["test1.b1.fpr_excludes_0_bca_main_n90"] = (f"{pct(t['b1']['fpr_excludes_0_two_sided'], 2)} "
                                                  f"[{100 * t['b1']['fpr_excludes_0_ci95'][0]:.2f}%, {100 * t['b1']['fpr_excludes_0_ci95'][1]:.2f}%]")
    fm["test1.b1.fpr_lower_gt_0_bca_main_n90"] = pct(t["b1"]["fpr_lower_gt_0_one_sided"], 2)
    fm["test1.b1.null_coverage_bca_main_n90"] = pct(t["b1"]["coverage"], 2)
    fm["test1.b1.injected_coverage_bca_main_n90"] = pct(t["b1"]["coverage_of_injected_effect_bca_main_n90"], 2)
    fm["test1.b1.fpr_excludes_0_bca_validation_hours_n90"] = pct(t["b1"]["validation_hours_arm_n90_bca_fpr_excludes_0"])
    fm["test1.b1.observed_over_placebo_width"] = f"{t['b1']['observed_over_placebo_width']:.1f}x"
    fm["test1.b2.observed_over_placebo_width"] = f"{min(t['b2']['observed_over_placebo_width']):.1f}x to {max(t['b2']['observed_over_placebo_width']):.1f}x"
    fm["test1.pooled.observed_over_placebo_width"] = f"{min(t['pooled']['observed_over_placebo_width']):.1f}x to {max(t['pooled']['observed_over_placebo_width']):.1f}x"
    for n in (47, 90, 147):
        fm[f"test1.r4.false_rejection_main_n{n}"] = pr(t["r4"]["false_rejection_main"][n])
        fm[f"test1.r4.false_rejection_validation_hours_n{n}"] = pr(t["r4"]["false_rejection_validation_hours"][n])
    e1, e2 = t["r4"]["empirical_p_B1"], t["r4"]["empirical_p_B2_unmatched_size"]
    fm["test1.r4.empirical_p_B1"] = f"{min(e1.values()):.3f} to {max(e1.values()):.3f}"
    fm["test1.r4.empirical_p_B2_unmatched_size"] = f"{min(e2.values()):.3f} to {max(e2.values()):.3f}"
    hf = s["headline_flags"]
    fm["headline.any_heldout_or_transport_check_failed"] = {True: "yes", False: "no"}[hf["any_heldout_or_transport_check_failed"]]
    fm["headline.failed_checks"] = "; ".join(f"{k}: {', '.join(v)}" for k, v in hf["failed_checks"].items()) or "none"
    fm["headline.transport_not_assessable"] = ", ".join(hf["transport_not_assessable"]) or "none"
    s["formatted"] = fm
    return s


def headline_flags(calib):
    """Failed or unassessable held-out/transport checks, stated first; the corrected-coverage claim is never allowed."""
    failed, unassessable = {}, []
    for name, res in calib["estimands"].items():
        for method, h in res["heldout"].items():
            f = []
            if not h["validated_within_simulation"]:
                f.append("H1 random-split label not met (mean held-out coverage >= 94.0% and each tail miss <= 3.5%)")
            if h["transport_checked"] is False:
                f.extend(h["transport_failed_checks"])
            if h["transport_checked"] is None:
                unassessable.append(f"{name}|{method}")
            if f:
                failed[f"{name}|{method}"] = f
    return {"any_heldout_or_transport_check_failed": bool(failed), "failed_checks": failed,
            "transport_not_assessable": unassessable,
            "general_corrected_95pct_coverage_claim_allowed": False,
            "four_hour_window_selection_accounted_for": False,
            "held_out_is_independent_validation": False}


def build_limitations(calib, test1, comp, pool_events):
    c1 = comp["C1"]
    b90 = next(r for r in test1["a18_rows"] if r["arm"].startswith("main") and r["n_events"] == 90 and r["interval"] == "bca")
    return [
        f"All C1 placebo replicates are redraws of 26 events from one pool of {pool_events} development-year (2022-2024) events moved by whole days; "
        f"an event recurs in about {100 * 26 / pool_events:.0f}% of replicates, so replicates are exchangeable but not independent, and the pool is not the "
        "2019 event set.",
        f"The 2019 sample lies partly outside the C1 placebo pool: its comparison-window expected count is {c1['E_pl']['observed']:.1f} against a placebo "
        f"median of {c1['E_pl']['null_median']:.1f} (97.5th percentile {c1['E_pl']['null_p97.5']:.1f}) and its comparison-window observed-to-expected "
        f"ratio is {c1['rho_pl']['observed']:.2f} against a placebo median of {c1['rho_pl']['null_median']:.2f}, so the C1 multipliers are applied "
        "beyond the simulated range of those quantities.",
        "All C2 placebo replicates move the same 42 outage and 73 control units by whole weeks; they calibrate sampling noise for those units only.",
        "The placebo-shift null removes real outages and storms. Calibration under it says nothing about confounding by storm severity, comparison "
        "selection, reporting gaps, exposure misclassification or baseline-model error, and does not repair observational bias.",
        "The four-hour onset window (hours -2 to +1) was chosen after inspecting Test 1. The placebo null uses that same window, so the empirical-null "
        "calibration is conditional on it and does not account for the data-dependent choice of window, floor or estimand; the false-positive risk "
        "of the whole analysis path is therefore larger than any rate simulated here.",
        "Calibrated intervals are sensitivity intervals under multipliers fitted to the placebo null; coverage away from the null is checked only "
        "for the C1 absolute excess at injected 0.47-1.43 per 100,000 and, from published aggregates, C2 coverage of injected effects up to 11.77 "
        "per 100,000. The observed C1 (A 2.69) and C2 (A_CAD 15.9) effects lie beyond those ranges.",
        "Simulation held-out coverage (random splits, cross-arm, cross-size, effect-size) is not independent data validation and not transport to "
        "other years, counties or regions; no independent region or period validation exists.",
        "Replicate-level C2 power and C2 SR_CAD interval limits were not saved, so size-corrected C2 power and a calibrated SR_CAD interval are not available.",
        "Test 1 interval limits per placebo replicate were not saved; no Test 1 interval is recalibrated. The reported B1 false-positive rate "
        f"({pct(b90['fpr_interval_excludes_0'], 2)}) belongs to the unshifted BCa interval, and the B1 coverage quoted in the manuscript "
        f"({pct(b90['coverage_of_injected_target'], 2)}) is the BCa coverage of the injected effect (the coverage of the null value is "
        f"{pct(b90['coverage_of_0'], 2)}); the shifted rule that decided R1 cannot be re-evaluated from saved data.",
        "Power is for a homogeneous Poisson excess injected into the observed outage windows; real effects are heterogeneous, and 1,000 replicates give "
        "Monte Carlo standard errors up to 1.6 percentage points. Power interpolation stays inside the tested effect sizes (C2: 0.47-11.77; C1: three "
        "injected effects) and is not a sample-size determination.",
        "The preregistered false-positive screen allowed 6% for a one-sided rule whose nominal rate is 2.5%, which is why the C2 rule at 5.5% passed the "
        "original screen.",
        "This sensitivity analysis is post hoc, separate from the frozen decision rules, and cannot establish first-access chronology.",
    ]


if __name__ == "__main__":
    main()

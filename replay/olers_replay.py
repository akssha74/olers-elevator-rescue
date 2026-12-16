#!/usr/bin/env python3
"""OLERS standalone endpoint replay: local, offline, numpy + standard library only.

    python3 -I replay/olers_replay.py            # from the extracted supplement; exit status 0 only if every check passes
    python3 -I replay/olers_replay.py --json replay-report.json

What it does
  1. integrity   Hashes every shipped file of the 66-entry freeze manifest, checks the manifest digest against the
                 timestamp record, and checks locally that the shipped OpenTimestamps proof commits to that digest and
                 that its commitment path ends in the Bitcoin Merkle root written in the timestamp record. It does not
                 contact the Bitcoin network and cannot show when any outcome file was first read.
  2. C1          Recomputes the 2019 NFIRS onset-surge endpoints (surge ratio SR, absolute excess A per 100,000 customers
                 out, percentile and BCa intervals, the SR P value, rules R1' and R2', secondary measures 1-8 and the
                 sensitivities of item 9) from the frozen C1 window tables plus the compact window-hour table in
                 replay/inputs, and compares every number with C1/results.json.
  3. C2          Recomputes the dispatch-call endpoints (A_CAD, SR_CAD, whole-county and per-agency estimates with their
                 stratified-bootstrap intervals) from the hourly observed/expected table and the dose table, and compares
                 every number with C2/results.json.
  4. extended    Post hoc checks that need nothing more: C1 per-event table and leave-one-event-out, C2 per-agency
                 and leave-one-agency-out values, compared with post-unseal/checks.json and loeo-bounds.json.

What it does not do: it reads no pickle, downloads nothing, and rebuilds neither the expected counts (they come from the
frozen model and panels that are not shipped) nor the raw outcome counts (see README.md, "What is and is not reproduced
here" and "Not reproducible end to end").

Estimators follow research/confirmatory-preregistration-v2.md. The resampling and interval conventions of the frozen code
(NumPy default_rng, one resample = the counts of a with-replacement draw of events or clusters, percentile = 2.5th and
97.5th percentile of finite resamples, BCa with jackknife acceleration, P value by test inversion) were read from the
frozen code and re-implemented here without importing it. Floating-point operations are ordered as in the frozen code so
agreement is normally at the 1e-13 level; the tolerance used for "agrees" is rtol 1e-9. The bootstrap streams come from
numpy.random.default_rng; NumPy does not guarantee identical streams across major versions, so a mismatch under a very
different NumPy is reported as a mismatch, never hidden.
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
from statistics import NormalDist

try:
    import numpy as np
except ImportError:                                                                  # pragma: no cover
    sys.exit("olers_replay.py needs NumPy (and nothing else outside the standard library): python3 -m pip install numpy")

# ---------------------------------------------------------------------------------------------------- constants
SEED = 20260929                       # preregistration v2: SEED
NB = 2000                             # resamples
FLOOR = 0.01                          # F: floor on a window's four-hour expected count (C1 only)
ONSET = (-2, -1, 0, 1)                # onset window, hours around the recorded onset
KS = list(range(-24, 73))             # hours stored per C1 window in replay/inputs
C1_SEEDS = {"main": SEED + 19000, "placebo_in_time_nonoutage": SEED + 19001, "null_exclusion": SEED + 19002,
            "hazard_matched": SEED + 19003, "clean_onset": SEED + 19004}
C2_SEED = SEED + 29500
R1_BOUND, R2_BOUND = 1.0, 0.25
POOL_E = 5.0                          # C2: sources whose control sum of E is below this share one control ratio
DAY_HOURS = set(range(7, 22))
RTOL, ATOL = 1e-9, 1e-12
V2 = "experiments/derived/confirm-v2"
ND = NormalDist()
TESTED = "run-tested with Python 3.12 and 3.14 and NumPy 2.5; syntax-checked on Python 3.9"


# ---------------------------------------------------------------------------------------------------- small helpers
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_table(path):
    """CSV -> {column: [str, ...]} (no type guessing)."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    head, body = rows[0], rows[1:]
    return {h: [r[i] for r in body] for i, h in enumerate(head)}


def fnum(s):
    """Text -> float; empty or 'nan' -> nan."""
    return float(s) if s not in ("", "nan", "NaN") else float("nan")


def jload(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def leaves(o, path=()):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from leaves(v, path + (k,))
    elif isinstance(o, (list, tuple)):
        for i, v in enumerate(o):
            yield from leaves(v, path + (i,))
    else:
        yield path, o


def lookup(o, path):
    for p in path:
        o = o[p]
    return o


def not_recomputed(replayed, stored):
    """Numeric entries of `stored` that `replayed` has no counterpart for, grouped by their first two path elements."""
    have = {p for p, v in leaves(replayed) if not isinstance(v, str)}
    groups = {}
    for p, v in leaves(stored):
        if not isinstance(v, str) and p not in have:
            key = "/".join(map(str, p[:2]))
            groups[key] = groups.get(key, 0) + 1
    return groups


def compare(replayed, stored, rtol=RTOL, atol=ATOL):
    """Compare every numeric/boolean/None leaf of `replayed` with the leaf at the same path of `stored`."""
    n, bad = 0, []
    for path, v in leaves(replayed):
        if isinstance(v, str):
            continue
        try:
            u = lookup(stored, path)
        except (KeyError, IndexError, TypeError):
            bad.append(("/".join(map(str, path)), v, "<absent>"))
            continue
        n += 1
        if isinstance(v, (bool, np.bool_)) or v is None or isinstance(u, (bool, type(None))):
            ok = (v is None and u is None) or (v is not None and u is not None and bool(v) == bool(u))
        else:
            v, u = float(v), float(u)
            ok = (math.isnan(v) and math.isnan(u)) or v == u or abs(v - u) <= atol + rtol * abs(u)
        if not ok:
            bad.append(("/".join(map(str, path)), v, u))
    return {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad}


# ---------------------------------------------------------------------------------------------------- resampling core
def boot_weights(g, seed, nb=NB):
    """Event bootstrap: row b holds how many times each of g events is drawn in resample b (with replacement)."""
    rng = np.random.default_rng(seed)
    return np.stack([np.bincount(rng.integers(g, size=g), minlength=g).astype(float) for _ in range(nb)])


def pct_ci(a):
    """95% percentile interval of the finite resamples."""
    a = np.asarray(a, float)
    a = a[np.isfinite(a)]
    return [None, None] if len(a) == 0 else [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


def bca_ci(est, boot, jack, alpha=0.05):
    """Bias-corrected and accelerated interval: bias from the share of resamples below the estimate, acceleration
    from the leave-one-unit-out jackknife values."""
    b = np.asarray(boot, float)
    b = b[np.isfinite(b)]
    j = np.asarray(jack, float)
    j = j[np.isfinite(j)]
    if len(b) == 0 or not np.isfinite(est) or len(j) < 2:
        return [None, None]
    nb = len(b)
    z0 = ND.inv_cdf(float(np.clip((b < est).mean(), 0.5 / nb, 1 - 0.5 / nb)))
    d = j.mean() - j
    ss = float((d ** 2).sum())
    acc = float((d ** 3).sum() / (6 * ss ** 1.5)) if ss > 0 else 0.0
    out = []
    for q in (alpha / 2, 1 - alpha / 2):
        z = ND.inv_cdf(q)
        den = 1 - acc * (z0 + z)
        arg = z0 + (z0 + z) / den if den != 0 else math.copysign(math.inf, z0 + z)
        out.append(float(np.percentile(b, 100 * ND.cdf(arg))))
    return out


def p_inversion(boot, null):
    """Two-sided P value by inverting the percentile interval at `null`, with the (k + 1) / (B + 1) correction."""
    b = np.asarray(boot, float)
    b = b[np.isfinite(b)]
    k = min(int((b <= null).sum()), int((b >= null).sum()))
    return min(1.0, 2 * (k + 1) / (len(b) + 1))


def pk(est, boot):
    return {"est": float(est), "ci95": pct_ci(boot)}


def nan_to_none(v):
    return None if v is None or not np.isfinite(v) else float(v)


# ---------------------------------------------------------------------------------------------------- C1 data
class C1:
    """The 284 C1 windows: frozen window tables + compact hourly table. Arrays are (windows, 97 hours -24..+72)."""

    def __init__(self, root):
        base, inp = root / V2 / "C1", root / "replay" / "inputs"
        w, e, f = (read_table(base / n) for n in ("windows.csv", "windows-expected.csv", "windows-flags.csv"))
        n = len(w["window_id"])
        assert [int(x) for x in w["window_id"]] == list(range(n)), "window ids must be 0..n-1"
        for tab in (e, f):
            for key in ("window_id", "event_id", "fips", "role"):
                assert tab[key] == w[key], f"window tables disagree on {key}"
        self.n = n
        self.event = np.array(w["event_id"], int)
        self.isO = np.array([r == "outage" for r in w["role"]])
        self.hod = np.array(w["hod"], int)
        self.peak = np.array(w["peak_customers_out_k0_72"], float)
        self.flags = {k: np.array([x == "True" for x in f[k]]) for k in
                      ("null_flag_pm24", "hazard_matched_keep", "clean_onset_violation_ge_1pct")}
        self.E = {key: np.array([fnum(x) for x in e[col]]) for key, col in (
            ("L4", "E_L_k-2_+1"), ("L6", "E_L_k0_+5"), ("T4", "E_T_k-2_+1"), ("G4", "E_G_k-2_+1"))}
        self.nfin = {key: np.array(e[col], int) for key, col in (("L4", "n_finite_L_k-2_+1"), ("L6", "n_finite_L_k0_+5"),
                                                                ("T4", "n_finite_T_k-2_+1"), ("G4", "n_finite_G_k-2_+1"))}
        h = read_table(inp / "c1_window_hours_2019.csv")
        self.Y, self.M = np.full((n, len(KS)), np.nan), np.full((n, len(KS)), np.nan)
        wi, ki = np.array(h["window_id"], int), np.array(h["k"], int) + 24
        assert len(set(zip(wi, ki))) == n * len(KS), "hourly table must hold every window-hour once"
        self.Y[wi, ki] = np.array(h["y"], float)
        self.M[wi, ki] = [fnum(x) for x in h["muL"]]
        s = read_table(inp / "c1_window_shift7d_2019.csv")
        wi, ki = np.array(s["window_id"], int), np.array(s["k"], int) + 24
        self.Y7, self.M7 = np.full((n, len(KS)), np.nan), np.full((n, len(KS)), np.nan)
        self.Y7[wi, ki] = np.array(s["y"], float)
        self.M7[wi, ki] = [fnum(x) for x in s["muL"]]
        self.clean7 = np.zeros(n, bool)
        nonout = np.zeros((n, 4), int)
        for a, k, v in zip(wi, ki, s["nonout"]):
            nonout[a, k - 22] = int(v)
        self.clean7 = nonout.all(1)
        self.cuts = jload(root / V2 / "calibration" / "dev-cutpoints.json")

    def consistency(self):
        """The compact hourly table must agree with the frozen four- and six-hour expected sums."""
        out = {}
        for key, cols in (("L4", slice(22, 26)), ("L6", slice(24, 30))):
            m = self.M[:, cols]
            fin = np.isfinite(m)
            out[key] = {"finite_counts_equal": bool((fin.sum(1) == self.nfin[key]).all()),
                        "max_rel_diff_sum": float(np.max(np.abs(np.where(fin, m, 0).sum(1) - self.E[key])
                                                         / np.maximum(1e-12, np.abs(self.E[key]))))}
        return out


def xs(y, mu):
    """Excess X = y - mu and expected S = mu, both NaN unless y and mu are finite (observed is later X + S)."""
    ok = np.isfinite(y) & np.isfinite(mu)
    return np.where(ok, y - mu, np.nan), np.where(ok, mu, np.nan)


class Wins:
    """A set of windows with its excess and expected matrices (rows = windows, columns = hours -24..+72)."""

    def __init__(self, event, isO, hod, peak, X, S):
        self.event, self.isO, self.hod, self.peak, self.X, self.S = event, isO, hod, peak, X, S
        self.ev = np.array(sorted(set(event[isO])))
        self.ei = np.searchsorted(self.ev, event)

    @property
    def n_events(self):
        return len(self.ev)

    def keep(self, k):
        """Keep windows in k, then drop events left without an outage window (and their comparison windows)."""
        k = np.asarray(k, bool).copy()
        k &= np.isin(self.event, list(set(self.event[k & self.isO])))
        return Wins(self.event[k], self.isO[k], self.hod[k], self.peak[k], self.X[k], self.S[k])


def cols(ks):
    return [k + 24 for k in ks]


def sums(w, ks=ONSET, floor=0.0, mask=None):
    """Per-event sums over hours ks: outage observed/expected (oo, eo), comparison observed/expected (op, ep), customers
    out N. A window's expected count over `ks` is floored at `floor` when it has a usable hour."""
    Xk, Sk = w.X[:, cols(ks)], w.S[:, cols(ks)]
    if mask is not None:
        Xk, Sk = np.where(mask[:, None], Xk, np.nan), np.where(mask[:, None], Sk, np.nan)
    x, m = np.nan_to_num(Xk), np.nan_to_num(Sk)
    h, g = x.shape[1], w.n_events
    XO, MO, XP, MP = (np.zeros((g, h)) for _ in range(4))
    np.add.at(XO, w.ei[w.isO], x[w.isO])
    np.add.at(MO, w.ei[w.isO], m[w.isO])
    np.add.at(XP, w.ei[~w.isO], x[~w.isO])
    np.add.at(MP, w.ei[~w.isO], m[~w.isO])
    s = {"oo": (XO + MO).sum(1), "eo": MO.sum(1), "op": (XP + MP).sum(1), "ep": MP.sum(1)}
    Ew, has = m.sum(1), (np.isfinite(Xk) & np.isfinite(Sk)).any(1)
    s["Ew"], s["has"] = Ew, has
    if floor > 0:
        d = np.where(has, np.maximum(Ew, floor) - Ew, 0.0)
        s["eo"] = s["eo"] + np.bincount(w.ei[w.isO], d[w.isO], g)
        s["ep"] = s["ep"] + np.bincount(w.ei[~w.isO], d[~w.isO], g)
    mo = w.isO if mask is None else w.isO & mask
    s["N"] = np.bincount(w.ei[mo], np.nan_to_num(w.peak[mo]), g)
    return s


def tot(W, v):
    return np.ones(len(v)) @ v, W @ v


def sr_stats(s, W, bca=True):
    oo, eo, op, ep = s["oo"], s["eo"], s["op"], s["ep"]
    one = np.ones(len(oo))
    o, e, po, pe = one @ oo, one @ eo, one @ op, one @ ep
    with np.errstate(divide="ignore", invalid="ignore"):
        est = (o / e) / (po / pe)
        boot = ((W @ oo) / (W @ eo)) / ((W @ op) / (W @ ep))
        jack = ((o - oo) / (e - eo)) / ((po - op) / (pe - ep))
    iv = bca_ci(est, boot, jack) if bca else [None, None]
    return {"est": float(est), "boot": boot, "pct": pct_ci(boot), "bca": [nan_to_none(v) for v in iv],
            "nonfinite_boot": int((~np.isfinite(boot)).sum()), "totals": (float(o), float(e), float(po), float(pe))}


def abs_stats(s, W, bca=True):
    """A = 1e5 (sum O_out - sum E_out * rho_pl) / sum N with rho_pl = sum O_pl / sum E_pl."""
    (o, ob), (e, eb), (po, pob), (pe, peb), (n, nb) = (tot(W, s[v]) for v in ("oo", "eo", "op", "ep", "N"))
    with np.errstate(divide="ignore", invalid="ignore"):
        est = 1e5 * (o - e * (po / pe)) / n
        boot = 1e5 * (ob - eb * (pob / peb)) / nb
        jack = 1e5 * ((o - s["oo"]) - (e - s["eo"]) * ((po - s["op"]) / (pe - s["ep"]))) / (n - s["N"])
    iv = bca_ci(est, boot, jack) if bca else [None, None]
    return {"est": float(est), "boot": boot, "pct": pct_ci(boot), "bca": [nan_to_none(v) for v in iv],
            "rho_pl": float(po / pe), "nonfinite_boot": int((~np.isfinite(boot)).sum())}


def sr_and_abs(w, W, floor, mask=None, ks=ONSET):
    s = sums(w, ks, floor, mask)
    a, r = abs_stats(s, W), sr_stats(s, W)
    o, e, po, pe = r["totals"]
    return {"SR": {"est": r["est"], "ci95": r["pct"], "ci95_bca": r["bca"]},
            "A_per_100k": {"est": a["est"], "ci95": a["pct"], "ci95_bca": a["bca"]},
            "outage_O": o, "outage_E": e, "placebo_O": po, "placebo_E": pe, "customers_out": float(s["N"].sum()),
            "events_with_outage_window": int((s["N"] > 0).sum()) if mask is not None else int(w.n_events)}


def tertile(v, cuts):
    v = np.asarray(v, float)
    return np.where(v <= cuts["q33"], 0, np.where(v <= cuts["q67"], 1, 2))


def wquantile(v, W, q):
    """Inverse-CDF weighted quantile of v under each weight row of W."""
    o = np.argsort(v, kind="stable")
    cw = np.cumsum(W[:, o], 1)
    j = (cw >= q * cw[:, -1:] - 1e-12).argmax(1)
    return v[o][j]


# ---------------------------------------------------------------------------------------------------- C1 measures
def c1_replay(d):
    """Everything in C1/results.json that can be recomputed from the shipped inputs."""
    X, S = xs(d.Y, d.M)
    w = Wins(d.event, d.isO, d.hod, d.peak, X, S)
    W = boot_weights(w.n_events, C1_SEEDS["main"])
    isO, k4 = w.isO, cols(ONSET)
    s = sums(w, ONSET, FLOOR)
    r, a = sr_stats(s, W), abs_stats(s, W)
    lo = (s["Ew"] < FLOOR) & s["has"]
    out = {"floor": FLOOR, "resamples": NB, "seeds": C1_SEEDS, "events": int(w.n_events),
           "windows": {"outage": int(isO.sum()), "placebo": int((~isO).sum())}}
    out["headline"] = sr_and_abs(w, W, FLOOR)
    out["primary"] = {"SR": {"est": r["est"], "ci95": r["pct"], "ci95_bca": r["bca"],
                             "p_two_sided_SR_eq_1": p_inversion(r["boot"], R1_BOUND), "nonfinite_boot": r["nonfinite_boot"]},
                      "A_per_100k": {"est": a["est"], "ci95": a["pct"], "ci95_bca": a["bca"], "rho_pl": a["rho_pl"],
                                     "nonfinite_boot": a["nonfinite_boot"]},
                      "outage_O": r["totals"][0], "outage_E": r["totals"][1], "placebo_O": r["totals"][2],
                      "placebo_E": r["totals"][3], "customers_out": float(s["N"].sum()),
                      "windows_floored": {"outage": int((lo & isO).sum()), "placebo": int((lo & ~isO).sum())}}
    out["rules"] = {"R1_SR_lower_gt_1": bool(r["pct"][0] is not None and r["pct"][0] > R1_BOUND),
                    "R2_A_lower_ge_0.25": bool(a["pct"][0] is not None and a["pct"][0] >= R2_BOUND)}

    # (1) placebo in time: the same windows with the onset moved 168 h earlier
    X7, S7 = xs(d.Y7, d.M7)
    w7 = Wins(d.event, d.isO, d.hod, d.peak, X7, S7)
    usable7 = np.isfinite(X7[:, k4]).any(1)
    w7c = w7.keep(d.clean7)
    out["a_placebo_in_time"] = {
        "shift_hours": -168, "same_path_shift0": out["headline"], "all_windows": sr_and_abs(w7, W, FLOOR),
        "windows_with_usable_shifted_hours": {"outage": int((isO & usable7).sum()), "placebo": int((~isO & usable7).sum())},
        "shifted_hours_nonoutage_only": {
            **sr_and_abs(w7c, boot_weights(w7c.n_events, C1_SEEDS["placebo_in_time_nonoutage"]), FLOOR),
            "outage_windows_kept": int(w7c.isO.sum()), "placebo_windows_kept": int((~w7c.isO).sum())}}

    # (2) day versus night (window onset local hour 07:00-21:59 versus the rest)
    day = np.isin(w.hod, list(DAY_HOURS))
    dn, bs = {}, {}
    for tag, m in (("day", day), ("night", ~day)):
        st = sums(w, ONSET, FLOOR, m)
        rr, aa = sr_stats(st, W, bca=False), abs_stats(st, W, bca=False)
        dn[tag] = {"SR": {"est": rr["est"], "ci95": rr["pct"]}, "A_per_100k": {"est": aa["est"], "ci95": aa["pct"]},
                   "outage_windows": int((isO & m).sum()), "placebo_windows": int((~isO & m).sum()),
                   "outage_O": rr["totals"][0], "outage_E": rr["totals"][1]}
        bs[tag] = (rr["est"], rr["boot"])
    with np.errstate(divide="ignore", invalid="ignore"):
        dn["SR_day_over_night"] = pk(np.divide(bs["day"][0], bs["night"][0]), bs["day"][1] / bs["night"][1])
    out["b_day_night"] = dn

    # (3) dose response: tertiles of window peak customers out (cut points fixed from development)
    cuts = d.cuts["window_peak_customers_out"]
    t = tertile(np.nan_to_num(w.peak), cuts)
    dr, bt = {"cuts_peak_customers_out": cuts}, {}
    for j, tag in enumerate(("T1_low", "T2_mid", "T3_high")):
        m = (~isO) | (isO & (t == j))
        st = sums(w, ONSET, FLOOR, m)
        rr, aa = sr_stats(st, W, bca=False), abs_stats(st, W, bca=False)
        dr[tag] = {"outage_windows": int((isO & (t == j)).sum()), "SR": {"est": rr["est"], "ci95": rr["pct"]},
                   "A_per_100k": {"est": aa["est"], "ci95": aa["pct"]}, "outage_O": rr["totals"][0],
                   "outage_E": rr["totals"][1], "customers_out": float(st["N"].sum())}
        bt[tag] = (rr, aa)
    with np.errstate(divide="ignore", invalid="ignore"):
        dr["SR_T3_over_T1"] = pk(np.divide(bt["T3_high"][0]["est"], bt["T1_low"][0]["est"]),
                                 bt["T3_high"][0]["boot"] / bt["T1_low"][0]["boot"])
        dr["A_T3_minus_T1"] = pk(bt["T3_high"][1]["est"] - bt["T1_low"][1]["est"],
                                 bt["T3_high"][1]["boot"] - bt["T1_low"][1]["boot"])
    out["c_dose_response"] = dr

    # (4) duration: hourly outage and comparison O/E, hours -6..+12, no floor
    rows, inc = [], []
    for k in range(-6, 13):
        st = sums(w, (k,), 0.0)
        (o, ob), (e, eb), (po, pob), (pe, peb), (n, nb) = (tot(W, st[v]) for v in ("oo", "eo", "op", "ep", "N"))
        with np.errstate(divide="ignore", invalid="ignore"):
            oe, pl = pk(o / e, ob / eb), pk(po / pe, pob / peb)
            ex = pk(o - e * po / pe, ob - eb * pob / peb)
            rate = pk(1e5 * (o - e * po / pe) / n, 1e5 * (ob - eb * pob / peb) / nb)
        c = oe["ci95"][0] <= pl["est"] <= oe["ci95"][1]
        rows.append({"k": k, "outage_O": float(o), "outage_E": float(e), "outage_O_over_E": oe, "placebo_O_over_E": pl,
                     "excess": ex, "excess_per_100k": rate, "outage_ci_contains_placebo": bool(c)})
        inc.append((k, bool(c)))
    post = [(k, c) for k, c in inc if k >= 0]
    out["d_duration"] = {"hours": rows,
                         "first_hour_ge0_outage_ci_contains_placebo": next((k for k, c in post if c), None),
                         "first_hour_ge0_from_which_all_later_contain":
                             next((k for i, (k, _) in enumerate(post) if all(c for _, c in post[i:])), None)}

    # (5) share of the -6..+72 placebo-adjusted excess that falls in -2..+1
    a4, a79 = sums(w, ONSET, FLOOR), sums(w, tuple(range(-6, 73)), 0.0)
    (o, ob), (e, eb), (po, pob), (pe, peb) = (tot(W, a4[v]) for v in ("oo", "eo", "op", "ep"))
    (O, Ob), (E, Eb), (PO, POb), (PE, PEb) = (tot(W, a79[v]) for v in ("oo", "eo", "op", "ep"))
    num, numb = o - e * po / pe, ob - eb * pob / peb
    den, denb = O - E * PO / PE, Ob - Eb * POb / PEb
    with np.errstate(divide="ignore", invalid="ignore"):
        out["e_onset_share"] = {"excess_-2_+1": pk(num, numb), "excess_-6_+72": pk(den, denb),
                                "share": pk(num / den, numb / denb),
                                "raw_excess_-2_+1_O_minus_E": float(o - e), "raw_excess_-6_+72_O_minus_E": float(O - E)}

    # (6) per-event excess in -2..+1
    out["f_per_event_excess"] = per_event_excess(w, W, d.cuts["event_customers_out_sum_of_window_peaks"])

    # (7) any rescue in hours 0..+5 at events with >= 100,000 customers out
    st = sums(w, tuple(range(0, 6)), 0.0)
    sel = st["N"] >= 1e5
    Wb, one = W[:, sel], np.ones(sel.sum())
    any_ = (st["oo"][sel] > 0.5).astype(float)
    p0 = 1 - np.exp(-st["eo"][sel])
    rho, rhob = st["op"].sum() / st["ep"].sum(), (W @ st["op"]) / (W @ st["ep"])
    p0r = 1 - np.exp(-st["eo"][sel] * rho)
    p0rb = 1 - np.exp(-st["eo"][sel][None, :] * rhob[:, None])
    dn_ = Wb.sum(1)
    out["g_any_rescue_0_5"] = {"events": int(sel.sum()), "min_customers_out": 1e5, "hours": list(range(0, 6)),
                               "observed_share_ge1": pk(any_ @ one / sel.sum(), (Wb @ any_) / dn_),
                               "expected_under_E": pk(p0.mean(), (Wb @ p0) / dn_),
                               "expected_under_E_times_rho_pl": pk(p0r.mean(), (Wb * p0rb).sum(1) / dn_)}

    # (8) onset-window rescues as a multiple of the expected count of the preceding 24 hours
    d24 = sums(w, tuple(range(-24, 0)), 0.0)
    E24, E24b = tot(W, d24["eo"])
    with np.errstate(divide="ignore", invalid="ignore"):
        out["h_multiple_of_day"] = {"expected_24h_before": float(E24), "onset_observed": float(o),
                                    "observed_over_expected_day": pk(o / E24, ob / E24b),
                                    "excess_over_expected_day": pk((o - e * po / pe) / E24, (ob - eb * pob / peb) / E24b)}

    # (9) sensitivities: null-record rule, hazard-matched comparison, clean onset, instruments T and G
    sens = {}
    for tag, keep, seed in (("null_record_rule_pm24", ~d.flags["null_flag_pm24"], "null_exclusion"),
                            ("hazard_matched_placebo", d.flags["hazard_matched_keep"], "hazard_matched"),
                            ("clean_onset", ~(isO & d.flags["clean_onset_violation_ge_1pct"]), "clean_onset")):
        wk = w.keep(keep)
        sens[tag] = {**sr_and_abs(wk, boot_weights(wk.n_events, C1_SEEDS[seed]), FLOOR),
                     "outage_windows": int(wk.isO.sum()), "placebo_windows": int((~wk.isO).sum())}
    y4 = d.Y[:, k4].sum(1)
    for inst in ("T", "G"):
        # The shipped expectation for T and G is the frozen four-hour window sum; the estimators only use that sum, so it
        # is carried in one column (all-or-nothing finite: a window without finite hours contributes nothing).
        fin = d.nfin[inst + "4"] == 4
        Xi = np.full((d.n, len(KS)), np.nan)
        Si = np.full((d.n, len(KS)), np.nan)
        Xi[fin, 22] = y4[fin] - d.E[inst + "4"][fin]
        Si[fin, 22] = d.E[inst + "4"][fin]
        Xi[fin, 23:26], Si[fin, 23:26] = 0.0, 0.0
        sens[f"instrument_{inst}"] = sr_and_abs(Wins(d.event, d.isO, d.hod, d.peak, Xi, Si), W, FLOOR)
    out["i_sensitivities"] = sens
    return out, (w, W, s)


def per_event_excess(w, W, size_cuts):
    s = sums(w, ONSET, FLOOR)
    one = np.ones((1, len(s["oo"])))
    rho, rhob = (one @ s["op"]) / (one @ s["ep"]), (W @ s["op"]) / (W @ s["ep"])

    def summ(sel):
        x0 = s["oo"][sel] - s["eo"][sel] * rho[0]
        xb = s["oo"][sel][None, :] - s["eo"][sel][None, :] * rhob[:, None]
        w1, Wb = one[:, sel], W[:, sel]
        out = {"events": int(sel.sum())}
        for tag, q in (("median", 0.5), ("q25", 0.25), ("q75", 0.75), ("q90", 0.9)):
            b = np.array([wquantile(xb[i], Wb[i:i + 1], q)[0] for i in range(len(Wb))])
            out[tag] = pk(wquantile(x0, w1, q)[0], b)
        for tag, c in (("share_ge_1", 1.0), ("share_ge_5", 5.0)):
            with np.errstate(divide="ignore", invalid="ignore"):
                out[tag] = pk((x0 >= c).mean(), ((xb >= c) * Wb).sum(1) / Wb.sum(1))
        out["total"] = float(x0.sum())
        return out

    t = tertile(s["N"], size_cuts)
    res = {"all": summ(np.ones(len(t), bool)), "size_cuts_event_customers_out": size_cuts}
    for j, tag in enumerate(("T1_small", "T2_mid", "T3_large")):
        res[tag] = summ(t == j)
    return res


def c1_extended(d, parts, checks):
    """Per-event table and leave-one-event-out values against post-unseal/checks.json and loeo-bounds.json."""
    w, W, s = parts
    out = {}
    tab = {str(r["event_id"]): r for r in checks["C1"]["per_event"]["table"]}
    mine = {}
    for j, ev in enumerate(w.ev):
        mine[str(ev)] = {"outage_O": float(s["oo"][j]), "outage_E": float(s["eo"][j]), "placebo_O": float(s["op"][j]),
                         "placebo_E": float(s["ep"][j]), "customers_out": float(s["N"][j])}
    n, bad = 0, []
    for ev, r in tab.items():
        for k in ("outage_O", "outage_E", "placebo_O", "placebo_E", "customers_out"):
            n += 1
            if abs(mine[ev][k] - r[k]) > 6e-5 + 1e-9 * abs(r[k]):      # the stored table is rounded to 4 decimals
                bad.append((ev, k, mine[ev][k], r[k]))
    out["per_event_table"] = {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad,
                              "note": "stored table is rounded to 4 decimals; tolerance 6e-5"}
    # shares behind "largest event holds x of the outage-window rescues"
    top = max(mine, key=lambda e: mine[e]["outage_O"])
    pe = checks["C1"]["per_event"]
    out["largest_event"] = {"event_id": top, "outage_O": mine[top]["outage_O"],
                            "share_of_outage_O": mine[top]["outage_O"] / sum(v["outage_O"] for v in mine.values()),
                            "stored_share": pe["top1_share_outage_O"],
                            "pass": abs(mine[top]["outage_O"] / sum(v["outage_O"] for v in mine.values())
                                        - pe["top1_share_outage_O"]) < 1e-9}
    # leave-one-event-out point estimates (exact sums), against the stored list
    loo = {r["event_id"]: r for r in checks["C1"]["leave_one_event_out"]["all"]}
    n, bad, loeo_pts = 0, [], []
    for ev in w.ev:
        sub = w.keep(w.event != ev)
        st = sums(sub, ONSET, FLOOR)
        Wsub = boot_weights(sub.n_events, C1_SEEDS["main"])
        rr, aa = sr_stats(st, Wsub, bca=False), abs_stats(st, Wsub, bca=False)
        loeo_pts.append((str(ev), rr["est"], aa["est"], rr["pct"], aa["pct"]))
        for key, v in (("SR", rr["est"]), ("A", aa["est"])):
            n += 1
            if abs(v - loo[str(ev)][key]) > 1e-9 * max(1.0, abs(v)):
                bad.append((str(ev), key, v, loo[str(ev)][key]))
    out["leave_one_event_out_points"] = {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad}
    return out, loeo_pts


def loeo_intervals(loeo_pts, bounds):
    """Leave-one-event-out intervals. The stored file was computed from per-event sums rounded to 4 decimals and states a
    0.01 tolerance against results.json, so agreement is required within 0.01 here."""
    stored = {r["event_id"]: r for r in bounds["all"]}
    n, bad, r1, r2 = 0, [], True, True
    for ev, sr, a, srci, aci in loeo_pts:
        r = stored[ev]
        for v, u in ((sr, r["SR"]), (a, r["A"]), (srci[0], r["SR_ci95"][0]), (srci[1], r["SR_ci95"][1]),
                     (aci[0], r["A_ci95"][0]), (aci[1], r["A_ci95"][1])):
            n += 1
            if abs(v - u) > 0.01:
                bad.append((ev, v, u))
        r1 &= srci[0] > R1_BOUND
        r2 &= aci[0] >= R2_BOUND
    return {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad, "all_R1_prime_met": bool(r1),
            "all_R2_prime_met": bool(r2), "stored_all_R1_prime_met": bounds["summary"]["all_R1_prime_met"],
            "stored_all_R2_prime_met": bounds["summary"]["all_R2_prime_met"], "tolerance": 0.01}


# ---------------------------------------------------------------------------------------------------- C2
class C2:
    """C2-confirm units: per-hour observed/expected (hourly table) and dose per onset (onsets table)."""

    def __init__(self, root):
        base = root / V2 / "C2"
        h = read_table(base / "confirm-hourly.csv")
        ex = read_table(base / "confirm-expected.csv")
        assert h["onset_id"] == ex["onset_id"] and h["k"] == ex["k"], "hourly and frozen expected tables disagree on keys"
        self.E_frozen = np.array([fnum(x) for x in ex["E"]])
        self.E = np.array([fnum(x) for x in h["E"]])
        self.O = np.array([fnum(x) for x in h["O"]])
        self.h = h
        self.k = np.array(h["k"], int)
        o = read_table(base / "onsets.csv")
        self.dose = {}
        for fips, ts, D, share in zip(o["fips"], o["onset_local"], o["D"], o["dose_share"]):
            self.dose[f"outage|{int(float(fips))}|{ts[:10]}T{ts[11:16]}"] = (float(D), float(share))

    def units(self, sources=None):
        """Per-unit four-hour sums (O4, E4, usable hours), outage onsets and controls, ordered by onset id."""
        acc = {}
        for i in np.flatnonzero(np.isin(self.k, ONSET)):
            u = acc.setdefault(self.h["onset_id"][i], {"kind": self.h["kind"][i], "source": self.h["source"][i],
                                                       "fips": int(self.h["fips"][i]), "onset_local": self.h["onset_local"][i],
                                                       "O4": 0.0, "E4": 0.0, "n4": 0})
            if np.isfinite(self.O[i]) and np.isfinite(self.E[i]):
                u["O4"] += self.O[i]
                u["E4"] += self.E[i]
                u["n4"] += 1
        on, ct = [], []
        for oid in sorted(acc):
            u = {"onset_id": oid, **acc[oid]}
            if sources is not None and u["source"] not in sources:
                continue
            if u["kind"] == "outage":
                if oid not in self.dose:
                    raise ValueError("outage onset without a dose")
                u["D"], u["dose_share"] = self.dose[oid]
                on.append(u)
            else:
                ct.append(u)
        return [u for u in on if u["n4"] > 0], [u for u in ct if u["n4"] > 0]


def c2_arrays(on, ct):
    f = lambda L, k: np.array([u[k] for u in L], float)                                   # noqa: E731
    A = {"on": {k: f(on, k) for k in ("O4", "E4", "D", "dose_share")}, "ct": {k: f(ct, k) for k in ("O4", "E4")}}
    A["on"]["source"], A["ct"]["source"] = np.array([u["source"] for u in on]), np.array([u["source"] for u in ct])
    A["on"]["cluster"] = np.array([f"{u['source']}|{u['fips']}|{u['onset_local'][:10]}" for u in on], dtype=str)
    A["ct"]["cluster"] = np.array([f"ctrl|{i}" for i in range(len(ct))], dtype=str)
    return A


def c2_weights(A, seed, nb=NB):
    """Stratified bootstrap: within each source, outage clusters (county x local day of onset) and controls are
    resampled separately with replacement; outage sources first, then control sources, each in sorted order."""
    rng = np.random.default_rng(seed)
    res = []
    for g in (A["on"], A["ct"]):
        W = np.zeros((nb, len(g["source"])))
        for s in sorted(set(g["source"])):
            m = g["source"] == s
            u, inv = np.unique(g["cluster"][m], return_inverse=True)
            draw = rng.integers(0, len(u), size=(nb, len(u)))
            cw = np.zeros((nb, len(u)))
            np.add.at(cw, (np.repeat(np.arange(nb), len(u)), draw.ravel()), 1.0)
            W[:, m] = cw[:, inv]
        res.append(W)
    return res


def c2_groups(A):
    e = {s: A["ct"]["E4"][A["ct"]["source"] == s].sum() for s in sorted(set(A["ct"]["source"]))}
    return {s: ("pooled" if v < POOL_E else s) for s, v in e.items()}


def c2_estimate(A, Won, Wct, grp):
    g = np.array([grp[s] for s in A["ct"]["source"]])
    res = {}
    for lab in sorted(set(g)):
        m = g == lab
        with np.errstate(divide="ignore", invalid="ignore"):
            res[lab] = (Wct[:, m] @ A["ct"]["O4"][m]) / (Wct[:, m] @ A["ct"]["E4"][m])
    rho = {s: res[grp[s]] for s in grp}
    miss = sorted(set(A["on"]["source"]) - set(rho))
    if miss:
        raise ValueError(f"no controls for sources {miss}")
    R = np.stack([rho[s] for s in A["on"]["source"]], axis=1)
    adj = R * A["on"]["E4"][None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        Ab = 1e5 * (Won * (A["on"]["O4"][None, :] - adj)).sum(1) / (Won @ A["on"]["D"])
        SRb = (Won @ A["on"]["O4"]) / (Won * adj).sum(1)
    return Ab, SRb, rho


def c2_stats(A, seed, bca=True):
    grp = c2_groups(A)
    n_on, n_ct = len(A["on"]["source"]), len(A["ct"]["source"])
    A0, SR0, rho0 = c2_estimate(A, np.ones((1, n_on)), np.ones((1, n_ct)), grp)
    Won, Wct = c2_weights(A, seed)
    Ab, SRb, _ = c2_estimate(A, Won, Wct, grp)
    out = {"A_CAD_per_100k": {"est": float(A0[0]), "ci95": pct_ci(Ab), "nonfinite_boot": int((~np.isfinite(Ab)).sum())},
           "SR_CAD": {"est": float(SR0[0]), "ci95": pct_ci(SRb)},
           "rho_ctrl": {s: float(v[0]) for s, v in rho0.items()}, "rho_groups": grp,
           "outage_onsets": n_on, "outage_clusters": int(len(np.unique(A["on"]["cluster"]))), "controls": n_ct,
           "sum_D": float(A["on"]["D"].sum()), "outage_O": float(A["on"]["O4"].sum()), "outage_E": float(A["on"]["E4"].sum()),
           "control_O": float(A["ct"]["O4"].sum()), "control_E": float(A["ct"]["E4"].sum()), "resamples": NB, "seed": seed}
    if bca:
        uo, uc = np.unique(A["on"]["cluster"]), np.unique(A["ct"]["cluster"])
        Wo = np.vstack([(A["on"]["cluster"][None, :] != uo[:, None]).astype(float), np.ones((len(uc), n_on))])
        Wc = np.vstack([np.ones((len(uo), n_ct)), (A["ct"]["cluster"][None, :] != uc[:, None]).astype(float)])
        jA, jS, _ = c2_estimate(A, Wo, Wc, grp)
        out["A_CAD_per_100k"]["ci95_bca"] = [nan_to_none(v) for v in bca_ci(A0[0], Ab, jA)]
        out["SR_CAD"]["ci95_bca"] = [nan_to_none(v) for v in bca_ci(SR0[0], SRb, jS)]
    return out


def c2_replay(d, cal):
    on, ct = d.units()
    A = c2_arrays(on, ct)
    st = c2_stats(A, C2_SEED)
    lo = st["A_CAD_per_100k"]["ci95" if cal["rule"]["interval"] == "percentile" else "ci95_bca"][0]
    whole = [u for u in on if u["dose_share"] >= 1.0]
    sec = {"SR_CAD": st["SR_CAD"], "whole_county_dispatch_areas": c2_stats(c2_arrays(whole, ct), C2_SEED + 1, bca=False)
           if whole else None, "per_city": {}}
    for i, s in enumerate(sorted({u["source"] for u in on})):
        sec["per_city"][s] = c2_stats(c2_arrays([u for u in on if u["source"] == s], ct), C2_SEED + 2 + i, bca=False)
    return {"interval": cal["rule"]["interval"], "seed": C2_SEED, "primary": st,
            "rules": {"R3_A_CAD_lower_gt_0": bool(lo is not None and np.isfinite(lo) and lo > 0)}, "secondaries": sec}, (on, ct)


def c2_extended(d, on, ct, checks):
    """Per-agency table and leave-one-agency-out point estimates against post-unseal/checks.json."""
    out = {}
    st = c2_stats(c2_arrays(on, ct), C2_SEED, bca=False)
    grp = st["rho_ctrl"]
    n, bad = 0, []
    for r in checks["C2"]["per_source"]:
        us = [u for u in on if u["source"] == r["source"]]
        O = sum(u["O4"] for u in us)
        adj = sum(grp[u["source"]] * u["E4"] for u in us)
        D = sum(u["D"] for u in us)
        for key, v in (("onsets", len(us)), ("O", O), ("adjE", adj), ("excess", O - adj), ("D", D)):
            n += 1
            if abs(v - r[key]) > 6e-5 + 1e-9 * abs(r[key]):               # stored values rounded to 4 decimals
                bad.append((r["source"], key, v, r[key]))
    out["per_source_table"] = {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad}
    n, bad = 0, []
    for r in checks["C2"]["leave_one_source_out"]:
        a = c2_arrays([u for u in on if u["source"] != r["left_out"]], [u for u in ct if u["source"] != r["left_out"]])
        s2 = c2_stats(a, C2_SEED, bca=False)
        for key, v, u in (("A_CAD", s2["A_CAD_per_100k"]["est"], r["A_CAD"]), ("SR_CAD", s2["SR_CAD"]["est"], r["SR_CAD"]),
                          ("onsets", s2["outage_onsets"], r["onsets"])):
            n += 1
            if abs(v - u) > 1e-9 * max(1.0, abs(u)):
                bad.append((r["left_out"], key, v, u))
    out["leave_one_source_out"] = {"numbers_compared": n, "mismatches": bad, "pass": n > 0 and not bad}
    return out


# ---------------------------------------------------------------------------------------------------- integrity
OTS_MAGIC = b"\x00OpenTimestamps\x00\x00Proof\x00\xbf\x89\xe2\xe8\x84\xe8\x92\x94"
OTS_BITCOIN, OTS_PENDING = b"\x05\x88\x96\x0d\x73\xd7\x19\x01", b"\x83\xdf\xe3\x0d\x2e\xf9\x0c\x8e"


def ots_walk(data):
    """Parse an OpenTimestamps proof and evaluate every commitment path from the file digest. Returns
    (digest, [(kind, detail, final message bytes)]). Only sha256 / append / prepend operations are evaluated."""
    pos = [0]

    def rd(n):
        if pos[0] + n > len(data):
            raise ValueError("truncated proof")
        b = data[pos[0]:pos[0] + n]
        pos[0] += n
        return b

    def varuint():
        v, sh = 0, 0
        while True:
            c = rd(1)[0]
            v |= (c & 0x7F) << sh
            sh += 7
            if not c & 0x80:
                return v

    def varbytes():
        return rd(varuint())

    if rd(len(OTS_MAGIC)) != OTS_MAGIC:
        raise ValueError("not an OpenTimestamps proof")
    version = varuint()
    optag = rd(1)[0]
    size = {0x08: 32, 0x02: 20, 0x03: 20, 0x67: 32}[optag]
    digest = rd(size)
    found = []

    def node(msg, depth):
        if depth > 400:
            raise ValueError("proof too deep")
        tag = rd(1)[0]
        while tag == 0xFF:
            one(rd(1)[0], msg, depth)
            tag = rd(1)[0]
        one(tag, msg, depth)

    def one(tag, msg, depth):
        if tag == 0x00:
            att = rd(8)
            payload = varbytes()
            if att == OTS_BITCOIN:
                p, v, sh = 0, 0, 0
                while True:
                    c = payload[p]
                    v |= (c & 0x7F) << sh
                    sh += 7
                    p += 1
                    if not c & 0x80:
                        break
                found.append(("bitcoin", {"height": v}, msg))
            elif att == OTS_PENDING:
                found.append(("pending", {"calendar": payload[1:].decode("utf-8", "replace")}, msg))
            else:
                found.append(("other", {"tag": att.hex()}, msg))
        elif tag == 0xF0:
            node(msg + varbytes(), depth + 1)
        elif tag == 0xF1:
            node(varbytes() + msg, depth + 1)
        elif tag == 0x08:
            node(hashlib.sha256(msg).digest(), depth + 1)
        elif tag == 0x02:
            node(hashlib.sha1(msg).digest(), depth + 1)
        else:
            raise ValueError(f"unsupported proof operation 0x{tag:02x}")

    node(digest, 0)
    return version, digest, found


def ots_local_check(manifest, proof, record):
    """Does the proof commit to the manifest digest, and do its Bitcoin commitments end in the Merkle roots that the
    timestamp record states? Local arithmetic only: no block header is fetched."""
    res = {"manifest_sha256": sha256_file(manifest), "ok": False, "attestations": []}
    try:
        _, digest, found = ots_walk(proof.read_bytes())
    except (ValueError, KeyError, IndexError) as e:
        res["error"] = str(e)
        return res
    res["proof_commits_to_manifest_digest"] = digest.hex() == res["manifest_sha256"]
    res["record_manifest_sha256_equal"] = record.get("manifest_sha256") == res["manifest_sha256"]
    stated = {a["height"]: a["merkle_root"] for a in record.get("bitcoin_attestations", [])}
    ok_all = bool(res["proof_commits_to_manifest_digest"] and res["record_manifest_sha256_equal"])
    for kind, info, msg in found:
        if kind == "bitcoin":
            root = stated.get(info["height"])
            hit = root is not None and root in (msg.hex(), msg[::-1].hex())
            res["attestations"].append({"kind": "bitcoin", "height": info["height"], "path_end": msg[::-1].hex(),
                                        "equals_root_in_record": bool(hit)})
            ok_all &= bool(hit)
        else:
            res["attestations"].append({"kind": kind, **info})
    res["bitcoin_attestations_found"] = sum(a["kind"] == "bitcoin" for a in res["attestations"])
    res["ok"] = bool(ok_all and res["bitcoin_attestations_found"] >= 1)
    return res


def integrity(root):
    out = {}
    man = root / V2 / "freeze-manifest-v2.txt"
    entries = [ln.split(maxsplit=1) for ln in man.read_text().splitlines() if ln.strip()]
    rec = jload(root / V2 / "timestamp-record.json")
    out["manifest"] = {"entries": len(entries), "entries_expected": rec.get("manifest_lines"),
                       "sha256": sha256_file(man), "sha256_in_timestamp_record": rec["manifest_sha256"]}
    out["manifest"]["pass"] = (len(entries) == 66 == rec.get("manifest_lines")
                               and out["manifest"]["sha256"] == rec["manifest_sha256"])
    shipped, missing, bad = [], [], []
    for sha, name in entries:
        p = root / name
        if not p.is_file():
            missing.append(name)
        elif sha256_file(p) == sha:
            shipped.append(name)
        else:
            bad.append(name)
    out["frozen_files"] = {"listed": len(entries), "shipped_and_matching": len(shipped), "not_shipped": missing,
                           "shipped_but_different": bad, "pass": not bad and len(shipped) + len(missing) == len(entries)}
    cf = jload(root / V2 / "code-freeze.json")
    in_manifest = {n: s for s, n in entries}
    listed = dict(cf["files"])
    listed[f"{V2}/code-freeze.json"] = sha256_file(root / V2 / "code-freeze.json")
    out["code_freeze_equals_manifest"] = {"pass": listed == in_manifest, "files": len(cf["files"])}
    locks = {}
    for blk in ("C1", "C2"):
        lk = jload(root / V2 / blk / "unseal.lock")
        locks[blk] = {"started_utc": lk["started_utc"], "completed_utc": lk.get("completed_utc"), "ok": bool(lk.get("ok")),
                      "freeze_sha256_matches_code_freeze": lk["freeze_sha256"] == sha256_file(root / V2 / "code-freeze.json")}
    locks["pass"] = all(v["ok"] and v["freeze_sha256_matches_code_freeze"] for v in locks.values())
    out["run_locks"] = locks
    out["timestamp_proof"] = ots_local_check(man, root / (V2 + "/freeze-manifest-v2.txt.ots"), rec)
    v1 = root / "experiments/derived/confirm/freeze-manifest.txt"
    if v1.is_file() and (v1.parent / "freeze-manifest.txt.ots").is_file():
        out["timestamp_proof_test1"] = ots_local_check(v1, v1.parent / "freeze-manifest.txt.ots",
                                                       jload(v1.parent / "timestamp-record.json"))
    prov = root / "replay" / "inputs" / "c1_window_inputs.provenance.json"
    if prov.is_file():
        p = jload(prov)
        got = {n: sha256_file(root / "replay" / "inputs" / n) for n in p["outputs"]}
        out["compact_inputs"] = {"pass": all(got[n] == p["outputs"][n]["sha256"] for n in got), "files": sorted(got)}
    cm = root / "completeness-manifest.json"
    if cm.is_file():
        inv = jload(cm)["frozen_files"]
        by_path, mhash = {r["path"]: r for r in inv}, {n: s for s, n in entries}
        wrong = [n for n in mhash if n not in by_path or by_path[n]["manifest_sha256"] != mhash[n]
                 or bool(by_path[n]["shipped"]) != (n in shipped)]
        out["completeness_manifest"] = {"pass": not wrong and len(inv) == len(entries), "entries": len(inv), "disagreements": wrong}
    sums = root / "SHA256SUMS"
    if sums.is_file():
        listed, bad_sum, absent = 0, [], []
        for ln in sums.read_text().splitlines():
            if not ln.strip():
                continue
            h, name = ln.split(None, 1)
            name = name.lstrip("*").strip()
            listed += 1
            q = root / name
            if not q.is_file():
                absent.append(name)
            elif sha256_file(q) != h:
                bad_sum.append(name)
        out["sha256sums"] = {"pass": not bad_sum and not absent, "listed": listed, "different": bad_sum, "absent": absent}
    return out


# ---------------------------------------------------------------------------------------------------- driver
def fmt_ci(q, d=4):
    f = lambda v: "NA" if v is None else f"{v:.{d}f}"                                      # noqa: E731
    return f"{f(q['est'])} [{f(q['ci95'][0])}, {f(q['ci95'][1])}]"


def main(argv=None):
    ap = argparse.ArgumentParser(description="OLERS standalone endpoint replay (local, offline).")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                    help="root of the extracted supplement (default: parent of replay/)")
    ap.add_argument("--json", type=Path, help="also write the full machine-readable report here")
    ap.add_argument("--only", choices=("integrity", "c1", "c2"), help="run one block only")
    a = ap.parse_args(argv)
    root, t0 = a.root.resolve(), time.time()
    rep = {"environment": {"python": platform.python_version(), "numpy": np.__version__, "platform": platform.system(),
                           "tested": TESTED, "tolerance": {"rtol": RTOL, "atol": ATOL}}, "checks": []}
    status = {}

    def add(name, ok, detail=""):
        status[name] = bool(ok)
        rep["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail else ""))

    print(f"OLERS endpoint replay  |  Python {platform.python_version()}  NumPy {np.__version__}  |  root {root}")
    run = lambda blk: a.only in (None, blk)                                              # noqa: E731

    if run("integrity"):
        print("\n[1] Integrity of the shipped files (hashes against the freeze manifest; proof arithmetic)")
        ig = rep["integrity"] = integrity(root)
        m, ff = ig["manifest"], ig["frozen_files"]
        add("manifest has 66 entries and its digest equals the timestamp record", m["pass"], f"sha256 {m['sha256'][:16]}...")
        add("every shipped frozen file matches its manifest hash", ff["pass"],
            f"{ff['shipped_and_matching']} of {ff['listed']} shipped and matching, {len(ff['not_shipped'])} not shipped, "
            f"{len(ff['shipped_but_different'])} different")
        add("code-freeze.json lists exactly the other 65 manifest entries", ig["code_freeze_equals_manifest"]["pass"])
        add("C1 and C2 run locks complete and point at this code-freeze.json", ig["run_locks"]["pass"],
            "self-recorded local files; not an independent access record")
        tp = ig["timestamp_proof"]
        add("timestamp proof commits to the manifest digest; its Bitcoin path ends in the recorded Merkle root", tp["ok"],
            "local arithmetic only; no block header fetched; says nothing about when outcomes were first read")
        if "timestamp_proof_test1" in ig:
            add("Test 1 timestamp proof: same local check", ig["timestamp_proof_test1"]["ok"])
        if "compact_inputs" in ig:
            add("compact replay inputs match their provenance record", ig["compact_inputs"]["pass"])
        if "completeness_manifest" in ig:
            add("completeness-manifest.json agrees with the freeze manifest and with the files present",
                ig["completeness_manifest"]["pass"], f"{ig['completeness_manifest']['entries']} entries")
        if "sha256sums" in ig:
            add("every file listed in SHA256SUMS is present and unchanged", ig["sha256sums"]["pass"],
                f"{ig['sha256sums']['listed']} files")
        if ff["not_shipped"]:
            print(f"      frozen entries not shipped here ({len(ff['not_shipped'])}; hashes only): "
                  + "; ".join(ff["not_shipped"]))

    checks = jload(root / V2 / "post-unseal" / "checks.json") if run("c1") or run("c2") else None
    if run("c1"):
        print("\n[2] C1 (2019 NFIRS onset surge): recomputation against C1/results.json")
        d = C1(root)
        cons = d.consistency()
        add("compact hourly table agrees with the frozen expected sums (hours -2..+1 and 0..+5)",
            all(v["finite_counts_equal"] and v["max_rel_diff_sum"] < 1e-6 for v in cons.values()),
            f"max relative difference {max(v['max_rel_diff_sum'] for v in cons.values()):.1e}")
        res, parts = c1_replay(d)
        stored = jload(root / V2 / "C1" / "results.json")
        cmp_ = compare(res, stored)
        rep["c1"] = {"replayed": res, "comparison": cmp_}
        p = res["primary"]
        print(f"      SR  {fmt_ci(p['SR'], 3)}   BCa {p['SR']['ci95_bca'][0]:.3f}-{p['SR']['ci95_bca'][1]:.3f}"
              f"   P(SR=1) {p['SR']['p_two_sided_SR_eq_1']:.4g}")
        print(f"      A   {fmt_ci(p['A_per_100k'], 3)} per 100,000 customers out   BCa "
              f"{p['A_per_100k']['ci95_bca'][0]:.3f}-{p['A_per_100k']['ci95_bca'][1]:.3f}")
        print(f"      outage O/E {p['outage_O']:.0f}/{p['outage_E']:.4f}   comparison O/E {p['placebo_O']:.0f}/"
              f"{p['placebo_E']:.4f}   customers out {p['customers_out']:,.1f}   events {res['events']}  windows "
              f"{res['windows']['outage']}+{res['windows']['placebo']}")
        add("C1 primary SR, A, intervals, P value, R1' and R2' reproduce", compare(
            {k: res[k] for k in ("primary", "rules")}, stored)["pass"])
        skipped = not_recomputed(res, stored)
        cmp_["not_recomputed"] = skipped
        add(f"C1 results.json: {cmp_['numbers_compared']} of {cmp_['numbers_compared'] + sum(skipped.values())} numeric entries "
            f"recomputed", cmp_["pass"], f"{len(cmp_['mismatches'])} mismatches; not recomputed: "
            + (", ".join(f"{k} ({v})" for k, v in skipped.items()) or "none"))
        for m in cmp_["mismatches"][:10]:
            print("        mismatch", m)
        ext, loeo_pts = c1_extended(d, parts, checks)
        for k, v in ext.items():
            add(f"C1 post hoc {k.replace('_', ' ')} vs post-unseal/checks.json", v["pass"],
                f"{v['numbers_compared']} numbers" if "numbers_compared" in v else "")
        lo = loeo_intervals(loeo_pts, jload(root / V2 / "post-unseal" / "loeo-bounds.json"))
        add("C1 post hoc leave-one-event-out intervals (within the stored file's 0.01 rounding tolerance)", lo["pass"],
            f"R1' met in all {len(loeo_pts)}: {lo['all_R1_prime_met']}; R2' met in all: {lo['all_R2_prime_met']}")
        rep["c1"]["extended"] = {**ext, "leave_one_event_out_intervals": lo}

    if run("c2"):
        print("\n[3] C2 (city dispatch calls): recomputation against C2/results.json")
        d2 = C2(root)
        rel = np.nanmax(np.abs(d2.E - d2.E_frozen) / np.maximum(1e-12, np.abs(d2.E_frozen)))
        add("expected counts in the hourly table equal the frozen expected table", rel < 1e-12, f"max relative difference {rel:.1e}")
        cal = jload(root / V2 / "C2" / "c2-calibration.json")
        res2, (on, ct) = c2_replay(d2, cal)
        stored2 = jload(root / V2 / "C2" / "results.json")
        cmp2 = compare(res2, stored2)
        rep["c2"] = {"replayed": res2, "comparison": cmp2}
        p = res2["primary"]
        print(f"      A_CAD  {fmt_ci(p['A_CAD_per_100k'], 3)} per 100,000 attributed customers out   BCa "
              f"{p['A_CAD_per_100k']['ci95_bca'][0]:.3f}-{p['A_CAD_per_100k']['ci95_bca'][1]:.3f}")
        print(f"      SR_CAD {fmt_ci(p['SR_CAD'], 3)}   outage O/E {p['outage_O']:.0f}/{p['outage_E']:.3f}   control O/E "
              f"{p['control_O']:.0f}/{p['control_E']:.3f}   onsets {p['outage_onsets']}  controls {p['controls']}")
        add("C2 primary A_CAD, SR_CAD, intervals and R3' reproduce", compare(
            {k: res2[k] for k in ("primary", "rules")}, stored2)["pass"])
        skipped2 = not_recomputed(res2, stored2)
        cmp2["not_recomputed"] = skipped2
        add(f"C2 results.json: {cmp2['numbers_compared']} of {cmp2['numbers_compared'] + sum(skipped2.values())} numeric entries "
            f"recomputed", cmp2["pass"], f"{len(cmp2['mismatches'])} mismatches; not recomputed: "
            + (", ".join(f"{k} ({v})" for k, v in skipped2.items()) or "none"))
        for m in cmp2["mismatches"][:10]:
            print("        mismatch", m)
        ext2 = c2_extended(d2, on, ct, checks)
        for k, v in ext2.items():
            add(f"C2 post hoc {k.replace('_', ' ')} vs post-unseal/checks.json", v["pass"], f"{v['numbers_compared']} numbers")
        rep["c2"]["extended"] = ext2
        print("      (the Montgomery sick-person counts and the NYC unoccupied-class estimate need call labels or raw calls; "
              "power_at_0.94 comes from the calibration simulation)")

    print("\nScope. Recomputed here: the arithmetic, resampling and intervals of the C1 and C2 endpoints from the shipped "
          "tables.\n  Taken from the shipped tables, not rebuilt: C1 expected counts (frozen model and 2019 panels are not "
          "shipped), C1 observed counts\n  (extracted from the shipped incident-row table by replay/derive_c1_window_hours.py), "
          "C2 observed counts (unseal output).\n  Not touched: Test 1 three-day estimates, forecasts, calibration simulations "
          "and the post hoc revision analyses (stored outputs only).\n  This is a replay on the same data, not an independent "
          "replication, and it cannot show when outcome data were first read.")

    ok = all(status.values()) and bool(status)
    rep["summary"] = {"all_pass": ok, "checks": len(status), "failed": [k for k, v in status.items() if not v],
                      "seconds": round(time.time() - t0, 1)}
    print(f"\nRESULT: {'ALL CHECKS PASSED' if ok else 'FAILURES: ' + '; '.join(rep['summary']['failed'])}  "
          f"({len(status)} checks, {rep['summary']['seconds']} s)")
    if a.json:
        a.json.write_text(json.dumps(rep, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

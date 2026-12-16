"""V2 CALIBRATION (development 2022-2024 only): shared pieces for the C1 decision rules of the DRAFT
research/confirmatory-preregistration-v2.md, imported by v2_cal_d3.py, v2_cal_sim.py and v2_cal_write.py.

Surge ratio over hours -2..+1 around onset: SR = [sum O_out / sum E_out] / [sum O_pl / sum E_pl], pooled over the
outage (out) and placebo (pl) windows of a set of events; E = L-expected counts (muL). Each window's four-hour E is
floored at F: E_w -> max(E_w, F), applied to outage and placebo windows alike; a window with no usable hour in -2..+1
contributes nothing and is not floored. Event sums follow post_unseal_diag_d3.py operation for operation (per-event
hourly accumulation of the excess X = O - E and of E in window order, observed = X + E, sum over the four hours,
totals as ones @ a, bootstrap totals as W @ a); the floor is added as a per-event increment sum_w (max(E_w, F) - E_w),
which is exactly 0 at F = 0, so F = 0 reproduces D3 bit for bit. Intervals: event bootstrap, percentile
(strengthen.ci, non-finite resamples dropped) and BCa (confirm.bca, leave-one-event-out jackknife acceleration).
No NFIRS query; nothing here reads a 2019, B1 or B2 outcome.
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import post_unseal_diag_common as D  # noqa: E402

C, S = D.C, D.S
SEED = D.SEED
NB = 2000
K4 = np.arange(-2, 2)
FLOORS = (0.0, 0.01, 0.02, 0.05)
FLOOR_CHOICES = (0.01, 0.02, 0.05)
FPR_MAX = 0.06
R1_BOUND, R2_BOUND = 1.0, 3.0
LABEL = ("V2 CALIBRATION, development 2022-2024 only (no 2019, B1 or B2 outcome read); sets the floor F and the "
         "interval type of the DRAFT v2 preregistration by its rule before freezing")
OUT = os.path.join(C.DERIVED, "confirm-v2", "calibration")
XV = os.path.join(C.SCR, "confirm-v2", "calibration")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(D.jsonable(obj), f, indent=1)
    os.replace(path + ".tmp", path)


def event_sums(X4, M4, ei, isO, n_ev):
    """Per-event sums over the four hours in d3's order: outage observed and expected, placebo observed and expected;
    plus each window's four-hour expected count and whether it has a usable hour."""
    x, m = np.nan_to_num(X4), np.nan_to_num(M4)
    h = x.shape[1]
    XO, MO, XP, MP = (np.zeros((n_ev, h)) for _ in range(4))
    np.add.at(XO, ei[isO], x[isO])
    np.add.at(MO, ei[isO], m[isO])
    np.add.at(XP, ei[~isO], x[~isO])
    np.add.at(MP, ei[~isO], m[~isO])
    return {"oo": (XO + MO).sum(1), "eo": MO.sum(1), "op": (XP + MP).sum(1), "ep": MP.sum(1),
            "Ew": m.sum(1), "has": (np.isfinite(X4) & np.isfinite(M4)).any(1)}


def floored(es, ei, isO, n_ev, F):
    """Event expected counts (outage, placebo) with every usable window's four-hour E floored at F."""
    if F <= 0:
        return es["eo"], es["ep"]
    d = np.where(es["has"], np.maximum(es["Ew"], F) - es["Ew"], 0.0)
    return es["eo"] + np.bincount(ei[isO], d[isO], n_ev), es["ep"] + np.bincount(ei[~isO], d[~isO], n_ev)


def n_floored(es, isO, F):
    lo = es["has"] & (es["Ew"] < F)
    return int((lo & isO).sum()), int((lo & ~isO).sum())


def sr_stats(oo, eo, op, ep, W, bca=True):
    """SR, its bootstrap distribution, percentile and BCa 95% intervals, and the number of non-finite resamples."""
    one = np.ones(len(oo))
    o, e, po, pe = one @ oo, one @ eo, one @ op, one @ ep
    with np.errstate(divide="ignore", invalid="ignore"):
        est = (o / e) / (po / pe)
        boot = ((W @ oo) / (W @ eo)) / ((W @ op) / (W @ ep))
        jack = ((o - oo) / (e - eo)) / ((po - op) / (pe - ep))
    pct = S.ci(boot)
    iv = C.bca(est, boot, jack)[0] if bca else [None, None]
    nan = lambda v: np.nan if v is None else float(v)  # noqa: E731
    return {"est": float(est), "boot": boot, "pct": [nan(v) for v in pct], "bca": [nan(v) for v in iv],
            "nonfinite_boot": int((~np.isfinite(boot)).sum()), "totals": (float(o), float(e), float(po), float(pe))}

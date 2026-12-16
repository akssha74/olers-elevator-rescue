"""CONFIRM-v2 C2 estimand (research/confirmatory-preregistration-v2.md, 'C2 endpoint'), called unchanged by the
calibration (v2_c2_calibrate.py) and by the runner (confirm_v2.py unseal_C2).

Units: outage onsets (kind 'outage', dose D = attributed customers out) and control onsets (kind 'control'), each with
per-hour observed O and expected E over hours k = -2..+1; an hour counts only if both are finite.
  rho_ctrl[s] = sum O / sum E over source s's controls; sources whose control sum E < 5 share the pooled ratio of
                every such source's controls (pooling fixed from the point-estimate sums of E, known before any O).
  A_CAD       = 1e5 * sum over outage onsets (O - E * rho_ctrl[source]) / sum D
  SR_CAD      = sum O / sum (E * rho_ctrl[source]) over outage onsets
Stratified bootstrap: within each source, outage clusters (county x local calendar day of onset) and controls are
resampled separately with replacement, 2,000 resamples; every sum above recomputed per resample. Percentile interval
(strengthen.ci); BCa with leave-one-cluster-out jackknife acceleration (confirm.bca) reported alongside.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
from v2_c2_common import C2D  # noqa: E402

C, S = V.C, V.S
ONSET = (-2, -1, 0, 1)
POOL_E = 5.0
NB = 2000


def unit_sums(hourly, ks=ONSET):
    """hourly: onset_id, k, O, E (+ unit columns) -> one row per unit with O4, E4 and usable hours."""
    h = hourly[hourly.k.isin(ks)].copy()
    ok = np.isfinite(h.O.values) & np.isfinite(h.E.values)
    h["O4"], h["E4"], h["n4"] = np.where(ok, h.O, 0.0), np.where(ok, h.E, 0.0), ok.astype(int)
    keys = [c for c in ("onset_id", "kind", "role", "source", "fips", "onset_local") if c in h.columns]
    return h.groupby(keys, sort=True, as_index=False)[["O4", "E4", "n4"]].sum()


def doses():
    on = pd.read_csv(os.path.join(C2D, "onsets.csv"), parse_dates=["onset_local"])
    on["onset_id"] = [f"outage|{r.fips}|{r.onset_local:%Y-%m-%dT%H:%M}" for r in on.itertuples()]
    return on.set_index("onset_id")[["D", "dose_share", "peak"]]


def split_units(u):
    """unit table -> (outage onsets with D, dose_share, peak; controls), each without units that have no usable
    onset hour (E undefined or every count missing), whose dose then leaves the denominator too."""
    on = u[u.kind == "outage"].join(doses(), on="onset_id")
    if on.D.isna().any():
        raise ValueError("outage onset without a dose")
    ct = u[u.kind == "control"]
    return on[on.n4 > 0].reset_index(drop=True), ct[ct.n4 > 0].reset_index(drop=True)


def rho_groups(ct):
    """source -> group label ('pooled' when the source's control sum E < 5)."""
    e = ct.groupby("source").E4.sum()
    return {s: ("pooled" if v < POOL_E else s) for s, v in e.items()}


def clusters(on, ct):
    """cluster ids: outage onsets by (source, county, local date); controls one per unit."""
    oc = (on.source.astype(str) + "|" + on.fips.astype(str) + "|"
          + pd.to_datetime(on.onset_local).dt.strftime("%Y-%m-%d")).to_numpy(dtype=str)
    cc = np.array([f"ctrl|{i}" for i in range(len(ct))])
    return oc, cc


def boot_weights(on, ct, seed, nb=NB):
    """(W_on, W_ct): (nb, n) resample counts, clusters drawn with replacement within source and kind."""
    rng = np.random.default_rng(seed)
    oc, cc = clusters(on, ct)
    out = []
    for df, cid in ((on, oc), (ct, cc)):
        W = np.zeros((nb, len(df)))
        for s in sorted(df.source.unique()):
            m = (df.source == s).values
            u, inv = np.unique(cid[m], return_inverse=True)
            draw = rng.integers(0, len(u), size=(nb, len(u)))
            cw = np.zeros((nb, len(u)))
            np.add.at(cw, (np.repeat(np.arange(nb), len(u)), draw.ravel()), 1.0)
            W[:, m] = cw[:, inv]
        out.append(W)
    return out[0], out[1]


def _rho(ct, grp, wct):
    """per-source rho (vector over sources of ct in sorted order) for weights wct (nb, n_ct) -> dict source -> (nb,)."""
    g = ct.source.map(grp).values
    res = {}
    for lab in sorted(set(g)):
        m = g == lab
        with np.errstate(divide="ignore", invalid="ignore"):
            res[lab] = (wct[:, m] @ ct.O4.values[m]) / (wct[:, m] @ ct.E4.values[m])
    return {s: res[grp[s]] for s in grp}


def estimate(on, ct, W_on, W_ct, grp=None):
    """A_CAD and SR_CAD for weight matrices (rows = replicates; a row of ones = point estimate)."""
    grp = grp or rho_groups(ct)
    rho = _rho(ct, grp, W_ct)
    miss = sorted(set(on.source) - set(rho))
    if miss:
        raise ValueError(f"no controls for sources {miss}")
    R = np.stack([rho[s] for s in on.source], axis=1)
    adjE = R * on.E4.values[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        A = 1e5 * (W_on * (on.O4.values[None, :] - adjE)).sum(1) / (W_on @ on.D.values)
        SR = (W_on @ on.O4.values) / (W_on * adjE).sum(1)
    return A, SR, {s: v for s, v in rho.items()}


def jackknife(on, ct, grp):
    """Leave one outage cluster or one control out at a time -> (A, SR) arrays."""
    oc, cc = clusters(on, ct)
    uo, uc = np.unique(oc), np.unique(cc)
    W_on = np.vstack([(oc[None, :] != uo[:, None]).astype(float), np.ones((len(uc), len(on)))])
    W_ct = np.vstack([np.ones((len(uo), len(ct))), (cc[None, :] != uc[:, None]).astype(float)])
    A, SR, _ = estimate(on, ct, W_on, W_ct, grp)
    return A, SR


def stats(on, ct, seed, nb=NB, bca=True):
    """Point estimates, percentile (and BCa) 95% intervals of A_CAD and SR_CAD, per-source rho."""
    grp = rho_groups(ct)
    A0, SR0, rho0 = estimate(on, ct, np.ones((1, len(on))), np.ones((1, len(ct))), grp)
    W_on, W_ct = boot_weights(on, ct, seed, nb)
    Ab, SRb, _ = estimate(on, ct, W_on, W_ct, grp)
    nan = lambda v: np.nan if v is None else float(v)  # noqa: E731
    out = {"A_CAD_per_100k": {"est": float(A0[0]), "ci95": [nan(v) for v in S.ci(Ab)],
                              "nonfinite_boot": int((~np.isfinite(Ab)).sum())},
           "SR_CAD": {"est": float(SR0[0]), "ci95": [nan(v) for v in S.ci(SRb)]},
           "rho_ctrl": {s: float(v[0]) for s, v in rho0.items()}, "rho_groups": grp,
           "outage_onsets": int(len(on)), "outage_clusters": int(len(np.unique(clusters(on, ct)[0]))),
           "controls": int(len(ct)), "sum_D": float(on.D.sum()), "outage_O": float(on.O4.sum()),
           "outage_E": float(on.E4.sum()), "control_O": float(ct.O4.sum()), "control_E": float(ct.E4.sum()),
           "resamples": nb, "seed": seed}
    if bca:
        jA, jS = jackknife(on, ct, grp)
        out["A_CAD_per_100k"]["ci95_bca"] = [nan(v) for v in C.bca(A0[0], Ab, jA)[0]]
        out["SR_CAD"]["ci95_bca"] = [nan(v) for v in C.bca(SR0[0], SRb, jS)[0]]
    out["_boot"] = {"A": Ab, "SR": SRb}
    return out

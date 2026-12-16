"""EXPLORATORY analyses X1-X7 of research/exploratory-plan.md (development data only; never confirmation).

Outcome access: NFIRS type-353 counts (y) are read only at the analysis-window rows of the 2022-2024 pilot events
(scratch/analysis_windows.parquet, the rows E1 used): the y column is loaded once in `rows`, indexed at those rows and
discarded. No y is read for 2020-2021 event windows or for 2025. X7 uses EAGLE-I exposure, prior-year eligibility
aggregates (2024 NFIRS totals for 2025) and the pilot's event-level variation only.

usage: exploratory.py {rows|x1|x2|x3|x4|x5|x6|build25|x7|summary}   (run_exploratory.sh runs all under ledger.py)
  rows     pilot analysis rows + exposure decompositions -> scratch/exploratory/pilot_rows.parquet
  x1..x6   analyses on the cached rows; instrument G primary, T and L alongside
  build25  EAGLE-I 2025 county x UTC-hour means (exposure only) -> scratch/exploratory/eaglei_hourly/
  x7       exposure-only enumeration of 2020-2021 and 2025 events; projected interval widths and power
  summary  derived/exploratory/exploratory-summary.md from the step JSONs

Operational choices (fixed before running; repeated in each JSON under "choices"):
- Rows: the pilot E1 common rows (onset3, stock and all three instrument predictions finite): 37,148 rows, 150 events.
- Intervals: 2,000 event-bootstrap resamples, percentile; weights drawn as in estimate.ols_boot from
  default_rng(SEED), so X1 reproduces the pilot E1 intervals exactly. Within a step every model/tier/band shares the
  same event weights.
- Newly-out customers at hour h: d1_h = max(0, out_h - out_{h-1}); onset3_h = d1_h + d1_{h-1} + d1_{h-2}, so one
  newly-out customer enters onset3 in three consecutive hours and the excess per newly-out customer is 3 beta_on/1e4.
- u_c = ACS 2019-2023 B25024 housing units in structures of >= 20 units / EAGLE-I modelled county customers (MCC).
- X2: models share [1, stock/1e4] and add onset3/1e4 (A), onset3*u_c/1e4 (B), or both (C). Held-out prediction for a
  row of event e = mu + x'beta_(-e) (fit without e), floored at 1e-6; Poisson deviance of y against it. Leave-one-
  event-out is primary; grouped 10-fold (event folds) is a check; the u_c main effect, u_c <= 1 and a 0.1 x mu floor
  (added after the 1e-6 floor was seen to bind on Hurricane Beryl rows) are sensitivities.
- X3: county-level u_c tertiles and top decile over the analysis counties (unweighted); tier-specific beta_on
  from E1 on the tier's rows; excess per 100,000 newly-out customers = 30 beta_on.
- X4: first 24 h = county rows at 0..23 h after the county's first episode onset, inside the analysis window.
- X5: onset3 split by the local clock band of each increment's hour (00-06, 06-12, 12-18, 18-24).
- X6: excess on [1, stock6/1e4, d1_{h-k}/1e4 for k = 0..5], stock6 = customers out 6 h earlier.
- X7: pilot definitions reused unchanged (events.episodes, events.link, estimate.prep window rule). 2025 exposure is
  built from the EAGLE-I 2025 file with build_eaglei.build (same code as 2019-2024). 2025 eligibility uses 2024 NFIRS
  aggregates for the 650 candidate counties. Projections: (a) design scaling: pilot bootstrap deviations scaled by
  sqrt of the ratio of (X'X)^-1 diagonal elements (keeps the pilot's skewed shape; a normal approximation is also
  reported but fails the pilot self-check); (b) stratified event resampling: each block event is replaced by a
  pilot event drawn from the same pilot quartile of event design size (sum of onset3), 2,000 replicates.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DERIVED, SCR, SEED, counties, load_hourly, mcc  # noqa: E402
import estimate as est  # noqa: E402

OUT = os.path.join(DERIVED, "exploratory")
XS = os.path.join(SCR, "exploratory")
os.makedirs(OUT, exist_ok=True)
os.makedirs(XS, exist_ok=True)
LABEL = ("EXPLORATORY. Development data only (2022-2024 pilot events; 2020-2021 and 2025 exposure-only in X7). "
         "Informs the confirmatory preregistration; not confirmatory evidence.")
NB = 2000
INSTR = ["T", "G", "L"]
PRIM = "G"
ROWS = os.path.join(XS, "pilot_rows.parquet")
PANEL = os.path.join(SCR, "panel", "panel.parquet")
PRED = os.path.join(SCR, "panel", "predictions.parquet")
BANDS = ["00-06", "06-12", "12-18", "18-24"]
PILOT_E1_G = 0.013298953080401198


def _default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def save(obj, name):
    obj = {"label": LABEL, **obj}
    path = os.path.join(OUT, name)
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, indent=1, default=_default)
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


def ci(a):
    a = np.asarray(a, float)
    a = a[np.isfinite(a)]
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


def uc_series():
    c = counties().set_index("fips")
    cust = pd.Series(mcc())
    return (c.units20 / cust.reindex(c.index)).rename("uc")


# ----------------------------------------------------------------------------------------------- linear algebra
def gsuff(X, Y, gi, G):
    k, m = X.shape[1], Y.shape[1]
    XtX = np.zeros((G, k, k))
    XtY = np.zeros((G, k, m))
    for j in range(k):
        for l in range(j, k):
            v = np.bincount(gi, weights=X[:, j] * X[:, l], minlength=G)
            XtX[:, j, l] = v
            XtX[:, l, j] = v
        for q in range(m):
            XtY[:, j, q] = np.bincount(gi, weights=X[:, j] * Y[:, q], minlength=G)
    return XtX, XtY


def solve(A, B):
    try:
        return np.linalg.solve(A, B)
    except np.linalg.LinAlgError:
        if A.ndim == 3:
            return np.stack([solve(a, b) for a, b in zip(A, B)])
        return np.linalg.lstsq(A, B, rcond=None)[0]


def boot_weights(G, seed=SEED, nb=NB):
    rng = np.random.default_rng(seed)
    return np.stack([np.bincount(rng.integers(G, size=G), minlength=G).astype(float) for _ in range(nb)])


def fit_boot(XtX, XtY, W):
    beta = solve(XtX.sum(0), XtY.sum(0))
    boots = solve(np.einsum("bg,gkl->bkl", W, XtX), np.einsum("bg,gkm->bkm", W, XtY))
    return beta, boots


def loeo(XtX, XtY):
    A, B = XtX.sum(0), XtY.sum(0)
    return solve(A[None] - XtX, B[None] - XtY)


def pdev(y, mu):
    with np.errstate(divide="ignore", invalid="ignore"):
        return 2 * (np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0.0) - (y - mu))


# ----------------------------------------------------------------------------------------------- rows
def rows():
    t0 = time.time()
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    pn = pd.read_parquet(PANEL, columns=["fips", "out", "onset3", "stock", "stock6"])
    uf, first = np.unique(pn.fips.values, return_index=True)
    starts = dict(zip(uf.tolist(), first.tolist()))
    idx, evid, fp, pos, s0 = [], [], [], [], []
    for r in ar.itertuples():
        if r.fips not in starts:
            continue
        s = starts[r.fips]
        ii = np.arange(s + r.w0, s + r.w1 + 1)
        idx.append(ii)
        evid.append(np.full(len(ii), r.event_id))
        fp.append(np.full(len(ii), r.fips))
        pos.append(np.arange(len(ii)) - 6)
        s0.append(np.full(len(ii), s))
    idx, evid, fp, pos, s0 = map(np.concatenate, (idx, evid, fp, pos, s0))
    assert (idx - s0).min() >= 7, "window too close to county start for lag construction"
    out = pn.out.values.astype(np.float64)
    d = {k: np.clip(out[idx - k] - out[idx - k - 1], 0, None) for k in range(6)}
    j = idx - s0
    for k in (1, 2, 3):
        inside = j + k <= est.NH - 1
        ii = np.where(inside, idx + k, idx)
        d[-k] = np.where(inside, np.clip(out[ii] - out[ii - 1], 0, None), np.nan)
    hod = {k: (j - k) % 24 for k in range(3)}
    on3 = pn.onset3.values[idx].astype(float)
    rec = d[0] + d[1] + d[2]
    fin = np.isfinite(on3) & np.isfinite(rec)
    df = pd.DataFrame({"event_id": evid.astype(np.int32), "fips": fp.astype(np.int32), "pos": pos.astype(np.int32),
                       "hod": hod[0].astype(np.int8), "onset3": on3, "stock": pn.stock.values[idx].astype(float),
                       "stock6": pn.stock6.values[idx].astype(float)})
    for k in range(6):
        df[f"d{k}"] = d[k]
    for k in (1, 2, 3):
        df[f"lead{k}"] = d[-k]
    for b in range(4):
        df[f"on_b{b}"] = sum(d[k] * ((hod[k] // 6) == b) for k in range(3))
    del pn, out
    pr = pq.read_table(PRED, columns=["muT", "muTf", "muG", "muL"])
    for c in ("muT", "muTf", "muG", "muL"):
        df[c] = pr.column(c).to_numpy()[idx].astype(float)
    del pr
    yall = pq.read_table(PANEL, columns=["y"]).column("y").to_numpy()
    df["y"] = yall[idx].astype(float)
    del yall
    df["uc"] = df.fips.astype(np.int64).map(uc_series()).astype(float)
    df["ok"] = np.isfinite(df.onset3) & np.isfinite(df.stock) & np.all([np.isfinite(df[c]) for c in ("muT", "muG", "muL")], axis=0)
    df["ok6"] = df.ok & np.all([np.isfinite(df[f"d{k}"]) for k in range(6)], axis=0) & np.isfinite(df.stock6)
    df.to_parquet(ROWS, index=False)
    r = df[df.ok]
    X = np.column_stack([np.ones(len(r)), r.onset3 / 1e4, r.stock / 1e4])
    b = np.linalg.lstsq(X, (r.y - r.muG).values, rcond=None)[0]
    bsum = df.loc[df.ok, [f"on_b{i}" for i in range(4)]].sum(axis=1).values
    save({"step": "rows", "n_rows_total": int(len(df)), "n_rows_ok": int(df.ok.sum()), "n_rows_ok6": int(df.ok6.sum()),
          "n_events_ok": int(r.event_id.nunique()), "n_counties_ok": int(r.fips.nunique()),
          "n_windows": int(len(ar)), "years_of_rows_note": "rows are the 2022-2024 pilot analysis windows only",
          "onset3_recompute_max_abs_diff": float(np.nanmax(np.abs(on3[fin] - rec[fin]))),
          "onset3_recompute_max_rel_diff": float(np.nanmax(np.abs(on3[fin] - rec[fin]) / np.maximum(1.0, np.abs(on3[fin])))),
          "band_split_sums_to_onset3_max_abs_diff": float(np.max(np.abs(bsum - df.loc[df.ok, "onset3"].values))),
          "E1_G_beta_on_reproduced": float(b[1]), "E1_G_beta_on_pilot": PILOT_E1_G,
          "E1_G_reproduced": bool(abs(b[1] / PILOT_E1_G - 1) < 1e-6),
          "uc_missing_rows_ok": int(r.uc.isna().sum()),
          "outcome_access": "y read only at these pilot analysis-window rows (full column loaded once, indexed, discarded)",
          "secs": round(time.time() - t0, 1)}, "rows.json")


def load_rows(mask="ok"):
    df = pd.read_parquet(ROWS)
    return df[df[mask]].reset_index(drop=True)


def excess_Y(r):
    return np.column_stack([(r.y - r["mu" + k]).values for k in INSTR])


def events_index(r):
    ug, gi = np.unique(r.event_id.values, return_inverse=True)
    return ug, gi, len(ug)


# ----------------------------------------------------------------------------------------------- X1
def x1():
    t0 = time.time()
    r = load_rows()
    ug, gi, G = events_index(r)
    X = np.column_stack([np.ones(len(r)), r.onset3 / 1e4, r.stock / 1e4])
    Y = excess_Y(r)
    XtX, XtY = gsuff(X, Y, gi, G)
    W = boot_weights(G)
    beta, boots = fit_boot(XtX, XtY, W)
    son, sst, n = float(r.onset3.sum()), float(r.stock.sum()), len(r)
    newly = float(r.d0.sum())
    res = {"step": "X1", "n_rows": n, "n_events": G, "sum_onset3": son, "newly_out_customers_in_windows": newly,
           "sum_onset3_over_newly_out": son / newly,
           "choices": "excess per newly-out customer = 3 beta_on/1e4 (onset3 counts each newly-out customer in 3 "
                      "consecutive hours); total onset-attributable excess = beta_on * sum(onset3)/1e4 over the "
                      "analysis rows, CI from the event bootstrap of beta_on with exposure fixed"}
    for m, k in enumerate(INSTR):
        bb = boots[:, 1, m]
        res[k] = {"beta_on_per_10k_onset3_per_h": float(beta[1, m]), "beta_on_ci95": ci(bb),
                  "excess_per_newly_out_customer": float(3 * beta[1, m] / 1e4),
                  "excess_per_million_newly_out": float(300 * beta[1, m]), "excess_per_million_ci95": ci(300 * bb),
                  "total_onset_attributable_excess": float(beta[1, m] * son / 1e4),
                  "total_onset_attributable_excess_ci95": ci(bb * son / 1e4),
                  "decomposition_of_observed_excess": {
                      "observed_excess_sum": float(Y[:, m].sum()), "intercept_part": float(beta[0, m] * n),
                      "onset_part": float(beta[1, m] * son / 1e4), "stock_part": float(beta[2, m] * sst / 1e4)},
                  "observed_excess_sum_ci95": ci(W @ np.bincount(gi, weights=Y[:, m], minlength=G))}
    pci = json.load(open(os.path.join(DERIVED, "estimates.json")))["E1"]["G"]["beta_on_ci95"]
    res["pilot_E1_G_ci_reproduced"] = bool(np.allclose(res["G"]["beta_on_ci95"], pci, rtol=1e-6))
    seg = pd.cut(r.pos, [-7, -1, 23, 47, 10 ** 6], labels=["pre_onset_-6_-1h", "0_23h", "24_47h", "48h_plus"])
    res["observed_excess_by_window_segment"] = {
        str(s): {"county_hours": int(len(g)), "observed": float(g.y.sum()),
                 **{f"excess_{k}": float((g.y - g["mu" + k]).sum()) for k in INSTR},
                 "excess_G_per_county_hour": float((g.y - g.muG).mean()), "mean_muG": float(g.muG.mean()),
                 "newly_out": float(g.d0.sum())}
        for s, g in r.groupby(seg, observed=True)}
    save(res, "x1_magnitude.json")
    # extrapolation to every episode county of all 226 pilot events (exposure only; EAGLE-I UTC hours)
    ep, ev = est.load_events()
    pv = ev[ev.pilot]
    elig, _ = est.eligibility()
    eps = ep[ep.event_id.isin(pv.event_id)]
    first = eps.groupby(["event_id", "fips"]).onset.min().reset_index().merge(pv[["event_id", "start", "year"]], on="event_id")
    h, _ = load_hourly([2021, 2022, 2023, 2024])
    h = h[h.fips.isin(first.fips.unique())]
    hg = {f: g.set_index("hour").out.astype(float) for f, g in h.groupby("fips")}
    del h
    end_utc = pd.Timestamp("2024-12-31 23:00")
    recs = []
    for f, g in first.groupby("fips"):
        s = hg.get(f, pd.Series(dtype=float))
        span = pd.date_range(g.onset.min() - pd.Timedelta(hours=7), min(g.start.max() + pd.Timedelta(hours=72), end_utc), freq="h")
        d1 = s.reindex(span, fill_value=0.0).diff().clip(lower=0)
        for q in g.itertuples():
            a, b = q.onset - pd.Timedelta(hours=6), min(q.start + pd.Timedelta(hours=72), end_utc)
            recs.append({"event_id": q.event_id, "fips": f, "newly": float(d1.loc[a:b].sum()),
                         "eligible": bool(elig.get((f, q.year), (False, False))[0])})
    nr = pd.DataFrame(recs)
    tot_all = float(nr.newly.sum())
    tot_el = float(nr.loc[nr.eligible & nr.event_id.isin(ug), "newly"].sum())
    ex = {}
    for m, k in enumerate(INSTR):
        bb = boots[:, 1, m]
        ex[k] = {"implied_excess_all_pilot_episode_counties": float(3 * beta[1, m] / 1e4 * tot_all),
                 "ci95": ci(3 * bb / 1e4 * tot_all)}
    res["extrapolation_all_pilot_events"] = {
        "n_pilot_events": int(pv.event_id.nunique()), "n_episode_county_windows": int(len(nr)),
        "newly_out_customers_all_episode_counties": tot_all,
        "newly_out_customers_eligible_windows_utc_route": tot_el,
        "newly_out_eligible_share": tot_el / tot_all,
        "check_panel_route_newly_out_all_window_rows": float(pd.read_parquet(ROWS, columns=["d0"]).d0.sum()),
        "note": "assumes every episode county reports like a reporting-adequate county at the pooled rate; NFIRS is "
                "voluntary, so this is an NFIRS-reporting-equivalent upper-scope figure, not a national count",
        **ex}
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x1_magnitude.json")


# ----------------------------------------------------------------------------------------------- X2
def x2_models(r, uc, with_main=False):
    on, st = r.onset3.values / 1e4, r.stock.values / 1e4
    one = np.ones(len(r))
    base = [one, st] + ([uc] if with_main else [])
    return {"base": np.column_stack(base), "A_onset": np.column_stack(base + [on]),
            "B_onset_x_uc": np.column_stack(base + [on * uc]), "C_both": np.column_stack(base + [on, on * uc])}


def x2_eval(r, uc, W, with_main=False, folds=None, floor_rel=None):
    ug, gi, G = events_index(r)
    Y = excess_Y(r)
    mus = np.column_stack([r["mu" + k].values for k in INSTR])
    y = r.y.values
    out, devs = {}, {}
    order = np.argsort(gi, kind="stable")
    bounds = np.concatenate([[0], np.cumsum(np.bincount(gi, minlength=G))])
    for name, X in x2_models(r, uc, with_main).items():
        XtX, XtY = gsuff(X, Y, gi, G)
        beta, boots = fit_boot(XtX, XtY, W)
        if folds is None:
            bl = loeo(XtX, XtY)  # G x k x m
            bpr = bl[gi]
        else:
            fa = folds[gi]
            FA = np.stack([XtX[folds == f].sum(0) for f in range(folds.max() + 1)])
            FB = np.stack([XtY[folds == f].sum(0) for f in range(folds.max() + 1)])
            bf = solve(XtX.sum(0)[None] - FA, XtY.sum(0)[None] - FB)
            bpr = bf[fa]
        pred = mus + np.einsum("nk,nkm->nm", X, bpr)
        flo = np.full_like(mus, 1e-6) if floor_rel is None else np.maximum(floor_rel * mus, 1e-6)
        fl = pred < flo
        pred = np.maximum(pred, flo)
        dv = pdev(y[:, None], pred)
        ev_dev = np.stack([np.bincount(gi, weights=dv[:, m], minlength=G) for m in range(len(INSTR))], 1)
        devs[name] = ev_dev
        out[name] = {"coef": {k: [float(v) for v in beta[:, m]] for m, k in enumerate(INSTR)},
                     "coef_ci95": {k: [ci(boots[:, j, m]) for j in range(X.shape[1])] for m, k in enumerate(INSTR)},
                     "heldout_deviance": {k: float(ev_dev[:, m].sum()) for m, k in enumerate(INSTR)},
                     "n_pred_floored": {k: int(fl[:, m].sum()) for m, k in enumerate(INSTR)},
                     "n_pred_floored_with_y_pos": {k: int((fl[:, m] & (y > 0)).sum()) for m, k in enumerate(INSTR)},
                     "deviance_from_floored_rows": {k: float(dv[fl[:, m], m].sum()) for m, k in enumerate(INSTR)},
                     "events_with_floored_rows": {k: [int(e) for e in np.unique(r.event_id.values[fl[:, m]])]
                                                  for m, k in enumerate(INSTR)}}
    mu0 = pdev(y[:, None], mus)
    ev0 = np.stack([np.bincount(gi, weights=mu0[:, m], minlength=G) for m in range(len(INSTR))], 1)
    out["counterfactual_only"] = {"heldout_deviance": {k: float(ev0[:, m].sum()) for m, k in enumerate(INSTR)}}
    comp = {}
    for a, b in (("B_onset_x_uc", "A_onset"), ("C_both", "A_onset"), ("A_onset", "base"), ("B_onset_x_uc", "base")):
        dd = devs[a] - devs[b]
        comp[f"{a}_minus_{b}"] = {k: {"delta_deviance": float(dd[:, m].sum()), "ci95": ci(W @ dd[:, m]),
                                      "share_events_better": float(np.mean(dd[:, m] < 0)),
                                      "share_events_worse": float(np.mean(dd[:, m] > 0))}
                                  for m, k in enumerate(INSTR)}
    return out, comp, G


def x2():
    t0 = time.time()
    r = load_rows()
    r = r[np.isfinite(r.uc)].reset_index(drop=True)
    uc = r.uc.values
    ug, gi, G = events_index(r)
    W = boot_weights(G)
    cu = r.groupby("fips").uc.first()
    cty = counties().set_index("fips")
    res = {"step": "X2", "n_rows": int(len(r)), "n_events": G, "n_counties": int(len(cu)),
           "uc_county_distribution": {"mean": float(cu.mean()), "median": float(cu.median()),
                                      "q10_q90": [float(cu.quantile(.1)), float(cu.quantile(.9))],
                                      "max": float(cu.max()), "n_gt_1": int((cu > 1).sum()),
                                      "corr_with_share20": float(np.corrcoef(cu.values, cty.share20.reindex(cu.index).values)[0, 1])},
           "choices": "held-out prediction = mu + x'beta_(-e); Poisson deviance vs y; negative delta = better. "
                      "onset3*u_c/1e4 = newly-out large-building housing units (assuming outages are spread in "
                      "proportion to customers); its coefficient is excess per 10k such units per hour."}
    m, comp, _ = x2_eval(r, uc, W)
    res["loeo"] = {"models": m, "comparisons": comp}
    save(res, "x2_elevator_exposure.json")
    rng = np.random.default_rng(SEED + 2)
    folds = rng.permutation(np.arange(G) % 10)
    m10, comp10, _ = x2_eval(r, uc, W, folds=folds)
    res["tenfold"] = {"comparisons": comp10, "heldout_deviance": {k: v["heldout_deviance"] for k, v in m10.items()}}
    mf, compf, _ = x2_eval(r, uc, W, floor_rel=0.1)
    res["sensitivity_floor_0.1mu"] = {"comparisons": compf,
                                      "heldout_deviance": {k: v["heldout_deviance"] for k, v in mf.items()},
                                      "note": "held-out predictions floored at 0.1 x mu instead of 1e-6; the floored "
                                              "rows are almost all in the highest-leverage event"}
    mm, compm, _ = x2_eval(r, uc, W, with_main=True)
    res["sensitivity_uc_main_effect"] = {"comparisons": compm,
                                         "C_both_coefs": mm["C_both"]["coef"], "C_both_ci95": mm["C_both"]["coef_ci95"],
                                         "B_coefs": mm["B_onset_x_uc"]["coef"], "B_ci95": mm["B_onset_x_uc"]["coef_ci95"]}
    keep = r.uc.values <= 1
    if (~keep).any():
        r1 = r[keep].reset_index(drop=True)
        W1 = boot_weights(r1.event_id.nunique())
        m1, comp1, G1 = x2_eval(r1, r1.uc.values, W1)
        res["sensitivity_uc_le_1"] = {"n_events": G1, "comparisons": comp1,
                                      "C_both_coefs": m1["C_both"]["coef"], "C_both_ci95": m1["C_both"]["coef_ci95"]}
    for name, key in (("B_onset_x_uc", 2), ("C_both", 3)):
        res[f"{name}_interaction"] = {k: {"coef_per_10k_units_per_h": m[name]["coef"][k][key],
                                          "ci95": m[name]["coef_ci95"][k][key],
                                          "per_million_newly_out_units": 300 * m[name]["coef"][k][key],
                                          "per_million_ci95": [300 * v for v in m[name]["coef_ci95"][k][key]]}
                                      for k in INSTR}
    res["C_both_onset_coef"] = {k: {"coef": m["C_both"]["coef"][k][2], "ci95": m["C_both"]["coef_ci95"][k][2]} for k in INSTR}
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x2_elevator_exposure.json")


# ----------------------------------------------------------------------------------------------- X3
def x3():
    t0 = time.time()
    r = load_rows()
    r = r[np.isfinite(r.uc)].reset_index(drop=True)
    ug, gi, G = events_index(r)
    W = boot_weights(G)
    cu = r.groupby("fips").uc.first()
    q1, q2, q9 = cu.quantile([1 / 3, 2 / 3, 0.9]).values
    tiers = {"tertile_1_low": cu.index[cu <= q1], "tertile_2_mid": cu.index[(cu > q1) & (cu <= q2)],
             "tertile_3_high": cu.index[cu > q2], "top_decile": cu.index[cu >= q9]}
    X = np.column_stack([np.ones(len(r)), r.onset3 / 1e4, r.stock / 1e4])
    Y = excess_Y(r)
    cty = counties().set_index("fips")
    res = {"step": "X3", "n_counties": int(len(cu)), "cutpoints_uc": {"q33": float(q1), "q67": float(q2), "q90": float(q9)},
           "choices": "county-unweighted u_c quantiles over the analysis counties; tier beta_on from E1 on the tier's "
                      "rows; bootstrap resamples all pilot events jointly (tier contributions per event), so tier "
                      "differences have valid intervals; per 100,000 newly-out customers = 30 beta_on",
           "tiers": {}}
    tb = {}
    for name, fl in tiers.items():
        msk = r.fips.isin(fl).values
        XtX, XtY = gsuff(X * msk[:, None], Y * msk[:, None], gi, G)
        beta, boots = fit_boot(XtX, XtY, W)
        tb[name] = boots[:, 1, :]
        rt = r[msk]
        res["tiers"][name] = {
            "n_counties": int(len(fl)), "n_events": int(rt.event_id.nunique()), "n_rows": int(msk.sum()),
            "uc_range": [float(cu.loc[fl].min()), float(cu.loc[fl].max())],
            "share20_mean": float(cty.share20.reindex(fl).mean()), "pop_total": float(cty["pop"].reindex(fl).sum()),
            "newly_out_customers": float(rt.d0.sum()), "newly_out_share": float(rt.d0.sum() / r.d0.sum()),
            **{k: {"beta_on": float(beta[1, m]), "beta_on_ci95": ci(boots[:, 1, m]),
                   "excess_per_100k_newly_out": float(30 * beta[1, m]), "per_100k_ci95": ci(30 * boots[:, 1, m])}
               for m, k in enumerate(INSTR)}}
    res["difference_tertile3_minus_tertile1_per_100k"] = {
        k: {"diff": res["tiers"]["tertile_3_high"][k]["excess_per_100k_newly_out"] - res["tiers"]["tertile_1_low"][k]["excess_per_100k_newly_out"],
            "ci95": ci(30 * (tb["tertile_3_high"][:, m] - tb["tertile_1_low"][:, m]))} for m, k in enumerate(INSTR)}
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x3_tiers.json")


# ----------------------------------------------------------------------------------------------- X4
def x4():
    t0 = time.time()
    r = load_rows()
    ug, gi, G = events_index(r)
    W = boot_weights(G)
    ep, ev = est.load_events()
    evm = ev.set_index("event_id")
    f24 = r[(r.pos >= 0) & (r.pos <= 23)]
    agg = f24.groupby("event_id").agg(y=("y", "sum"), muG=("muG", "sum"), muT=("muT", "sum"), muL=("muL", "sum"),
                                      newly=("d0", "sum"), n_counties=("fips", "nunique"), n_rows=("y", "size"))
    for k in INSTR:
        agg[f"excess_{k}"] = agg.y - agg["mu" + k]
    agg = agg.reindex(ug, fill_value=0.0)
    agg["start_utc"] = evm.start.reindex(agg.index).astype(str)
    agg["states"] = evm.states.reindex(agg.index)
    agg["max_peak_customers_out"] = evm.max_peak.reindex(agg.index).astype(float)
    res = {"step": "X4", "n_events": G, "events_without_first24h_rows": int((agg.n_rows == 0).sum()),
           "choices": "per-event excess = sum over its eligible outage counties of (y - mu) at 0..23 h after each "
                      "county's first episode onset, within the analysis window and E1 common rows"}
    for k in INSTR:
        e = agg[f"excess_{k}"].sort_values(ascending=False)
        tot, pos = float(e.sum()), float(e.clip(lower=0).sum())
        res[f"first24h_{k}"] = {
            "total_excess": tot, "total_excess_ci95": ci(W @ agg[f"excess_{k}"].values),
            "top5_sum": float(e.iloc[:5].sum()), "top5_share_of_net_total": float(e.iloc[:5].sum() / tot),
            "top5_share_of_positive_excess": float(e.iloc[:5].sum() / pos),
            "top10_share_of_net_total": float(e.iloc[:10].sum() / tot),
            "n_events_positive": int((e > 0).sum()), "n_events_negative": int((e < 0).sum()),
            "n_events_to_reach_50pct_of_net_total": int(np.searchsorted(np.cumsum(e.values), 0.5 * tot) + 1),
            "top5_event_ids": [int(i) for i in e.index[:5]]}
    top = agg.loc[res["first24h_G"]["top5_event_ids"]]
    res["top5_events_G"] = top.reset_index().rename(columns={"index": "event_id"}).to_dict("records")
    res["top5_newly_out_share"] = float(top.newly.sum() / agg.newly.sum())
    X = np.column_stack([np.ones(len(r)), r.onset3 / 1e4, r.stock / 1e4])
    XtX, XtY = gsuff(X, excess_Y(r), gi, G)
    full = solve(XtX.sum(0), XtY.sum(0))
    bl = loeo(XtX, XtY)
    oc = r.onset3.values / 1e4 - r.onset3.values.mean() / 1e4
    lev = np.bincount(gi, weights=oc ** 2, minlength=G)
    lev = lev / lev.sum()
    top_lev = np.argsort(-lev)[:5]
    res["onset_leverage_share_top5"] = [
        {"event_id": int(ug[i]), "share_of_centered_sum_sq_onset3": float(lev[i]), "start_utc": str(evm.start.get(ug[i])),
         "states": evm.states.get(ug[i]), "loeo_beta_on_G": float(bl[i, 1, 1])} for i in top_lev]
    for m, k in enumerate(INSTR):
        b = bl[:, 1, m]
        imin, imax = int(np.argmin(b)), int(np.argmax(b))
        infl = np.argsort(-(full[1, m] - b))[:5]
        keep = np.ones(G, bool)
        keep[infl] = False
        b5 = solve(XtX[keep].sum(0), XtY[keep].sum(0))[1, m]
        top24 = np.isin(ug, res[f"first24h_{k}"]["top5_event_ids"])
        b24 = solve(XtX[~top24].sum(0), XtY[~top24].sum(0))[1, m]
        res[f"loeo_beta_on_{k}"] = {
            "full": float(full[1, m]), "min": float(b[imin]), "max": float(b[imax]),
            "min_dropped_event": int(ug[imin]), "max_dropped_event": int(ug[imax]),
            "range_pct_of_full": [float(100 * (b[imin] / full[1, m] - 1)), float(100 * (b[imax] / full[1, m] - 1))],
            "drop_5_most_influential_events": {"events": [int(ug[i]) for i in infl], "beta_on": float(b5)},
            "drop_top5_first24h_excess_events": {"beta_on": float(b24)},
            "loeo_all": {int(ug[i]): float(b[i]) for i in range(G)}}
    agg = agg.reset_index().rename(columns={"index": "event_id"})
    res["per_event"] = agg.to_dict("records")
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x4_event_distribution.json")


# ----------------------------------------------------------------------------------------------- X5
def x5():
    t0 = time.time()
    r = load_rows()
    ug, gi, G = events_index(r)
    W = boot_weights(G)
    X = np.column_stack([np.ones(len(r)), r.stock / 1e4] + [r[f"on_b{b}"] / 1e4 for b in range(4)])
    XtX, XtY = gsuff(X, excess_Y(r), gi, G)
    beta, boots = fit_boot(XtX, XtY, W)
    nb = [float(r.loc[(r.hod // 6) == b, "d0"].sum()) for b in range(4)]
    res = {"step": "X5", "n_rows": int(len(r)), "n_events": G,
           "choices": "onset3 split into four local-clock bands by the hour of each increment; excess per million "
                      "newly-out customers in band b = 300 beta_b; differences vs the 12-18 band share bootstrap draws",
           "bands": {}}
    for b, lab in enumerate(BANDS):
        res["bands"][lab] = {"newly_out_customers": nb[b], "newly_out_share": nb[b] / sum(nb),
                             "n_events_with_band_onsets": int(len(np.unique(r.event_id[(r.hod // 6 == b) & (r.d0 > 0)]))),
                             **{k: {"beta": float(beta[2 + b, m]), "beta_ci95": ci(boots[:, 2 + b, m]),
                                    "per_million_newly_out": float(300 * beta[2 + b, m]),
                                    "per_million_ci95": ci(300 * boots[:, 2 + b, m]),
                                    "diff_vs_12_18_per_million": float(300 * (beta[2 + b, m] - beta[4, m])),
                                    "diff_vs_12_18_ci95": ci(300 * (boots[:, 2 + b, m] - boots[:, 4, m]))}
                                for m, k in enumerate(INSTR)}}
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x5_time_of_day.json")


# ----------------------------------------------------------------------------------------------- X6
def x6():
    t0 = time.time()
    r = load_rows("ok6")
    ug, gi, G = events_index(r)
    W = boot_weights(G)
    X = np.column_stack([np.ones(len(r)), r.stock6 / 1e4] + [r[f"d{k}"] / 1e4 for k in range(6)])
    XtX, XtY = gsuff(X, excess_Y(r), gi, G)
    beta, boots = fit_boot(XtX, XtY, W)
    v1 = json.load(open(os.path.join(DERIVED, "estimates.json")))["V1_onset_lags_0_5"]
    res = {"step": "X6", "n_rows": int(len(r)), "n_events": G,
           "choices": "excess on [1, stock6/1e4, d1 lags 0..5 /1e4]; coefficient k = excess in hour k after onset "
                      "per 10k newly-out customers; per million = 100 beta_k; cumulative = sum over lags 0..5",
           "lags": {}}
    for m, k in enumerate(INSTR):
        cum, cumb = beta[2:, m].sum(), boots[:, 2:, m].sum(1)
        res["lags"][k] = {f"lag{j}": {"beta": float(beta[2 + j, m]), "ci95": ci(boots[:, 2 + j, m]),
                                      "per_million": float(100 * beta[2 + j, m]), "per_million_ci95": ci(100 * boots[:, 2 + j, m])}
                          for j in range(6)}
        res["lags"][k]["cumulative_0_5_per_million"] = float(100 * cum)
        res["lags"][k]["cumulative_ci95"] = ci(100 * cumb)
        res["lags"][k]["cumulative_0_2_per_million"] = float(100 * beta[2:5, m].sum())
        res["lags"][k]["cumulative_0_2_ci95"] = ci(100 * boots[:, 2:5, m].sum(1))
        res["lags"][k]["V1_implied_6h_per_million"] = 600 * v1[k]["beta_on"]
    save(res, "x6_lag_profile.json")
    if "lead1" in r.columns:
        rl = r[np.all([np.isfinite(r[f"lead{k}"]) for k in (1, 2, 3)], axis=0)].reset_index(drop=True)
        ugl, gil, Gl = events_index(rl)
        names = [f"lead{k}" for k in (3, 2, 1)] + [f"d{k}" for k in range(6)]
        labels = ["-3", "-2", "-1"] + [str(k) for k in range(6)]
        Xl = np.column_stack([np.ones(len(rl)), rl.stock6 / 1e4] + [rl[c] / 1e4 for c in names])
        XtXl, XtYl = gsuff(Xl, excess_Y(rl), gil, Gl)
        bl, bbl = fit_boot(XtXl, XtYl, boot_weights(Gl))
        seg = r[(r.pos >= -6) & (r.pos <= 3)].groupby("pos")
        res["diagnostic_leads_and_lags"] = {
            "added_after_results": "added after the X1 window-segment breakdown showed excess peaking 1 h before the "
                                   "county's recorded episode onset; diagnostic for EAGLE-I recording delay, not a "
                                   "planned X6 estimand",
            "n_rows": int(len(rl)), "n_events": Gl,
            "excess_and_newly_out_by_hour_from_onset_G": {int(p): {"excess": float((g.y - g.muG).sum()), "observed": float(g.y.sum()),
                                                                   "expected": float(g.muG.sum()), "newly_out": float(g.d0.sum())}
                                                          for p, g in seg},
            **{k: {**{f"lag{lab}": {"per_million": float(100 * bl[2 + i, m]), "per_million_ci95": ci(100 * bbl[:, 2 + i, m])}
                      for i, lab in enumerate(labels)},
                   "cumulative_leads_1_3_per_million": float(100 * bl[2:5, m].sum()),
                   "cumulative_leads_1_3_ci95": ci(100 * bbl[:, 2:5, m].sum(1)),
                   "cumulative_all_per_million": float(100 * bl[2:, m].sum()),
                   "cumulative_all_ci95": ci(100 * bbl[:, 2:, m].sum(1))}
               for m, k in enumerate(INSTR)}}
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x6_lag_profile.json")


# ----------------------------------------------------------------------------------------------- X7
H25_START = pd.Timestamp("2024-12-01 00:00")
H25_END = pd.Timestamp("2025-12-31 23:00")
LAST_UTC_2025 = pd.Timestamp("2025-12-31 23:00")


def build_2025():
    d = os.path.join(XS, "eaglei_hourly")
    p = os.path.join(d, "eaglei_hourly_2025.parquet")
    if os.path.exists(p) and os.path.exists(os.path.join(d, "gaps_2025.json")):
        return json.load(open(os.path.join(d, "build_info_2025.json")))
    import build_eaglei as be
    os.makedirs(d, exist_ok=True)
    be.OUT = d
    be.SRC[2025] = os.path.join(be.KILLED, "eaglei_outages_2025.csv")
    info = be.build(2025)
    json.dump(info, open(os.path.join(d, "build_info_2025.json"), "w"), default=str)
    return info


def load_hourly_2024_2025():
    parts = [pd.read_parquet(os.path.join(SCR, "eaglei_hourly", "eaglei_hourly_2024.parquet")),
             pd.read_parquet(os.path.join(XS, "eaglei_hourly", "eaglei_hourly_2025.parquet"))]
    gaps = json.load(open(os.path.join(SCR, "eaglei_hourly", "gaps_2024.json")))["gaps"] + \
        json.load(open(os.path.join(XS, "eaglei_hourly", "gaps_2025.json")))["gaps"]
    h = pd.concat(parts, ignore_index=True)
    h["hour"] = pd.to_datetime(h.hour)
    if gaps:
        by_hour = {k: g for k, g in h.groupby("hour")}
        add, prev_fill = [], {}
        for g in sorted(pd.to_datetime(gaps)):
            src = prev_fill.get(g - pd.Timedelta(hours=1))
            if src is None:
                src = by_hour.get(g - pd.Timedelta(hours=1))
            if src is None or len(src) == 0:
                continue
            f = src.copy()
            f["hour"] = g
            prev_fill[g] = f
            add.append(f)
        if add:
            h = pd.concat([h] + add, ignore_index=True)
    return h.sort_values(["fips", "hour"]).reset_index(drop=True), len(gaps)


def eligibility_from(prev_year):
    """Reporting adequacy for prev_year + 1 from prev_year aggregates (same rule as panel.eligibility)."""
    r = pd.read_parquet(os.path.join(SCR, "nfirs", "rows_353.parquet"), columns=["fips", "inc_date"]).dropna(subset=["fips"])
    r = r[r.inc_date.dt.year == prev_year]
    n353 = r.groupby(r.fips.astype(int)).size()
    ndays = 366 if pd.Timestamp(f"{prev_year}-12-31").dayofyear == 366 else 365
    recs = []
    d = os.path.join(SCR, "allinc")
    for fn in os.listdir(d):
        fips, year = map(int, fn[:-5].split("_"))
        if year != prev_year:
            continue
        rows_ = json.load(open(os.path.join(d, fn)))
        days = 0
        if rows_:
            dd = pd.DataFrame(rows_)
            dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
                else pd.to_datetime(dd.INC_DATE, errors="coerce")
            dd = dd[dd.date.dt.year == year]
            days = int((dd.n > 0).sum())
        recs.append({"fips": fips, "day_share": days / ndays, "n353": int(n353.get(fips, 0))})
    e = pd.DataFrame(recs)
    e["eligible"] = (e.day_share >= 0.95) & (e.n353 >= 12)
    noncand = n353[(n353 >= 12) & ~n353.index.isin(e.fips)]
    return e, noncand


def windows_for(evs, ep, is_elig, cty, last_local):
    rows_ = []
    for e in evs.itertuples():
        first = ep[ep.event_id == e.event_id].groupby("fips").onset.min()
        for f, on in first.items():
            if not is_elig(f, e.year) or f not in cty.index:
                continue
            tz = cty.loc[f, "tzid"]
            a = est.to_local(on, tz) - pd.Timedelta(hours=6)
            b = min(est.to_local(e.start, tz) + pd.Timedelta(hours=72), last_local(tz))
            if b < a:
                continue
            rows_.append({"event_id": int(e.event_id), "fips": int(f), "a": a, "b": b, "year": int(e.year)})
    return pd.DataFrame(rows_)


def design_stats(X_on, X_st, uc, ev):
    """Per-event X'X for E1 [1,on,st] and X2 models B [1,st,on*u] and C [1,st,on,on*u]; plus design size."""
    ug, gi = np.unique(ev, return_inverse=True)
    G = len(ug)
    one = np.ones(len(ev))
    on, st = X_on / 1e4, X_st / 1e4
    Z = np.zeros((len(ev), 1))
    out = {}
    for name, X in (("E1", np.column_stack([one, on, st])), ("B", np.column_stack([one, st, on * uc])),
                    ("C", np.column_stack([one, st, on, on * uc]))):
        out[name] = gsuff(X, Z, gi, G)[0]
    out["size"] = np.bincount(gi, weights=X_on, minlength=G)
    out["events"] = ug
    return out


def leverage_top(on, uc, ev, fp, evmeta, cty, n=5):
    """(event, county) shares of the uncentered sums of squares of onset3 and onset3*u_c (exposure only)."""
    d = pd.DataFrame({"event_id": ev, "fips": fp, "on2": (on / 1e4) ** 2, "onu2": (on * uc / 1e4) ** 2})
    g = d.groupby(["event_id", "fips"])[["on2", "onu2"]].sum()
    out = {}
    for c in ("on2", "onu2"):
        s = (g[c] / g[c].sum()).sort_values(ascending=False).head(n)
        out[{"on2": "onset3", "onu2": "onset3_x_uc"}[c]] = [
            {"event_id": int(e), "fips": int(f), "county": f"{cty['name'].get(f)}, {cty['state_abbr'].get(f)}",
             "uc": float(uc[(fp == f)][0]), "share": float(v), "event_start_utc": str(evmeta.start.get(e))}
            for (e, f), v in s.items()]
    return out


def pilot_stats(max_uc=np.inf):
    r = load_rows()
    r = r[np.isfinite(r.uc) & (r.uc <= max_uc)].reset_index(drop=True)
    ug, gi, G = events_index(r)
    Y = excess_Y(r)
    on, st, uc = r.onset3.values / 1e4, r.stock.values / 1e4, r.uc.values
    one = np.ones(len(r))
    ps = {"events": ug, "size": np.bincount(gi, weights=r.onset3.values, minlength=G)}
    for name, X in (("E1", np.column_stack([one, on, st])), ("B", np.column_stack([one, st, on * uc])),
                    ("C", np.column_stack([one, st, on, on * uc]))):
        ps[name] = gsuff(X, Y, gi, G)
    return ps


COEF = {"E1": 1, "B": 2, "C": 3}


def project(ps, bs, Wp, nrep=NB, seed=SEED + 7):
    """Projected 95% widths and power for beta_on (E1) and the u_c interaction (B, C) in a block with design bs."""
    rng = np.random.default_rng(seed)
    cuts = np.quantile(ps["size"], [0.25, 0.5, 0.75])
    sp_ = np.searchsorted(cuts, ps["size"], side="right")
    sb = np.searchsorted(cuts, bs["size"], side="right")
    pools = {s: np.where(sp_ == s)[0] for s in range(4)}
    Gp = len(ps["size"])
    Wb = np.zeros((nrep, Gp))
    for s in range(4):
        nb_s = int((sb == s).sum())
        if nb_s == 0:
            continue
        draws = pools[s][rng.integers(len(pools[s]), size=(nrep, nb_s))]
        np.add.at(Wb, (np.repeat(np.arange(nrep), nb_s), draws.ravel()), 1)
    out = {"n_events": int(len(bs["size"])), "design_size_sum_onset3": float(bs["size"].sum()),
           "events_per_pilot_size_quartile": [int((sb == s).sum()) for s in range(4)]}
    for name, j in COEF.items():
        XtX, XtY = ps[name]
        beta = solve(XtX.sum(0), XtY.sum(0))
        pb = solve(np.einsum("bg,gkl->bkl", Wp, XtX), np.einsum("bg,gkm->bkm", Wp, XtY))
        rep = solve(np.einsum("bg,gkl->bkl", Wb, XtX), np.einsum("bg,gkm->bkm", Wb, XtY))
        vp = np.linalg.inv(XtX.sum(0))[j, j]
        vb = np.linalg.inv(bs[name].sum(0))[j, j]
        o = {}
        for m, k in enumerate(INSTR):
            b0 = float(beta[j, m])
            pci = ci(pb[:, j, m])
            pw = pci[1] - pci[0]
            wa = pw * np.sqrt(vb / vp)
            se_a = wa / 3.92
            rr = rep[:, j, m]
            q = np.percentile(rr, [2.5, 50, 97.5])
            ds = b0 + (pb[:, j, m] - b0) * np.sqrt(vb / vp)
            qd = np.percentile(ds, [2.5, 50, 97.5])
            eff = {"pilot": b0, "half_pilot": b0 / 2, "pilot_ci_lower": pci[0]}

            def pw_dist(d, qq, v):
                est_v = d - b0 + v  # exact OLS shift of every replicate when the true coefficient is v
                return float(np.mean(est_v - (qq[1] - qq[0]) > 0) + np.mean(est_v + (qq[2] - qq[1]) < 0))

            o[k] = {"pilot_beta": b0, "pilot_ci95": pci, "pilot_width": pw,
                    "design_scaling": {"variance_ratio_block_over_pilot": float(vb / vp), "projected_width": float(wa),
                                       "power_bootstrap_shape": {e: pw_dist(ds, qd, v) for e, v in eff.items()},
                                       "power_normal_approx": {e: float(norm.cdf(abs(v) / se_a - 1.96) + norm.cdf(-abs(v) / se_a - 1.96))
                                                               for e, v in eff.items()}},
                    "stratified_resampling": {"median": float(q[1]), "q025": float(q[0]), "q975": float(q[2]),
                                              "projected_width": float(q[2] - q[0]),
                                              "power": {e: pw_dist(rr, q, v) for e, v in eff.items()}}}
        out[name] = o
    return out


def x7():
    t0 = time.time()
    res = {"step": "X7", "choices": __doc__.split("- X7:")[1].strip(),
           "outcome_access": "no NFIRS outcome counts read for 2020-2021 windows or any 2025 data; 2025 eligibility "
                             "from 2024 NFIRS aggregates (prior-year rule)"}
    ep, ev = est.load_events()
    cty = counties().set_index("fips")
    uc = uc_series()
    elig, el = est.eligibility()
    ps = pilot_stats()
    Wp = boot_weights(len(ps["size"]))
    # ---------------- 2020-2021 (existing 2019-2024 event build)
    b21 = ev[ev.year.isin([2020, 2021])]
    pdef = b21[b21.max_peak >= 20000]
    wi = windows_for(pdef, ep, lambda f, y: elig.get((f, y), (False, False))[0], cty, lambda tz: est.END)
    pn = pd.read_parquet(PANEL, columns=["fips", "onset3", "stock"])
    uf, first = np.unique(pn.fips.values, return_index=True)
    starts = dict(zip(uf.tolist(), first.tolist()))
    muG = pq.read_table(PRED, columns=["muG"]).column("muG").to_numpy()
    idx, evv, fpp = [], [], []
    for w in wi.itertuples():
        s = starts[w.fips]
        ii = np.arange(s + est.hidx(w.a), s + est.hidx(w.b) + 1)
        idx.append(ii)
        evv.append(np.full(len(ii), w.event_id))
        fpp.append(np.full(len(ii), w.fips))
    idx, evv, fpp = map(np.concatenate, (idx, evv, fpp))
    on, st = pn.onset3.values[idx].astype(float), pn.stock.values[idx].astype(float)
    ucr = pd.Series(fpp).map(uc).values
    okd = np.isfinite(on) & np.isfinite(st) & np.isfinite(ucr)
    hasG = okd & np.isfinite(muG[idx])
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    pil = set()
    for w in ar.itertuples():
        if w.fips in starts:
            pil.update((starts[w.fips] + np.arange(w.w0, w.w1 + 1)).tolist())
    overlap = int(np.isin(idx, np.fromiter(pil, np.int64)).sum())
    del pn, muG
    bs21 = design_stats(on[okd], st[okd], ucr[okd], evv[okd])
    res["block_2020_2021"] = {
        "events_all_by_year": b21.groupby("year").size().to_dict(),
        "events_pilot_definition_by_year": pdef.groupby("year").size().to_dict(),
        "events_with_eligible_county_by_year": wi.groupby("year").event_id.nunique().to_dict(),
        "eligible_outage_county_windows": int(len(wi)), "eligible_counties_unique": int(wi.fips.nunique()),
        "eligible_county_years": {int(k): int(v) for k, v in el.groupby("year").eligible.sum().items() if k in (2020, 2021)},
        "design_rows": int(okd.sum()), "design_rows_with_G_prediction": int(hasG.sum()),
        "events_with_design_rows": int(len(bs21["events"])),
        "rows_overlapping_pilot_windows": overlap,
        "newly_out_proxy_sum_onset3_over_3": float(on[okd].sum() / 3),
        "design_leverage_top": leverage_top(on[okd], ucr[okd], evv[okd], fpp[okd], ev.set_index("event_id"), cty)}
    save(res, "x7_power.json")
    # ---------------- 2025 (exposure only)
    info = build_2025()
    res["eaglei_2025_build"] = info
    save(res, "x7_power.json")
    import events as evmod
    h, ngaps = load_hourly_2024_2025()
    cust = mcc()
    epi = evmod.episodes(h, cust)
    epi, evi = evmod.link(epi, counties())
    evi["year"] = evi.start.dt.year
    ev25 = evi[(evi.year == 2025) & (evi.max_peak >= 20000)]
    chk24 = int(((evi.year == 2024) & (evi.max_peak >= 20000)).sum())
    e25, noncand = eligibility_from(2024)
    e24, _ = eligibility_from(2023)
    ref24 = el[el.year == 2024].set_index("fips").eligible
    agree24 = float((e24.set_index("fips").eligible.reindex(ref24.index).fillna(False) == ref24).mean())
    el25 = set(e25.loc[e25.eligible, "fips"].astype(int))
    last_local = lambda tz: est.to_local(LAST_UTC_2025, tz).floor("h")  # noqa: E731
    w25 = windows_for(ev25, epi, lambda f, y: f in el25, cty, last_local)
    hg = {f: g.set_index("hour").out.astype(float) for f, g in h[h.fips.isin(w25.fips.unique())].groupby("fips")}
    del h
    utc = pd.date_range(H25_START - pd.Timedelta(hours=14), LAST_UTC_2025, freq="h")
    H25 = pd.date_range(H25_START, H25_END, freq="h")
    O, S, E, F = [], [], [], []
    for f, g in w25.groupby("fips"):
        tz = cty.loc[f, "tzid"]
        s = hg.get(f, pd.Series(dtype=float)).reindex(utc).fillna(0.0)
        loc = s.index.tz_localize("UTC").tz_convert(tz).tz_localize(None)
        o = pd.Series(s.values, index=loc).groupby(level=0).mean().reindex(H25).ffill()
        d1 = (o - o.shift(1)).clip(lower=0)
        on3 = d1 + d1.shift(1) + d1.shift(2)
        stk = o.shift(3)
        for w in g.itertuples():
            sl = slice(w.a, w.b)
            O.append(on3.loc[sl].values)
            S.append(stk.loc[sl].values)
            E.append(np.full(len(O[-1]), w.event_id))
            F.append(np.full(len(O[-1]), f))
    on25, st25, ev25r, f25 = map(np.concatenate, (O, S, E, F))
    uc25 = pd.Series(f25).map(uc).values
    ok25 = np.isfinite(on25) & np.isfinite(st25) & np.isfinite(uc25)
    bs25 = design_stats(on25[ok25], st25[ok25], uc25[ok25], ev25r[ok25])
    g_levels = set(pd.read_parquet(PANEL, columns=["fips"]).fips.unique().tolist())
    res["block_2025"] = {
        "events_all": int((evi.year == 2025).sum()), "events_pilot_definition": int(len(ev25)),
        "events_with_eligible_county": int(w25.event_id.nunique()),
        "eligible_outage_county_windows": int(len(w25)), "eligible_counties_unique": int(w25.fips.nunique()),
        "eligible_counties_not_in_pilot_panel": int(len(set(w25.fips) - g_levels)),
        "eligible_county_years_2025": int(len(el25)),
        "counties_ge12_353_in_2024_not_candidates_eligibility_unknown": int(len(noncand)),
        "design_rows": int(ok25.sum()), "events_with_design_rows": int(len(bs25["events"])),
        "newly_out_proxy_sum_onset3_over_3": float(on25[ok25].sum() / 3),
        "design_leverage_top": leverage_top(on25[ok25], uc25[ok25], ev25r[ok25], f25[ok25], evi.set_index("event_id"), cty),
        "checks": {"pilot_definition_2024_events_in_2024_2025_rebuild": chk24, "pilot_2024_events": 92,
                   "eligibility_rule_reimplementation_agreement_2024": agree24, "gap_hours_2024_2025": ngaps},
        "note": "2025 counterfactual predictions do not exist yet (weather and instruments end in 2024); 2025 NFIRS "
                "availability was not checked (sealed)."}
    save(res, "x7_power.json")
    pil_d = {"n_events": int(len(ps["size"])), "design_size_sum_onset3": float(ps["size"].sum())}
    res["projections"] = {"pilot_self_check": project(ps, {"size": ps["size"], "E1": ps["E1"][0], "B": ps["B"][0],
                                                           "C": ps["C"][0]}, Wp),
                          "block_2020_2021": project(ps, bs21, Wp), "block_2025": project(ps, bs25, Wp)}
    comb = {k: np.concatenate([bs21[k], bs25[k]]) for k in ("E1", "B", "C", "size")}
    res["projections"]["combined_2020_2021_2025"] = project(ps, comb, Wp)
    m21, m25 = okd & (ucr <= 1), ok25 & (uc25 <= 1)
    ps1 = pilot_stats(1.0)
    Wp1 = boot_weights(len(ps1["size"]))
    b21u = design_stats(on[m21], st[m21], ucr[m21], evv[m21])
    b25u = design_stats(on25[m25], st25[m25], uc25[m25], ev25r[m25])
    res["projections_uc_le_1"] = {
        "added_after_results": "u_c > 1 (more >= 20-unit housing units than EAGLE-I modelled customers) marks an "
                               "implausibly small MCC denominator; Henderson NC (u_c 60) dominated the 2020-2021 "
                               "interaction design, so these projections drop counties with u_c > 1 in pilot and blocks",
        "counties_uc_gt_1": {"pilot": int((pd.read_parquet(ROWS, columns=["fips", "uc"]).drop_duplicates("fips").uc > 1).sum()),
                             "block_2020_2021": sorted({int(f) for f, u in zip(fpp[okd], ucr[okd]) if u > 1}),
                             "block_2025": sorted({int(f) for f, u in zip(f25[ok25], uc25[ok25]) if u > 1})},
        "pilot_self_check": project(ps1, {"size": ps1["size"], "E1": ps1["E1"][0], "B": ps1["B"][0], "C": ps1["C"][0]}, Wp1),
        "block_2020_2021": project(ps1, b21u, Wp1), "block_2025": project(ps1, b25u, Wp1),
        "combined_2020_2021_2025": project(ps1, {k: np.concatenate([b21u[k], b25u[k]]) for k in ("E1", "B", "C", "size")}, Wp1)}
    res["projections"]["pilot"] = pil_d
    res["projections"]["power_note"] = (
        "power = probability the block's 95% interval excludes 0 when the true coefficient is the pilot estimate, half "
        "of it, or the pilot lower bound. Replicates (design-scaled pilot bootstrap, or stratified resamples) are "
        "shifted exactly to the assumed effect; a replicate's interval = estimate - (median - 2.5th pct) to estimate + "
        "(97.5th pct - median) of the replicate distribution. The normal approximation (SE = width/3.92) is reported "
        "only as power_normal_approx: it gives 0.28 for the pilot itself although the pilot interval excludes 0, "
        "because the pilot bootstrap is strongly right-skewed. All methods assume block events resemble pilot events "
        "(same size strata or same residual variation per unit of design) and NFIRS reporting like the pilot's.")
    res["secs"] = round(time.time() - t0, 1)
    save(res, "x7_power.json")


# ----------------------------------------------------------------------------------------------- summary
def fmt(v, d=3):
    return "NA" if v is None else f"{v:.{d}f}"


def fci(c, d=3):
    return f"[{c[0]:.{d}f}, {c[1]:.{d}f}]"


def summary():
    J = {}
    for n in ("rows", "x1_magnitude", "x2_elevator_exposure", "x3_tiers", "x4_event_distribution", "x5_time_of_day",
              "x6_lag_profile", "x7_power"):
        p = os.path.join(OUT, n + ".json")
        J[n] = json.load(open(p)) if os.path.exists(p) else None
    L = ["# EXPLORATORY analyses X1-X7 (development data only)", "",
         f"**{LABEL}**", "",
         "Plan: `research/exploratory-plan.md`. Code: `experiments/code/exploratory.py`. Primary instrument G (pilot "
         "rule); T and L alongside. Intervals: 2,000 event-bootstrap resamples (percentile). Outcome counts were read "
         "only at the 2022-2024 pilot analysis-window rows; 2020-2021 and 2025 enter X7 through EAGLE-I exposure only.",
         f"Generated {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}.", ""]
    r = J["rows"]
    if r:
        L += [f"Rows: {r['n_rows_ok']:,} E1 rows over {r['n_events_ok']} events and {r['n_counties_ok']} counties "
              f"(E1 G beta_on reproduced: {r['E1_G_reproduced']}).", ""]
    x = J["x1_magnitude"]
    if x:
        g = x["G"]
        L += ["## X1 Magnitude", "",
              "| instrument | beta_on per 10k onset3 per h | excess per million newly-out customers | total onset-attributable excess (analysis rows) |",
              "|---|---|---|---|"]
        for k in INSTR:
            q = x[k]
            L.append(f"| {k} | {fmt(q['beta_on_per_10k_onset3_per_h'], 4)} {fci(q['beta_on_ci95'], 4)} | "
                     f"{fmt(q['excess_per_million_newly_out'], 2)} {fci(q['excess_per_million_ci95'], 2)} | "
                     f"{fmt(q['total_onset_attributable_excess'], 1)} {fci(q['total_onset_attributable_excess_ci95'], 1)} |")
        dd = g["decomposition_of_observed_excess"]
        L += ["", f"Newly-out customers in the analysis windows: {x['newly_out_customers_in_windows']:,.0f} "
              f"(sum onset3 / newly-out = {x['sum_onset3_over_newly_out']:.3f}). Observed excess (G) over all analysis "
              f"rows {dd['observed_excess_sum']:.1f} {fci(g['observed_excess_sum_ci95'], 1)} = intercept "
              f"{dd['intercept_part']:.1f} + onset {dd['onset_part']:.1f} + stock {dd['stock_part']:.1f}."]
        sg = x.get("observed_excess_by_window_segment")
        if sg:
            L += ["Observed excess (G) by window segment: " + "; ".join(
                f"{s} {v['excess_G']:.1f} over {v['county_hours']:,} county-hours ({v['excess_G_per_county_hour']:.4f}/h vs mean mu "
                f"{v['mean_muG']:.4f})" for s, v in sg.items()) + "."]
        ex = x.get("extrapolation_all_pilot_events")
        if ex:
            L += [f"Extrapolated to all {ex['n_pilot_events']} pilot events' episode counties "
                  f"({ex['newly_out_customers_all_episode_counties']:,.0f} newly-out customers; analysis windows hold "
                  f"{100 * ex['newly_out_eligible_share']:.1f}%): {ex['G']['implied_excess_all_pilot_episode_counties']:.1f} "
                  f"{fci(ex['G']['ci95'], 1)} NFIRS-reporting-equivalent rescues (G). {ex['note']}."]
        L.append("")
    x = J["x2_elevator_exposure"]
    if x:
        u = x["uc_county_distribution"]
        L += ["## X2 Elevator exposure (u_c = units in >= 20-unit structures per EAGLE-I customer)", "",
              f"{x['n_counties']} counties; u_c median {u['median']:.3f}, 10-90% {fci(u['q10_q90'])}, max {u['max']:.2f} "
              f"({u['n_gt_1']} counties > 1); correlation with share20 {u['corr_with_share20']:.2f}.", "",
              "| instrument | onset3 x u_c alone (per 10k units/h) | onset3 x u_c with onset3 | onset3 with onset3 x u_c |",
              "|---|---|---|---|"]
        for k in INSTR:
            b, c, o = x["B_onset_x_uc_interaction"][k], x["C_both_interaction"][k], x["C_both_onset_coef"][k]
            L.append(f"| {k} | {b['coef_per_10k_units_per_h']:.4f} {fci(b['ci95'], 4)} | "
                     f"{c['coef_per_10k_units_per_h']:.4f} {fci(c['ci95'], 4)} | {o['coef']:.4f} {fci(o['ci95'], 4)} |")
        L += ["", "Held-out Poisson deviance differences (negative = better than onset3 alone):", "",
              "| comparison | instrument | leave-one-event-out delta [95% CI] | events better | 10-fold delta |", "|---|---|---|---|---|"]
        for cmp_ in ("B_onset_x_uc_minus_A_onset", "C_both_minus_A_onset", "A_onset_minus_base"):
            for k in INSTR:
                q = x["loeo"]["comparisons"][cmp_][k]
                t10 = x.get("tenfold", {}).get("comparisons", {}).get(cmp_, {}).get(k)
                L.append(f"| {cmp_} | {k} | {q['delta_deviance']:.2f} {fci(q['ci95'], 2)} | "
                         f"{100 * q['share_events_better']:.0f}% | {fmt(t10['delta_deviance'], 2) if t10 else 'NA'} |")
        fm = x["loeo"]["models"]
        L += ["", "Held-out predictions below 1e-6 were floored (G): " + "; ".join(
            f"{nm} {fm[nm]['n_pred_floored']['G']} rows ({fm[nm]['n_pred_floored_with_y_pos']['G']} with y > 0; deviance "
            f"{fm[nm]['deviance_from_floored_rows']['G']:.1f}; events {fm[nm]['events_with_floored_rows']['G']})"
            for nm in ("A_onset", "B_onset_x_uc", "C_both") if "n_pred_floored_with_y_pos" in fm[nm]) + "."]
        s = x.get("sensitivity_floor_0.1mu")
        if s:
            q, q2 = s["comparisons"]["B_onset_x_uc_minus_A_onset"]["G"], s["comparisons"]["C_both_minus_A_onset"]["G"]
            L += [f"Sensitivity floor 0.1 x mu (G): B - A delta {q['delta_deviance']:.2f} {fci(q['ci95'], 2)}; C - A "
                  f"{q2['delta_deviance']:.2f} {fci(q2['ci95'], 2)}."]
        s = x.get("sensitivity_uc_main_effect")
        if s:
            q = s["comparisons"]["B_onset_x_uc_minus_A_onset"]["G"]
            L += [f"Sensitivity with u_c main effect (G): B - A delta {q['delta_deviance']:.2f} {fci(q['ci95'], 2)}."]
        s = x.get("sensitivity_uc_le_1")
        if s:
            q = s["comparisons"]["B_onset_x_uc_minus_A_onset"]["G"]
            L += [f"Sensitivity u_c <= 1 (G): B - A delta {q['delta_deviance']:.2f} {fci(q['ci95'], 2)}."]
        L.append("")
    x = J["x3_tiers"]
    if x:
        L += ["## X3 Tiers of u_c", "", "| tier | u_c range | counties | events | newly-out share | excess per 100k newly-out, G | T | L |",
              "|---|---|---|---|---|---|---|---|"]
        for n, t in x["tiers"].items():
            L.append(f"| {n} | {fci(t['uc_range'])} | {t['n_counties']} | {t['n_events']} | {100 * t['newly_out_share']:.1f}% | "
                     f"{t['G']['excess_per_100k_newly_out']:.3f} {fci(t['G']['per_100k_ci95'])} | "
                     f"{t['T']['excess_per_100k_newly_out']:.3f} | {t['L']['excess_per_100k_newly_out']:.3f} |")
        d = x["difference_tertile3_minus_tertile1_per_100k"]["G"]
        L += ["", f"Tertile 3 minus tertile 1 (G): {d['diff']:.3f} {fci(d['ci95'])} per 100k newly-out customers.", ""]
    x = J["x4_event_distribution"]
    if x:
        q, lo = x["first24h_G"], x["loeo_beta_on_G"]
        L += ["## X4 Event distribution", "",
              f"First-24 h excess (G) summed over {x['n_events']} events: {q['total_excess']:.1f} {fci(q['total_excess_ci95'], 1)}; "
              f"top five events {q['top5_sum']:.1f} = {100 * q['top5_share_of_net_total']:.1f}% of the net total "
              f"({100 * q['top5_share_of_positive_excess']:.1f}% of positive excess); {q['n_events_positive']} events positive, "
              f"{q['n_events_negative']} negative; {q['n_events_to_reach_50pct_of_net_total']} events reach half the net total. "
              f"Top-5 events carry {100 * x['top5_newly_out_share']:.1f}% of first-24 h newly-out customers.", "",
              "| event | start (UTC) | states | counties | newly-out 24 h | observed | expected (G) | excess (G) |", "|---|---|---|---|---|---|---|---|"]
        for e in x["top5_events_G"]:
            L.append(f"| {e['event_id']} | {e['start_utc']} | {e['states']} | {e['n_counties']:.0f} | {e['newly']:,.0f} | "
                     f"{e['y']:.0f} | {e['muG']:.1f} | {e['excess_G']:.1f} |")
        L += ["", f"Leave-one-event-out beta_on (G): {lo['min']:.4f} to {lo['max']:.4f} "
              f"({lo['range_pct_of_full'][0]:+.1f}% to {lo['range_pct_of_full'][1]:+.1f}% of {lo['full']:.4f}); min when "
              f"dropping event {lo['min_dropped_event']}. Dropping the five most influential events: "
              f"{lo['drop_5_most_influential_events']['beta_on']:.4f}; dropping the top-5 first-24 h events: "
              f"{lo['drop_top5_first24h_excess_events']['beta_on']:.4f}. T: "
              f"{x['loeo_beta_on_T']['min']:.4f}-{x['loeo_beta_on_T']['max']:.4f}; L: "
              f"{x['loeo_beta_on_L']['min']:.4f}-{x['loeo_beta_on_L']['max']:.4f}."]
        if x.get("onset_leverage_share_top5"):
            L += ["", "Onset3 leverage (share of centered sum of squares) and beta_on without the event (G): " + "; ".join(
                f"event {d['event_id']} ({d['states']}, {d['start_utc'][:10]}) {100 * d['share_of_centered_sum_sq_onset3']:.1f}% -> "
                f"{d['loeo_beta_on_G']:.4f}" for d in x["onset_leverage_share_top5"]) + "."]
        L.append("")
    x = J["x5_time_of_day"]
    if x:
        L += ["## X5 Time of day (local clock band of the increment)", "",
              "| band | newly-out share | per million newly-out, G | diff vs 12-18, G | T | L |", "|---|---|---|---|---|---|"]
        for b, q in x["bands"].items():
            L.append(f"| {b} | {100 * q['newly_out_share']:.1f}% | {q['G']['per_million_newly_out']:.2f} {fci(q['G']['per_million_ci95'], 2)} | "
                     f"{q['G']['diff_vs_12_18_per_million']:+.2f} {fci(q['G']['diff_vs_12_18_ci95'], 2)} | "
                     f"{q['T']['per_million_newly_out']:.2f} | {q['L']['per_million_newly_out']:.2f} |")
        L.append("")
    x = J["x6_lag_profile"]
    if x:
        L += ["## X6 Lag profile (excess in hour k after onset, per million newly-out customers)", "",
              "| lag | G | T | L |", "|---|---|---|---|"]
        for j in range(6):
            L.append(f"| {j} | {x['lags']['G'][f'lag{j}']['per_million']:.2f} {fci(x['lags']['G'][f'lag{j}']['per_million_ci95'], 2)} | "
                     f"{x['lags']['T'][f'lag{j}']['per_million']:.2f} | {x['lags']['L'][f'lag{j}']['per_million']:.2f} |")
        g = x["lags"]["G"]
        L += ["", f"Cumulative lags 0-5 (G): {g['cumulative_0_5_per_million']:.2f} {fci(g['cumulative_ci95'], 2)} per million; "
              f"lags 0-2: {g['cumulative_0_2_per_million']:.2f} {fci(g['cumulative_0_2_ci95'], 2)}; V1-implied 6 h: "
              f"{g['V1_implied_6h_per_million']:.2f}.", ""]
        dl = x.get("diagnostic_leads_and_lags")
        if dl:
            L += ["### X6 diagnostic: leads -3..-1 h added (not a planned estimand)", "", f"{dl['added_after_results']}.", "",
                  "| hour from recorded onset | observed | expected (G) | excess (G) | newly-out customers |", "|---|---|---|---|---|"]
            for p, v in dl["excess_and_newly_out_by_hour_from_onset_G"].items():
                L.append(f"| {p} | {v['observed']:.0f} | {v['expected']:.1f} | {v['excess']:.1f} | {v['newly_out']:,.0f} |")
            L += ["", "| lag (h; negative = newly-out recorded after the rescue hour) | per million, G | T | L |", "|---|---|---|---|"]
            for lab in ["-3", "-2", "-1"] + [str(k) for k in range(6)]:
                q = dl["G"][f"lag{lab}"]
                L.append(f"| {lab} | {q['per_million']:.2f} {fci(q['per_million_ci95'], 2)} | {dl['T'][f'lag{lab}']['per_million']:.2f} | "
                         f"{dl['L'][f'lag{lab}']['per_million']:.2f} |")
            L += ["", f"Cumulative leads 1-3 (G): {dl['G']['cumulative_leads_1_3_per_million']:.2f} {fci(dl['G']['cumulative_leads_1_3_ci95'], 2)}; "
                  f"leads + lags 0-5: {dl['G']['cumulative_all_per_million']:.2f} {fci(dl['G']['cumulative_all_ci95'], 2)} per million.", ""]
    x = J["x7_power"]
    if x:
        L += ["## X7 Power for confirmation (exposure only)", ""]
        b = x.get("block_2020_2021")
        if b:
            L += [f"2020-2021: pilot-definition events {b['events_pilot_definition_by_year']}; with >= 1 eligible county "
                  f"{b['events_with_eligible_county_by_year']}; {b['eligible_outage_county_windows']} county windows, "
                  f"{b['eligible_counties_unique']} unique eligible counties; eligible county-years {b['eligible_county_years']}; "
                  f"{b['design_rows']:,} design rows ({b['design_rows_with_G_prediction']:,} with a G prediction); "
                  f"rows overlapping pilot windows: {b['rows_overlapping_pilot_windows']}."]
        b = x.get("block_2025")
        if b:
            L += [f"2025: {b['events_all']} events, {b['events_pilot_definition']} pilot-definition, "
                  f"{b['events_with_eligible_county']} with >= 1 eligible county; {b['eligible_outage_county_windows']} county "
                  f"windows, {b['eligible_counties_unique']} unique eligible counties ({b['eligible_counties_not_in_pilot_panel']} "
                  f"not in the pilot panel); {b['eligible_county_years_2025']} eligible county-years from 2024 aggregates; "
                  f"{b['counties_ge12_353_in_2024_not_candidates_eligibility_unknown']} counties with >= 12 type-353 in 2024 "
                  f"lack a 2024 all-incident pull (eligibility unknown). Checks: {b['checks']}."]
        pj = x.get("projections")
        if pj:
            L += ["", "Power columns: effect = pilot estimate / half of it / pilot lower bound (G).", "",
                  "| block | events | coefficient | pilot width | design-scaled width | resampling width (median) | power, design-scaled | power, resampling | power, normal approx. |",
                  "|---|---|---|---|---|---|---|---|---|"]
            for bn in ("pilot_self_check", "block_2020_2021", "block_2025", "combined_2020_2021_2025"):
                p = pj[bn]
                for nm, lab in (("E1", "beta_on"), ("C", "onset3 x u_c (with onset3)"), ("B", "onset3 x u_c (alone)")):
                    q = p[nm]["G"]
                    sr, dsc = q["stratified_resampling"], q["design_scaling"]
                    f3 = lambda d: f"{d['pilot']:.2f} / {d['half_pilot']:.2f} / {d['pilot_ci_lower']:.2f}"  # noqa: E731
                    L.append(f"| {bn} | {p['n_events']} | {lab} | {q['pilot_width']:.4f} | {dsc['projected_width']:.4f} | "
                             f"{sr['projected_width']:.4f} ({sr['median']:.4f}) | {f3(dsc['power_bootstrap_shape'])} | "
                             f"{f3(sr['power'])} | {f3(dsc['power_normal_approx'])} |")
            L += ["", pj["power_note"]]
            pu = x.get("projections_uc_le_1")
            if pu:
                L += ["", f"Interaction projections restricted to u_c <= 1 ({pu['added_after_results']}; counties with u_c > 1: "
                      f"{pu['counties_uc_gt_1']}):", "",
                      "| block | events | coefficient | pilot width | design-scaled width | resampling width | power, design-scaled | power, resampling |",
                      "|---|---|---|---|---|---|---|---|"]
                for bn in ("pilot_self_check", "block_2020_2021", "block_2025", "combined_2020_2021_2025"):
                    p = pu[bn]
                    for nm, lab in (("C", "onset3 x u_c (with onset3)"), ("B", "onset3 x u_c (alone)")):
                        q = p[nm]["G"]
                        sr, dsc = q["stratified_resampling"], q["design_scaling"]
                        f3 = lambda d: f"{d['pilot']:.2f} / {d['half_pilot']:.2f} / {d['pilot_ci_lower']:.2f}"  # noqa: E731
                        L.append(f"| {bn} | {p['n_events']} | {lab} | {q['pilot_width']:.4f} | {dsc['projected_width']:.4f} | "
                                 f"{sr['projected_width']:.4f} | {f3(dsc['power_bootstrap_shape'])} | {f3(sr['power'])} |")
            for bn in ("block_2020_2021", "block_2025"):
                lv = x[bn].get("design_leverage_top")
                if lv:
                    L += ["", f"{bn} design leverage (share of sum of squares): onset3 " +
                          "; ".join(f"{d['county']} ev {d['event_id']} {d['event_start_utc'][:10]} {100 * d['share']:.0f}%" for d in lv["onset3"][:3]) +
                          ". onset3 x u_c " +
                          "; ".join(f"{d['county']} (u_c {d['uc']:.2f}) ev {d['event_id']} {d['event_start_utc'][:10]} {100 * d['share']:.0f}%" for d in lv["onset3_x_uc"][:3]) + "."]
        L.append("")
    F = []
    x4, x1, x6, x7, x2 = (J[k] for k in ("x4_event_distribution", "x1_magnitude", "x6_lag_profile", "x7_power", "x2_elevator_exposure"))
    if x4 and x4.get("onset_leverage_share_top5"):
        t = x4["onset_leverage_share_top5"][0]
        nm = ", Hurricane Beryl" if t["event_id"] == 1154 else ""
        F.append(f"Leverage: event {t['event_id']} ({t['states']}, {t['start_utc'][:10]}{nm}) holds "
                 f"{100 * t['share_of_centered_sum_sq_onset3']:.0f}% of the centered onset3 sum of squares; without it beta_on (G) is "
                 f"{t['loeo_beta_on_G']:.4f} vs {x4['loeo_beta_on_G']['full']:.4f}. The pilot bootstrap is bimodal (resamples with or "
                 "without this event), so percentile intervals, projections and power are all shaped by one event. A leverage-robust "
                 "confirmatory estimator (for example an event-weighted ratio or a pre-set cap on per-event weight) should be considered.")
    if x6 and x6.get("diagnostic_leads_and_lags"):
        h = x6["diagnostic_leads_and_lags"]["excess_and_newly_out_by_hour_from_onset_G"]
        F.append(f"Timing: excess (G) is {h['-1']['excess']:.0f} in the hour before the county's recorded episode onset and "
                 f"{h['0']['excess']:.0f} in the onset hour, with {h['-1']['newly_out']:,.0f} vs {h['0']['newly_out']:,.0f} newly-out "
                 "customers; consistent with EAGLE-I recording outages about 1 h after they start (in the pilot's Moore County trace "
                 "the first EAGLE-I rise is at 20:15 local, about an hour after the attack reported just after 19:00), and also with "
                 "momentary interruptions or the hazard itself preceding the recorded sustained outage; the data here cannot "
                 "separate these. onset3 (lags "
                 "0-2) then misses excess that lands in lead hours, which the E1 intercept absorbs; the confirmatory onset window "
                 "should be set with this in mind (e.g., include lead 1), decided before any 2020-2021 or 2025 outcome is read.")
    if x1 and x1.get("observed_excess_by_window_segment"):
        d = x1["G"]["decomposition_of_observed_excess"]
        F.append(f"Intercept: of {d['observed_excess_sum']:.0f} observed excess rescues (G) in the analysis rows, the onset term accounts "
                 f"for {d['onset_part']:.0f} and the intercept for {d['intercept_part']:.0f}; the pre-onset and first-24 h segments hold most of "
                 "the intercept part, so 'total excess' and 'onset-attributable excess' differ by a factor of about four.")
    if x7:
        pu = x7.get("projections_uc_le_1", {}).get("counties_uc_gt_1")
        if pu:
            F.append(f"u_c denominator: counties with u_c > 1 (EAGLE-I modelled customers implausibly small): pilot {pu['pilot']}, "
                     f"2020-2021 {pu['block_2020_2021']}, 2025 {pu['block_2025']}; all are North Carolina counties, where EAGLE-I's "
                     "modelled customer counts are far below housing units (Mecklenburg 28,172 vs 491,721 units; Durham 6,008 vs 149,150; "
                     "Henderson 24; NC median customers/units 0.50 vs 1.09 nationally). Henderson NC (u_c ~60) alone drives the "
                     "unrestricted 2020-2021 interaction design. The same undercount affects the pilot's fraction-based episode "
                     "threshold (10% of customers) and the 0.5% non-outage flag in those counties. The confirmatory u_c needs a robust "
                     "denominator (e.g., ACS occupied units) or a cap.")
        b = x7.get("block_2025", {})
        lv = b.get("design_leverage_top", {}).get("onset3")
        if lv:
            F.append(f"2025 design: two January 2025 Southern California county-events ({lv[0]['county']} {100 * lv[0]['share']:.0f}%, "
                     f"{lv[1]['county']} {100 * lv[1]['share']:.0f}% of the onset3 sum of squares; likely wind/fire de-energization) dominate "
                     f"the 2025 block; {b.get('counties_ge12_353_in_2024_not_candidates_eligibility_unknown')} counties with >= 12 type-353 "
                     "in 2024 have no 2024 all-incident pull, so 2025 eligibility is a lower bound until that aggregate query is run.")
        F.append("Power: the normal approximation fails the pilot self-check (0.28 for a pilot whose interval excludes 0); the "
                 "design-scaled bootstrap and stratified-resampling projections agree with each other on the pilot (0.78-0.80).")
    if x2:
        fm = x2["loeo"]["models"]["B_onset_x_uc"]
        if "events_with_floored_rows" in fm:
            F.append(f"X2 deviance: held-out predictions below zero were floored; they fall in events {fm['events_with_floored_rows']['G']} "
                     "and inflate the onset3 x u_c penalty; the 0.1 x mu floor sensitivity keeps the ranking.")
    if F:
        L += ["## Flags and problems", ""] + [f"- {s}" for s in F] + [""]
    with open(os.path.join(OUT, "exploratory-summary.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    {"rows": rows, "x1": x1, "x2": x2, "x3": x3, "x4": x4, "x5": x5, "x6": x6, "build25": build_2025, "x7": x7,
     "summary": summary}[sys.argv[1]]()

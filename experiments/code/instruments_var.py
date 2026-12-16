"""Instrument variance model and validity tests v2 (strengthening plan v2, item 2).

The mean models are not refitted: T, G and L predictions come from scratch/panel/predictions.parquet (instruments.py).
Dispersion (NB2, Var = mu + alpha_k mu^2, alpha_k by county volume tier) is estimated by maximum likelihood with mu
fixed, on training non-outage rows only, at two scales:
- hourly alpha_k on training county-hours (hourly PI coverage, NB calibration slope);
- window alpha_k^W on non-overlapping 79-h training windows wholly inside one county's training rows (the
  aggregation of the pseudo-onset statistic).
Validity tests are recomputed on the unchanged validation rows; the pseudo-onset draws reproduce instruments.py's
random stream, so the 1,000 pseudo-onsets and their excess are identical and only the variance changes.
Specification: derived/strengthen/notes.json (item2_spec).
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.special import gammaln
from scipy.stats import nbinom, poisson

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, SCR, SEED  # noqa: E402
from instruments import calib_slope, dev, split  # noqa: E402

P = os.path.join(SCR, "panel")
OUT = os.path.join(DERIVED, "strengthen", "instrument-validity-v2.json")
INSTR = ["T", "G", "L"]
WIN = 79
NTIER = 4


def write(res):
    with open(OUT, "w") as f:
        json.dump(res, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def nb_loglik(y, mu, alpha):
    """Sum of NB2 log-likelihood without -log y! (constant in alpha), in the form
    sum_{j<y} log1p(j alpha) + y log mu - (y + 1/alpha) log1p(mu alpha), which is exact and stable as alpha -> 0."""
    if alpha <= 0:
        return float(np.sum(y * np.log(mu) - mu))
    ymax = int(y.max()) if len(y) else 0
    if ymax > 500:
        r = 1.0 / alpha
        lf = gammaln(y + r) - gammaln(r) - y * np.log(r)
    else:
        lf = np.zeros(len(y))
        for j in range(1, ymax):
            lf[y > j] += np.log1p(j * alpha)
    return float(np.sum(lf + y * np.log(mu) - (y + 1.0 / alpha) * np.log1p(mu * alpha)))


def fit_alpha(y, mu):
    """MLE of alpha with mu fixed; returns alpha (0 if Poisson is not improved), LR statistic, approx SE of log alpha."""
    ll0 = nb_loglik(y, mu, 0.0)
    f = lambda la: -nb_loglik(y, mu, np.exp(la))  # noqa: E731
    o = minimize_scalar(f, bounds=(np.log(1e-5), np.log(100.0)), method="bounded", options={"xatol": 1e-4})
    la, ll = o.x, -o.fun
    lr = 2 * (ll - ll0)
    if lr <= 0:
        return {"alpha": 0.0, "lr_vs_poisson": 0.0, "se_log_alpha": None, "at_bound": False}
    h = 1e-2
    d2 = (f(la + h) - 2 * o.fun + f(la - h)) / h ** 2
    return {"alpha": float(np.exp(la)), "lr_vs_poisson": float(lr),
            "se_log_alpha": float(1 / np.sqrt(d2)) if d2 > 0 else None,
            "at_bound": bool(la > np.log(100.0) - 1e-3 or la < np.log(1e-5) + 1e-3)}


def nb_cdf(y, mu, alpha):
    a = np.asarray(alpha, float)
    out = poisson.cdf(y, mu)
    m = a > 0
    if np.any(m):
        r = 1.0 / a[m] if a.ndim else 1.0 / a
        mm = mu[m]
        out[m] = nbinom.cdf(y[m], r, r / (r + mm))
    return out


def coverage_nb(y, mu, alpha, V):
    Fy = nb_cdf(y, mu, alpha)
    Fy1 = np.where(y > 0, nb_cdf(np.maximum(y - 1, 0), mu, alpha), 0.0)
    u = Fy1 + V * (Fy - Fy1)
    return float(np.mean((u >= 0.05) & (u <= 0.95)))


def coverage_pois(y, mu, V):
    Fy = poisson.cdf(y, mu)
    Fy1 = np.where(y > 0, poisson.cdf(y - 1, mu), 0.0)
    u = Fy1 + V * (Fy - Fy1)
    return float(np.mean((u >= 0.05) & (u <= 0.95)))


def calib_slope_nb(y, mu, alpha, maxit=100, tol=1e-12):
    """Slope on log(mu) in an NB2 GLM (log link) of y on [1, log mu] with row-specific known alpha."""
    x = np.log(mu)
    X = np.column_stack([np.ones(len(y)), x])
    b = np.array([0.0, 1.0])
    for _ in range(maxit):
        eta = np.clip(X @ b, -30, 30)
        m = np.exp(eta)
        w = m / (1 + alpha * m)
        z = eta + (y - m) / m
        A = (X * w[:, None]).T @ X
        bn = np.linalg.solve(A, (X * w[:, None]).T @ z)
        if np.max(np.abs(bn - b)) < tol:
            b = bn
            break
        b = bn
    return float(b[1])


def nb_logscore(y, mu, alpha):
    """Mean NB2 negative log predictive density (log y! included), alpha row-specific."""
    a = np.asarray(alpha, float)
    out = -(y * np.log(mu) - mu - gammaln(y + 1))
    m = a > 0
    r = 1.0 / a[m]
    mm, yy = mu[m], y[m]
    out[m] = -(gammaln(yy + r) - gammaln(r) - gammaln(yy + 1) + r * np.log(r / (r + mm)) + yy * np.log(mm / (r + mm)))
    return float(out.mean())


def windows(mask, fips, grid=True):
    """Start indices i with rows i..i+WIN-1 all in mask and in one county; grid=True keeps i % WIN == 0 (non-overlapping)."""
    N = len(mask)
    cs = np.concatenate([[0], np.cumsum(mask.astype(np.int64))])
    i = np.arange(0, N - WIN + 1)
    if grid:
        i = i[i % WIN == 0]
    ok = ((cs[i + WIN] - cs[i]) == WIN) & (fips[i] == fips[i + WIN - 1])
    return i[ok]


def window_sums(a, starts):
    """Sums over rows start..start+WIN-1; windows are chosen wholly finite, so NaN elsewhere is zeroed first."""
    a = np.where(np.isfinite(a), a, 0.0).astype(np.float64)
    cs = np.concatenate([[0], np.cumsum(a)])
    return cs[starts + WIN] - cs[starts]


def pseudo_picks(pn_hour, fips, val, finite, onsets, rng, n=1000):
    """Exactly instruments.pseudo_onsets' draw sequence; returns window start rows (i - 6)."""
    season = ((pn_hour.dt.month.values % 12) // 3)
    hod = pn_hour.dt.hour.values
    ok = val & finite
    N = len(ok)
    cs = np.concatenate([[0], np.cumsum(ok.astype(np.int64))])
    cand = np.zeros(N, bool)
    i = np.arange(6, N - 72)
    cand[i] = ((cs[i + 73] - cs[i - 6]) == 79) & (fips[i - 6] == fips[i + 72])
    idx_by = pd.DataFrame({"i": np.where(cand)[0], "fips": fips[cand], "hod": hod[cand], "season": season[cand]})
    groups = {k: g.i.values for k, g in idx_by.groupby(["fips", "hod", "season"])}
    by_hs = {k: g.i.values for k, g in idx_by.groupby(["hod", "season"])}
    picks, fb = [], []
    for _ in range(n):
        o = onsets.iloc[rng.integers(len(onsets))]
        pool = groups.get((o.fips, o.hod, o.season))
        f = pool is None or len(pool) == 0
        if f:
            pool = by_hs.get((o.hod, o.season))
        if pool is None or len(pool) == 0:
            continue
        picks.append(int(pool[rng.integers(len(pool))]))
        fb.append(f)
    return np.array(picks) - 6, np.array(fb)


def expected_share(M, alpha):
    """Model-implied P(|z| > 1.96) for a window sum S ~ NB2(M, alpha) (Poisson if alpha = 0), z = (S - M) / sd."""
    sd = np.sqrt(M + alpha * M ** 2)
    s_hi = np.floor(M + 1.96 * sd) + 1
    s_lo = np.ceil(M - 1.96 * sd) - 1
    a = np.broadcast_to(np.asarray(alpha, float), M.shape)
    return float(np.mean(1 - nb_cdf(s_hi - 1, M, a) + np.where(s_lo >= 0, nb_cdf(np.maximum(s_lo, 0), M, a), 0.0)))


def pit_window_share(S, M, alpha, V):
    """Share outside the central 95% under the model by randomized PIT (exact level for discrete sums)."""
    a = np.broadcast_to(np.asarray(alpha, float), M.shape)
    F = nb_cdf(S, M, a)
    F1 = np.where(S > 0, nb_cdf(np.maximum(S - 1, 0), M, a), 0.0)
    u = F1 + V * (F - F1)
    return float(np.mean((u < 0.025) | (u > 0.975)))


def summarize_z(z, excess):
    se = excess.std(ddof=1) / np.sqrt(len(excess))
    return {"n": int(len(z)), "share_abs_z_gt_1.96": float(np.mean(np.abs(z) > 1.96)),
            "mean_pseudo_excess": float(excess.mean()),
            "ci95": [float(excess.mean() - 1.96 * se), float(excess.mean() + 1.96 * se)]}


def run():
    t0 = time.time()
    res = {"spec": "derived/strengthen/notes.json item2_spec", "status": "running"}
    old = json.load(open(os.path.join(DERIVED, "instrument-validity.json")))
    pn = pd.read_parquet(os.path.join(P, "panel.parquet"),
                         columns=["fips", "hour", "y", "nonout", "eligible", "heldout_week"])
    pr = pd.read_parquet(os.path.join(P, "predictions.parquet"), columns=["muTf", "muG", "muL"])
    log("loaded", len(pn), round(time.time() - t0, 1), "s")
    train, val = split(pn)
    fips = pn.fips.values
    y_all = pn.y.values.astype(float)
    tr = pn[train]
    cmean = tr.groupby("fips").y.mean()
    q = np.quantile(cmean.values, [0.25, 0.5, 0.75])
    tier_c = pd.Series(np.searchsorted(q, cmean.values, side="right"), index=cmean.index)
    tier = pd.Series(fips).map(tier_c).values  # NaN for counties without training rows
    has_t = np.isfinite(tier)
    tier = np.where(has_t, tier, -1).astype(int)
    full = {"T": pr.muTf.values.astype(float), "G": pr.muG.values.astype(float), "L": pr.muL.values.astype(float)}
    fin = np.all([np.isfinite(m) for m in full.values()], axis=0)
    res["tiers"] = {"cmean_quartile_cuts": [float(v) for v in q],
                    "n_counties": {int(k): int(v) for k, v in tier_c.value_counts().sort_index().items()},
                    "train_rows": {int(k): int(np.sum(train & (tier == k))) for k in range(NTIER)}}
    del tr

    # ---- dispersion on training rows ----
    trm = train & fin & has_t
    res["n_train_rows_used"] = int(trm.sum())
    wst = windows(trm, fips)
    wtier = tier[wst]
    res["n_train_windows"] = int(len(wst))
    res["train_windows_by_tier"] = {int(k): int(np.sum(wtier == k)) for k in range(NTIER)}
    Sw = window_sums(y_all, wst)
    disp = {}
    for k in INSTR:
        mu = full[k]
        Mw = window_sums(mu, wst)
        d = {"hourly": {}, "window": {}, "window_pooled": None, "quasi_poisson_window_phi": {}}
        for t in range(NTIER):
            m = trm & (tier == t)
            d["hourly"][t] = fit_alpha(y_all[m], mu[m])
            mw = wtier == t
            d["window"][t] = fit_alpha(Sw[mw], Mw[mw])
            d["quasi_poisson_window_phi"][t] = float(np.sum((Sw[mw] - Mw[mw]) ** 2 / Mw[mw]) / mw.sum())
            log(k, "tier", t, "hourly", d["hourly"][t]["alpha"], "window", d["window"][t]["alpha"])
        d["window_pooled"] = fit_alpha(Sw, Mw)
        disp[k] = d
        res["dispersion"] = disp
        write(res)
    del Sw

    # ---- validation tests ----
    common = val & fin & has_t
    common_old = val & fin
    res["n_val_rows_common"] = int(common.sum())
    res["n_val_rows_common_pilot_definition"] = int(common_old.sum())
    res["val_rows_dropped_no_tier"] = int((common_old & ~has_t).sum())
    rng = np.random.default_rng(SEED)
    n_old = int(common_old.sum())
    V = {k: rng.uniform(size=n_old) for k in INSTR}  # instruments.coverage draws, in T, G, L order
    y = y_all[common_old]
    tv = tier[common_old]
    for k in INSTR:
        mu = full[k][common_old]
        ah = np.array([disp[k]["hourly"][t]["alpha"] for t in range(NTIER)])[np.clip(tv, 0, NTIER - 1)]
        ah = np.where(tv >= 0, ah, 0.0)
        r = {"poisson_deviance": dev(y, mu),
             "calibration_slope_poisson_glm": calib_slope(y, mu),
             "calibration_slope_nb_glm": calib_slope_nb(y, mu, ah),
             "pi90_coverage_randomized_poisson": coverage_pois(y, mu, V[k]),
             "pi90_coverage_randomized_nb": coverage_nb(y, mu, ah, V[k]),
             "mean_log_score_poisson": nb_logscore(y, mu, np.zeros(len(y))),
             "mean_log_score_nb": nb_logscore(y, mu, ah),
             "mean_pred": float(mu.mean())}
        res[k] = r
        log(k, json.dumps(r))
        write(res)
    res["val_mean_y"] = float(y.mean())

    # ---- pseudo-onsets (same draws as instruments.py) ----
    onsets = pd.read_csv(os.path.join(SCR, "pilot_onsets.csv"))
    starts, fb = pseudo_picks(pn.hour, fips, val, fin, onsets, rng)
    res["pseudo_onset_fallback_draws"] = int(fb.sum())
    S = window_sums(y_all, starts)
    wt = tier[starts]
    in2024 = (pn.hour.values[starts + 6].astype("datetime64[Y]").astype(int) + 1970) == 2024
    po = {}
    for k in INSTR:
        mu = full[k]
        M = window_sums(mu, starts)
        M2 = window_sums(mu ** 2, starts)
        e = S - M
        aW = np.array([disp[k]["window"][t]["alpha"] for t in range(NTIER)])[wt]
        aH = np.array([disp[k]["hourly"][t]["alpha"] for t in range(NTIER)])[wt]
        phi = np.array([disp[k]["quasi_poisson_window_phi"][t] for t in range(NTIER)])[wt]
        aP = disp[k]["window_pooled"]["alpha"]
        po[k] = {"poisson": summarize_z(e / np.sqrt(M), e),
                 "nb_window_tier": summarize_z(e / np.sqrt(M + aW * M ** 2), e),
                 "sens_a_hourly_alpha_independent_hours": summarize_z(e / np.sqrt(M + aH * M2), e),
                 "sens_b_quasi_poisson_window_phi": summarize_z(e / np.sqrt(phi * M), e),
                 "sens_c_nb_window_pooled": summarize_z(e / np.sqrt(M + aP * M ** 2), e)}
        z = e / np.sqrt(M + aW * M ** 2)
        po[k]["nb_window_tier"]["share_by_tier"] = {int(t): [float(np.mean(np.abs(z[wt == t]) > 1.96)), int(np.sum(wt == t))]
                                                    for t in range(NTIER)}
        diag = {"heldout_weeks_2020_2023": ~in2024, "year_2024": in2024, "matched_county": ~fb, "fallback_county": fb}
        po[k]["nb_window_tier"]["diagnostic_share_by_subset"] = {
            name: [float(np.mean(np.abs(z[m]) > 1.96)), int(m.sum()), float(np.mean(z[m]))] for name, m in diag.items()}
        po[k]["nb_window_tier"]["share_z_gt_1.96"] = float(np.mean(z > 1.96))
        po[k]["nb_window_tier"]["share_z_lt_-1.96"] = float(np.mean(z < -1.96))
        Vw = np.random.default_rng(SEED + 1).uniform(size=len(S))
        po[k]["post_hoc_discreteness_diagnostics"] = {
            "note": "Not pre-specified and not a decision input. The |z| > 1.96 share has nominal level 5% only for "
                    "large window means; expected_share_* is the share the same 1,000 windows would show if the "
                    "stated model were exactly true; pit_share_* is an exact-level (5%) randomized-PIT window test.",
            "window_mean_M_quartiles": [float(v) for v in np.quantile(M, [0.25, 0.5, 0.75])],
            "expected_share_if_poisson_true": expected_share(M, np.zeros(len(M))),
            "expected_share_if_nb_window_tier_true": expected_share(M, aW),
            "observed_share_poisson_z": po[k]["poisson"]["share_abs_z_gt_1.96"],
            "observed_share_nb_window_tier_z": po[k]["nb_window_tier"]["share_abs_z_gt_1.96"],
            "pit_share_poisson": pit_window_share(S, M, np.zeros(len(M)), Vw),
            "pit_share_nb_window_tier": pit_window_share(S, M, aW, Vw)}
    res["pseudo_onsets"] = po
    write(res)

    # ---- reproduction of the pilot's Poisson metrics ----
    rep = {}
    for k in INSTR:
        rep[k] = {"deviance": [old[k]["deviance"], res[k]["poisson_deviance"]],
                  "calibration_slope": [old[k]["calibration_slope"], res[k]["calibration_slope_poisson_glm"]],
                  "pi90_coverage_randomized": [old[k]["pi90_coverage_randomized"], res[k]["pi90_coverage_randomized_poisson"]],
                  "pseudo_share": [old["pseudo_onsets"][k]["share_abs_z_gt_1.96"], po[k]["poisson"]["share_abs_z_gt_1.96"]],
                  "pseudo_mean_excess": [old["pseudo_onsets"][k]["mean_pseudo_excess"], po[k]["poisson"]["mean_pseudo_excess"]]}
    res["reproduction_pilot_vs_recomputed"] = rep
    res["reproduction_ok"] = bool(all(abs(a - b) <= 1e-4 * max(1.0, abs(a)) for r in rep.values() for a, b in r.values())
                                  and n_old == old["n_val_rows_common"])

    # ---- tests and the unchanged primary-instrument rule ----
    def tests(k):
        r, p = res[k], po[k]["nb_window_tier"]
        return {"test1_poisson_deviance_le_others": all(r["poisson_deviance"] <= res[o]["poisson_deviance"] for o in INSTR if o != k),
                "test2_calibration_slope_nb_0.9_1.1": 0.9 <= r["calibration_slope_nb_glm"] <= 1.1,
                "test2_pi90_coverage_nb_0.87_0.93": 0.87 <= r["pi90_coverage_randomized_nb"] <= 0.93,
                "test3_pseudo_onset_share_nb_3_7pct": 0.03 <= p["share_abs_z_gt_1.96"] <= 0.07,
                "test3_pseudo_excess_ci_contains_0": p["ci95"][0] <= 0 <= p["ci95"][1]}
    res["tests_v2"] = {k: tests(k) for k in INSTR}
    res["calibration_slope_poisson_glm_pass"] = {k: bool(0.9 <= res[k]["calibration_slope_poisson_glm"] <= 1.1) for k in INSTR}
    res["calibration_slope_pass_disagreement"] = {k: res["calibration_slope_poisson_glm_pass"][k] != res["tests_v2"][k]["test2_calibration_slope_nb_0.9_1.1"]
                                                  for k in INSTR}
    res["passes_all_v2"] = {k: bool(all(v.values())) for k, v in res["tests_v2"].items()}
    res["L_passes_all_v2"] = res["passes_all_v2"]["L"]
    res["primary_instrument_v2"] = "L" if res["L_passes_all_v2"] else "G"
    res["primary_instrument_pilot"] = old["primary_instrument"]
    res["summary_table"] = {k: {
        "poisson_deviance": res[k]["poisson_deviance"],
        "calibration_slope_nb (decision)": res[k]["calibration_slope_nb_glm"],
        "calibration_slope_poisson (pilot)": res[k]["calibration_slope_poisson_glm"],
        "pi90_coverage_nb (decision)": res[k]["pi90_coverage_randomized_nb"],
        "pi90_coverage_poisson (pilot)": res[k]["pi90_coverage_randomized_poisson"],
        "pseudo_share_nb_window_tier (decision)": po[k]["nb_window_tier"]["share_abs_z_gt_1.96"],
        "pseudo_share_poisson (pilot)": po[k]["poisson"]["share_abs_z_gt_1.96"],
        "pseudo_share_sensitivities_a_b_c": [po[k][s]["share_abs_z_gt_1.96"] for s in (
            "sens_a_hourly_alpha_independent_hours", "sens_b_quasi_poisson_window_phi", "sens_c_nb_window_pooled")],
        "pseudo_excess_mean": po[k]["nb_window_tier"]["mean_pseudo_excess"],
        "pseudo_excess_ci95": po[k]["nb_window_tier"]["ci95"],
        "passes_all_v2": res["passes_all_v2"][k]} for k in INSTR}
    res["status"] = "completed"
    res["secs"] = round(time.time() - t0, 1)
    write(res)
    log("done", res["primary_instrument_v2"], res["secs"], "s")


if __name__ == "__main__":
    run()

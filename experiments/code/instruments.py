"""Counterfactual instruments T, G, L and their validity tests (prereg 'Counterfactual instruments').

Training rows: non-outage hours of reporting-adequate county-years 2020-2023 (2019 cannot be classified), outside
the randomly held-out 10% of weeks. Validation rows: non-outage hours of reporting-adequate county-years in the
held-out weeks plus all 2024 non-outage hours of reporting-adequate county-years.

Operational choices fixed before fitting (recorded in pilot-result.json):
- T is floored at 0.1 x the county's training mean hourly rate when a Poisson likelihood is needed (deviance,
  calibration, intervals, z-scores); excess uses the unfloored T.
- Calibration slope: coefficient on log(mu) in a Poisson GLM of y on log(mu) with intercept.
- 90% PI coverage: randomized PIT, u = F(y-1) + V (F(y) - F(y-1)), V ~ U(0,1); covered if 0.05 <= u <= 0.95.
  Naive discrete-quantile coverage is also reported.
- Pseudo-onsets: 1,000 draws. Each draws a real pilot county onset (county, local hour of day, season) and places a
  pseudo-onset in the same county at the same local hour and season, at a random time whose window (-6 h, +72 h)
  lies wholly in validation non-outage hours; if the county has no such window, a random county that has one.
  z = sum(y - mu) / sqrt(sum(mu)) over the window.
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.stats import poisson
from sklearn.ensemble import HistGradientBoostingRegressor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR, SEED, dump  # noqa: E402
from poisson import irls  # noqa: E402

P = os.path.join(SCR, "panel")
WX = ["tmin", "tmax", "precip", "wind"]
LF = ["cmean", "how", "doy", "holiday", "trend"] + WX + ["T", "ai_lag7", "ai_lag7_7d", "ai_lag7_28d"]


def load_panel():
    return pd.read_parquet(os.path.join(P, "panel.parquet"))


def split(pn):
    yr = pn.hour.dt.year
    base = pn.eligible & pn.nonout
    train = base & yr.between(2020, 2023) & ~pn.heldout_week
    val = base & ((yr.between(2020, 2023) & pn.heldout_week) | (yr == 2024))
    return train.values, val.values


def g_design(df, levels, wmean, wsd):
    n = len(df)
    ci = df.fips.map(levels["fips"]).values
    cols, blocks = [], []
    blocks.append(sp.csr_matrix(np.ones((n, 1))))
    for key, codes in (("fips", ci), ("how", df.how.values), ("month", df.month.values)):
        if key != "fips":
            codes = pd.Series(codes).map(levels[key]).values
        k = len(levels[key])
        ok = codes > 0  # level 0 is the reference
        blocks.append(sp.csr_matrix((np.ones(ok.sum()), (np.where(ok)[0], codes[ok] - 1)), shape=(n, k - 1)))
    cont = [df.holiday.values.astype(float)]
    for v in WX:
        x = df[v].values.astype(float)
        x = np.where(np.isnan(x), wmean[v], x)
        cont.append((x - wmean[v]) / wsd[v])
    cont.append(df.trend.values.astype(float))
    blocks.append(sp.csr_matrix(np.column_stack(cont)))
    return sp.hstack(blocks).tocsr()


def fit_g(tr):
    levels = {k: {v: i for i, v in enumerate(sorted(tr[k].unique()))} for k in ("fips", "how", "month")}
    wmean = {v: float(np.nanmean(tr[v])) for v in WX}
    wsd = {v: float(np.nanstd(tr[v])) or 1.0 for v in WX}
    X = g_design(tr, levels, wmean, wsd)
    beta, mu, it = irls(X, tr.y.values.astype(float))
    return {"beta": beta, "levels": levels, "wmean": wmean, "wsd": wsd, "iters": it}


def predict_g(m, df):
    known = df.fips.isin(m["levels"]["fips"].keys()).values
    out = np.full(len(df), np.nan)
    if known.any():
        X = g_design(df[known], m["levels"], m["wmean"], m["wsd"])
        out[known] = np.exp(np.clip(X @ m["beta"], -30, 30))
    return out


def fit_l(tr):
    X = tr[LF].astype(float).values
    cat = [LF.index("how")]
    m = HistGradientBoostingRegressor(loss="poisson", learning_rate=0.1, max_iter=500, max_leaf_nodes=63,
                                      min_samples_leaf=200, l2_regularization=1.0, categorical_features=cat,
                                      early_stopping=True, validation_fraction=0.1, n_iter_no_change=20,
                                      random_state=SEED)
    m.fit(X, tr.y.values.astype(float))
    return m


def dev(y, mu):
    with np.errstate(divide="ignore", invalid="ignore"):
        return float(np.mean(2 * (np.where(y > 0, y * np.log(y / mu), 0) - (y - mu))))


def calib_slope(y, mu):
    X = sp.csr_matrix(np.column_stack([np.ones(len(y)), np.log(mu)]))
    b, _, _ = irls(X, y.astype(float))
    return float(b[1])


def coverage(y, mu, rng):
    Fy = poisson.cdf(y, mu)
    Fy1 = np.where(y > 0, poisson.cdf(y - 1, mu), 0.0)
    u = Fy1 + rng.uniform(size=len(y)) * (Fy - Fy1)
    rand = float(np.mean((u >= 0.05) & (u <= 0.95)))
    lo, hi = poisson.ppf(0.05, mu), poisson.ppf(0.95, mu)
    naive = float(np.mean((y >= lo) & (y <= hi)))
    return rand, naive


def pseudo_onsets(pn, val, mus, onsets, rng, n=1000):
    """mus: dict name -> array aligned with pn. onsets: DataFrame(fips, hod, season) of real pilot county onsets."""
    season = ((pn.hour.dt.month.values % 12) // 3)
    hod = pn.hour.dt.hour.values
    fips = pn.fips.values
    ok = val & np.all([np.isfinite(m) for m in mus.values()], axis=0)
    # window rows i-6 .. i+72 all valid and in one county (panel is county-contiguous and hourly)
    N = len(ok)
    cs = np.concatenate([[0], np.cumsum(ok.astype(np.int64))])
    cand = np.zeros(N, bool)
    i = np.arange(6, N - 72)
    cand[i] = ((cs[i + 73] - cs[i - 6]) == 79) & (fips[i - 6] == fips[i + 72])
    idx_by = pd.DataFrame({"i": np.where(cand)[0], "fips": fips[cand], "hod": hod[cand], "season": season[cand]})
    groups = {k: g.i.values for k, g in idx_by.groupby(["fips", "hod", "season"])}
    by_hs = {k: g.i.values for k, g in idx_by.groupby(["hod", "season"])}
    res = {k: {"z": [], "excess": []} for k in mus}
    picks = []
    for _ in range(n):
        o = onsets.iloc[rng.integers(len(onsets))]
        pool = groups.get((o.fips, o.hod, o.season))
        if pool is None or len(pool) == 0:
            pool = by_hs.get((o.hod, o.season))
        if pool is None or len(pool) == 0:
            continue
        i = int(pool[rng.integers(len(pool))])
        picks.append(i)
    y = pn.y.values.astype(float)
    for i in picks:
        sl = slice(i - 6, i + 73)
        for k, m in mus.items():
            e = float(np.sum(y[sl] - m[sl]))
            res[k]["excess"].append(e)
            res[k]["z"].append(e / np.sqrt(np.sum(m[sl])))
    out = {}
    for k, r in res.items():
        z, e = np.array(r["z"]), np.array(r["excess"])
        se = e.std(ddof=1) / np.sqrt(len(e))
        out[k] = {"n": int(len(z)), "share_abs_z_gt_1.96": float(np.mean(np.abs(z) > 1.96)),
                  "mean_pseudo_excess": float(e.mean()), "ci95": [float(e.mean() - 1.96 * se), float(e.mean() + 1.96 * se)]}
    return out


def run(onsets_path):
    t0 = time.time()
    rng = np.random.default_rng(SEED)
    pn = load_panel()
    train, val = split(pn)
    tr = pn[train]
    cmean = tr.groupby("fips").y.mean()
    pn["cmean"] = pn.fips.map(cmean).astype(float)
    tr = pn[train]
    g = fit_g(tr)
    t_g = time.time() - t0
    lm = fit_l(tr)
    t_l = time.time() - t0 - t_g
    muG = predict_g(g, pn)
    muL = np.full(len(pn), np.nan)
    has_c = pn.cmean.notna().values
    muL[has_c] = lm.predict(pn.loc[has_c, LF].astype(float).values)
    muT = pn["T"].values.astype(float)
    floor = np.maximum(0.1 * pn.cmean.values, 1e-4)
    muTf = np.where(np.isfinite(muT), np.maximum(muT, floor), np.nan)
    pd.DataFrame({"muT": muT.astype(np.float32), "muTf": muTf.astype(np.float32), "muG": muG.astype(np.float32),
                  "muL": muL.astype(np.float32)}).to_parquet(os.path.join(P, "predictions.parquet"), index=False)
    common = val & np.isfinite(muTf) & np.isfinite(muG) & np.isfinite(muL)
    y = pn.y.values.astype(float)[common]
    mus = {"T": muTf[common], "G": muG[common], "L": muL[common]}
    res = {"n_train_rows": int(train.sum()), "n_val_rows_common": int(common.sum()),
           "n_train_counties": int(tr.fips.nunique()), "val_rows_heldout_weeks": int((common & ~(pn.hour.dt.year.values == 2024)).sum()),
           "val_rows_2024": int((common & (pn.hour.dt.year.values == 2024)).sum()),
           "train_mean_y": float(tr.y.mean()), "val_mean_y": float(y.mean()),
           "T_zero_share_val": float(np.mean(muT[common] == 0)), "g_irls_iters": g["iters"],
           "l_n_iter": int(lm.n_iter_), "fit_secs": {"G": round(t_g, 1), "L": round(t_l, 1)}}
    for k, m in mus.items():
        rc, nc = coverage(y, m, rng)
        res[k] = {"deviance": dev(y, m), "calibration_slope": calib_slope(y, m), "pi90_coverage_randomized": rc,
                  "pi90_coverage_naive": nc, "mean_pred": float(m.mean())}
    res["T_deviance_floor_1e-4_sensitivity"] = dev(y, np.maximum(muT[common], 1e-4))
    onsets = pd.read_csv(onsets_path)
    full = {"T": muTf, "G": muG, "L": muL}
    res["pseudo_onsets"] = pseudo_onsets(pn, val, full, onsets, rng)
    L = res["L"]
    po = res["pseudo_onsets"]["L"]
    tests = {"test1_deviance_L_le_T_and_G": L["deviance"] <= res["T"]["deviance"] and L["deviance"] <= res["G"]["deviance"],
             "test2_calibration_slope_0.9_1.1": 0.9 <= L["calibration_slope"] <= 1.1,
             "test2_pi90_coverage_0.87_0.93": 0.87 <= L["pi90_coverage_randomized"] <= 0.93,
             "test3_pseudo_onset_share_3_7pct": 0.03 <= po["share_abs_z_gt_1.96"] <= 0.07,
             "test3_pseudo_excess_ci_contains_0": po["ci95"][0] <= 0 <= po["ci95"][1]}
    res["L_tests"] = tests
    res["L_passes_all"] = all(tests.values())
    res["primary_instrument"] = "L" if res["L_passes_all"] else "G"
    for k in ("T", "G"):
        pk = res["pseudo_onsets"][k]
        res[f"{k}_tests_same_criteria"] = {
            "calibration_slope_0.9_1.1": 0.9 <= res[k]["calibration_slope"] <= 1.1,
            "pi90_coverage_0.87_0.93": 0.87 <= res[k]["pi90_coverage_randomized"] <= 0.93,
            "pseudo_onset_share_3_7pct": 0.03 <= pk["share_abs_z_gt_1.96"] <= 0.07,
            "pseudo_excess_ci_contains_0": pk["ci95"][0] <= 0 <= pk["ci95"][1]}
    res["secs"] = round(time.time() - t0, 1)
    dump(res, "instrument-validity.json")
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    run(sys.argv[1])

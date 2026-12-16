"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md, Amendment 3): learned surge model.

Keep the learned baseline L summed over hours 0 to 5 (L6) as the starting point and learn how the surge factor varies
with the county and the outage: Poisson models of obs6 with offset log L6 (fitted as the ratio obs6 / L6 with weight
L6). Settings and the model family are selected by event-grouped cross-validation within the training years; the
selected model is tested once on 2024 against the constant factor (P2) and the county mean x factor (P1).
Development block only.

  python onset_surge_learn.py  ->  experiments/derived/onset-staging/results-surge-learn.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import PoissonRegressor
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import onset_staging_model as M
import onset_surge_model as P

S = M.S
SURGE = ["log_L6", "share20", "log_units20", "hod_sin", "hod_cos", "night", "weekend", "log_out0", "frac0"]
FAMILIES = ("Q1_poisson_regression", "Q2_gradient_boosting", "Q3_random_forest")


def candidates():
    c = {}
    for a in (0.001, 0.01, 0.1, 1.0, 10.0):
        c[("Q1_poisson_regression", f"alpha={a}")] = lambda a=a: make_pipeline(
            SimpleImputer(strategy="median"), StandardScaler(), PoissonRegressor(alpha=a, max_iter=5000))
    for d in (2, 3):
        for it in (50, 100, 200):
            c[("Q2_gradient_boosting", f"max_depth={d},max_iter={it}")] = lambda d=d, it=it: (
                HistGradientBoostingRegressor(loss="poisson", max_depth=d, learning_rate=0.05, max_iter=it,
                                              min_samples_leaf=20, l2_regularization=1.0, early_stopping=False,
                                              random_state=M.SEED))
    for mf in (0.33, 0.67):
        c[("Q3_random_forest", f"max_features={mf}")] = lambda mf=mf: make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestRegressor(n_estimators=500, criterion="poisson", min_samples_leaf=20, max_features=mf,
                                  random_state=M.SEED, n_jobs=-1))
    return c


def fit_one(make, X, y, L):
    m = make()
    if hasattr(m, "steps"):
        m.fit(X, y / L, **{f"{m.steps[-1][0]}__sample_weight": L})
    else:
        m.fit(X, y / L, sample_weight=L)
    return m


def arrays(d):
    return d[SURGE].values.astype(float), d.obs6.values.astype(float), np.maximum(d.L6.values, 1e-6)


def select(tr):
    """Event-grouped 5-fold CV deviance for every candidate; best setting per family, then the best family."""
    X, y, L = arrays(tr)
    folds = list(GroupKFold(n_splits=5).split(X, y, groups=tr.event_id.values))
    cv = {}
    for (fam, setting), make in candidates().items():
        oof = np.zeros(len(tr))
        for a, b in folds:
            oof[b] = fit_one(make, X[a], y[a], L[a]).predict(X[b]) * L[b]
        cv.setdefault(fam, {})[setting] = float(P.dev(y, oof).mean())
    oof = np.zeros(len(tr))
    for a, b in folds:
        oof[b] = y[a].sum() / L[a].sum() * L[b]
    best = {f: min(cv[f], key=cv[f].get) for f in FAMILIES}
    chosen = min(FAMILIES, key=lambda f: cv[f][best[f]])
    return {"cv_mean_deviance": cv, "cv_constant_factor": float(P.dev(y, oof).mean()),
            "best_setting": best, "selected_family": chosen}


def fit_surge(tr, te):
    sel = select(tr)
    c = candidates()
    X, y, L = arrays(tr)
    Xt, _, Lt = arrays(te)
    preds = {f: fit_one(c[(f, sel["best_setting"][f])], X, y, L).predict(Xt) * Lt for f in FAMILIES}
    return preds, sel


def paired(T, preds, seed, refs=("P2_L_x_surge", "P1_county_mean_x_surge")):
    ev = np.array(sorted(T.event_id.unique()))
    gi = pd.Series(np.arange(len(ev)), index=ev)[T.event_id].values
    Wb = S.boot_weights(len(ev), seed)[:, gi]
    y = T.obs6.values
    dv = {k: P.dev(y, p) for k, p in preds.items()}
    out = {}
    for k in FAMILIES:
        out[k] = {}
        for r in refs:
            dd = dv[r] - dv[k]
            out[k][f"deviance_{r}_minus_this"] = M.pk(dd.mean(), (Wb @ dd) / Wb.sum(1))
    return out


def run(tr, te, seed, cut=None):
    base, fit = P.fit_forecasts(tr, te)
    surge, sel = fit_surge(tr, te)
    preds = {**base, **surge}
    cut = np.quantile(tr.L6.values, [1 / 3, 2 / 3]) if cut is None else cut
    res = P.evaluate(te, preds, cut, seed)
    res["paired_against_constant_factor_and_county_mean"] = paired(te, preds, seed)
    res["selection_on_training_years"] = sel
    res["fitted_constant_factors"] = {k: fit[k] for k in ("k_out", "k_B", "k_L")}
    return res, preds


def factor_table(te, tr, p):
    """Forecast and observed factor (sum over sum of L6) by L6 tertile, night or day, and share20 vs training median."""
    cut = np.quantile(tr.L6.values, [1 / 3, 2 / 3])
    groups = {f"L6_tertile_T{t + 1}": np.digitize(te.L6.values, cut) == t for t in range(3)}
    groups["night"], groups["day"] = te.night.values == 1, te.night.values == 0
    med = float(np.nanmedian(tr.share20.values))
    groups["share20_above_training_median"] = te.share20.values > med
    groups["share20_at_or_below_training_median"] = ~(te.share20.values > med)
    L, y = te.L6.values, te.obs6.values
    return {g: {"onsets": int(m.sum()), "observed": float(y[m].sum()),
                "forecast_factor": float(p[m].sum() / L[m].sum()) if m.any() else None,
                "observed_factor": float(y[m].sum() / L[m].sum()) if m.any() else None}
            for g, m in groups.items()}


def main():
    t0 = time.time()
    O, sums = M.onset_table()
    O = P.add_l6(O)

    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    primary, pr = run(tr, te, M.SEED + 6)
    chosen = primary["selection_on_training_years"]["selected_family"]
    lb = primary["paired_against_constant_factor_and_county_mean"][chosen]
    primary["decision"] = {
        **primary["decision"], "selected_family": chosen,
        "learned_surge_beats_constant_factor_lower_bound_gt_0":
            bool(lb["deviance_P2_L_x_surge_minus_this"]["ci95"][0] > 0),
        "learned_surge_beats_county_mean_lower_bound_gt_0":
            bool(lb["deviance_P1_county_mean_x_surge_minus_this"]["ci95"][0] > 0)}
    primary["factor_by_group_selected_model"] = factor_table(te, tr, pr[chosen])
    primary["factor_by_group_constant_factor"] = factor_table(te, tr, pr["P2_L_x_surge"])

    X1 = M.fold_inputs(O, sums, (2022,))
    forward, _ = run(X1[X1.year == 2022], X1[X1.year == 2023], M.SEED + 8)

    oof, sels = [], {}
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        base, _ = P.fit_forecasts(a, b)
        surge, sel = fit_surge(a, b)
        sels[str(Y)] = {"selected_family": sel["selected_family"], "best_setting": sel["best_setting"]}
        for k, v in {**base, **surge}.items():
            b[k] = v
        oof.append(b)
    Pq = pd.concat(oof, ignore_index=True)
    names = P.NAMES + list(FAMILIES)
    pq = {k: Pq[k].values for k in names}
    loyo = P.evaluate(Pq, pq, np.quantile(Pq.L6.values, [1 / 3, 2 / 3]), M.SEED + 7)
    loyo["paired_against_constant_factor_and_county_mean"] = paired(Pq, pq, M.SEED + 7)
    loyo["selection_by_held_out_year"] = sels

    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md "
                    "Amendment 3",
           "target": "NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded onset",
           "surge_inputs": SURGE,
           "primary_train_2022_2023_test_2024": primary,
           "secondary_train_2022_test_2023": forward,
           "secondary_leave_one_year_out": loyo,
           "runtime_secs": None}
    res["runtime_secs"] = round(time.time() - t0, 1)
    path = os.path.join(M.OUT, "results-surge-learn.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

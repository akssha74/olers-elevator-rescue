"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md, Amendment 2): baseline-times-surge forecasting model.

Forecast rescues in hours 0 to 5 after a county's recorded outage onset as k x (the learned baseline L summed over
those hours), with k fitted on the training onsets; compared with customers out, the county mean x surge, a Poisson
regression and Poisson gradient boosting. Train 2022-2023, test 2024; leave one year out. Development block only.

  python onset_surge_model.py  ->  experiments/derived/onset-staging/results-surge-model.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import roc_auc_score

import onset_staging_model as M

S = M.S
D3 = os.path.join(M.C.DERIVED, "post-unseal", "diagnostics.json")
FEATS4 = M.FEATS + ["log_L6"]
NAMES = ["P0_customers_out", "P1_county_mean_x_surge", "P2_L_x_surge", "P3_poisson_regression",
         "P4_gradient_boosting_poisson"]


def add_l6(O):
    muL = S.preds(("muL",))["muL"]
    k6 = (S.KS >= 0) & (S.KS <= 5)
    O = O.copy()
    O["L6"] = np.nansum(S.wmat(muL, O.ci.values, O.t0.values)[:, k6], 1)
    O["log_L6"] = np.log(O.L6 + 1e-4)
    return O


def fit_forecasts(tr, te):
    y = tr.obs6.values
    k = {"k_out": y.sum() / tr.out0.sum(), "k_B": y.sum() / tr.B6.sum(), "k_L": y.sum() / tr.L6.sum()}
    pr = {"P0_customers_out": k["k_out"] * te.out0.values,
          "P1_county_mean_x_surge": k["k_B"] * te.B6.values,
          "P2_L_x_surge": k["k_L"] * te.L6.values}
    glm = PoissonRegressor(alpha=1e-6, max_iter=1000)
    Z = lambda d: np.column_stack([d.log_L6.values, np.log1p(d.out0.values)])  # noqa: E731
    glm.fit(Z(tr), y)
    pr["P3_poisson_regression"] = glm.predict(Z(te))
    hgb = HistGradientBoostingRegressor(loss="poisson", max_depth=3, learning_rate=0.05, max_iter=300,
                                        min_samples_leaf=20, l2_regularization=1.0, early_stopping=False,
                                        random_state=M.SEED)
    hgb.fit(tr[FEATS4].values, y)
    pr["P4_gradient_boosting_poisson"] = hgb.predict(te[FEATS4].values)
    k["P3_coefficients_log_L6_log1p_out0"] = [float(c) for c in glm.coef_]
    k["P3_intercept"] = float(glm.intercept_)
    return pr, {a: (float(b) if np.isscalar(b) else b) for a, b in k.items()}


def dev(y, mu):
    mu = np.maximum(mu, 1e-9)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(y > 0, y * np.log(y / mu), 0.0)
    return 2 * (t - (y - mu))


def evaluate(T, preds, cut, seed):
    ev = np.array(sorted(T.event_id.unique()))
    gi = pd.Series(np.arange(len(ev)), index=ev)[T.event_id].values
    Wb = S.boot_weights(len(ev), seed)[:, gi]
    y = T.obs6.values
    pos = (y >= 1).astype(int)
    n = len(T)
    tier = np.digitize(T.L6.values, cut)
    res, dv = {}, {}
    for k, p in preds.items():
        d = dev(y, p)
        dv[k] = d
        r = {"observed_total": float(y.sum()), "predicted_total": float(p.sum()),
             "O_over_P": M.pk(y.sum() / p.sum(), (Wb @ y) / (Wb @ p)),
             "O_over_P_by_L6_tertile": {},
             "mean_poisson_deviance": M.pk(d.mean(), (Wb @ d) / Wb.sum(1)),
             "roc_auc_any_rescue": M.pk(roc_auc_score(pos, p), [M.wauc(pos, p, w) for w in Wb]),
             "share_of_rescues_in_top": {}}
        for t in range(3):
            m = tier == t
            r["O_over_P_by_L6_tertile"][f"T{t + 1}"] = {"onsets": int(m.sum()), "observed": float(y[m].sum()),
                                                        "predicted": float(p[m].sum()),
                                                        "O_over_P": M.pk(y[m].sum() / p[m].sum() if p[m].sum() else
                                                                         np.nan, (Wb[:, m] @ y[m]) / (Wb[:, m] @ p[m]))}
        order = np.argsort(-p, kind="stable")
        for f in M.BUDGETS:
            mm = int(round(f * n))
            st = np.zeros(n)
            st[order[:mm]] = 1.0
            r["share_of_rescues_in_top"][f"{int(f * 100)}pct"] = M.pk((st * y).sum() / y.sum(),
                                                                      (Wb @ (st * y)) / (Wb @ y))
        res[k] = r
    for k in preds:
        if k != "P0_customers_out":
            dd = dv["P0_customers_out"] - dv[k]
            res[k]["deviance_P0_minus_this"] = M.pk(dd.mean(), (Wb @ dd) / Wb.sum(1))
    p2 = res["P2_L_x_surge"]
    ci_op, ci_dd = p2["O_over_P"]["ci95"], p2["deviance_P0_minus_this"]["ci95"]
    sup = {"O_over_P_ci_contains_1": bool(ci_op[0] <= 1 <= ci_op[1]),
           "deviance_better_than_P0_lower_bound_gt_0": bool(ci_dd[0] > 0)}
    sup["P2_supported"] = bool(all(sup.values()))
    return {"n_onsets": int(n), "n_events": int(len(ev)), "onsets_with_rescue": int(pos.sum()),
            "L6_tertile_cutpoints_from_training": [float(c) for c in cut], "metrics": res, "decision": sup}


def main():
    t0 = time.time()
    O, sums = M.onset_table()
    O = add_l6(O)
    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    pr, fit = fit_forecasts(tr, te)
    cut = np.quantile(tr.L6.values, [1 / 3, 2 / 3])
    primary = evaluate(te, pr, cut, M.SEED + 6)
    primary["fitted_on_2022_2023"] = fit

    oof, factors = [], {}
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        p, f = fit_forecasts(a, b)
        factors[str(Y)] = {"k_L_from_other_years": f["k_L"], "k_L_within_year": float(b.obs6.sum() / b.L6.sum())}
        for k, v in p.items():
            b[k] = v
        oof.append(b)
    P = pd.concat(oof, ignore_index=True)
    loyo = evaluate(P, {k: P[k].values for k in NAMES}, np.quantile(P.L6.values, [1 / 3, 2 / 3]), M.SEED + 7)
    loyo["surge_factor_by_year"] = factors

    d3 = json.load(open(D3))["sections"]["D3"]["blocks"]
    transfer = {b: d3[b]["windows"]["0..+5"]["outage_O_over_E"] for b in ("DEV", "B1", "B2_rule")}

    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md "
                    "Amendment 2",
           "target": "NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded onset",
           "baseline": "L (histogram gradient boosting, Poisson loss; trained on non-outage hours of 2020-2023)",
           "primary_train_2022_2023_test_2024": primary,
           "secondary_leave_one_year_out": loyo,
           "transfer_saved_D3_outage_O_over_L_expected_hours_0_5": {
               "source": "experiments/derived/post-unseal/diagnostics.json sections.D3 (saved; no sealed block read)",
               **transfer},
           "runtime_secs": None}
    res["runtime_secs"] = round(time.time() - t0, 1)
    path = os.path.join(M.OUT, "results-surge-model.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

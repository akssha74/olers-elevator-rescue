"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md, Amendment 1): onset staging retargeted to extra demand.

(a) Onsets where a rescue is rare on a normal day (B6 <= 0.1054): classifiers of onset_staging_model evaluated there.
(b) Rescues above normal (z = obs6 - B6): regressors ranked by excess rescues captured at staging budgets.
Development block only (2022-2024); same data, split, inputs, seed and bootstrap as onset_staging_model.

  python onset_staging_extra.py  ->  experiments/derived/onset-staging/results-extra-demand.json
"""
import json
import os
import time

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

import onset_staging_model as M

RARE = 0.1054                                   # expected normal count with P(>= 1 rescue) <= 10% (Poisson)
MIN_POS = 10


def regressors():
    return {
        "M1_ridge": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=1.0)),
        "M2_gradient_boosting": HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300,
                                                              min_samples_leaf=20, l2_regularization=1.0,
                                                              early_stopping=False, random_state=M.SEED),
        "M3_random_forest": make_pipeline(SimpleImputer(strategy="median"),
                                          RandomForestRegressor(n_estimators=500, min_samples_leaf=5,
                                                                max_features="sqrt", random_state=M.SEED,
                                                                n_jobs=-1)),
        "M4_neural_network": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                           MLPRegressor(hidden_layer_sizes=(16,), alpha=0.01, max_iter=2000,
                                                        random_state=M.SEED)),
    }


# ----------------------------------------------------------------------------------------------- (a)
def rare_eval(T, probs, seed):
    k = T.B6.values <= RARE
    Ts = T[k]
    ps = {m: p[k] for m, p in probs.items()}
    r = {"n_onsets_subset": int(k.sum()), "onsets_with_rescue_subset": int(Ts.pos.sum())}
    if Ts.pos.sum() < MIN_POS or Ts.pos.sum() == len(Ts):
        r["descriptive_only"] = True
        return r
    r["descriptive_only"] = False
    r.update(M.evaluate(Ts, M.scores_of(Ts, ps), ps, seed))
    return r


def part_a(O, sums):
    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    probs, _ = M.fit_predict(tr, te)
    res = {"primary_all_training_onsets": rare_eval(te, probs, M.SEED)}
    trs, tes = tr[tr.B6 <= RARE], te[te.B6 <= RARE]
    res["primary_refit_on_subset"] = {"n_training_onsets_subset": int(len(trs)),
                                      "training_onsets_with_rescue_subset": int(trs.pos.sum())}
    if trs.pos.sum() >= MIN_POS and tes.pos.sum() >= MIN_POS:
        p2, _ = M.fit_predict(trs, tes)
        res["primary_refit_on_subset"].update(M.evaluate(tes, M.scores_of(tes, p2), p2, M.SEED + 2))
    else:
        res["primary_refit_on_subset"]["descriptive_only"] = True
    oof = []
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        p, _ = M.fit_predict(a, b)
        for m, v in p.items():
            b[m] = v
        oof.append(b)
    P = pd.concat(oof, ignore_index=True)
    res["leave_one_year_out"] = rare_eval(P, {m: P[m].values for m in M.models()}, M.SEED + 3)
    res["rare_threshold_B6"] = RARE
    return res


# ----------------------------------------------------------------------------------------------- (b)
def excess_eval(T, scores, seed):
    ev = np.array(sorted(T.event_id.unique()))
    gi = pd.Series(np.arange(len(ev)), index=ev)[T.event_id].values
    Wb = M.S.boot_weights(len(ev), seed)[:, gi]
    z = (T.obs6 - T.B6).values
    n = len(T)
    idx = np.arange(n)
    res, cap_b = {}, {}
    for k, s in scores.items():
        rho_b = []
        for w in Wb:
            ii = np.repeat(idx, w.astype(int))
            rho_b.append(spearmanr(s[ii], z[ii]).statistic if len(np.unique(s[ii])) > 1 else np.nan)
        r = {"spearman_with_excess": M.pk(spearmanr(s, z).statistic, rho_b), "budgets": {}}
        order = np.argsort(-s, kind="stable")
        cap_b[k] = {}
        for f in M.BUDGETS:
            m = int(round(f * n))
            st = np.zeros(n)
            st[order[:m]] = 1.0
            b = f"{int(f * 100)}pct"
            cap_b[k][b] = Wb @ (st * z)
            r["budgets"][b] = {"stagings": m, "excess_captured": M.pk(float((st * z).sum()), cap_b[k][b]),
                               "share_of_total_excess": M.pk(float((st * z).sum() / z.sum()), cap_b[k][b] / (Wb @ z))}
        res[k] = r
    s0 = "S0_customers_out"
    for k in scores:
        if k == s0:
            continue
        for b in res[k]["budgets"]:
            res[k]["budgets"][b]["excess_captured_minus_S0"] = M.pk(
                res[k]["budgets"][b]["excess_captured"]["est"] - res[s0]["budgets"][b]["excess_captured"]["est"],
                cap_b[k][b] - cap_b[s0][b])
        lo = res[k]["budgets"]["20pct"]["excess_captured_minus_S0"]["ci95"][0]
        res[k]["adds_value_beyond_outage_size"] = bool(lo is not None and lo > 0) if k.startswith("M") else None
    return {"n_onsets": int(n), "n_events": int(len(ev)), "observed_rescues_0_5h": float(T.obs6.sum()),
            "expected_normal_B6": float(T.B6.sum()), "total_excess": float(z.sum()), "metrics": res}


def fit_predict_reg(Xtr, Xte):
    out = {}
    ztr = (Xtr.obs6 - Xtr.B6).values
    for k, m in regressors().items():
        m.fit(Xtr[M.FEATS].values, ztr)
        out[k] = m.predict(Xte[M.FEATS].values)
    return out


def part_b(O, sums):
    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    pr = fit_predict_reg(tr, te)
    res = {"primary_train_2022_2023_test_2024": excess_eval(te, M.scores_of(te, pr), M.SEED + 4)}
    oof = []
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        p = fit_predict_reg(a, b)
        for m, v in p.items():
            b[m] = v
        oof.append(b)
    P = pd.concat(oof, ignore_index=True)
    res["leave_one_year_out"] = excess_eval(P, M.scores_of(P, {m: P[m].values for m in regressors()}), M.SEED + 5)
    return res


def main():
    t0 = time.time()
    O, sums = M.onset_table()
    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md "
                    "Amendment 1",
           "a_rare_on_normal_days": part_a(O, sums),
           "b_rescues_above_normal": part_b(O, sums),
           "runtime_secs": None}
    res["runtime_secs"] = round(time.time() - t0, 1)
    path = os.path.join(M.OUT, "results-extra-demand.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md, Amendment 5): further metrics for the eight forecasts.

Refits the forecasts of onset_surge_learn.py with its own functions (same data, inputs, splits, seed and selection),
checks that every forecast's mean Poisson deviance equals the value saved in results-surge-learn.json, then scores
each forecast by Brier score and average precision for any rescue, mean absolute error, root mean squared error and
calibration slope. Development block only. Point estimates.

  python onset_surge_metrics_extra.py  ->  experiments/derived/onset-staging/results-surge-metrics-extra.json
"""
import json
import math
import os
import time

import numpy as np
import pandas as pd
from sklearn.linear_model import PoissonRegressor
from sklearn.metrics import average_precision_score

import onset_staging_model as M
import onset_surge_learn as Q
import onset_surge_model as P

NAMES = P.NAMES + list(Q.FAMILIES)
SAVED = os.path.join(M.OUT, "results-surge-learn.json")


def score(y, mu):
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-9)
    pos = (y >= 1).astype(int)
    slope = PoissonRegressor(alpha=0.0, max_iter=10000).fit(np.log(mu).reshape(-1, 1), y).coef_[0]
    return {"mean_poisson_deviance": float(P.dev(y, mu).mean()),
            "brier_any_rescue": float(np.mean((1 - np.exp(-mu) - pos) ** 2)),
            "average_precision_any_rescue": float(average_precision_score(pos, mu)),
            "mae": float(np.mean(np.abs(y - mu))),
            "rmse": float(np.sqrt(np.mean((y - mu) ** 2))),
            "calibration_slope": float(slope)}


def block(T, preds, saved):
    y = T.obs6.values.astype(float)
    out = {"n_onsets": int(len(T)), "onsets_with_rescue": int((y >= 1).sum()), "metrics": {}}
    for k in NAMES:
        s = score(y, preds[k])
        ref = saved["metrics"][k]["mean_poisson_deviance"]["est"]
        if not math.isclose(s["mean_poisson_deviance"], ref, rel_tol=1e-9):
            raise SystemExit(f"{k}: refitted deviance {s['mean_poisson_deviance']!r} != saved {ref!r}")
        out["metrics"][k] = s
    return out


def refit(tr, te):
    base, _ = P.fit_forecasts(tr, te)
    surge, _ = Q.fit_surge(tr, te)
    return {**base, **surge}


def main():
    t0 = time.time()
    saved = json.load(open(SAVED))
    O, sums = M.onset_table()
    O = P.add_l6(O)

    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    primary = block(te, refit(tr, te), saved["primary_train_2022_2023_test_2024"])

    X1 = M.fold_inputs(O, sums, (2022,))
    a, b = X1[X1.year == 2022], X1[X1.year == 2023]
    forward = block(b, refit(a, b), saved["secondary_train_2022_test_2023"])

    oof = []
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        for k, v in refit(a, b).items():
            b[k] = v
        oof.append(b)
    Pq = pd.concat(oof, ignore_index=True)
    loyo = block(Pq, {k: Pq[k].values for k in NAMES}, saved["secondary_leave_one_year_out"])

    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md "
                    "Amendment 5",
           "target": "NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded onset",
           "check": "every forecast's mean Poisson deviance equals results-surge-learn.json (rel_tol 1e-9)",
           "primary_train_2022_2023_test_2024": primary,
           "secondary_train_2022_test_2023": forward,
           "secondary_leave_one_year_out": loyo,
           "runtime_secs": None}
    res["runtime_secs"] = round(time.time() - t0, 1)
    path = os.path.join(M.OUT, "results-surge-metrics-extra.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

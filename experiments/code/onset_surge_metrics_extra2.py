"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md, Amendment 6): count-forecast scores for the eight forecasts.

Refits the forecasts as onset_surge_metrics_extra.py does, checks every forecast's mean Poisson deviance against
results-surge-learn.json, then scores each forecast, read as the mean of a Poisson distribution, by the ranked
probability score and the Dawid-Sebastiani score. Development block only. Point estimates.

  python onset_surge_metrics_extra2.py  ->  experiments/derived/onset-staging/results-surge-metrics-extra2.json
"""
import json
import math
import os
import time

import numpy as np
import pandas as pd
from scipy.stats import poisson

import onset_staging_model as M
import onset_surge_metrics_extra as E
import onset_surge_model as P


def score(y, mu):
    mu = np.maximum(np.asarray(mu, dtype=float), 1e-9)
    K = int(max(y.max(), poisson.ppf(1 - 1e-12, mu.max()))) + 1
    ks = np.arange(K + 1)
    F = poisson.cdf(ks[None, :], mu[:, None])
    rps = ((F - (y[:, None] <= ks[None, :])) ** 2).sum(1)
    dss = (y - mu) ** 2 / mu + np.log(mu)
    return {"mean_poisson_deviance": float(P.dev(y, mu).mean()),
            "ranked_probability_score": float(rps.mean()),
            "dawid_sebastiani_score": float(dss.mean())}


def block(T, preds, saved):
    y = T.obs6.values.astype(float)
    out = {"n_onsets": int(len(T)), "metrics": {}}
    for k in E.NAMES:
        s = score(y, preds[k])
        ref = saved["metrics"][k]["mean_poisson_deviance"]["est"]
        if not math.isclose(s["mean_poisson_deviance"], ref, rel_tol=1e-9):
            raise SystemExit(f"{k}: refitted deviance {s['mean_poisson_deviance']!r} != saved {ref!r}")
        out["metrics"][k] = s
    return out


def main():
    t0 = time.time()
    saved = json.load(open(E.SAVED))
    O, sums = M.onset_table()
    O = P.add_l6(O)

    X = M.fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    primary = block(te, E.refit(tr, te), saved["primary_train_2022_2023_test_2024"])

    X1 = M.fold_inputs(O, sums, (2022,))
    a, b = X1[X1.year == 2022], X1[X1.year == 2023]
    forward = block(b, E.refit(a, b), saved["secondary_train_2022_test_2023"])

    oof = []
    for Y in M.YEARS:
        trn = tuple(z for z in M.YEARS if z != Y)
        Xf = M.fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        for k, v in E.refit(a, b).items():
            b[k] = v
        oof.append(b)
    Pq = pd.concat(oof, ignore_index=True)
    loyo = block(Pq, {k: Pq[k].values for k in E.NAMES}, saved["secondary_leave_one_year_out"])

    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md "
                    "Amendment 6 (added after Amendment 5's results were seen)",
           "target": "NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded onset",
           "check": "every forecast's mean Poisson deviance equals results-surge-learn.json (rel_tol 1e-9)",
           "primary_train_2022_2023_test_2024": primary,
           "secondary_train_2022_test_2023": forward,
           "secondary_leave_one_year_out": loyo,
           "runtime_secs": None}
    res["runtime_secs"] = round(time.time() - t0, 1)
    path = os.path.join(M.OUT, "results-surge-metrics-extra2.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

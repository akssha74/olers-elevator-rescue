"""POST HOC, EXPLORATORY (research/onset-staging-model-plan.md): onset staging model on development data.

At each development county onset (2022-2024), predict at least one NFIRS 353 rescue in local hours 0 to 5 from what is
known at onset. Primary: train on 2022-2023 events, test once on 2024 events. Secondary: leave one year out. County
rates and the hour-of-week profile come from the training years only. No confirmatory block is read.

  python onset_staging_model.py  ->  experiments/derived/onset-staging/results.json
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import confirm as C  # noqa: E402
import strengthen as S  # noqa: E402

OUT = os.path.join(C.DERIVED, "onset-staging")
SEED = 20261004
YEARS = (2022, 2023, 2024)
BUDGETS = (0.10, 0.20, 0.30)
STATIC = ["log_out0", "frac0", "share20", "log_units20", "log_pop", "hod_sin", "hod_cos", "night", "weekend",
          "mon_sin", "mon_cos", "tmin", "tmax", "precip", "wind", "snow_depth"]
FOLD = ["log_cmean", "B6"]
FEATS = STATIC + FOLD
SCORES = {"S0_customers_out": "out0", "S1_baseline_only": "B6"}


def models():
    return {
        "M1_logistic": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                     LogisticRegression(C=1.0, max_iter=5000)),
        "M2_gradient_boosting": HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300,
                                                               min_samples_leaf=20, l2_regularization=1.0,
                                                               early_stopping=False, random_state=SEED),
        "M3_random_forest": make_pipeline(SimpleImputer(strategy="median"),
                                          RandomForestClassifier(n_estimators=500, min_samples_leaf=5,
                                                                 max_features="sqrt", random_state=SEED, n_jobs=-1)),
        "M4_neural_network": make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                           MLPClassifier(hidden_layer_sizes=(16,), alpha=0.01, max_iter=2000,
                                                         random_state=SEED)),
    }


# ----------------------------------------------------------------------------------------------- data
def onset_table():
    """Development county onsets with obs6 and the static inputs; per-year base-hour sums for the fold inputs."""
    S.set_block(**C.block_cfg("DEV", os.path.join(C.XC, "onset-staging"), C.DEV_XS))
    fips = S.panel_fips()
    y = np.nan_to_num(S.outcome353(fips))
    w3 = pd.read_parquet(os.path.join(C.DEV_XS, "windows3.parquet"))
    O = S.select3(w3)
    O = O[O.role == "O"].reset_index(drop=True)
    k6 = (S.KS >= 0) & (S.KS <= 5)
    O["obs6"] = np.nansum(S.wmat(y, O.ci.values, O.t0.values)[:, k6], 1)
    O["pos"] = (O.obs6 >= 1).astype(int)
    assert (O.groupby("event_id").year.nunique() == 1).all(), "an event spans two years"

    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    inwin = np.zeros_like(nonout)
    for r in w3[w3.role == "O"].itertuples():
        inwin[r.ci, max(0, r.t0 - 24):max(0, min(S.NH3, r.t0 + 73))] = True
    base = nonout & ~inwin
    del nonout, inwin
    hrs = pd.date_range(S.T2022, periods=S.NH3, freq="h")
    yr, how = hrs.year.values, (hrs.dayofweek * 24 + hrs.hour).values
    sums = {}
    for Y in YEARS:
        m = yr == Y
        b, yy = base[:, m], y[:, m]
        hw = np.broadcast_to(how[m], b.shape)
        sums[Y] = {"s": np.where(b, yy, 0.0).sum(1), "n": b.sum(1).astype(float),
                   "pn": np.bincount(hw[b], weights=yy[b], minlength=168),
                   "pd": np.bincount(hw[b], minlength=168).astype(float)}
    del base, y

    ol = pd.to_datetime(O.onset_local)
    O["how0"] = (ol.dt.dayofweek * 24 + ol.dt.hour).values
    cty = common.counties().set_index("fips")
    cust = pd.Series(common.mcc())
    O["out0"] = O.out0.fillna(0.0)
    O["log_out0"] = np.log1p(O.out0)
    O["frac0"] = O.out0 / O.fips.map(cust).astype(float)
    O["log_units20"] = np.log1p(O.fips.map(cty.units20).astype(float))
    O["log_pop"] = np.log(O.fips.map(cty["pop"]).astype(float))
    O["hod_sin"], O["hod_cos"] = np.sin(2 * np.pi * ol.dt.hour / 24), np.cos(2 * np.pi * ol.dt.hour / 24)
    O["night"] = (O.band == 0).astype(int)
    O["weekend"] = (ol.dt.dayofweek >= 5).astype(int)
    O["mon_sin"], O["mon_cos"] = np.sin(2 * np.pi * (ol.dt.month - 1) / 12), np.cos(2 * np.pi * (ol.dt.month - 1) / 12)
    wd = pd.read_parquet(os.path.join(common.SCR, "weather_daily.parquet"))
    wd["date"] = pd.to_datetime(wd.date)
    O["date"] = ol.dt.normalize()
    O = O.merge(wd, on=["fips", "date"], how="left", validate="many_to_one")
    return O, sums


def fold_inputs(O, sums, train_years):
    """County normal rate (log) and expected count in hours 0 to 5 from the training years' base hours."""
    s = sum(sums[Y]["s"] for Y in train_years)
    n = sum(sums[Y]["n"] for Y in train_years)
    pn = sum(sums[Y]["pn"] for Y in train_years)
    pdn = sum(sums[Y]["pd"] for Y in train_years)
    cmean = s / np.maximum(n, 1)
    prof = (pn / pdn) / (pn.sum() / pdn.sum())
    X = O.copy()
    cm = cmean[X.ci.values]
    X["log_cmean"] = np.log(cm + 1e-4)
    X["B6"] = cm * np.array([prof[[(h + q) % 168 for q in range(6)]].sum() for h in X.how0])
    return X


# ----------------------------------------------------------------------------------------------- metrics
def pk(v, b):
    b = np.asarray(b, float)
    b = b[np.isfinite(b)]
    return {"est": float(v), "ci95": [float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5))] if len(b) else None}


def wauc(y, s, w):
    k = w > 0
    if len(np.unique(y[k])) < 2:
        return np.nan
    return roc_auc_score(y[k], s[k], sample_weight=w[k])


def wap(y, s, w):
    k = w > 0
    if y[k].sum() == 0:
        return np.nan
    return average_precision_score(y[k], s[k], sample_weight=w[k])


def evaluate(T, scores, probs, seed):
    """Point estimates and event-bootstrap intervals on one test set; paired differences against S0."""
    ev = np.array(sorted(T.event_id.unique()))
    gi = pd.Series(np.arange(len(ev)), index=ev)[T.event_id].values
    Wb = S.boot_weights(len(ev), seed)[:, gi]
    y = T.pos.values
    n = len(T)
    res, auc_b = {}, {}
    for k, s in scores.items():
        a_b = np.array([wauc(y, s, w) for w in Wb])
        p_b = np.array([wap(y, s, w) for w in Wb])
        auc_b[k] = a_b
        r = {"roc_auc": pk(roc_auc_score(y, s), a_b), "average_precision": pk(average_precision_score(y, s), p_b)}
        if k in probs:
            p = probs[k]
            r["brier"] = pk(np.mean((p - y) ** 2), (Wb @ (p - y) ** 2) / Wb.sum(1))
            r["mean_predicted_minus_observed"] = pk(p.mean() - y.mean(), (Wb @ (p - y)) / Wb.sum(1))
        order = np.argsort(-s, kind="stable")
        r["budgets"] = {}
        for f in BUDGETS:
            m = int(round(f * n))
            st = np.zeros(n, bool)
            st[order[:m]] = True
            cap = st & (y == 1)
            r["budgets"][f"{int(f * 100)}pct"] = {
                "stagings": m, "captured_onsets": int(cap.sum()),
                "captured_share_of_onsets_with_rescue": pk(cap.sum() / y.sum(), (Wb @ cap) / (Wb @ y)),
                "stagings_per_captured_onset": pk(m / cap.sum() if cap.sum() else np.nan, (Wb @ st) / (Wb @ cap))}
        res[k] = r
    s0 = "S0_customers_out"
    for k in scores:
        if k != s0:
            d = auc_b[k] - auc_b[s0]
            res[k]["auc_minus_S0"] = pk(res[k]["roc_auc"]["est"] - res[s0]["roc_auc"]["est"], d)
            for f in BUDGETS:
                b = f"{int(f * 100)}pct"
                res[k]["budgets"][b]["captured_minus_S0"] = int(res[k]["budgets"][b]["captured_onsets"]
                                                                - res[s0]["budgets"][b]["captured_onsets"])
            lo = res[k]["auc_minus_S0"]["ci95"][0]
            res[k]["adds_value_beyond_outage_size"] = bool(lo is not None and lo > 0) if k.startswith("M") else None
    return {"n_onsets": int(n), "n_events": int(len(ev)), "onsets_with_rescue": int(y.sum()), "metrics": res}


def fit_predict(Xtr, Xte):
    probs, fitted = {}, {}
    for k, m in models().items():
        m.fit(Xtr[FEATS].values, Xtr.pos.values)
        probs[k] = m.predict_proba(Xte[FEATS].values)[:, 1]
        fitted[k] = m
    return probs, fitted


def scores_of(X, probs):
    sc = {k: X[c].values.astype(float) for k, c in SCORES.items()}
    sc.update(probs)
    return sc


# ----------------------------------------------------------------------------------------------- main
def main():
    t0 = time.time()
    O, sums = onset_table()
    desc = {str(Y): {"onsets": int((O.year == Y).sum()), "events": int(O[O.year == Y].event_id.nunique()),
                     "onsets_with_rescue": int(O[O.year == Y].pos.sum())} for Y in YEARS}
    desc["weather_missing_share"] = float(O.tmax.isna().mean())

    X = fold_inputs(O, sums, (2022, 2023))
    tr, te = X[X.year.isin((2022, 2023))], X[X.year == 2024]
    probs, fitted = fit_predict(tr, te)
    primary = evaluate(te, scores_of(te, probs), probs, SEED)
    pi = permutation_importance(fitted["M2_gradient_boosting"], te[FEATS].values, te.pos.values, scoring="roc_auc",
                                n_repeats=200, random_state=SEED)
    primary["M2_permutation_importance_auc_drop"] = dict(sorted(
        {f: {"mean": float(m), "sd": float(s)} for f, m, s in zip(FEATS, pi.importances_mean, pi.importances_std)}
        .items(), key=lambda kv: -kv[1]["mean"]))
    lr = fitted["M1_logistic"][-1]
    primary["M1_standardized_coefficients"] = {f: float(c) for f, c in zip(FEATS, lr.coef_[0])}

    oof = []
    for Y in YEARS:
        trn = tuple(z for z in YEARS if z != Y)
        Xf = fold_inputs(O, sums, trn)
        a, b = Xf[Xf.year.isin(trn)], Xf[Xf.year == Y].copy()
        p, _ = fit_predict(a, b)
        for k, v in p.items():
            b[k] = v
        oof.append(b)
    P = pd.concat(oof, ignore_index=True)
    pk_ = {k: P[k].values for k in models()}
    loyo = evaluate(P, scores_of(P, pk_), pk_, SEED + 1)
    loyo["per_year_auc"] = {str(Y): {k: float(roc_auc_score(P[P.year == Y].pos, s[P.year.values == Y]))
                                     for k, s in scores_of(P, pk_).items()} for Y in YEARS}

    res = {"label": "POST HOC, EXPLORATORY: development block only (2022-2024); research/onset-staging-model-plan.md",
           "target": "at least one NFIRS 353 rescue in the county in local hours 0 to 5 after the recorded onset",
           "inputs": FEATS, "seed": SEED, "bootstrap": f"event bootstrap, {S.NB} resamples, 95% percentile",
           "descriptive": desc,
           "primary_train_2022_2023_test_2024": primary,
           "secondary_leave_one_year_out": loyo,
           "runtime_secs": round(time.time() - t0, 1)}
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "results.json")
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=2)
        f.write("\n")
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


if __name__ == "__main__":
    main()

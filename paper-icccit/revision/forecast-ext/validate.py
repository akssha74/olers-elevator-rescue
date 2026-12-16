"""Post hoc external validation of the OLERS 6-hour onset forecaster (2022-2023 model).

Reproduces frozen 2024 results from experiments/derived/onset-staging/results-surge-learn.json
(rtol=1e-12), then evaluates the exact same 2022-2023 fitted Q3_random_forest model,
P0_customers_out (outage-size-only baseline), and P2_L_x_surge (constant-factor baseline)
on unseen local years: 2019 (C1), 2020-2021 (B1), and 2025 (B2, A1.1 completeness rule),
plus pooled unseen and pooled all-OOS sets, stratified by outage size (out0 and peak_out)
and county baseline size (L6).

Run from study root:
    ../../.venv/bin/python -B paper-icccit/revision/forecast-ext/validate.py
"""
import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import roc_auc_score

OUT = Path(__file__).resolve().parent
STUDY = OUT.parents[2]
EXP = STUDY / "experiments"
CODE = EXP / "code"
sys.path.insert(0, str(CODE))

import common  # noqa: E402
import confirm as C  # noqa: E402
import confirm_v2 as C2  # noqa: E402
import onset_staging_model as M  # noqa: E402
import onset_surge_learn as Q  # noqa: E402
import onset_surge_model as P  # noqa: E402
import strengthen as S  # noqa: E402

FROZEN_LEARN = EXP / "derived/onset-staging/results-surge-learn.json"
MODELS = ("P0_customers_out", "P2_L_x_surge", "Q3_random_forest")
K6 = (S.KS >= 0) & (S.KS <= 5)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def add_surge_features(df: pd.DataFrame, cty: pd.DataFrame, cust: pd.Series) -> pd.DataFrame:
    """Attach the exact 9 SURGE features from onset_staging_model.py + onset_surge_model.py."""
    d = df.copy()
    ol = pd.to_datetime(d["onset_local"])
    d["out0"] = d["out0"].fillna(0.0).astype(float)
    d["peak_out"] = d["peak_out"].astype(float)
    d["log_out0"] = np.log1p(d["out0"])
    d["frac0"] = d["out0"] / d["fips"].map(cust).astype(float)
    d["share20"] = d["share20"].astype(float)
    d["log_units20"] = np.log1p(d["fips"].map(cty["units20"]).astype(float))
    d["hod_sin"] = np.sin(2.0 * np.pi * ol.dt.hour / 24.0)
    d["hod_cos"] = np.cos(2.0 * np.pi * ol.dt.hour / 24.0)
    d["night"] = (d["hod"].astype(int) < 6).astype(int)
    d["weekend"] = (ol.dt.dayofweek >= 5).astype(int)
    d["log_L6"] = np.log(d["L6"].astype(float) + 1e-4)
    d["pos"] = (d["obs6"] >= 1).astype(int)
    return d


def load_block_standard(block_name: str, xs_dir: Path, tmp_out: str, cty: pd.DataFrame, cust: pd.Series) -> pd.DataFrame:
    """Load outage onsets for DEV, B1, or B2 using the exact onset_staging_model / onset_surge_model path."""
    S.set_block(**C.block_cfg(block_name, tmp_out, str(xs_dir)))
    fips = S.panel_fips()
    y = np.nan_to_num(S.outcome353(fips))
    muL = S.preds(("muL",))["muL"]
    w3 = pd.read_parquet(xs_dir / "windows3.parquet")
    O = S.select3(w3)
    O = O[O.role == "O"].reset_index(drop=True)
    Y6 = S.wmat(y, O.ci.values, O.t0.values)[:, K6]
    L6m = S.wmat(muL, O.ci.values, O.t0.values)[:, K6]
    O["obs6"] = np.nansum(Y6, axis=1)
    O["L6"] = np.nansum(L6m, axis=1)
    O["L6_nan_hours"] = np.isnan(L6m).sum(axis=1).astype(int)
    O["block"] = block_name
    O["ev_key"] = [f"{block_name}_{int(e)}" for e in O.event_id.values]
    assert (O["band"] == (O["hod"] // 6)).all(), f"{block_name}: band != hod // 6"
    return add_surge_features(O, cty, cust)


def load_block_c1(cty: pd.DataFrame, cust: pd.Series) -> pd.DataFrame:
    """Load 2019 (C1) outage onsets using confirm_v2.c1_windows / c1_mu / c1_y."""
    ws, fl, _ = C2.c1_windows()
    mu, _ = C2.c1_mu(fl)
    y = np.nan_to_num(C2.c1_y(fl))
    wc = pd.read_csv(EXP / "derived/confirm-v2/C1/windows.csv")
    wco = wc[wc.role == "outage"].reset_index(drop=True)
    wso = ws[ws.role == "O"].reset_index(drop=True)
    assert (wso.event_id.values == wco.event_id.values).all()
    assert (wso.fips.values == wco.fips.values).all()

    Y6 = S.wmat(y, wso.ci.values, wso.t0.values)[:, K6]
    L6m = S.wmat(mu["L"], wso.ci.values, wso.t0.values)[:, K6]

    O = pd.DataFrame({
        "event_id": wco["event_id"].astype(int).values,
        "year": 2019,
        "fips": wco["fips"].astype(int).values,
        "onset_local": wco["onset_local"].values,
        "hod": wco["hod"].astype(int).values,
        "out0": wco["customers_out_k0"].astype(float).values,
        "peak_out": wco["peak_customers_out_k0_72"].astype(float).values,
        "share20": wco["share20"].astype(float).values,
        "obs6": np.nansum(Y6, axis=1),
        "L6": np.nansum(L6m, axis=1),
        "L6_nan_hours": np.isnan(L6m).sum(axis=1).astype(int),
        "block": "C1",
        "ev_key": [f"C1_{int(e)}" for e in wco["event_id"].values],
    })
    return add_surge_features(O, cty, cust)


def predict_models(df: pd.DataFrame, rf_model, k_out: float, k_L: float) -> dict:
    Xt, _, Lt = Q.arrays(df)
    return {
        "P0_customers_out": k_out * df["out0"].values.astype(float),
        "P2_L_x_surge": k_L * df["L6"].values.astype(float),
        "Q3_random_forest": rf_model.predict(Xt) * Lt,
    }


def eval_subset(df: pd.DataFrame, preds: dict, Wb: np.ndarray, mask: np.ndarray) -> dict:
    """Evaluate models on subset `mask` using full-block event-bootstrap weights `Wb`."""
    m = np.asarray(mask, dtype=bool)
    n = int(m.sum())
    ev_n = int(df.loc[m, "ev_key"].nunique())
    y = df["obs6"].values[m].astype(float)
    pos = (y >= 1).astype(int)
    Wm = Wb[:, m]
    wsum = Wm.sum(axis=1)
    valid_w = wsum > 0

    dv = {k: P.dev(y, preds[k][m]) for k in MODELS}
    metrics = {}
    for k in MODELS:
        p = preds[k][m].astype(float)
        d = dv[k]
        with np.errstate(divide="ignore", invalid="ignore"):
            op_b = (Wm @ y) / (Wm @ p)
            dev_b = np.where(valid_w, (Wm @ d) / wsum, np.nan)
        auc_est = float(roc_auc_score(pos, p)) if len(np.unique(pos)) == 2 else np.nan
        auc_b = np.array([M.wauc(pos, p, w) for w in Wm]) if len(np.unique(pos)) == 2 else np.array([np.nan])

        top = {}
        order = np.argsort(-p, kind="stable")
        for f in M.BUDGETS:
            mm = int(round(f * n))
            st = np.zeros(n)
            st[order[:mm]] = 1.0
            with np.errstate(divide="ignore", invalid="ignore"):
                sh_est = float((st * y).sum() / y.sum()) if y.sum() > 0 else np.nan
                sh_b = (Wm @ (st * y)) / (Wm @ y)
            top[f"{int(f * 100)}pct"] = M.pk(sh_est, sh_b)

        metrics[k] = {
            "observed_total": float(y.sum()),
            "predicted_total": float(p.sum()),
            "O_over_P": M.pk(float(y.sum() / p.sum()) if p.sum() > 0 else np.nan, op_b),
            "mean_poisson_deviance": M.pk(float(d.mean()) if n > 0 else np.nan, dev_b),
            "roc_auc_any_rescue": M.pk(auc_est, auc_b),
            "share_of_rescues_in_top": top,
        }

    for k in ("P2_L_x_surge", "Q3_random_forest"):
        dd0 = dv["P0_customers_out"] - dv[k]
        with np.errstate(divide="ignore", invalid="ignore"):
            dd0_b = np.where(valid_w, (Wm @ dd0) / wsum, np.nan)
        metrics[k]["deviance_P0_minus_this"] = M.pk(float(dd0.mean()) if n > 0 else np.nan, dd0_b)

    dd2 = dv["P2_L_x_surge"] - dv["Q3_random_forest"]
    with np.errstate(divide="ignore", invalid="ignore"):
        dd2_b = np.where(valid_w, (Wm @ dd2) / wsum, np.nan)
    metrics["Q3_random_forest"]["deviance_P2_minus_this"] = M.pk(float(dd2.mean()) if n > 0 else np.nan, dd2_b)

    return {
        "n_onsets": n,
        "n_events": ev_n,
        "onsets_with_rescue": int(pos.sum()),
        "L6_missing_onsets": int((df["L6_nan_hours"].values[m] > 0).sum()),
        "metrics": metrics,
    }


def make_Wb(df: pd.DataFrame, seed: int) -> np.ndarray:
    ev = np.array(sorted(df["ev_key"].unique()))
    gi = pd.Series(np.arange(len(ev)), index=ev)[df["ev_key"]].values
    return S.boot_weights(len(ev), seed)[:, gi]


def evaluate_dataset(name: str, df: pd.DataFrame, preds: dict, seed: int, cuts: dict) -> dict:
    Wb = make_Wb(df, seed)
    overall = eval_subset(df, preds, Wb, np.ones(len(df), dtype=bool))

    strata = {}
    # Outage size at onset (out0): median split & terciles
    med_o = cuts["out0_median"]
    q_o = cuts["out0_tertiles"]
    strata["out0_median"] = {
        "le_median": eval_subset(df, preds, Wb, df["out0"].values <= med_o),
        "gt_median": eval_subset(df, preds, Wb, df["out0"].values > med_o),
    }
    t_o = np.digitize(df["out0"].values, q_o)
    strata["out0_tertile"] = {f"T{i + 1}": eval_subset(df, preds, Wb, t_o == i) for i in range(3)}

    # Peak outage size (peak_out, hours 0..+72): median split & terciles
    med_p = cuts["peak_out_median"]
    q_p = cuts["peak_out_tertiles"]
    strata["peak_out_median"] = {
        "le_median": eval_subset(df, preds, Wb, df["peak_out"].values <= med_p),
        "gt_median": eval_subset(df, preds, Wb, df["peak_out"].values > med_p),
    }
    t_p = np.digitize(df["peak_out"].values, q_p)
    strata["peak_out_tertile"] = {f"T{i + 1}": eval_subset(df, preds, Wb, t_p == i) for i in range(3)}

    # County baseline size (L6): exact frozen training terciles & median split
    med_l = cuts["L6_median"]
    q_l = cuts["L6_tertiles"]
    t_l = np.digitize(df["L6"].values, q_l)
    strata["L6_tertile"] = {f"T{i + 1}": eval_subset(df, preds, Wb, t_l == i) for i in range(3)}
    strata["L6_median"] = {
        "le_median": eval_subset(df, preds, Wb, df["L6"].values <= med_l),
        "gt_median": eval_subset(df, preds, Wb, df["L6"].values > med_l),
    }

    return {"dataset": name, "seed": seed, "overall": overall, "strata": strata}


def flatten_row(dataset: str, scheme: str, stratum: str, blk: dict, model: str) -> dict:
    mt = blk["metrics"][model]
    d0 = mt.get("deviance_P0_minus_this", {"est": np.nan, "ci95": [np.nan, np.nan]})
    d2 = mt.get("deviance_P2_minus_this", {"est": np.nan, "ci95": [np.nan, np.nan]})

    def ci(obj):
        c = obj.get("ci95") if isinstance(obj, dict) else None
        return (c[0], c[1]) if c is not None else (np.nan, np.nan)

    op_lo, op_hi = ci(mt["O_over_P"])
    dv_lo, dv_hi = ci(mt["mean_poisson_deviance"])
    au_lo, au_hi = ci(mt["roc_auc_any_rescue"])
    d0_lo, d0_hi = ci(d0)
    d2_lo, d2_hi = ci(d2)
    return {
        "dataset": dataset,
        "scheme": scheme,
        "stratum": stratum,
        "model": model,
        "n_onsets": blk["n_onsets"],
        "n_events": blk["n_events"],
        "onsets_with_rescue": blk["onsets_with_rescue"],
        "L6_missing_onsets": blk["L6_missing_onsets"],
        "observed": mt["observed_total"],
        "predicted": mt["predicted_total"],
        "O_over_P": mt["O_over_P"]["est"],
        "O_over_P_lo": op_lo,
        "O_over_P_hi": op_hi,
        "deviance": mt["mean_poisson_deviance"]["est"],
        "deviance_lo": dv_lo,
        "deviance_hi": dv_hi,
        "dev_red_vs_P0": d0["est"],
        "dev_red_vs_P0_lo": d0_lo,
        "dev_red_vs_P0_hi": d0_hi,
        "dev_red_vs_P2": d2["est"],
        "dev_red_vs_P2_lo": d2_lo,
        "dev_red_vs_P2_hi": d2_hi,
        "roc_auc": mt["roc_auc_any_rescue"]["est"],
        "roc_auc_lo": au_lo,
        "roc_auc_hi": au_hi,
        "top10_share": mt["share_of_rescues_in_top"]["10pct"]["est"],
        "top20_share": mt["share_of_rescues_in_top"]["20pct"]["est"],
        "top30_share": mt["share_of_rescues_in_top"]["30pct"]["est"],
    }


def verify_frozen_2024(res24: dict, sel: dict, k_out: float, k_L: float, cuts: dict):
    frozen = json.loads(FROZEN_LEARN.read_text())["primary_train_2022_2023_test_2024"]
    assert sel["selected_family"] == frozen["selection_on_training_years"]["selected_family"] == "Q3_random_forest"
    assert sel["best_setting"]["Q3_random_forest"] == frozen["selection_on_training_years"]["best_setting"]["Q3_random_forest"] == "max_features=0.33"
    np.testing.assert_allclose(k_out, frozen["fitted_constant_factors"]["k_out"], rtol=1e-12)
    np.testing.assert_allclose(k_L, frozen["fitted_constant_factors"]["k_L"], rtol=1e-12)
    np.testing.assert_allclose(cuts["L6_tertiles"], frozen["L6_tertile_cutpoints_from_training"], rtol=1e-12)

    ov = res24["overall"]
    assert ov["n_onsets"] == frozen["n_onsets"] == 201
    assert ov["n_events"] == frozen["n_events"] == 54
    assert ov["onsets_with_rescue"] == frozen["onsets_with_rescue"] == 50

    for m in MODELS:
        got = ov["metrics"][m]
        ref = frozen["metrics"][m]
        np.testing.assert_allclose(got["observed_total"], ref["observed_total"], rtol=1e-12)
        np.testing.assert_allclose(got["predicted_total"], ref["predicted_total"], rtol=1e-12)
        np.testing.assert_allclose(got["O_over_P"]["est"], ref["O_over_P"]["est"], rtol=1e-12)
        np.testing.assert_allclose(got["O_over_P"]["ci95"], ref["O_over_P"]["ci95"], rtol=1e-12)
        np.testing.assert_allclose(got["mean_poisson_deviance"]["est"], ref["mean_poisson_deviance"]["est"], rtol=1e-12)
        np.testing.assert_allclose(got["mean_poisson_deviance"]["ci95"], ref["mean_poisson_deviance"]["ci95"], rtol=1e-12)
        np.testing.assert_allclose(got["roc_auc_any_rescue"]["est"], ref["roc_auc_any_rescue"]["est"], rtol=1e-12)
        np.testing.assert_allclose(got["roc_auc_any_rescue"]["ci95"], ref["roc_auc_any_rescue"]["ci95"], rtol=1e-12)
        if m != "P0_customers_out":
            np.testing.assert_allclose(got["deviance_P0_minus_this"]["est"], ref["deviance_P0_minus_this"]["est"], rtol=1e-12)
            np.testing.assert_allclose(got["deviance_P0_minus_this"]["ci95"], ref["deviance_P0_minus_this"]["ci95"], rtol=1e-12)
        for t in ("T1", "T2", "T3"):
            gt = res24["strata"]["L6_tertile"][t]["metrics"][m]
            rt = ref["O_over_P_by_L6_tertile"][t]
            np.testing.assert_allclose(gt["observed_total"], rt["observed"], rtol=1e-12)
            np.testing.assert_allclose(gt["predicted_total"], rt["predicted"], rtol=1e-12)
            np.testing.assert_allclose(gt["O_over_P"]["est"], rt["O_over_P"]["est"], rtol=1e-12)
            np.testing.assert_allclose(gt["O_over_P"]["ci95"], rt["O_over_P"]["ci95"], rtol=1e-12)

    got_p2 = ov["metrics"]["Q3_random_forest"]["deviance_P2_minus_this"]
    ref_p2 = frozen["paired_against_constant_factor_and_county_mean"]["Q3_random_forest"]["deviance_P2_L_x_surge_minus_this"]
    np.testing.assert_allclose(got_p2["est"], ref_p2["est"], rtol=1e-12)
    np.testing.assert_allclose(got_p2["ci95"], ref_p2["ci95"], rtol=1e-12)
    print("VERIFIED: 2024 refit reproduces frozen results-surge-learn.json exactly (rtol=1e-12).", flush=True)


def main():
    t0 = time.time()
    cty = common.counties().set_index("fips")
    cust = pd.Series(common.mcc())

    with tempfile.TemporaryDirectory() as tmp_out:
        print("Loading DEV (2022-2024), B1 (2020-2021), B2 (2025), and C1 (2019)...", flush=True)
        O_dev = load_block_standard("DEV", Path(C.DEV_XS), tmp_out, cty, cust)
        O_b1 = load_block_standard("B1", EXP / "scratch/confirm/B1/block", tmp_out, cty, cust)
        O_b2_rule = load_block_standard("B2", EXP / "scratch/confirm/B2/block_rule", tmp_out, cty, cust)
        O_b2_all = load_block_standard("B2", EXP / "scratch/confirm/B2/block", tmp_out, cty, cust)
        O_c1 = load_block_c1(cty, cust)

    # Check feature completeness across all blocks
    feature_audit = {}
    for name, df in [("DEV_2022_2023", O_dev[O_dev.year.isin((2022, 2023))]),
                     ("DEV_2024", O_dev[O_dev.year == 2024]),
                     ("C1_2019", O_c1),
                     ("B1_2020_2021", O_b1),
                     ("B2_2025_rule", O_b2_rule),
                     ("B2_2025_all", O_b2_all)]:
        feature_audit[name] = {
            "n_onsets": int(len(df)),
            "n_events": int(df["ev_key"].nunique()),
            "missing_surge_cells": {c: int(df[c].isna().sum()) for c in Q.SURGE},
            "L6_missing_onsets": int((df["L6_nan_hours"] > 0).sum()),
            "obs6_on_L6_missing": float(df.loc[df["L6_nan_hours"] > 0, "obs6"].sum()),
        }

    # Fit exact 2022-2023 models (zero refitting on external years)
    tr = O_dev[O_dev.year.isin((2022, 2023))].reset_index(drop=True)
    te24 = O_dev[O_dev.year == 2024].reset_index(drop=True)

    print("Running 5-fold event-grouped CV selection and fitting 2022-2023 models...", flush=True)
    sel = Q.select(tr)
    chosen = sel["selected_family"]
    best_rf = sel["best_setting"]["Q3_random_forest"]
    Xtr, ytr, Ltr = Q.arrays(tr)
    rf_model = Q.fit_one(Q.candidates()[("Q3_random_forest", best_rf)], Xtr, ytr, Ltr)
    k_out = float(tr["obs6"].sum() / tr["out0"].sum())
    k_L = float(tr["obs6"].sum() / tr["L6"].sum())

    # Frozen 2022-2023 training cutpoints
    cuts = {
        "out0_median": float(np.median(tr["out0"].values)),
        "out0_tertiles": [float(v) for v in np.quantile(tr["out0"].values, [1 / 3, 2 / 3])],
        "peak_out_median": float(np.median(tr["peak_out"].values)),
        "peak_out_tertiles": [float(v) for v in np.quantile(tr["peak_out"].values, [1 / 3, 2 / 3])],
        "L6_median": float(np.median(tr["L6"].values)),
        "L6_tertiles": [float(v) for v in np.quantile(tr["L6"].values, [1 / 3, 2 / 3])],
    }

    # Datasets to evaluate
    O_unseen = pd.concat([O_c1, O_b1, O_b2_rule], ignore_index=True)
    O_all_oos = pd.concat([O_c1, O_b1, te24, O_b2_rule], ignore_index=True)
    datasets = [
        ("2024_DEV_verify", te24, M.SEED + 6),
        ("2019_C1", O_c1, M.SEED + 101),
        ("2020_2021_B1", O_b1, M.SEED + 102),
        ("2020_B1", O_b1[O_b1.year == 2020].reset_index(drop=True), M.SEED + 103),
        ("2021_B1", O_b1[O_b1.year == 2021].reset_index(drop=True), M.SEED + 104),
        ("2025_B2_rule", O_b2_rule, M.SEED + 105),
        ("2025_B2_rule_finite_L6", O_b2_rule[O_b2_rule.L6_nan_hours == 0].reset_index(drop=True), M.SEED + 106),
        ("2025_B2_all", O_b2_all, M.SEED + 107),
        ("pooled_unseen_2019_2020_2021_2025", O_unseen, M.SEED + 108),
        ("pooled_all_oos_2019_2020_2021_2024_2025", O_all_oos, M.SEED + 109),
    ]

    results = {}
    year_rows, strat_rows = [], []
    for name, df, seed in datasets:
        print(f"Evaluating {name} (n={len(df)}, events={df.ev_key.nunique()})...", flush=True)
        preds = predict_models(df, rf_model, k_out, k_L)
        res = evaluate_dataset(name, df, preds, seed, cuts)
        results[name] = res
        if name == "2024_DEV_verify":
            verify_frozen_2024(res, sel, k_out, k_L, cuts)
        for m in MODELS:
            year_rows.append(flatten_row(name, "overall", "all", res["overall"], m))
        for scheme, groups in res["strata"].items():
            for st_name, blk in groups.items():
                for m in MODELS:
                    strat_rows.append(flatten_row(name, scheme, st_name, blk, m))

    df_year = pd.DataFrame(year_rows)
    df_strat = pd.DataFrame(strat_rows)
    df_year.to_csv(OUT / "results_by_year.csv", index=False)
    df_strat.to_csv(OUT / "results_stratified.csv", index=False)

    full = {
        "label": "POST HOC EXTERNAL VALIDATION of the 2022-2023 OLERS 6-hour onset forecaster (onset_surge_learn.py)",
        "target": "NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded outage onset",
        "training_block": {"years": [2022, 2023], "n_onsets": int(len(tr)), "n_events": int(tr.ev_key.nunique()),
                           "observed_total": float(tr.obs6.sum())},
        "selected_family": chosen,
        "selected_setting": best_rf,
        "fitted_constant_factors": {"k_out": k_out, "k_L": k_L},
        "training_cutpoints": cuts,
        "feature_audit": feature_audit,
        "baseline_L_provenance": (
            "Instrument L (Poisson HistGradientBoosting) was trained on non-outage hours of reporting-adequate "
            "county-years 2020-2023 outside held-out weeks (602 counties). Therefore 2019 (C1), 2024 (DEV test), "
            "and 2025 (B2) are strictly out-of-sample for both L and the 2022-2023 RF surge model; 2020-2021 (B1) "
            "is out-of-sample for the RF surge model and all outage windows, while L used non-outage hours of 2020-2023."
        ),
        "verified_2024_exact_match": True,
        "results": results,
        "runtime_secs": round(time.time() - t0, 1),
    }
    (OUT / "results_full.json").write_text(json.dumps(full, indent=2) + "\n")

    # Provenance manifest
    in_files = [
        FROZEN_LEARN,
        EXP / "code/onset_surge_learn.py",
        EXP / "code/onset_surge_model.py",
        EXP / "code/onset_staging_model.py",
        EXP / "scratch/strengthen/windows3.parquet",
        EXP / "scratch/confirm/B1/block/windows3.parquet",
        EXP / "scratch/confirm/B2/block_rule/windows3.parquet",
        EXP / "scratch/confirm/B2/block/windows3.parquet",
        EXP / "derived/confirm-v2/C1/windows.csv",
        EXP / "scratch/confirm-v2/C1/panel_2019/predictions.parquet",
    ]
    manifest = {
        "python": sys.version,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "sklearn": sklearn.__version__,
        "sha256": {str(p.relative_to(STUDY)): sha256(p) for p in in_files if p.exists()},
    }
    (OUT / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")

    print("\n=== BY-YEAR SUMMARY (Q3_random_forest vs P0_customers_out) ===")
    cols = ["dataset", "model", "n_onsets", "n_events", "observed", "predicted",
            "O_over_P", "O_over_P_lo", "O_over_P_hi", "deviance", "dev_red_vs_P0",
            "dev_red_vs_P0_lo", "dev_red_vs_P0_hi", "roc_auc"]
    print(df_year[df_year.model.isin(["Q3_random_forest", "P0_customers_out", "P2_L_x_surge"])][cols].round(4).to_string(index=False))

    print("\n=== POOLED UNSEEN (2019 + 2020-2021 + 2025_rule) STRATA (Q3_random_forest) ===")
    su = df_strat[(df_strat.dataset == "pooled_unseen_2019_2020_2021_2025") & (df_strat.model == "Q3_random_forest")]
    scols = ["scheme", "stratum", "n_onsets", "n_events", "observed", "predicted",
             "O_over_P", "O_over_P_lo", "O_over_P_hi", "deviance", "dev_red_vs_P0",
             "dev_red_vs_P0_lo", "dev_red_vs_P0_hi", "roc_auc"]
    print(su[scols].round(4).to_string(index=False))

    print(f"\nDone in {full['runtime_secs']}s. Outputs written to {OUT}", flush=True)


if __name__ == "__main__":
    main()

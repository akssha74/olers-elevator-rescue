"""Post hoc county overlap check. Run with -B in the study environment."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
EXT = OUT.parent / "forecast-ext"
sys.path.insert(0, str(EXT))
import validate as v  # noqa: E402


def compare(name, df, pred, weights, training, l_counties):
    unseen = ~df.fips.isin(training).to_numpy()
    rows = []
    for label, mask in (("zero", unseen), ("recurring", ~unseen)):
        block = v.eval_subset(df, pred, weights, mask)
        fips = df.loc[mask, "fips"]
        for model in v.MODELS:
            row = v.flatten_row(name, "training_onsets", label, block, model)
            row.update(counties=fips.nunique(), counties_in_L=fips[fips.isin(l_counties)].nunique())
            rows.append(row)

    # Same event multiplicities on both sides, even for events spanning groups.
    def gap(w):
        def mean(mask):
            return (w[:, mask] @ improvement[mask]) / w[:, mask].sum(axis=1)
        with np.errstate(invalid="ignore"):
            return mean(unseen) - mean(~unseen)

    contrasts = []
    y = df.obs6.to_numpy(float)
    for base in v.MODELS[:2]:
        improvement = v.P.dev(y, pred[base]) - v.P.dev(y, pred[v.MODELS[2]])
        draws = gap(weights)
        result = v.M.pk(gap(np.ones((1, len(df))))[0], draws)
        contrasts.append(dict(dataset=name, baseline=base, zero_minus_recurring=result["est"],
                              lo=result["ci95"][0], hi=result["ci95"][1],
                              valid_draws=np.isfinite(draws).sum()))
    return rows, contrasts


def main():
    counties = v.common.counties().set_index("fips")
    cust = pd.Series(v.common.mcc())

    def load(block, path):
        return v.load_block_standard(block, path, str(OUT), counties, cust)

    dev = load("DEV", Path(v.C.DEV_XS))
    train = dev[dev.year.isin([2022, 2023])].reset_index(drop=True)
    assert len(train) == 307 and train.fips.notna().all()
    b1 = load("B1", v.EXP / "scratch/confirm/B1/block")
    b2 = load("B2", v.EXP / "scratch/confirm/B2/block_rule")
    pooled = pd.concat([v.load_block_c1(counties, cust), b1, b2], ignore_index=True)
    assert len(pooled) == 433
    frozen = json.loads(v.FROZEN_LEARN.read_text())["primary_train_2022_2023_test_2024"]
    p0, p2, rf = v.MODELS
    selection = frozen["selection_on_training_years"]
    assert selection["selected_family"] == rf
    setting = selection["best_setting"][rf]
    model = v.Q.fit_one(v.Q.candidates()[rf, setting], *v.Q.arrays(train))
    factors = [train.obs6.sum() / train[c].sum() for c in ("out0", "L6")]
    np.testing.assert_allclose(factors, [frozen["fitted_constant_factors"][k]
                                         for k in ("k_out", "k_L")], rtol=1e-12)
    ref = pd.read_csv(EXT / "results_by_year.csv", float_precision="round_trip")
    verified = []
    for name, df, offset in [
        ("2024_DEV_verify", dev[dev.year == 2024].reset_index(drop=True), 6),
        ("pooled_unseen_2019_2020_2021_2025", pooled, 108),
    ]:
        assert df.fips.notna().all()
        pred = v.predict_models(df, model, *factors)
        weights = v.make_Wb(df, v.M.SEED + offset)
        overall = v.eval_subset(df, pred, weights, np.ones(len(df), bool))
        for key in (p0, p2, rf):
            row = v.flatten_row(name, "overall", "all", overall, key)
            expected = ref[(ref.dataset == name) & (ref.model == key)]
            for field, value in row.items():
                if not isinstance(value, str):
                    np.testing.assert_allclose(value, expected[field].item(), rtol=1e-12,
                                               err_msg=f"{name} {key} {field}")
        print("Verified", name, flush=True)
        verified.append((name, df, pred, weights))

    l_counties = v.C.load_l()[1].index
    print("Training counties:", train.fips.nunique(), "L counties:", len(l_counties))
    rows, contrasts = [], []
    for args in verified:
        group, gap = compare(*args, train.fips, l_counties)
        rows.extend(group)
        contrasts.extend(gap)
    pd.DataFrame(rows).to_csv(OUT / "results.csv", index=False)
    pd.DataFrame(contrasts).to_csv(OUT / "contrasts.csv", index=False)


if __name__ == "__main__":
    main()

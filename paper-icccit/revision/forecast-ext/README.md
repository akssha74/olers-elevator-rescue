# Post hoc external validation of the OLERS 6-hour onset forecaster

## Scope and provenance
This directory contains a post hoc external validation of the exploratory 2022–2023 6-hour onset forecaster (`experiments/code/onset_surge_learn.py`) requested under Reviewer 1 comment #6.

- **Frozen model**: `Q3_random_forest` (`max_features=0.33`, 500 trees, Poisson criterion, `min_samples_leaf=20`, seed `20261004`), fitted strictly on 2022–2023 county onsets (`n = 307`, `93` events, `214` rescues) using the 9-feature vector `SURGE = ["log_L6", "share20", "log_units20", "hod_sin", "hod_cos", "night", "weekend", "log_out0", "frac0"]`. Zero refitting or re-tuning on external years.
- **Comparators**: outage-size-only baseline `P0_customers_out` (`k_out = 2.4349e-5` from 2022–2023) and constant-factor baseline `P2_L_x_surge` (`k_L = 7.0322` from 2022–2023).
- **Feature & baseline `L` audit**:
  - All 9 `SURGE` features are available locally with zero missing cells across 2019 (C1), 2020–2021 (B1), 2024 (DEV test), and 2025 (B2).
  - Baseline `L` (`muL`, Poisson HistGradientBoosting) was trained on non-outage hours of reporting-adequate county-years 2020–2023 (`602` counties). Therefore **2019 (C1)**, **2024 (DEV test)**, and **2025 (B2)** are strictly out-of-sample for both `L` and the 2022–2023 RF surge model, whereas **2020–2021 (B1)** is out-of-sample for the RF surge model and all outage windows but overlapped `L`'s non-outage training years.
  - Counties outside `L`'s 602 training counties have NaN `muL` (`4/201` onsets in 2024; `0/62` in 2019; `0/299` in B1 when reading `muL` directly as in `onset_surge_learn.py`; `5/72` in 2025 B2 under A1.1 rule, all with `obs6 = 0`). As in the frozen 2024 pipeline, these evaluate at `L6 = 0.0`, `log_L6 = log(1e-4)`, `Lt = 1e-6`. Sensitivity excluding the 5 missing-`muL` 2025 onsets (`2025_B2_rule_finite_L6`, `n = 67`) and evaluating without the A1.1 completeness rule (`2025_B2_all`, `n = 97`) are included below.
- **Exact 2024 verification**: Refitting on 2022–2023 reproduced `experiments/derived/onset-staging/results-surge-learn.json` (`primary_train_2022_2023_test_2024`) to `rtol = 1e-12` across all point estimates, 95% event-bootstrap CIs, and `L6` tertiles (`Q3_random_forest`: 150 observed vs 140.33 predicted, `O/P = 1.0689 [0.7424, 1.5038]`, deviance `1.5066`, Δdev vs `P0` `+0.5766 [0.1866, 1.0640]`, ROC AUC `0.7607`).

## Performance by year (`Q3_random_forest`, 2,000-resample event-bootstrap 95% CIs)

| Dataset | Onsets (Events) | Obs | Pred | O/P [95% CI] | Deviance | ΔDev vs `P0` [95% CI] | ROC AUC [95% CI] | `P0` O/P / Dev / AUC |
|---|---:|---:|---:|---|---:|---|---|---|
| 2024 (DEV verify) | 201 (54) | 150 | 140.33 | 1.07 [0.74, 1.50] | 1.507 | +0.577 [0.187, 1.064] | 0.761 [0.694, 0.841] | 0.76 / 2.083 / 0.682 |
| 2019 (C1) | 62 (26) | 58 | 33.64 | 1.72 [1.34, 1.98] | 0.979 | +1.275 [0.250, 3.499] | 0.886 [0.810, 0.954] | 1.39 / 2.254 / 0.750 |
| 2020–2021 (B1) | 299 (90) | 146 | 139.05 | 1.05 [0.63, 1.40] | 1.072 | +0.440 [0.251, 0.601] | 0.768 [0.714, 0.815] | 0.65 / 1.512 / 0.701 |
| — 2020 (B1) | 195 (48) | 88 | 92.02 | 0.96 [0.52, 1.33] | 1.025 | +0.327 [0.048, 0.516] | 0.782 [0.710, 0.843] | 0.68 / 1.352 / 0.742 |
| — 2021 (B1) | 104 (42) | 58 | 47.03 | 1.23 [0.57, 1.80] | 1.161 | +0.653 [0.363, 0.997] | 0.744 [0.636, 0.835] | 0.60 / 1.814 / 0.631 |
| 2025 (B2, A1.1 rule) | 72 (39) | 31 | 29.06 | 1.07 [0.62, 1.63] | 1.013 | +0.910 [-0.045, 2.767] | 0.721 [0.542, 0.851] | 0.42 / 1.924 / 0.635 |
| — 2025 finite `L6` | 67 (37) | 31 | 29.06 | 1.07 [0.60, 1.65] | 1.089 | +0.935 [-0.063, 3.118] | 0.692 [0.500, 0.836] | 0.43 / 2.024 / 0.613 |
| — 2025 all (no rule) | 97 (47) | 48 | 38.35 | 1.25 [0.77, 1.83] | 1.305 | +0.616 [-0.475, 2.080] | 0.731 [0.606, 0.833] | 0.50 / 1.921 / 0.678 |
| **Pooled unseen (19+20–21+25)** | **433 (155)** | **235** | **201.75** | **1.16 [0.86, 1.43]** | **1.049** | **+0.638 [0.343, 1.036]** | **0.776 [0.733, 0.818]** | **0.69 / 1.687 / 0.699** |
| Pooled all OOS (+2024) | 634 (209) | 385 | 342.08 | 1.13 [0.91, 1.38] | 1.194 | +0.618 [0.369, 0.924] | 0.765 [0.727, 0.804] | 0.71 / 1.813 / 0.694 |

Note: Across pooled unseen years, `Q3_random_forest` showed no reliable deviance advantage over constant-factor `P2_L_x_surge` (`O/P = 1.19 [0.89, 1.45]`, deviance `1.057`, AUC `0.788`, paired `dev(P2) - dev(Q3) = +0.007 [-0.038, +0.050]`).

## Stratified performance on pooled unseen years (`2019 + 2020–2021 + 2025_rule`, `n = 433`, frozen 2022–2023 cutpoints)

| Stratification (2022–2023 cutpoints) | Stratum | Onsets (Events) | Obs | Pred | O/P [95% CI] | Deviance | ΔDev vs `P0` [95% CI] | ROC AUC |
|---|---|---:|---:|---:|---|---:|---|---:|
| Onset customers out (`out0`, med `20,670`) | `≤ median` | 202 (90) | 38 | 42.86 | 0.89 [0.51, 1.22] | 0.651 | +0.153 [0.056, 0.258] | 0.735 |
| Onset customers out (`out0`, med `20,670`) | `> median` | 231 (110) | 197 | 158.89 | 1.24 [0.91, 1.52] | 1.397 | +1.062 [0.530, 1.794] | 0.745 |
| Onset customers out (`out0` terciles `13,793 / 27,354`) | `T1` | 127 (64) | 17 | 23.35 | 0.73 [0.39, 1.10] | 0.458 | +0.157 [0.037, 0.302] | 0.780 |
| Onset customers out (`out0` terciles) | `T2` | 146 (79) | 51 | 48.47 | 1.05 [0.74, 1.39] | 1.010 | +0.257 [0.082, 0.479] | 0.676 |
| Onset customers out (`out0` terciles) | `T3` | 160 (82) | 167 | 129.93 | 1.29 [0.86, 1.65] | 1.555 | +1.367 [0.572, 2.487] | 0.749 |
| Peak customers out (`peak_out`, med `29,168`) | `≤ median` | 188 (90) | 24 | 45.17 | 0.53 [0.30, 0.82] | 0.613 | +0.173 [0.077, 0.283] | 0.698 |
| Peak customers out (`peak_out`, med `29,168`) | `> median` | 245 (104) | 211 | 156.58 | 1.35 [0.98, 1.64] | 1.384 | +0.994 [0.489, 1.734] | 0.755 |
| County baseline (`L6` tertiles `0.0205 / 0.0621`) | `T1` (low) | 206 (89) | 22 | 24.64 | 0.89 [0.55, 1.27] | 0.424 | +0.496 [0.375, 0.619] | 0.755 |
| County baseline (`L6` tertiles) | `T2` (mid) | 125 (77) | 54 | 44.25 | 1.22 [0.75, 1.68] | 1.269 | +0.467 [-0.104, 1.592] | 0.462 |
| County baseline (`L6` tertiles) | `T3` (high) | 102 (59) | 159 | 132.87 | 1.20 [0.85, 1.50] | 2.043 | +1.132 [0.295, 2.402] | 0.622 |

## Key takeaways and limitations
1. **Consistent improvement over outage size alone (`P0`)**: Across pooled unseen years (`n = 433`, `155` events), `Q3_random_forest` reduced mean Poisson deviance by `0.638` (`95% CI [0.343, 1.036]`), improved AUC from `0.699` to `0.776`, and beat `P0` in both below- and above-median onset outages (`out0`) as well as low- and high-baseline counties (`L6` `T1` and `T3`).
2. **Real calibration drift across years**: Aggregate `O/P` was near 1 in 2020–2021 (`1.05 [0.63, 1.40]`), 2024 (`1.07 [0.74, 1.50]`), and 2025 (`1.07 [0.62, 1.63]`), but **systematically under-predicted 2019 (C1) (`O/P = 1.72 [1.34, 1.98]`)**, reflecting higher 2019 surge intensity (`11.69× L6` vs `7.03×` in 2022–2023). In 2025 (`39` events, `31` rescues), the deviance reduction CI vs `P0` crossed zero (`[-0.045, 2.767]`).
3. **Outage-trajectory miscalibration**: Stratifying by retrospective 0–72h `peak_out` exposes a clear onset-time limitation—the model over-predicts outages whose peak remains below the training median (`O/P = 0.53 [0.30, 0.82]`) and tends to under-predict storms that escalate above the median (`O/P = 1.35 [0.98, 1.64]`).
4. **No gain over constant-factor `P2_L_x_surge` and cold-start counties**: The RF surge model does not outperform `k_L × L6` (`Δdev = +0.007 [-0.038, +0.050]` pooled unseen), and counties absent from `L`'s 602-county training set cannot be scored natively (`5/72` onsets in 2025).

## Files in this directory
- `PLAN.md` — analysis plan written before execution.
- `validate.py` — reproducible validation script (`../../.venv/bin/python -B paper-icccit/revision/forecast-ext/validate.py`).
- `results_by_year.csv` — full by-year and pooled metrics for `P0_customers_out`, `P2_L_x_surge`, and `Q3_random_forest`.
- `results_stratified.csv` — full stratified metrics across all 6 schemes (`out0_median`, `out0_tertile`, `peak_out_median`, `peak_out_tertile`, `L6_tertile`, `L6_median`) for every dataset.
- `results_full.json` — complete machine-readable output including feature audit, cutpoints, and provenance.
- `inputs.json` — Python/package versions and SHA-256 hashes of input files.

# Post hoc external validation of the OLERS 6-hour onset forecaster: plan (before running)

## Purpose
Address Reviewer 1 comment #6 ("Insufficient evidence for broad forecasting claims... require broader external validation and more evidence of performance under different outage conditions") by evaluating the frozen 2022–2023 OLERS 6-hour onset forecaster (`experiments/code/onset_surge_learn.py`) on unseen years available locally, stratified by outage size and county baseline size. This is a post hoc external validation of an exploratory model, not a prospective or confirmatory test.

## Step 1: Exact reproduction of frozen 2024 development-test results
- Refit the exact `onset_surge_learn.py` pipeline on 2022–2023 county onsets (`n = 307`, `93` events) using the exact 9-feature surge vector `SURGE = ["log_L6", "share20", "log_units20", "hod_sin", "hod_cos", "night", "weekend", "log_out0", "frac0"]`, 5-fold event-grouped CV selection, seed `20261004`, and evaluation seed `20261004 + 6`.
- Verify exact reproduction (relative tolerance `1e-12`) against `experiments/derived/onset-staging/results-surge-learn.json` (`primary_train_2022_2023_test_2024`) for:
  - selected family `Q3_random_forest` (`max_features=0.33`, 500 trees, Poisson criterion, `min_samples_leaf=20`),
  - `Q3_random_forest` on 2024 (`n = 201` onsets, `54` events): observed `150.0`, predicted `140.328069...`, O/P `1.068924...` (95% CI `[0.7424, 1.5038]`), mean Poisson deviance `1.506558...`, ROC AUC `0.760662...`, deviance reduction vs `P0_customers_out` `0.576622...` (95% CI `[0.1866, 1.0640]`),
  - outage-size-only baseline `P0_customers_out` (`k_out = sum(obs6_tr) / sum(out0_tr)`) and constant-factor baseline `P2_L_x_surge` (`k_L = sum(obs6_tr) / sum(L6_tr)`).

## Step 2: External validation sets and feature/leakage audit
Evaluate the **exact same 2022–2023 fitted models** (`Q3_random_forest`, `P0_customers_out`, and `P2_L_x_surge` as reference — zero refitting or re-tuning) on every unseen year available locally:
1. **2019 (C1)**: `62` outage onsets (`26` events) from `experiments/derived/confirm-v2/C1/windows.csv`, outcomes via `confirm_v2.c1_y`, baseline `L` via `confirm_v2.c1_mu`. All 9 `SURGE` features and `L6` are present with zero missing values. Strictly out-of-sample for both the 2022–2023 RF surge model and baseline `L` (trained on non-outage hours of 2020–2023).
2. **2020–2021 (B1)**: `299` outage onsets (`90` events; `2020`: `195`, `2021`: `104`) from `experiments/scratch/confirm/B1/block/windows3.parquet` via `strengthen.select3`, outcomes via `strengthen.outcome353`, baseline `L` via `strengthen.preds(("muL",))` (matching `onset_surge_learn.py`, avoiding `muT` masking in `pool_353_primary.npz`). All 9 `SURGE` features and `L6` are present with zero missing values. Out-of-sample for the 2022–2023 RF surge model and all outage windows; note transparently that `L` used non-outage hours of 2020–2023. Report B1 combined (`2020–2021`) plus `2020` and `2021` individually.
3. **2025 (B2, A1.1 completeness rule `block_rule`)**: `72` outage onsets (`39` events) from `experiments/scratch/confirm/B2/block_rule/windows3.parquet` via `strengthen.select3`, outcomes via `strengthen.outcome353`, baseline `L` via `strengthen.preds(("muL",))`. Strictly out-of-sample for both the RF surge model and baseline `L`. Note transparently that `5/72` onsets (all with `obs6 = 0`) belong to counties outside `L`'s 602-county training set (`muL` is NaN, handled identically to the `4/201` such onsets in 2024: `L6 = 0.0`, `log_L6 = log(1e-4)`, `Lt = 1e-6`). Also report sensitivities: (a) `2025_B2_rule_finite_L6` excluding the 5 missing-`muL` onsets (`n = 67`), and (b) `2025_B2_all` without the A1.1 completeness rule (`n = 97`, `47` events).
4. **2024 (DEV test)**: `201` onsets (`54` events), baseline verification.
5. **Pooled summaries**:
   - **Pooled unseen (`2019 + 2020–2021 + 2025_rule`)**: `433` onsets (`155` events), with block-prefixed `event_id` to prevent cross-block ID collisions.
   - **Pooled all out-of-sample (`2019 + 2020–2021 + 2024 + 2025_rule`)**: `634` onsets (`209` events).

## Step 3: Stratified performance under different outage conditions
Use **frozen 2022–2023 training cutpoints** (no test-set peeking):
- **Outage size at onset (`out0`)**:
  - Below/at vs above training median (`20,670.0` customers out), reported per year, pooled unseen, and pooled all-OOS.
  - Training terciles (`[13,792.75, 27,353.75]`), reported on pooled unseen, pooled all-OOS, and per year.
- **Peak outage size (`peak_out`, local hours 0..+72)**:
  - Below/at vs above training median (`29,167.75` customers out), reported per year, pooled unseen, and pooled all-OOS.
  - Training terciles (`[20,670.0, 41,409.5]`), reported on pooled unseen, pooled all-OOS, and per year.
- **County baseline size (`L6`)**:
  - Exact frozen training `L6` tertiles from `results-surge-learn.json` (`T1 ≤ 0.020479`, `T2 ∈ (0.020479, 0.062114]`, `T3 > 0.062114`), reported per year, pooled unseen, and pooled all-OOS.
  - Below/at vs above training median `L6` (`0.033825`).

## Step 4: Metrics and uncertainty
For every dataset and stratum, compute point estimates and **2,000-resample event-bootstrap 95% percentile CIs** (`strengthen.boot_weights`, deterministic seeds) for:
- Observed rescues (`obs6` total), predicted rescues (`pred` total), calibration ratio `O/P`,
- Mean Poisson deviance,
- Paired deviance reduction `deviance(P0_customers_out) - deviance(Q3_random_forest)` (and vs `P2_L_x_surge`),
- ROC AUC for any rescue (`obs6 >= 1`) and top-10%/20%/30% rescue capture shares.

## Step 5: Outputs and constraints
Write ONLY inside `paper-icccit/revision/forecast-ext/`:
- `PLAN.md` (this file, written before execution),
- `validate.py` (self-contained reproducible script),
- `results_by_year.csv`, `results_stratified.csv`, `results_full.json`, `inputs.json` (hashes and environment),
- `README.md` (concise summary of findings, limitations, and exact tables).
No existing files outside `paper-icccit/revision/forecast-ext/` will be modified.

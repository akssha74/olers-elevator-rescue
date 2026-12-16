# Post hoc CAD label-specificity and multi-year pooled onset-window checks: before running

All confirmatory results are frozen and known. This directory (`paper-icccit/revision/cad-and-pooled/`) executes two strictly post hoc checks using only local frozen files, without modifying any existing file, to address Reviewer 1 #4 (small 2019 sample: 26 events) and #5 (CAD counts elevator calls rather than confirmed entrapments).

## Check 1: CAD label-specificity and NYC occupied vs. unoccupied breakdown (Reviewer 1 #5)

- **Inputs**: `experiments/derived/confirm-v2/C2/crosswalk.json`, `confirm-hourly.csv`, `confirm-expected.csv`, `onsets.csv`, `controls.csv`, `results.json`, `onsets-meta.json`, and frozen `experiments/raw/cad/*/elev_rows_20260930.csv.gz`, reusing frozen `v2_c2_analysis`, `v2_c2_calls`, and `v2_c2_baseline`.
- **Baseline verification**: Verify exact reproduction of frozen C2 primary estimates (`A_CAD = 15.9078`, 95% percentile CI `[8.3309, 25.5637]`, `SR_CAD = 4.9596 [2.6420, 9.6573]`, 42 outage onsets, 71 controls, seed `20290429`, 2,000 stratified-bootstrap resamples) and frozen NYC unoccupied secondary (`A_CAD = 16.9059 [11.1427, 23.6379]`, `SR_CAD = 10.0460 [2.5561, 69.6317]`) before running any subset.
- **Agency classification from `crosswalk.json`**:
  - *Explicit entrapment / occupied-car / rescue (5 agencies)*:
    - `seattle`: primary label `Rescue Elevator`.
    - `sf`: primary label `Elevator / Escalator Rescue`.
    - `ramsey`: primary label `ELV - Elevator Rescue` (`agency_type == 'Medical/Fire'`).
    - `nyc`: primary labels `Elevator Emergency - Occupied` + `Elevator Emergency - Undefined` (explicitly excluding `Elevator Emergency - Unoccupied`).
    - `cincinnati`: legacy `STUCK`/`=STUCK` and IAED Fire Protocol-56 (Elevator/Escalator Rescue) `STUCK*`/`TRAP*`/`INVEST*` determinants (`56A1`, `56A2`, `56B1`, `56B3`, `56D1`, `56D2`, `56O2`).
  - *General elevator malfunction / response (2 agencies)*:
    - `montgomery`: `ELEVATOR MALFUNCTION*` (+ `ESCALATOR ENTRAPMENT`; `ELEVATOR ALARM*` excluded to secondary, but `ELEVATOR MALFUNCTION` does not distinguish entrapment/occupancy).
    - `everett`: `ELEV` (`ELEVATOR RESPONSE`; general elevator response, 0 outage onsets in C2-confirm).
- **Recomputed estimates** (same `v2_c2_analysis.stats`, 2,000 stratified-bootstrap resamples, seed `20290429`):
  1. `baseline_all_7`: all agencies (verification).
  2. `explicit_5_agencies`: restricted to the 5 explicit entrapment/occupied-car/rescue agencies (`cincinnati`, `nyc`, `ramsey`, `seattle`, `sf`) — dropping `montgomery` and `everett` from both outage onsets and controls.
  3. `strict_rescue_3_agencies`: restricted to the 3 agencies whose sole primary label literally specifies elevator rescue (`ramsey`, `seattle`, `sf`).
  4. `strict_rescue_plus_nyc_occupied`: the 3 rescue-only agencies plus `nyc` restricted strictly to `Elevator Emergency - Occupied` (recomputing NYC `Occupied`-only `E` via frozen `v2_c2_baseline.Source` level × shape and `O` via frozen `raw/cad/nyc/elev_rows_20260930.csv.gz`).
  5. **NYC breakdown**: summarize `Elevator Emergency - Occupied` only, `Occupied + Undefined` (C2 primary), `Undefined` only, and `Unoccupied` (C2 secondary) — both `A_CAD`/`SR_CAD` with 95% CIs and exact call counts in the 3 NYC outage onset windows and 19 control windows.
  6. Audit exact label counts inside C2-confirm outage onset windows for `cincinnati` and `montgomery` to document what labels actually fired during outage onsets.

## Check 2: Consistent 4-hour onset window across all local NFIRS blocks and pooled 2019–2025 (Reviewer 1 #4)

- **Inputs**:
  - `2019 (C1)`: `experiments/derived/confirm-v2/C1/windows.csv`, `predictions-2019-index.json`, `experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet`, `experiments/raw/nfirs/nfirs_353_2019.jsonl.gz` (via `confirm_v2.c1_windows`, `c1_mu`, `c1_y`, `v2_measures.window_matrices`).
  - `2020-2021 (B1)`: `experiments/scratch/confirm/B1/block/pool_353_primary.{parquet,npz}`.
  - `2022-2024 (Dev)`: `experiments/scratch/confirm/dryrun/pool_353_primary.{parquet,npz}`.
  - `2025 (B2)`: `experiments/scratch/confirm/B2/block_rule/pool_353_primary.{parquet,npz}` (primary A1.1 completeness rule); also report `B2_norule` (`experiments/scratch/confirm/B2/block/pool_353_primary.{parquet,npz}`) as a sensitivity row.
- **Baseline verification**: Verify exact reproduction of frozen C1 primary (`SR = 13.2048 [8.3557, 17.3663]`, `A = 2.6920 [0.9733, 5.8715]`, 26 events, seed `20279929`) and frozen Dev headline (`SR = 12.4897 [8.7587, 18.4611]`, `A = 1.4312 [1.0112, 2.0864]`, 147 events, seed `20270529`) before computing B1, B2, and pooled estimates.
- **Estimand**: Identical to C1 (`v2_measures.sr_and_abs` with hours `k = -2, -1, 0, +1`, frozen counterfactual `L`, per-window 4-hour expected floor `F = 0.01`, 2,000 event-bootstrap resamples, percentile and BCa 95% CIs).
- **Pooling**: Stack `(ws, X, Sx)` with block-prefixed `event_id` across all four disjoint blocks:
  - `pooled_2019_2025` (C1 + B1 + Dev + B2_rule).
  - `pooled_oos_excl_dev` (C1 + B1 + B2_rule, strictly out-of-sample relative to `L` training/Dev).
  - `pooled_2019_2025_b2norule` (C1 + B1 + Dev + B2_norule, completeness-rule sensitivity).

## Constraints

- Write only inside `paper-icccit/revision/cad-and-pooled/`.
- No edits to existing files, frozen data, or manuscript.
- Save runnable script (`run.py`), CSV/JSON outputs, input manifest (`inputs.json`), and concise `README.md`.

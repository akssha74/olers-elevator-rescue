# Post hoc EAGLE-I missingness sensitivity (Test 1 B1/B2/Pooled and C2): before running

The published and frozen confirmatory results are known. Reconstruct county hourly exposures from the raw quarter-hour EAGLE-I CSVs (2020–2022 for B1, 2025 for B2, 2015–2025 for C2) and verify exact reproduction of baseline exposures and frozen estimates before evaluating any variant:

1. **Test 1 — B1 (2020–2021), B2 (2025 with A1.1 completeness rule), and Pooled (B1 + B2)**:
   - Reuse frozen `experiments/scratch/confirm/B1/block/pool_353_primary.{parquet,npz}`, `experiments/scratch/confirm/B2/block_rule/pool_353_primary.{parquet,npz}`, and frozen estimators (`strengthen.did_fit`, `confirm.rate_stats`).
   - Verify reconstructed baseline `out0`, `peak_out` (local 0…+72), and `peakfrac` (local −24…+72) against frozen window tables, and verify baseline primary `event_rho` (instrument `L`, three-day excess per 100,000 peak customers out, hours −6…+72) point estimates and 95% intervals (percentile, BCa, and A2.2-shifted rule interval) against `experiments/derived/confirm/{B1,B2}/block-summary.json` and `pooled.json`.
   - Keep onsets, forecasts (`L`), outcomes, completeness rule, DQ rule, and candidate window set fixed.
   - Variants:
     - `county_carry4`: carry last reported county count forward up to 4 absent 15-minute slots (resetting to zero on explicit nulls, counting elapsed slots including national gaps, retaining baseline national denominator and empty-hour carry); reapply `<1%` control peak-fraction rule over local −24…+72 and recompute outage `peak_out` over local 0…+72.
     - `reported_mean`: average only numeric county reports within partially reported county-hours (zero for empty county-hours when national snapshots exist, retaining empty-hour carry); reapply `<1%` control rule and recompute outage `peak_out`.
     - `no_national_gap`: exclude controls touching any missing national 15-minute snapshot in local −24…+72 (holding outage dose at baseline); also report a common-support `_paired` restriction to events retaining ≥1 control whenever any event loses all controls.
   - Use original event-bootstrap seeds (`SEED + 300` for B1 and B2; `SEED + 900` for Pooled; 2,000 resamples).

2. **Dispatch C2 (CAD onsets and controls)**:
   - Reuse frozen `experiments/derived/confirm-v2/C2/{confirm-hourly.csv,onsets.csv,controls.csv}` and `v2_c2_analysis.stats`.
   - Verify reconstructed baseline `peak` (UTC `[onset_utc, end_utc]`), `max_out_pre_m24_m3` (UTC −24…−3), and `max_out_m24_p24` (UTC −24…+24) against frozen tables, and verify baseline `A_CAD_per_100k` and `SR_CAD` point estimates and 95% percentile intervals (seed `20290429`, 2,000 resamples) against `experiments/derived/confirm-v2/C2/results.json`.
   - Keep onsets, CAD outcomes, baseline expectations, dose shares, and candidate set fixed.
   - Variants (C2 equivalents of the same three mechanisms):
     - `county_carry4`: reapply control rule (`<1,000` over UTC −24…+24) and recompute outage `peak` over `[onset_utc, end_utc]` (`D = peak × dose_share`); also check whether any outage onset fails the clean pre-period rule (`<1,000` over UTC −24…−3) and report the full-recheck variant if any onset is affected.
     - `reported_mean`: same control-rule recheck, outage `peak`/`D` recomputation, and clean pre-period check.
     - `no_national_gap`: exclude controls touching any missing national 15-minute snapshot in UTC −24…+24 (check estimability per source).
   - Note: C2 baseline already excluded windows with raw EAGLE-I null records in `[onset − 24 h, onset + 25 h)`.

3. **Constraints**:
   - No edits to frozen files or manuscript. Write only inside `paper-icccit/revision/missing-other-blocks/`.
   - If any required raw input is missing or a variant is non-estimable, record it explicitly as not feasible rather than fabricating.
   - These are post hoc missingness and denominator sensitivity checks, not new confirmatory tests or event rediscovery.

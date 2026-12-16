# Missing EAGLE-I data: post hoc replay for Test 1 (B1, B2, Pooled) and Dispatch C2

From `studies/disaster-outage-elevator-rescue`, run `../../.venv/bin/python -B paper-icccit/revision/missing-other-blocks/replay.py` (no `-O`). All required local inputs (2015–2025 raw EAGLE-I CSVs, frozen `pool_353_primary` parquet/npz, frozen C2 tables) were present; nothing was infeasible. `PLAN.md` preceded execution. `inputs.json` records package versions and SHA-256 hashes. No frozen files or manuscript files were modified.

## Baseline verification
- **Exposures**: Reconstructed baseline `out0`, `peak_out` (0…+72), and `peakfrac` (−24…+72) matched frozen `pool_353_primary.parquet` to `0.00e+00` max difference in both B1 (2020–2021) and B2 (2025 with A1.1 completeness rule). Reconstructed C2 `peak` (`[onset_utc, end_utc]`), outage pre-period (`−24…−3`), and control max (`−24…+24`) matched frozen `onsets.csv` and `controls.csv` to `0.00e+00`.
- **Estimates and intervals**: All baseline primary estimates and 95% CIs (percentile, BCa, and A2.2-shifted rule intervals) matched `B1/block-summary.json`, `B2/block-summary.json` (`with_completeness_rule`), `pooled.json`, and `C2/results.json` to relative tolerance `1e-12`.

## Findings
- **Test 1 — B1 (2020–2021; 90 events, 299 outages, 819 controls)**: Baseline unshifted `event_rho` L = `3.018` (percentile `[1.614, 4.196]`, shifted BCa rule interval `[1.744, 4.365]`).
  - `county_carry4` (−4 controls): `3.018` (pct `[1.614, 4.196]`, rule `[1.744, 4.365]`).
  - `reported_mean` (−13 controls): `3.013` (pct `[1.606, 4.195]`, rule `[1.739, 4.359]`).
  - `no_national_gap` (−149 controls; 67 control events): `2.965` (pct `[1.523, 4.176]`, rule `[1.680, 4.354]`); common-support `no_national_gap_paired` (67 events): `2.399` (pct `[1.205, 3.329]`, rule `[1.275, 3.538]`).
- **Test 1 — B2 (2025 with A1.1 completeness rule; 39 events, 72 outages, 306 controls)**: Baseline `event_rho` L = `−3.784` (rule percentile `[−19.692, 3.161]`; `eb_rho` `1.650 [0.490, 4.497]`).
  - `county_carry4` (−2 controls): `−3.784` (`[−19.692, 3.161]`).
  - `reported_mean` (−8 controls): `−3.678` (`[−19.197, 3.404]`).
  - `no_national_gap` (−6 controls; 34 control events): `−3.794` (`[−19.737, 3.136]`); `no_national_gap_paired` (34 events): `−4.091` (`[−22.091, 3.146]`).
- **Test 1 — Pooled (B1 + B2; 129 events, 371 outages, 1,125 controls)**: Baseline unshifted `1.543` (pct `[−1.944, 3.551]`, shifted BCa rule `[−3.288, 3.147]`).
  - `county_carry4` (−6 controls): `1.543` (rule `[−3.288, 3.147]`).
  - `reported_mean` (−21 controls): `1.561` (rule `[−3.205, 3.168]`).
  - `no_national_gap` (−155 controls): `1.497` (rule `[−3.357, 3.122]`); `no_national_gap_paired` (101 events): `0.465` (rule `[−8.263, 2.302]`).
- **Dispatch C2 (42 outage onsets, 71 controls)**: Baseline `A_CAD` = `15.908` (pct `[8.331, 25.564]`), `SR_CAD` = `4.960` (`[2.642, 9.657]`).
  - `county_carry4` (0 controls dropped): `A_CAD` = `15.772` (`[8.286, 25.265]`), `SR_CAD` = `4.960` (`[2.642, 9.657]`); full recheck (−1 outage onset failing clean pre-period `<1,000`): `A_CAD` = `15.765` (`[8.137, 25.509]`), `SR_CAD` = `5.020` (`[2.645, 9.829]`).
  - `reported_mean` (0 controls dropped): `A_CAD` = `15.637` (`[8.240, 25.104]`), `SR_CAD` = `4.960` (`[2.642, 9.657]`); full recheck (−1 outage onset): `A_CAD` = `15.628` (`[8.061, 25.286]`), `SR_CAD` = `5.020` (`[2.645, 9.829]`).
  - `no_national_gap` (−5 controls): `A_CAD` = `15.523` (`[7.766, 24.774]`), `SR_CAD` = `4.526` (`[2.401, 9.332]`).

No conclusion changes under any variant (B1 remains positive with lower bound > 0; B2 and Pooled remain negative/straddling zero with NOT CONFIRMED; C2 remains positive with lower bound > 0). No new confirmatory decisions.

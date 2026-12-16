# Test 1 Selection Sensitivity Plan (Post Hoc)

## Goal
Extend the 2019 C1 selection sensitivity (`paper-icccit/revision/selection/`) to the confirmatory Test 1 NFIRS blocks—**B1 (2020–2021)**, **B2 (2025)**, and **Pooled (B1 + B2)**—for the primary estimand: three-day excess elevator rescues (local hours \(-6\) to \(+72\)) per 100,000 peak customers out, using unshifted `event_rho` with instrument `L` (and recording `eb_rho` `L` as a secondary diagnostic). This answers Reviewer 2 #3 across all NFIRS blocks.

## Baseline Verification Gate
Before interpreting any variant, rebuild B1 and B2 episodes, linked events, windows, exposures, DQ filter, and (for B2) the Amendment A1.1 completeness rule from local hourly EAGLE-I and panel/prediction arrays, and assert exact reproduction (`rtol=1e-12`) of frozen Test 1 unshifted estimates:
- **B1 (2020–2021)**: `3.0181038526743333` (90 events)
- **B2 (2025, with A1.1 completeness rule)**: `-3.7839271850603886` (39 events); also verify B2 without rule (`-2.3831126271313985`, 47 events)
- **Pooled (B1 + B2, with B2 A1.1 rule)**: `1.543230065242906` (129 events)

## One-at-a-Time Selection Variants
Around the preregistered baseline (`absolute=5000`, `fraction=0.10`, `duration=4h`, `peak=20000`, `link=250 km` / `24 h`, `radius=250 km`), test all 12 one-at-a-time perturbations (matching `paper-icccit/revision/selection/run.py`, including the 8 key variants):
- County absolute floor: `2,500` and `10,000`
- County fractional floor: `5%` and `15%`
- Episode persistence: `2 h` and `6 h`
- Control radius: `150 km` and `350 km`
- Event peak threshold: `15,000` and `30,000`
- Spatial linkage radius: `150 km` and `350 km`

Hold fixed: county eligibility, DQ rule (`mcc/occ >= 0.5`), control exposure screen (`peakfrac < 0.01` over \(-24\dots+72\)), frozen panel outcomes, and frozen `T`/`G`/`L` prediction arrays (requiring all three finite for the common-row mask, matching `strengthen.window_values`).

## Local Data Feasibility Check (B2 A1.1 Completeness)
- **B1**: All 632 panel counties and frozen predictions (2019–2024) and EAGLE-I hourly files (2019–2022) are local; no A1.1 completeness rule applies. All 12 variants are 100% locally feasible.
- **B2**: All 539 eligible 2025 counties have local panel/prediction arrays (`B2/panel.parquet`, `B2/predictions.parquet`) and EAGLE-I hourly files (2024–2025). However, local Amendment A1.1 completeness files (daily NFIRS counts excluding `INC_TYPE` 321 and 353) were pulled only for the 329 counties appearing in baseline B2 windows. For any B2 variant that introduces counties lacking local A1.1 completeness files (or needing 2023 files for early-January onsets without a local 2023 file), we will NOT let missing files silently pass `0 >= 0.7 * 0`. Instead we will:
  1. Explicitly count unverifiable outage and placebo windows lacking local A1.1 files.
  2. Evaluate `B2_rule` and `pooled_rule` restricting A1.1-ruled B2 windows to locally verifiable counties (exact whenever missing count is 0; flagged when > 0).
  3. Also evaluate `B2_norule` and `pooled_norule` across the full 539-county B2 panel (100% locally feasible for all 12 variants).

## Outputs (Strictly Inside `paper-icccit/revision/selection-test1/`)
- `PLAN.md` (this file, written before execution)
- `run.py` (self-contained post hoc script; no edits to any existing study files)
- `results.csv` (all blocks × 13 specifications, counts, unshifted `event_rho` L, 95% percentile CIs, `eb_rho` L, deltas from baseline, and B2 completeness coverage flags)
- `README.md` (concise summary of verification, results, and feasibility notes)

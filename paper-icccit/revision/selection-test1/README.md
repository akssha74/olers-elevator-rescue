# Test 1 Post Hoc Selection Sensitivity (B1 2020–2021, B2 2025, Pooled B1+B2)

Post hoc extension of `paper-icccit/revision/selection/` (2019 C1) to the confirmatory Test 1 NFIRS blocks, answering Reviewer 2 #3 across all NFIRS blocks. Descriptive sensitivity only; no model refit or changes to confirmatory results.

## Command
Run from study root (`studies/disaster-outage-elevator-rescue`):
```bash
../../.venv/bin/python -B paper-icccit/revision/selection-test1/run.py
```

## Baseline Verification (`rtol = 1e-12`)
Rebuilding episodes, linked events, windows, exposures, DQ filter, and (for B2) the Amendment A1.1 completeness rule from local EAGLE-I hourly and frozen panel/prediction arrays reproduced frozen Test 1 unshifted primary (`event_rho`, instrument `L`, local hours \(-6\) to \(+72\), per 100,000 peak customers out) point estimates and 95% event-bootstrap percentile CIs to `1e-12`:
- **B1 (2020–2021)**: `3.018104` (rounded `3.02`; 95% pct CI `[1.61, 4.20]`; `E = 90`)
- **B2 (2025, with A1.1 rule)**: `-3.783927` (rounded `-3.78`; 95% pct CI `[-19.69, 3.16]`; `E = 39`)
- **B2 (2025, without A1.1 rule)**: `-2.383113` (rounded `-2.38`; 95% pct CI `[-14.83, 3.37]`; `E = 47`)
- **Pooled (B1+B2, with B2 A1.1 rule)**: `1.543230` (rounded `1.54`; 95% pct CI `[-1.94, 3.55]`; `E = 129`)
- **Pooled (B1+B2, without B2 A1.1 rule)**: `1.623724` (rounded `1.62`; 95% pct CI `[-1.59, 3.48]`; `E = 137`)

## Summary of 12 One-at-a-Time Variants (Including All 8 Key Variants)
Variants perturb one factor at a time around baseline (`absolute=5000`, `fraction=0.10`, `duration=4h`, `radius=250 km`, `peak=20000`, `link=250 km`):
- **B1 (`event_rho` L)**: `2.85` to `3.24` (8 key variants: `2.85` to `3.24`; `eb_rho` L: `2.76` to `2.96`). All 12 variants are 100% locally feasible across all 632 panel counties and remain narrowly clustered around `3.02`.
- **B2 with A1.1 rule (`event_rho` L)**: `-4.69` to `+2.70` (8 key variants: `-4.69` to `+2.70`; `eb_rho` L: `+1.05` to `+3.07`). Changing control radius to `150 km` (`missO=0, missP=0`) or `350 km` flips B2 `event_rho` from `-3.78` to `+1.41` and `+1.52`, confirming that the negative B2 `event_rho` baseline is driven by unshrunk event-specific placebo ratios rather than a negative raw signal.
- **B2 without A1.1 rule (`event_rho` L, full 539-county panel)**: `-2.60` to `+2.36` (8 key variants: `-2.59` to `+2.36`; `eb_rho` L: `+1.44` to `+2.32`).
- **Pooled with B2 A1.1 rule (`event_rho` L)**: `1.27` to `3.13` (8 key variants: `1.27` to `3.13`; `eb_rho` L: `2.55` to `2.97`).
- **Pooled without B2 A1.1 rule (`event_rho` L)**: `1.48` to `2.96` (8 key variants: `1.48` to `2.96`; `eb_rho` L: `2.42` to `2.75`).

## Local Feasibility Note (B2 A1.1 Completeness Archive)
All 632 B1 panel counties and all 539 B2 eligible counties have complete local hourly EAGLE-I, NFIRS outcome, and frozen `T`/`G`/`L` prediction arrays (`B1`, `B2_norule`, and `pooled_norule` are 100% locally feasible for all 12 variants). Local Amendment A1.1 completeness files (daily NFIRS counts excluding `INC_TYPE` 321 and 353) were pulled only for the 329 counties appearing in baseline B2 windows. In `results.csv`, `B2_rule` and `pooled_rule` strictly require local A1.1 files (`has_comp`) rather than letting missing files silently pass `0 >= 0.7 * 0`, and report `b2_missing_comp_outage`, `b2_missing_comp_placebo`, and `b2_missing_comp_counties`:
- **Zero missing A1.1 files** (100% exact): `baseline`, `radius_150`, `peak_30000`.
- **Missing placebo A1.1 files only** (`missO = 0`): `absolute_10000` (20 P), `fraction_0.15` (7 P), `duration_6` (9 P), `radius_350` (147 P), `link_150` (10 P), `link_350` (5 P).
- **Missing both outage and placebo A1.1 files**: `absolute_2500` (12 O, 23 P), `fraction_0.05` (33 O, 70 P), `duration_2` (18 O, 38 P), `peak_15000` (8 O, 41 P).
In every case, `B2_norule` and `pooled_norule` corroborate the same pattern with zero missing counties.

## Files
- `PLAN.md` — preregistered post hoc plan written before execution
- `run.py` — reproducible runner
- `results.csv` — 65 rows (5 block specifications × 13 scenarios)
- `README.md` — this summary

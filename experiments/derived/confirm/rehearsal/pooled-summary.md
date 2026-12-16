# Confirmatory results (REHEARSAL on SYNTHETIC outcomes (code-path test of the sealed steps). Not data; no sealed outcome read.)

Verdict: **NOT CONFIRMED**. Pooled primary (event_rho, L, per 100,000 customers out, k = -6..+72): -0.51 [-1.46, -0.03] shifted by 0.183 (unshifted -0.32 [-1.28, 0.16]).

| block | events | primary per 100k [95% CI the rule reads] | shift (A2.2) | unshifted [95% CI] | interval | calibration arm | P (two-sided) | lower > 0 | pre-trend joint p | R4 | level-shift adj. | observed - expected | eb_rho |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B1 | 90 | -0.37 [-0.76, 0.00] | 0.189 | -0.18 [-0.57, 0.19] | bca | main | 0.0516 | False | 0.003 | False | -0.22 [-1.02, 0.50] | -0.11 [-0.28, 0.03] | -0.06 [-0.22, 0.09] |
| B2 | 44 | -0.76 [-4.10, 1.01] | 0.000 | -0.76 [-4.10, 1.01] | percentile | sensitivity_validation_hours | 0.5227 | False | 0.000 | False | -0.79 [-4.57, 1.30] | 2.21 [1.08, 4.59] | 0.67 [-0.38, 1.89] |

Pooled primary: -0.51 [-1.46, -0.03] shifted by 0.183 (unshifted -0.32 [-1.28, 0.16]) (bca); P = 0.0364 (unshifted 0.2003); observed - expected 0.44 [0.17, 0.93]; eb_rho 0.15 [-0.14, 0.59]. B2 uninformative (A1.1): False.

R1 False, R2 False, R3 (pooled lower >= 1.0) False, R4 {'B1': False, 'B2': False}.

Instrument invariance (pooled per 100k): T 0.04, G -0.38, L -0.32; % vs L T -111.2, G +17.6; instrument-sensitive True.
Estimator sensitivity (L, per 100k): event_rho -0.32 [-1.02, 0.26]; eb_rho 0.15 [-0.14, 0.59]; pooled_rho 0.31 [0.02, 0.77]; no_dq_rule event_rho -0.30 [-0.96, 0.25], eb_rho 0.15 [-0.17, 0.56]; placebo_radius_150km event_rho 0.01 [-0.59, 0.49], eb_rho 0.31 [0.01, 0.75].
Density gradient T3 - T1 (event_rho, L, pooled): -1.32 [-3.01, -0.24]; claim True.
EMS 321 (Gm, eb_rho, pooled): 0.66 [-1.34, 3.22]; pre-trend p 0.354; claim False (Gm not calibrated in A1.8; not shifted, disclosed).
No active warning: 26 events (minimum 10); estimate -0.77 [-4.02, 1.39] shifted by 0.183 (unshifted -0.58 [-3.84, 1.57]); claim False; red-flag ignored (A1.9): 29 events, estimate -0.56 [-3.88, 1.38] shifted by 0.183 (unshifted -0.38 [-3.69, 1.56]).
Two-clock (A1.6): 353 share in k -6..23 0.44 [-2.93, 3.29]; 321 share in k 24..72 0.21 [-7.36, 6.76]; claim False.
Fixed sequence (A1.5): S1_density_gradient criterion True claim True; S2_no_active_warning criterion False claim False; S3_ems_321 criterion False claim False; S4_two_clock criterion False claim False.
Hazard-matched placebo (A1.4, pooled, event_rho L): -0.16 [-0.94, 0.42].
B2 without the completeness rule (reported): B2 -13.97 [-55.92, 0.61]; pooled -3.94 [-20.66, -0.32] shifted by 0.187 (unshifted -3.75 [-20.47, -0.13]); verdict if not applied NOT CONFIRMED.
B1: rescue-unit-hours per 100k (L) -0.48 [-1.46, 0.42]; LOEO -0.26--0.09; median event rate -0.20 [-0.44, 0.00].
B2: rescue-unit-hours per 100k (L) -0.50 [-4.35, 2.37]; LOEO -1.12-0.19; median event rate 0.75 [-0.33, 3.41].
staging_rule_B2: {'O_over_E_ci_contains_1': False, 'share_difference_ci_above_0': False, 'rule_succeeds': False}.
staging_comparators_B2: {'paired_captured_difference_frozen_minus_comparator': {'a_customers_out_threshold': {'est': 1.0, 'ci95': [0.0, 3.0]}, 'b_baseline_only': {'est': -2.0, 'ci95': [-5.0, 0.0]}, 'c_stage_always': {'est': -9.0, 'ci95': [-16.0, -3.0]}}, 'frozen_rule_adds_value_beyond_outage_size': False, 'operational_rule_reported': 'customers-out threshold (comparator a)'}.

# Confirmatory results (CONFIRMATORY pooled B1 + B2)

Verdict: **NOT CONFIRMED**. Pooled primary (event_rho, L, per 100,000 customers out, k = -6..+72): 1.36 [-3.29, 3.15] shifted by 0.184 (unshifted 1.54 [-3.10, 3.33]).

| block | events | primary per 100k [95% CI the rule reads] | shift (A2.2) | unshifted [95% CI] | interval | calibration arm | P (two-sided) | lower > 0 | pre-trend joint p | R4 | level-shift adj. | observed - expected | eb_rho |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B1 | 90 | 2.83 [1.74, 4.36] | 0.189 | 3.02 [1.93, 4.55] | bca | main | 0.0000 | True | 0.000 | False | 1.59 [0.41, 2.39] | 2.86 [1.51, 4.03] | 2.83 [1.47, 4.01] |
| B2 | 39 | -3.78 [-19.69, 3.16] | 0.000 | -3.78 [-19.69, 3.16] | percentile | sensitivity_validation_hours | 0.6967 | False | 0.000 | False | -4.76 [-20.96, 1.79] | 1.87 [0.60, 4.98] | 1.65 [0.49, 4.50] |

Pooled primary: 1.36 [-3.29, 3.15] shifted by 0.184 (unshifted 1.54 [-3.10, 3.33]) (bca); P = 0.4890 (unshifted 0.4381); observed - expected 2.64 [1.50, 3.75]; eb_rho 2.60 [1.44, 3.71]. B2 uninformative (A1.1): False.

R1 True, R2 False, R3 (pooled lower >= 1.0) False, R4 {'B1': False, 'B2': False}.

Instrument invariance (pooled per 100k): T 2.80, G 1.57, L 1.54; % vs L T +81.7, G +1.4; instrument-sensitive True.
Estimator sensitivity (L, per 100k): event_rho 1.54 [-1.94, 3.55]; eb_rho 2.60 [1.44, 3.71]; pooled_rho 2.58 [1.42, 3.69]; no_dq_rule event_rho 1.56 [-1.80, 3.53], eb_rho 2.56 [1.40, 3.62]; placebo_radius_150km event_rho 2.55 [1.33, 3.65], eb_rho 2.61 [1.38, 3.70].
Density gradient T3 - T1 (event_rho, L, pooled): 0.80 [-7.76, 4.21]; claim False.
EMS 321 (Gm, eb_rho, pooled): 25.71 [10.05, 38.84]; pre-trend p 0.174; claim False (Gm not calibrated in A1.8; not shifted, disclosed).
No active warning: 25 events (minimum 10); estimate 0.74 [-0.25, 2.28] shifted by 0.184 (unshifted 0.93 [-0.06, 2.46]); claim False; red-flag ignored (A1.9): 28 events, estimate 0.69 [-0.22, 1.98] shifted by 0.184 (unshifted 0.88 [-0.03, 2.17]).
Two-clock (A1.6): 353 share in k -6..23 1.25 [-10.28, 8.95]; 321 share in k 24..72 0.58 [0.23, 0.71]; claim False.
Fixed sequence (A1.5): S1_density_gradient criterion False claim False; S2_no_active_warning criterion False claim False; S3_ems_321 criterion True claim False; S4_two_clock criterion False claim False.
Hazard-matched placebo (A1.4, pooled, event_rho L): 1.62 [-2.00, 3.56].
B2 without the completeness rule (reported): B2 -2.38 [-14.83, 3.37]; pooled 1.44 [-2.80, 3.03] shifted by 0.187 (unshifted 1.62 [-2.62, 3.22]); verdict if not applied NOT CONFIRMED.
B1: rescue-unit-hours per 100k (L) 3.10 [1.25, 4.66]; LOEO 2.29-3.13; median event rate 1.11 [0.04, 1.87].
B2: rescue-unit-hours per 100k (L) -14.01 [-65.65, 3.97]; LOEO -5.40-1.45; median event rate 1.58 [0.00, 2.71].
staging_rule_B2: {'O_over_E_ci_contains_1': True, 'share_difference_ci_above_0': True, 'rule_succeeds': True}.
staging_comparators_B2: {'paired_captured_difference_frozen_minus_comparator': {'a_customers_out_threshold': {'est': 0.0, 'ci95': [-3.0, 3.0]}, 'b_baseline_only': {'est': 2.0, 'ci95': [-2.0, 7.024999999999864]}, 'c_stage_always': {'est': -11.0, 'ci95': [-18.0, -5.0]}}, 'frozen_rule_adds_value_beyond_outage_size': False, 'operational_rule_reported': 'customers-out threshold (comparator a)'}.

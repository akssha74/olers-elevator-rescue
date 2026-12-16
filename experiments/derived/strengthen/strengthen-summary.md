# EXPLORATORY strengthening items 3-8 (development data only)

**EXPLORATORY (development). 2022-2024 pilot events only for outcomes; 2020-2021 outage windows and all 2025 NFIRS data sealed (exposure only in item 8). Informs the confirmatory preregistration; not confirmatory evidence.**

Plan: `research/strengthening-plan-v2.md` items 3-8 and 'v2.1 refinements'. Specification written before any outcome-bearing step: `derived/strengthen/notes-items3-8.json` (spec, deviations, operational notes). Code: `experiments/code/strengthen.py`, `strengthen_pull.py`. Intervals: 2,000 event-bootstrap resamples, percentile. Instruments T, G, L (353); Gm, Tm (311/321). Estimators of the hazard-only placebo adjustment: event_rho (prespecified), eb_rho (empirical-Bayes shrinkage; post hoc deviation), pooled_rho (not event-matched).
Generated 2026-09-29T23:49:43Z.

Primary instrument: item 2 (instruments_var.py, other agent) reports primary_instrument_v2 = **L** (L passes all v2 tests: True); tables below list G first (pilot rule at the time items 3-8 were specified) and always include T and L. Mean predictions are unchanged by the variance fix, so the L rows are the primary-instrument results.

## Data-quality rule (EAGLE-I customers < 50% of ACS occupied units)

21 of 632 panel counties fail (18 in North Carolina; list in windows3.json). Excluded: 56 of 564 pilot outage county windows (5 events lose all outage counties), 13 of 1661 placebo windows; 31 of 996 candidate county-years (13 counties).

## Item 3. Event-study DiD, total outage-attributable excess 353 (k = -6..+72 h)

147 events, 508 outage and 1320 placebo county windows; events without any placebo window 17; events using the pooled rho in 0-23 h (event_rho) {'T': 53, 'G': 19, 'L': 19}.

| estimator | instrument | total excess | per event | per 100k customers out (peak) | per 100k newly out | pre-trend sum -24..-7 | joint p | pre-trend pass | level-shift adj. per 100k |
|---|---|---|---|---|---|---|---|---|---|
| event_rho | G | 886 [619, 1196] | 6.02 [4.21, 8.14] | 2.96 [2.39, 3.72] | 1.96 [1.47, 2.80] | -18 [-106, 55] | 0.200 | True | 3.22 [2.05, 4.92] |
| event_rho | T | 778 [522, 1056] | 5.29 [3.55, 7.18] | 2.60 [1.97, 3.51] | 1.73 [1.23, 2.63] | 3 [-44, 47] | 0.388 | True | 2.55 [1.79, 3.50] |
| event_rho | L | 841 [586, 1145] | 5.72 [3.98, 7.79] | 2.81 [2.20, 3.60] | 1.87 [1.36, 2.71] | -34 [-133, 49] | 0.134 | True | 3.31 [2.02, 5.20] |
| eb_rho | G | 928 [665, 1219] | 6.31 [4.52, 8.29] | 3.10 [2.45, 4.05] | 2.06 [1.51, 3.04] | 34 [-4, 67] | 0.092 | True | 2.60 [1.94, 3.56] |
| eb_rho | T | 830 [595, 1100] | 5.65 [4.05, 7.48] | 2.77 [2.15, 3.69] | 1.84 [1.33, 2.75] | 17 [-24, 56] | 0.311 | True | 2.53 [1.83, 3.51] |
| eb_rho | L | 863 [607, 1151] | 5.87 [4.13, 7.83] | 2.88 [2.24, 3.85] | 1.91 [1.39, 2.87] | 21 [-12, 54] | 0.069 | True | 2.57 [1.90, 3.54] |
| pooled_rho | G | 959 [692, 1257] | 6.52 [4.71, 8.55] | 3.20 [2.48, 4.25] | 2.13 [1.55, 3.17] | 60 [16, 102] | 0.051 | False | 2.32 [1.61, 3.37] |
| pooled_rho | T | 851 [611, 1125] | 5.79 [4.15, 7.65] | 2.84 [2.21, 3.78] | 1.89 [1.37, 2.82] | 30 [-12, 70] | 0.298 | True | 2.41 [1.66, 3.44] |
| pooled_rho | L | 877 [621, 1168] | 5.97 [4.23, 7.94] | 2.93 [2.25, 3.93] | 1.95 [1.40, 2.92] | 40 [4, 77] | 0.054 | False | 2.34 [1.62, 3.39] |

Segments (G): event_rho: lead 293 [195, 419], h0_23 448 [283, 630], h24_47 134 [80, 195], h48_72 11 [-109, 103] (lead share 0.33); eb_rho: lead 274 [180, 394], h0_23 466 [324, 620], h24_47 113 [63, 171], h48_72 75 [29, 123] (lead share 0.30).
Hourly DiD profile (event_rho, G), k = -6..+6: -6: 11, -5: 9, -4: 17, -3: 27, -2: 68, -1: 160, 0: 137, 1: 74, 2: 37, 3: 27, 4: 18, 5: 24, 6: 10.

Leverage-robust variants (per 100k customers out):

| estimator | instrument | pooled | LOEO range | without 1154 (Beryl) | without top customers-out event | median event rate (all) | median event rate (N >= 10k) |
|---|---|---|---|---|---|---|---|
| event_rho | G | 2.96 [2.39, 3.72] | 2.86-3.10 | 3.10 [2.46, 3.82] | 1227: 3.07 [2.40, 3.82] | 2.25 [1.59, 3.16] | 2.32 [1.63, 3.26] |
| event_rho | T | 2.60 [1.97, 3.51] | 2.43-2.77 | 2.71 [1.99, 3.60] | 1227: 2.77 [2.02, 3.63] | 2.07 [1.44, 2.86] | 2.17 [1.49, 2.91] |
| event_rho | L | 2.81 [2.20, 3.60] | 2.70-2.96 | 2.93 [2.26, 3.70] | 1227: 2.96 [2.27, 3.73] | 2.07 [1.51, 3.22] | 2.10 [1.51, 3.26] |
| eb_rho | G | 3.10 [2.45, 4.05] | 2.91-3.25 | 3.25 [2.53, 4.21] | 1227: 3.25 [2.49, 4.20] | 2.30 [1.72, 3.19] | 2.39 [1.77, 3.23] |
| eb_rho | T | 2.77 [2.15, 3.69] | 2.60-2.94 | 2.90 [2.22, 3.81] | 1227: 2.94 [2.26, 3.80] | 2.36 [1.86, 3.15] | 2.44 [1.89, 3.16] |
| eb_rho | L | 2.88 [2.24, 3.85] | 2.68-3.06 | 3.02 [2.28, 3.97] | 1227: 3.06 [2.31, 3.99] | 2.18 [1.49, 2.85] | 2.23 [1.51, 2.86] |

Strata (G, per 100k customers out; n events):

- event_rho onset_band: 00-06 2.56 [1.52, 3.58] (n 36); 06-12 1.94 [1.24, 3.05] (n 44); 12-18 5.55 [3.97, 7.31] (n 56); 18-24 2.44 [1.65, 3.52] (n 76); diff_18_24_minus_00_06_G -0.12 [-1.42, 1.51]
- event_rho share20_tertile: T1_low 1.80 [1.14, 2.46] (n 75); T2_mid 2.42 [1.72, 3.25] (n 86); T3_high 3.51 [2.73, 4.78] (n 92); diff_T3_minus_T1_G 1.71 [1.01, 2.80]
- event_rho share20_top_decile: rest 2.24 [1.68, 2.95] (n 138); D10_dense 5.25 [3.68, 7.67] (n 34); diff_D10_minus_rest_G 3.01 [1.40, 5.35]
- eb_rho onset_band: 00-06 2.33 [1.39, 3.27] (n 36); 06-12 1.95 [1.30, 3.01] (n 44); 12-18 5.34 [4.04, 6.81] (n 56); 18-24 3.03 [1.92, 4.86] (n 76); diff_18_24_minus_00_06_G 0.70 [-0.86, 2.91]
- eb_rho share20_tertile: T1_low 1.80 [1.17, 2.42] (n 75); T2_mid 2.40 [1.71, 3.20] (n 86); T3_high 3.76 [2.83, 5.34] (n 92); diff_T3_minus_T1_G 1.96 [1.10, 3.39]
- eb_rho share20_top_decile: rest 2.28 [1.76, 2.94] (n 138); D10_dense 5.72 [3.81, 8.77] (n 34); diff_D10_minus_rest_G 3.43 [1.45, 6.32]

Sensitivities (G per 100k customers out; event_rho / eb_rho):

- no_dq_rule (152 events): 2.85 [2.29, 3.50] / 2.98 [2.35, 3.79]
- placebo_radius_150km (147 events): 2.90 [1.99, 3.94] / 2.86 [1.85, 3.91]
- pseudo_onset_event_start (147 events): 2.95 [2.21, 3.94] / 3.05 [2.37, 4.03]
- drop_overlapping_outage_windows (142 events): 2.98 [2.37, 3.78] / 3.14 [2.44, 4.16]
- hourly_rho (147 events): 2.99 [2.36, 3.73] / 3.15 [2.45, 4.14]
- residents_scaling (147 events): 3.53 [2.77, 4.50] / 4.13 [2.81, 5.96]
- drop_events_without_placebo (130 events): 2.90 [2.25, 3.68] / 3.07 [2.36, 4.10]

## Item 4. Dense-metro estimand (relaxed outage definition; share20 tiers). Descriptive secondary.

Relaxed episodes (>= max(2,000; 1%) for >= 2 h), 2022-2024: 21,315 (all counties) in 5,305 relaxed events (312 pilot-size). Outage windows 6,527 (466 dropped by the 96 h rule) in 2,782 events; placebo windows 35,859. Dense decile (share20 >= 0.147): 603 windows in 51 counties.

| estimator | stratum | events | per 100k customers out G | T | L | per event G | first day (-6..23) per 100k G | pre-trend sum G | level-shift adj. G |
|---|---|---|---|---|---|---|---|---|---|
| eb_rho | T1_low | 810 | 2.24 [1.74, 2.77] | 2.12 | 2.02 | 0.36 [0.26, 0.48] | 1.81 [1.42, 2.21] | 14 [-8, 39] | 1.77 [0.80, 2.64] |
| eb_rho | T2_mid | 1327 | 3.66 [3.02, 4.30] | 2.87 | 3.11 | 0.61 [0.49, 0.75] | 2.90 [2.44, 3.35] | 111 [65, 158] | 1.46 [0.43, 2.45] |
| eb_rho | T3_high | 1383 | 7.57 [6.14, 9.49] | 6.05 | 6.31 | 1.98 [1.58, 2.44] | 5.84 [4.73, 7.29] | 273 [149, 410] | 4.26 [2.72, 6.15] |
| eb_rho | D10_dense | 433 | 11.84 [8.94, 15.58] | 9.60 | 10.11 | 3.81 [2.97, 4.78] | 9.05 [6.92, 11.83] | 204 [101, 315] | 5.42 [2.34, 9.14] |
| eb_rho | rest_not_D10 | 2578 | 3.82 [3.23, 4.47] | 3.07 | 3.18 | 0.85 [0.68, 1.04] | 3.02 [2.59, 3.49] | 194 [106, 283] | 2.34 [1.61, 3.11] |
| eb_rho | D10_dense_small_events | 302 | 16.86 [10.78, 23.00] | 11.82 | 12.71 | 1.23 [0.78, 1.70] | 13.00 [8.88, 17.04] | 53 [6, 99] | 6.27 [-1.98, 14.99] |
| eb_rho | D10_dense_pilot_size_events | 131 | 10.90 [7.94, 14.84] | 9.18 | 9.63 | 9.77 [7.45, 12.37] | 8.31 [6.10, 11.42] | 151 [64, 249] | 5.26 [1.84, 9.37] |
| eb_rho | all | 2782 | 5.39 [4.58, 6.32] | 4.35 | 4.54 | 1.38 [1.11, 1.68] | 4.20 [3.61, 4.87] | 398 [244, 562] | 2.94 [1.97, 4.00] |
| eb_rho | T3 - T1 | | 5.33 [3.94, 7.16] | | | | | | |
| eb_rho | D10 - rest | | 8.02 [5.28, 11.53] | | | | | | |
| event_rho | T1_low | 810 | 1.38 [0.24, 2.31] | 1.68 | 1.27 | 0.22 [0.04, 0.39] | 1.29 [0.35, 2.01] | 12 [-17, 43] | 0.99 [-0.60, 2.47] |
| event_rho | T2_mid | 1327 | 2.06 [0.49, 3.37] | 2.10 | 1.83 | 0.34 [0.08, 0.56] | 2.15 [0.93, 3.09] | 105 [36, 175] | -0.02 [-2.08, 2.04] |
| event_rho | T3_high | 1383 | 0.95 [-8.29, 7.24] | 3.84 | 0.72 | 0.25 [-2.44, 1.81] | 1.12 [-6.96, 6.38] | 182 [-57, 420] | -1.26 [-11.43, 6.58] |
| event_rho | D10_dense | 433 | 0.94 [-17.76, 12.15] | 6.68 | 0.70 | 0.30 [-5.59, 3.68] | 0.88 [-14.96, 10.08] | 135 [-33, 311] | -3.32 [-23.77, 10.59] |
| event_rho | rest_not_D10 | 2578 | 1.48 [-1.23, 3.50] | 1.99 | 1.27 | 0.33 [-0.29, 0.76] | 1.61 [-0.69, 3.22] | 163 [-4, 331] | 0.23 [-2.85, 2.87] |
| event_rho | D10_dense_small_events | 302 | 8.42 [-1.99, 17.76] | 3.33 | 6.89 | 0.61 [-0.15, 1.31] | 7.95 [0.16, 13.97] | 8 [-72, 81] | 6.86 [-9.59, 22.54] |
| event_rho | D10_dense_pilot_size_events | 131 | -0.46 [-22.79, 12.31] | 7.31 | -0.46 | -0.41 [-20.62, 10.34] | -0.44 [-19.65, 10.20] | 128 [-35, 282] | -5.23 [-29.99, 11.02] |
| event_rho | all | 2782 | 1.37 [-4.16, 4.98] | 2.91 | 1.16 | 0.35 [-1.15, 1.25] | 1.47 [-3.28, 4.42] | 299 [-10, 607] | -0.47 [-6.49, 4.15] |
| event_rho | T3 - T1 | | -0.43 [-8.80, 5.21] | | | | | | |
| event_rho | D10 - rest | | -0.54 [-16.78, 9.00] | | | | | | |

## Item 5. Rescue-unit-hours and the frozen staging rule

Fields: ALARM/ARRIVAL/LU_CLEAR non-null 1.000/1.000/1.000; apparatus counts 0.968. Units: epoch ms holding local wall-clock time. Valid durations (0-12 h) 0.9992; median 20 min. Unit-hours per rescue: baseline 0.633 vs outage windows 0.842 (incident-hours 0.393 vs 0.470; median response 6 vs 7 min). Count check vs panel: {'cells_mismatch': 0, 'total_rows': 309957.0, 'panel_y_total': 309957.0}.

- Excess rescue unit hours (event_rho): G total 808 [578, 1063], per 100k customers out 2.70 [1.97, 3.73]; T total 726 [506, 971], per 100k customers out 2.43 [1.66, 3.43]; L total 780 [552, 1043], per 100k customers out 2.61 [1.86, 3.65]. G by share20 tertile: T1_low 1.09 [0.58, 1.65]; T2_mid 2.53 [1.62, 3.60]; T3_high 3.23 [2.14, 4.93]; D10 3.81 [2.60, 5.83]. G by onset band: 00-06 2.44 [1.07, 4.23]; 06-12 1.72 [0.99, 2.83]; 12-18 5.12 [3.47, 7.20]; 18-24 2.19 [1.18, 3.88].
- Excess incident hours (event_rho): G total 448 [320, 592], per 100k customers out 1.50 [1.13, 1.97]; T total 413 [289, 557], per 100k customers out 1.38 [0.98, 1.89]; L total 429 [305, 573], per 100k customers out 1.43 [1.06, 1.92]. G by share20 tertile: T1_low 0.65 [0.39, 0.96]; T2_mid 1.34 [0.91, 1.88]; T3_high 1.80 [1.27, 2.60]; D10 2.60 [1.84, 3.84]. G by onset band: 00-06 1.23 [0.65, 1.95]; 06-12 1.06 [0.67, 1.63]; 12-18 2.64 [1.90, 3.36]; 18-24 1.30 [0.72, 2.18].

Staging rule frozen in `derived/strengthen/staging-rule-frozen.json` (sha256 40db277bf9d1fd11...): stage if E6 = B6_c + OUT0/1e5 x r_cell >= 1; r per 100k customers out at onset: 0_0 1.36, 0_1 1.53, 1_0 1.99, 1_1 1.34, 2_0 2.30, 2_1 0.81 (cell = share20 tertile _ night). Development performance (not 2025):

- in sample, primary_E6: triggered 96 of 508 county onsets (59 events); O/E triggered 0.95 [0.70, 1.28]; share with >= 1 rescue triggered 0.69 [0.59, 0.78] vs not 0.24 [0.20, 0.28]; difference 0.45 [0.35, 0.54]; sensitivity 0.56.
- in sample, excess_only: triggered 77 of 508 county onsets (51 events); O/E triggered 0.95 [0.64, 1.38]; share with >= 1 rescue triggered 0.68 [0.55, 0.79] vs not 0.26 [0.22, 0.30]; difference 0.41 [0.29, 0.52]; sensitivity 0.44.
- leave-one-event-out, primary_E6: triggered 96 of 508 county onsets (59 events); O/E triggered 0.92 [0.67, 1.26]; share with >= 1 rescue triggered 0.68 [0.57, 0.77] vs not 0.24 [0.20, 0.28]; difference 0.43 [0.34, 0.53]; sensitivity 0.55.
- leave-one-event-out, excess_only: triggered 78 of 508 county onsets (52 events); O/E triggered 0.92 [0.61, 1.36]; share with >= 1 rescue triggered 0.67 [0.55, 0.77] vs not 0.26 [0.22, 0.30]; difference 0.40 [0.29, 0.51]; sensitivity 0.44.

## Item 6. Medical co-outcome (NFIRS 321, 311), same DiD

Pull check: {'expected_files': 3036, 'missing_files': 0, 'missing_examples': [], 'counts_outside_intervals': 0, 'files_at_2000_row_limit': 0}.

| outcome | estimator | instrument | events | total excess | per 100k customers out | excess / expected | pre-trend sum | joint p | pass | level-shift adj. |
|---|---|---|---|---|---|---|---|---|---|---|
| 321 | event_rho | Gm | 129 | 5661 [147, 12154] | 23.02 [0.76, 41.10] | 0.054 | -370 [-1997, 1814] | 0.122 | True | 29.63 [-2.86, 57.53] |
| 321 | event_rho | Tm | 129 | 5249 [977, 10157] | 21.34 [4.74, 36.15] | 0.051 | -766 [-3233, 1495] | 0.368 | True | 35.01 [-0.36, 78.50] |
| 321 | eb_rho | Gm | 129 | 5320 [880, 10593] | 21.63 [4.77, 37.13] | 0.051 | -812 [-1698, 16] | 0.141 | True | 36.13 [19.91, 51.39] |
| 321 | eb_rho | Tm | 129 | 4968 [1169, 9126] | 20.20 [5.49, 34.07] | 0.048 | -800 [-1817, 49] | 0.451 | True | 34.47 [20.16, 47.01] |
| 321 | pooled_rho | Gm | 129 | 4223 [24, 8808] | 17.17 [0.11, 31.56] | 0.040 | -1103 [-2179, -242] | 0.171 | False | 36.86 [20.97, 51.91] |
| 321 | pooled_rho | Tm | 129 | 4217 [598, 8161] | 17.15 [2.36, 31.21] | 0.041 | -1193 [-2397, -217] | 0.485 | False | 38.43 [22.95, 51.72] |
| 311 | event_rho | Gm | 122 | 528 [-758, 1675] | 2.35 [-3.86, 7.48] | 0.043 | 350 [-44, 840] | 0.002 | False | -4.49 [-17.76, 4.21] |
| 311 | event_rho | Tm | 122 | 373 [-804, 1426] | 1.66 [-3.78, 6.55] | 0.030 | 189 [-204, 563] | 0.003 | False | -2.03 [-10.87, 5.17] |
| 311 | eb_rho | Gm | 122 | 1181 [391, 1987] | 5.26 [1.88, 8.85] | 0.097 | 152 [-82, 401] | 0.001 | False | 2.29 [-2.73, 6.65] |
| 311 | eb_rho | Tm | 122 | 973 [156, 1767] | 4.34 [0.71, 8.03] | 0.080 | 87 [-191, 342] | 0.003 | False | 2.63 [-2.50, 7.50] |
| 311 | pooled_rho | Gm | 122 | 1270 [576, 2032] | 5.66 [2.72, 9.11] | 0.104 | 145 [-84, 393] | 0.001 | False | 2.83 [-1.83, 7.10] |
| 311 | pooled_rho | Tm | 122 | 1093 [425, 1804] | 4.87 [1.97, 8.34] | 0.089 | 79 [-150, 303] | 0.004 | False | 3.32 [-0.98, 7.69] |
| 321_311 | event_rho | Gm | 129 | 6968 [1030, 13709] | 27.99 [5.42, 46.42] | 0.060 | 17 [-1795, 2409] | 0.084 | True | 27.69 [-6.96, 57.69] |
| 321_311 | event_rho | Tm | 129 | 6289 [1636, 11460] | 25.26 [7.99, 41.27] | 0.054 | -542 [-3175, 1846] | 0.069 | True | 34.81 [-2.14, 80.57] |
| 321_311 | eb_rho | Gm | 129 | 6523 [1559, 12150] | 26.20 [7.93, 42.20] | 0.056 | -683 [-1582, 145] | 0.067 | True | 38.24 [21.19, 55.31] |
| 321_311 | eb_rho | Tm | 129 | 6104 [1871, 10860] | 24.52 [8.58, 39.75] | 0.053 | -715 [-1772, 218] | 0.104 | True | 37.12 [20.83, 51.60] |
| 321_311 | pooled_rho | Gm | 129 | 5600 [1003, 10676] | 22.50 [5.00, 37.35] | 0.048 | -946 [-2048, -75] | 0.074 | False | 39.17 [21.31, 55.93] |
| 321_311 | pooled_rho | Tm | 129 | 5475 [1506, 9815] | 21.99 [6.12, 38.09] | 0.047 | -1085 [-2354, -42] | 0.136 | False | 41.11 [24.30, 55.45] |
- 321 eb_rho Gm segments: lead -502 [-1192, 93], h0_23 1405 [-247, 3191], h24_47 2419 [544, 4673], h48_72 1998 [337, 3975]; by event year: 2022 25.94 [-12.63, 87.80], 2023 -3.64 [-27.36, 20.31], 2024 30.44 [9.05, 43.57]; by share20 tertile: T1_low 19.05 [-10.64, 46.82], T2_mid 13.37 [-12.59, 35.69], T3_high 25.10 [6.64, 42.87].
- 311 eb_rho Gm segments: lead 24 [-68, 119], h0_23 388 [47, 753], h24_47 449 [127, 820], h48_72 319 [2, 649]; by event year: 2022 0.69 [-6.84, 7.66], 2023 6.76 [-1.76, 15.01], 2024 6.62 [3.11, 11.18]; by share20 tertile: T1_low 2.82 [-2.69, 9.08], T2_mid 7.36 [1.26, 12.88], T3_high 5.14 [1.15, 9.76].

Reporting drift (NFIRS PDR Lite, AID received/none for 311/321; all-incident totals unfiltered): 2019: 321 11.95 M (41.3% of all), 311 2.64 M, 311/321 0.221; 2022: 321 13.94 M (43.8% of all), 311 2.66 M, 311/321 0.191; 2023: 321 14.20 M (43.6% of all), 311 2.69 M, 311/321 0.190; 2024: 321 14.49 M (44.3% of all), 311 2.73 M, 311/321 0.188. 2020-2021 not queried (seal).
County-level 321 year over year (item-6 counties): 2019_2022: 480 both reporting, median log change +0.150, 29% change > 50%, started 0, stopped 0, total ratio 1.189; 2022_2023: 480 both reporting, median log change +0.017, 15% change > 50%, started 0, stopped 0, total ratio 1.026; 2023_2024: 480 both reporting, median log change +0.011, 12% change > 50%, started 0, stopped 0, total ratio 1.032.

## Item 7. Robustness (per 100k customers out)

Hurricane events (prespecified NHC list): {'Fiona': [657], 'Ian': [660, 662], 'Nicole': [691], 'Idalia': [937], 'Beryl': [1154], 'Debby': [1175, 1180], 'Ernesto': [1185], 'Francine': [1208], 'Helene': [1216, 1219], 'Milton': [1227, 1232]}.

| outcome | estimator | instrument | full | LOEO range | hurricanes excluded | all TCs excluded | without 1154 | median event (N >= 10k) | RE mean | RE 95% PI |
|---|---|---|---|---|---|---|---|---|---|---|
| 353 | event_rho | T | 2.60 [1.95, 3.48] | 2.43-2.77 | 3.02 [2.11, 4.00] (n 136) | 3.02 [2.11, 4.00] | 2.71 [2.03, 3.58] | 2.17 [1.49, 2.91] | 2.30 [1.78, 2.82] | [-0.85, 5.45] |
| 353 | event_rho | G | 2.96 [2.36, 3.75] | 2.86-3.10 | 3.44 [2.72, 4.21] (n 136) | 3.44 [2.72, 4.21] | 3.10 [2.47, 3.85] | 2.32 [1.59, 3.26] | 2.07 [1.62, 2.52] | [-0.34, 4.48] |
| 353 | event_rho | L | 2.81 [2.18, 3.65] | 2.70-2.96 | 3.35 [2.60, 4.11] (n 136) | 3.35 [2.60, 4.11] | 2.93 [2.24, 3.72] | 2.10 [1.51, 3.26] | 1.97 [1.52, 2.42] | [-0.40, 4.34] |
| 353 | eb_rho | T | 2.77 [2.16, 3.68] | 2.60-2.94 | 3.39 [2.58, 4.33] (n 136) | 3.39 [2.58, 4.33] | 2.90 [2.24, 3.80] | 2.44 [1.86, 3.16] | 2.50 [2.00, 3.00] | [-0.82, 5.83] |
| 353 | eb_rho | G | 3.10 [2.43, 4.05] | 2.91-3.25 | 3.80 [2.93, 4.81] (n 136) | 3.80 [2.93, 4.81] | 3.25 [2.54, 4.20] | 2.39 [1.77, 3.23] | 2.54 [2.08, 2.99] | [-0.74, 5.82] |
| 353 | eb_rho | L | 2.88 [2.22, 3.83] | 2.68-3.06 | 3.60 [2.72, 4.62] (n 136) | 3.60 [2.72, 4.62] | 3.02 [2.31, 3.98] | 2.23 [1.51, 2.86] | 2.33 [1.89, 2.78] | [-0.83, 5.49] |
| 321 | event_rho | Gm | 23.02 [0.01, 41.09] | 18.97-26.23 | 13.24 [-9.57, 36.97] (n 119) | 13.24 [-9.57, 36.97] | 18.97 [-4.15, 37.34] | 9.21 [-13.45, 30.70] | 13.72 [3.91, 23.52] | [-70.73, 98.16] |
| 321 | event_rho | Tm | 21.34 [4.37, 35.70] | 17.80-23.28 | 14.38 [-6.47, 36.01] (n 119) | 14.38 [-6.47, 36.01] | 17.80 [0.96, 32.54] | 7.24 [-6.13, 20.21] | 12.61 [3.13, 22.09] | [-68.06, 93.27] |
| 321 | eb_rho | Gm | 21.63 [4.21, 36.50] | 18.05-24.17 | 12.14 [-8.03, 33.46] (n 119) | 12.14 [-8.03, 33.46] | 18.05 [0.90, 33.43] | 9.21 [-12.44, 21.98] | 8.87 [0.10, 17.64] | [-70.31, 88.05] |
| 321 | eb_rho | Tm | 20.20 [5.63, 33.40] | 17.00-22.74 | 16.85 [-0.75, 35.43] (n 119) | 16.85 [-0.75, 35.43] | 17.00 [2.78, 30.01] | 10.22 [-2.52, 18.93] | 10.61 [2.32, 18.89] | [-62.83, 84.04] |
| 321_311 | event_rho | Gm | 27.99 [5.27, 46.91] | 24.11-31.09 | 19.08 [-5.07, 44.75] (n 119) | 19.08 [-5.07, 44.75] | 24.61 [0.72, 44.43] | 20.03 [0.86, 44.60] | 22.42 [9.76, 35.08] | [-93.47, 138.31] |
| 321_311 | event_rho | Tm | 25.26 [7.33, 40.62] | 22.07-27.68 | 19.96 [-2.44, 43.55] (n 119) | 19.96 [-2.44, 43.55] | 22.07 [4.26, 38.77] | 11.54 [-6.77, 25.05] | 19.22 [7.83, 30.61] | [-81.12, 119.57] |
| 321_311 | eb_rho | Gm | 26.20 [8.10, 41.79] | 22.85-28.62 | 17.65 [-3.53, 40.55] (n 119) | 17.65 [-3.53, 40.55] | 22.85 [4.97, 39.32] | 18.24 [1.27, 30.43] | 17.01 [6.14, 27.88] | [-85.42, 119.44] |
| 321_311 | eb_rho | Tm | 24.52 [8.75, 38.82] | 21.44-27.08 | 22.94 [3.67, 42.63] (n 119) | 22.94 [3.67, 42.63] | 21.44 [5.68, 36.18] | 12.60 [-3.00, 27.77] | 17.39 [7.44, 27.34] | [-73.71, 108.50] |

## Item 8. Power projections (exposure only for the blocks)

2020-2021: 122 pilot-definition events, 90 with an eligible DQ-pass outage county, 299 outage / 1006 placebo windows, customers out 17,833,864. 2025: 66 events, 46 with an outage window, 94 / 408 windows, customers out 6,126,895; 35 counties with >= 12 type-353 in 2024 lack a 2024 all-incident pull (eligibility lower bound).

Effects: development estimate / half / development lower bound.

| estimand | block | events | resampling width | power (resampling) | design-based width (calibrated) | power (design, calibrated) |
|---|---|---|---|---|---|---|
| 353_event_rho_G | development (bootstrap width 1.36) | | 1.31 (self-check) | | 1.95 uncalibrated (self-check; factor 0.70) | |
| 353_event_rho_G | block_2020_2021 | 90 | 1.80 | 1.00 / 0.94 / 1.00 | 0.61 | 1.00 / 1.00 / 1.00 |
| 353_event_rho_G | block_2025 | 46 | 2.76 | 1.00 / 0.72 / 0.98 | 0.96 | 1.00 / 1.00 / 1.00 |
| 353_event_rho_G | combined_2020_2021_2025 | 136 | 1.53 | 1.00 / 0.99 / 1.00 | 0.51 | 1.00 / 1.00 / 1.00 |
| 353_eb_rho_G | development (bootstrap width 1.56) | | 1.47 (self-check) | | 1.47 uncalibrated (self-check; factor 1.06) | |
| 353_eb_rho_G | block_2020_2021 | 90 | 2.06 | 1.00 / 0.95 / 1.00 | 2.21 | 1.00 / 0.79 / 0.99 |
| 353_eb_rho_G | block_2025 | 46 | 3.14 | 1.00 / 0.76 / 1.00 | 2.54 | 1.00 / 0.67 / 0.96 |
| 353_eb_rho_G | combined_2020_2021_2025 | 136 | 1.76 | 1.00 / 0.99 / 1.00 | 1.76 | 1.00 / 0.93 / 1.00 |
| 321_event_rho_Gm | development (bootstrap width 38.50) | | 39.42 (self-check) | | 38.04 uncalibrated (self-check; factor 1.01) | |
| 321_event_rho_Gm | block_2020_2021 | 90 | 50.75 | 0.25 / 0.06 / 0.06 | 47.55 | 0.48 / 0.16 / 0.05 |
| 321_event_rho_Gm | block_2025 | 46 | 77.62 | 0.11 / 0.05 / 0.07 | 54.92 | 0.38 / 0.13 / 0.05 |
| 321_event_rho_Gm | combined_2020_2021_2025 | 136 | 40.02 | 0.48 / 0.11 / 0.06 | 38.08 | 0.66 / 0.22 / 0.05 |
| 321_eb_rho_Gm | development (bootstrap width 31.41) | | 29.03 (self-check) | | 27.98 uncalibrated (self-check; factor 1.12) | |
| 321_eb_rho_Gm | block_2020_2021 | 90 | 35.80 | 0.57 / 0.14 / 0.06 | 40.11 | 0.56 / 0.18 / 0.07 |
| 321_eb_rho_Gm | block_2025 | 46 | 57.19 | 0.22 / 0.07 / 0.05 | 44.58 | 0.48 / 0.16 / 0.07 |
| 321_eb_rho_Gm | combined_2020_2021_2025 | 136 | 29.96 | 0.73 / 0.22 / 0.06 | 31.95 | 0.76 / 0.26 / 0.09 |
| 321_311_event_rho_Gm | development (bootstrap width 40.30) | | 39.47 (self-check) | | 38.72 uncalibrated (self-check; factor 1.04) | |
| 321_311_event_rho_Gm | block_2020_2021 | 90 | 51.06 | 0.45 / 0.10 / 0.04 | 49.42 | 0.60 / 0.20 / 0.07 |
| 321_311_event_rho_Gm | block_2025 | 46 | 78.08 | 0.19 / 0.06 / 0.05 | 57.06 | 0.49 / 0.16 / 0.07 |
| 321_311_event_rho_Gm | combined_2020_2021_2025 | 136 | 40.76 | 0.67 / 0.18 / 0.05 | 39.57 | 0.79 / 0.28 / 0.08 |
| 321_311_eb_rho_Gm | development (bootstrap width 31.82) | | 29.82 (self-check) | | 28.94 uncalibrated (self-check; factor 1.10) | |
| 321_311_eb_rho_Gm | block_2020_2021 | 90 | 37.49 | 0.73 / 0.19 / 0.11 | 40.55 | 0.72 / 0.24 / 0.14 |
| 321_311_eb_rho_Gm | block_2025 | 46 | 59.18 | 0.34 / 0.10 / 0.07 | 45.21 | 0.62 / 0.21 / 0.12 |
| 321_311_eb_rho_Gm | combined_2020_2021_2025 | 136 | 31.38 | 0.87 / 0.30 / 0.16 | 32.32 | 0.89 / 0.36 / 0.20 |

power = probability that the block's 95% interval excludes 0 when the true pooled rate equals the development estimate, half of it, or the development lower bound. Stratified resampling replaces each block event by a development event of the same customers-out quartile (keeps the development heterogeneity; ignores block-specific expected counts; primary). The design-based model uses Var(tau_e - R N_e) = V_e + sigma2 N_e^2 (V_e = Poisson outage expected count + placebo-ratio term, sigma2 by moments on development residuals) with the block's expected counts and customers out, calibrated so the development self-check reproduces the development bootstrap width; a calibration factor far from 1 (event_rho: 0.70) marks it as unreliable.

## Deviations and operational notes

- DEVIATION (post hoc, added 2026-09-29 ~23:24Z after the first item-3/item-4 runs (23:15-23:20Z)): the prespecified event-specific placebo relative excess rho_es = XP_es/MP_es is unstable when an event's placebo expected count is tiny relative to its outage expected count (item 3: 73 of 147 events have MO/MP > 1 under G, e.g. Helene MO 50.6 vs MP 0.16, so one placebo rescue more or less moves the event total by ~50; item 4 dense decile: Miami-Dade -412, Broward -295 from such ratios; G 95% CI for dense-decile pilot-size events -22.8 to 12.3 per 100k). Added two estimators, reported alongside the prespecified one everywhere: (i) eb_rho, empirical-Bayes credibility shrinkage rho_es = (XP_es + kappa_s rho_s)/(MP_es + kappa_s) with rho_s the pooled placebo relative excess (recomputed in each bootstrap replicate) and kappa_s = rbar/v from a method-of-moments between-event variance of the placebo observed/expected ratios (Poisson within-event variance), kappa fixed at its full-sample value in the bootstrap; (ii) pooled_rho (kappa = inf). The prespecified estimator stays labelled event_rho; nothing is replaced. The same estimator set is used in items 4-7.
- OPERATIONAL REPAIR (item 6, 2026-09-29 ~23:38Z, after the first item-6 run at 23:36Z): the per-window Gm Poisson GLM exploded when predicting storm days whose standardized weather lay far outside the 56-day calm training range (311 expected count 1.2e10; 321 Gm expected 41% above Tm). Gm prediction now clamps each standardized weather covariate to its training [min, max] and holds the trend at its last training value (no extrapolation). The Gm model form is unchanged; Tm is unaffected.
- DEVIATION item 8 (after the first power run at 23:41Z, changed ~23:43Z): the prespecified design-based variance model fitted by non-negative least squares put all variance on rate heterogeneity (phi = 0) and failed its development self-check (353 G width 0.95 vs bootstrap 1.36; 321 Gm 18.2 vs 31.4). Replaced by V_e Poisson (phi = 1) + sigma2 N_e^2 with sigma2 by moments, and a calibration factor that scales the design-based SE so the development self-check reproduces the development bootstrap width; uncalibrated and calibrated figures are both in item8_power.json. The stratified-resampling projection (prespecified, method a) passes its self-check unchanged and is the primary projection.
- Note: Item 3 first run (23:15Z) reported events_without_placebo = 53 using instrument T; under T the unfloored predictions are 0 in some small placebo counties so their expected count is 0 and the pooled rho is used. Under G 19 events use the pooled rho in 0-23 h (17 events have no placebo window). Reporting fixed to per-instrument counts; estimates unchanged.
- Note: Item 6 pulls: 3,036 aggregated county x interval queries (<= 40 days each, none at the 2,000-row page limit), 0 missing files, 0 counts outside the intervals; drift: state x type totals for 2019, 2022, 2023, 2024 and 1,920 county-year totals (480 counties x 4 years). No 2020, 2021 or 2025 NFIRS query was made (all logged in outcome-access.jsonl).
- Note: Item 6 Gm: for windows whose 56-day training period had < 336 usable non-outage hours the Gm prediction is missing (window dropped from common rows); for counties with < 10 counts in training (non-reporting for that code) likewise; sparse series (< 200 training counts) use 4 six-hour bands + weekend instead of 24 hour + 7 day dummies. Poisson fit with ridge 1.0 on non-intercept terms. Windows with no common row are dropped from the item-6 DiD so non-reporting counties do not dilute the per-100k denominator.
- Note: Item 5 staging rule: the frozen JSON (derived/strengthen/staging-rule-frozen.json) contains the r cells, the share20 cutpoints, the hour-of-week profile and county cmean (2022-2024 non-outage hours outside item-3 outage windows); its sha256 is recorded in item5_rescue_unit_hours.json. It was NOT scored on 2025.
- Note: Item 7 random-effects summary (DerSimonian-Laird on event rates per 100k customers out, events with N >= 10,000): events with zero expected count (no common rows) are excluded and each event's variance is floored at one count, after the first run showed two zero-variance events (zero expected count) collapsing the pooled mean to 0.
- Note: Staging-rule freeze is write-once: a rerun of item 5 recomputes the rule and keeps the existing frozen file only if the recomputation is identical (verified: sha256 40db277bf9d1fd11b6c53d6a0beb447a2eb3ff915090ef41518e6ed4bcc5792c, status 'existing frozen file kept (recomputation identical)'); otherwise it writes staging-rule-recomputed-mismatch.json and flags a mismatch.
- Note: Item 2 (other agent, derived/strengthen/instrument-validity-v2.json, read only) reports primary_instrument_v2 = L after the variance fix. Items 3-8 were specified with G listed first (pilot rule then in force) and report T, G and L throughout; mean predictions are unchanged, so the L rows are the primary-instrument results. Items 5 (staging-rule r cells) and 8 (projections) were computed with G; their L analogues are not separately frozen.


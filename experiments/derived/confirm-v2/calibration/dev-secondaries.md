# Development secondaries and consequence measures (v2; DESCRIPTIVE)

*DESCRIPTIVE development secondaries (2022-2024; V2 CALIBRATION, development 2022-2024 only (no 2019, B1 or B2 outcome read); sets the floor F and the interval type of the DRAFT v2 preregistration by its rule before freezing).* Written 2026-09-30T06:39:24Z. JSON twin `dev-secondaries.json`; functions `experiments/code/v2_measures.py` (called unchanged by the C1 runner); script `v2_cal_secondaries.py`; cut points `dev-cutpoints.json`.

Settings: V2 development secondaries and consequence measures (DESCRIPTIVE, development 2022-2024 only; no NFIRS query): v2_measures.py applied to D3's development inputs (dry-run primary window set, L excess / expected matrices), floor F = 0.01 on four-hour sums, 2,000 event-bootstrap resamples (seed SEED + 9600; SEED + 9601 for the placebo-in-time non-outage subset; SEED + 9602 for the null-record exclusion), percentile intervals. Tertile cut points (window peak customers out; event customers out) are fixed here from development and saved for C1 (dev-cutpoints.json). (a) placebo-in-time uses the panel y and muL (2022-2024 local hours, v2_cal_sim prep arrays) at onset - 168 h; also reported restricted to windows whose shifted hours -2..+1 are all non-outage hours. Null-record exclusion: windows flagged by v2_cal_nulls.py dropped, then events without an outage window.

Headline (hours −2..+1, F = 0.01): SR 12.49 [8.76, 18.46]; A 1.431 [1.011, 2.086] per 100,000 customers out (466 observed vs 38.40 expected in outage counties; 147 events).

## (a) Placebo in time (same windows, onset 7 days earlier)

| set | SR | A per 100k | outage O / E |
|---|---|---|---|
| reference: real onsets, same data path | 12.48 [8.75, 18.44] | 1.446 [1.026, 2.108] | 471 / 38.85 |
| 7 days earlier, all windows | 1.30 [0.86, 1.93] | 0.029 [-0.016, 0.079] | 37 / 36.08 |
| 7 days earlier, shifted −2..+1 all non-outage hours | 1.07 [0.57, 1.88] | 0.007 [-0.056, 0.066] | 17 / 19.67 |

## (b) Day (07:00–21:59) versus night (22:00–06:59) onsets

| class | outage windows | placebo windows | SR | A per 100k | outage O / E |
|---|---|---|---|---|---|
| day | 354 | 1056 | 13.92 [9.36, 21.56] | 1.806 [1.236, 2.660] | 403 / 31.96 |
| night | 154 | 264 | 6.61 [3.95, 11.35] | 0.579 [0.404, 0.854] | 63 / 6.45 |

SR day ÷ night: 2.11 [1.05, 4.12].

## (c) Dose-response by tertile of window peak customers out

Cut points (development, fixed for C1): 22,171 and 47,065 peak customers out. Placebo ratio: every placebo window.

| tertile | outage windows | SR | A per 100k | outage O / E |
|---|---|---|---|---|
| T1_low | 170 | 11.86 [7.50, 17.35] | 1.672 [0.988, 2.354] | 43 / 3.73 |
| T2_mid | 169 | 13.07 [8.76, 19.68] | 1.575 [1.176, 2.032] | 95 / 7.48 |
| T3_high | 169 | 12.42 [8.24, 19.53] | 1.369 [0.847, 2.257] | 328 / 27.19 |

SR T3 ÷ T1: 1.05 [0.65, 1.81]; A T3 − T1: -0.303 [-1.167, 0.824].

## (d) Duration, hours −6..+12 (single hours, no floor)

| k | outage O / E | outage O/E | placebo O/E | excess (O − E·ρ_pl,k) | per 100k | outage CI contains placebo |
|---|---|---|---|---|---|---|
| -6 | 16 / 8.81 | 1.82 [0.69, 3.52] | 1.08 [0.72, 1.59] | 6.5 [-5.1, 20.0] | 0.022 [-0.016, 0.074] | True |
| -5 | 14 / 9.05 | 1.55 [0.51, 3.03] | 0.72 [0.47, 1.05] | 7.5 [-1.9, 19.5] | 0.025 [-0.007, 0.069] | True |
| -4 | 22 / 9.04 | 2.43 [1.36, 3.89] | 0.79 [0.53, 1.15] | 14.8 [4.7, 27.4] | 0.049 [0.015, 0.102] | False |
| -3 | 32 / 9.03 | 3.54 [1.96, 5.59] | 0.73 [0.39, 1.17] | 25.4 [10.0, 43.9] | 0.085 [0.036, 0.151] | False |
| -2 | 73 / 9.58 | 7.62 [4.66, 11.70] | 1.00 [0.68, 1.45] | 63.5 [32.5, 105.3] | 0.212 [0.120, 0.352] | False |
| -1 | 165 / 9.63 | 17.14 [12.21, 23.88] | 0.84 [0.55, 1.15] | 156.9 [101.8, 222.0] | 0.524 [0.336, 0.820] | False |
| 0 | 146 / 9.42 | 15.51 [12.31, 19.78] | 0.98 [0.73, 1.32] | 136.8 [97.8, 180.6] | 0.457 [0.317, 0.666] | False |
| 1 | 82 / 9.31 | 8.80 [5.74, 12.18] | 1.10 [0.78, 1.51] | 71.7 [39.1, 107.8] | 0.240 [0.134, 0.375] | False |
| 2 | 44 / 8.67 | 5.07 [3.27, 6.97] | 1.01 [0.66, 1.37] | 35.2 [17.3, 56.3] | 0.118 [0.063, 0.183] | False |
| 3 | 34 / 7.99 | 4.26 [2.91, 5.64] | 0.81 [0.59, 1.02] | 27.5 [14.8, 41.9] | 0.092 [0.059, 0.127] | False |
| 4 | 24 / 8.00 | 3.00 [1.43, 4.66] | 0.89 [0.63, 1.18] | 16.8 [3.5, 32.8] | 0.056 [0.013, 0.101] | False |
| 5 | 30 / 7.61 | 3.94 [2.55, 5.58] | 0.76 [0.53, 1.04] | 24.2 [12.0, 39.5] | 0.081 [0.043, 0.128] | False |
| 6 | 15 / 7.21 | 2.08 [0.83, 3.71] | 0.74 [0.55, 0.92] | 9.6 [0.1, 21.1] | 0.032 [0.000, 0.076] | False |
| 7 | 16 / 6.92 | 2.31 [1.01, 3.63] | 0.81 [0.58, 1.05] | 10.4 [1.2, 20.9] | 0.035 [0.005, 0.064] | False |
| 8 | 12 / 6.88 | 1.74 [0.92, 2.76] | 0.78 [0.44, 1.11] | 6.6 [0.6, 14.0] | 0.022 [0.002, 0.049] | False |
| 9 | 19 / 6.93 | 2.74 [1.55, 4.08] | 1.00 [0.72, 1.30] | 12.1 [3.4, 22.2] | 0.040 [0.013, 0.075] | False |
| 10 | 13 / 7.05 | 1.85 [0.80, 2.75] | 0.93 [0.67, 1.22] | 6.5 [-1.1, 15.1] | 0.022 [-0.004, 0.042] | True |
| 11 | 15 / 7.20 | 2.08 [1.11, 3.33] | 0.94 [0.70, 1.23] | 8.2 [0.5, 17.3] | 0.027 [0.002, 0.058] | False |
| 12 | 6 / 7.31 | 0.82 [0.26, 1.44] | 0.94 [0.58, 1.28] | -0.8 [-5.8, 4.5] | -0.003 [-0.020, 0.014] | True |

First hour k ≥ 0 whose outage O/E interval contains the placebo O/E: 10; first k ≥ 0 from which every later hour to +12 does: 12.

## (e) Share of the −6..+72 placebo-adjusted excess in hours −2..+1

Excess −2..+1 428.7 [299.8, 581.8]; −6..+72 877.0 [613.3, 1165.7]; share 0.489 [0.403, 0.588] (raw O − E: 427.6 of 775.3). Each span uses its own pooled placebo ratio; F = 0.01 on the four-hour span only.

## (f) Per-event excess in hours −2..+1 (O_e − E_e·ρ_pl)

Event-size cut points (sum of outage-window peak customers out; development, fixed for C1): 49,154 and 129,843.

| events | n | median | IQR | 90th pct | share ≥ 1 | share ≥ 5 | total |
|---|---|---|---|---|---|---|---|
| all | 147 | 0.96 [0.69, 1.69] | -0.02 to 3.34 | 8.64 [5.27, 11.34] | 0.44 [0.35, 0.52] | 0.16 [0.10, 0.22] | 428.7 |
| T1_small | 49 | -0.01 [-0.02, 0.00] | -0.02 to 0.94 | 1.99 [0.98, 3.48] | 0.14 [0.06, 0.25] | 0.00 [0.00, 0.00] | 24.6 |
| T2_mid | 49 | 0.95 [-0.01, 1.95] | -0.03 to 2.79 | 4.90 [2.92, 6.58] | 0.43 [0.29, 0.57] | 0.08 [0.02, 0.17] | 84.5 |
| T3_large | 49 | 3.56 [1.80, 5.42] | 0.99 to 9.49 | 19.05 [10.63, 20.65] | 0.73 [0.60, 0.86] | 0.39 [0.25, 0.53] | 319.6 |

## (g) At least one rescue in hours 0..+5, events with ≥ 100,000 customers out

60 events. Observed share with ≥ 1 rescue 0.88 [0.80, 0.95]; expected under L (Poisson, 1 − exp(−E)) 0.41 [0.35, 0.47]; under E·ρ_pl 0.39 [0.32, 0.47].

## (h) Onset-window rescues as a multiple of a day's expected count

Definition: denominator = sum of E over k = -24..-1 in the outage-county windows (193.2 expected). Observed −2..+1 (466) ÷ expected day: 2.41 [1.83, 3.22]; placebo-adjusted excess ÷ expected day: 2.22 [1.64, 3.02].

## Null-record exclusion (exposure only)

Hourly build preserves nulls: False (nulls are zeros after build_eaglei); raw 2022–2024 CSVs: 2022 0 null and 0 non-numeric of 25,796,465 rows; 2023 0 null and 0 non-numeric of 26,101,051 rows; 2024 0 null and 0 non-numeric of 27,701,334 rows.
Flagged windows (null in UTC hours −24..+24 around onset): outage 0, placebo 0; events dropped entirely 0; kept 147 events, 508 outage and 1320 placebo windows.
With the rule: SR 12.49 [8.73, 18.23]; A 1.431 [1.013, 2.031] per 100k.

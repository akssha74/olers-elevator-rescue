# C1 calibration of the v2 decision rules (development data only)

*V2 CALIBRATION, development 2022-2024 only (no 2019, B1 or B2 outcome read); sets the floor F and the interval type of the DRAFT v2 preregistration by its rule before freezing.* Written 2026-09-30T06:53:16Z; status: complete. JSON twin: `c1-calibration.json`. Code: `experiments/code/v2_cal_{common,d3,sim,write}.py`. Per-replicate results: `replicates/<arm>_n<n>.npz`; per-run summaries: `runs/<arm>_n<n>.json`. Each run has a `v2_cal_*` record in `experiments/run-ledger.jsonl`.

## Quotable paragraph for the frozen preregistration

The R2′ ratio rule (SR ≥ 3) in this paragraph and in the tables below is superseded by the absolute R2′ (section at the end); F, the R1′ interval and the R1′ calibration are unchanged.

Calibration (development 2022–2024 data only; `experiments/derived/confirm-v2/calibration/c1-calibration.json`). The new SR code reproduces D3's development surge ratio exactly (12.59 [8.83, 18.12], percentile, 2,000 event resamples). No-effect null: Amendment A1.8's placebo-onset replicates (each development event moved by whole days to non-outage hours, its outage and placebo windows together; true SR = 1), 1,000 replicates × 2,000 event-bootstrap resamples at 27, 30, 33, 36 and 46 events, with pseudo-onsets either in L's held-out hours (the arm matching the out-of-sample 2019 block, which the rule reads) or in L's in-sample hours. By the rule, the setting at 27, 30, 33, 36 events is F = 0.01 with the percentile interval. At that setting, in the held-out arm, R1′'s false-positive rate is 1.8–2.8% (Monte Carlo SE ≤ 0.5 points; the other interval type gives 3.2–4.1%), the interval covers SR = 1 in 91.4–94.4% of replicates (the misses are mostly upper bounds below 1, 3.8–6.3%), R2′ passes in none of the null replicates, and the median null SR is 1.05–1.07; in the in-sample arm R1′'s false-positive rate is 1.3–1.7%. F = 0 would also meet the 6% bound. Power (held-out arm, same replicates and bootstrap weights) with Poisson counts injected into the outage windows in hours −2..+1: at 0.94 excess rescues per 100,000 customers out (B1's D3 excess; mean outage O/E 9.1 on these windows) R1′ 100.0%, R2′ 89.9–96.7%; at 0.47 per 100,000 (half of B1) R1′ 97.6–99.7%, R2′ 32.3–40.1%; at 1.43 per 100,000 (development; mean outage O/E 13.2–13.4, B1's 13.5 in O/E terms) R2′ 99.4–99.9%. The setting is the same at every tabulated size from 27 to 46 events, so it applies to any realised C1 count in that range.

## Settings

- **Endpoint**: SR over hours -2..+1 around recorded onset = [sum O_out / sum E_out] / [sum O_pl / sum E_pl], pooled over the outage and placebo windows of the sampled events; O = NFIRS 353 (development panel y), E = muL (frozen L predictions); usable hours: y and muL finite.
- **Floor**: each window's four-hour E -> max(E, F), outage and placebo windows; windows with no usable hour in -2..+1 contribute nothing and are not floored; F ∈ {0, 0.01, 0.02, 0.05} (the rule chooses among {0.01, 0.02, 0.05}; F = 0 for disclosure).
- **Intervals**: percentile — 2.5th/97.5th percentiles of the 2,000 event-bootstrap SRs (strengthen.ci; non-finite resamples dropped); BCa — confirm.bca: bias correction from the share of resamples below SR, acceleration from the leave-one-event-out jackknife of SR.
- **Null (no effect)**: Machinery of Amendment A1.8 reused unchanged from confirm.py: _full_ok, _event_shifts (through post_unseal_diag_d4.shifts_for) and the replicate sampler of _cal_arm, with A1.8's seeds (main SEED + 800 + n, validation_hours SEED + 850 + n) and its full random-number stream (event draw, per-event whole-day shift, the unused A1.8 Poisson injection draw, bootstrap seed), so replicate r at size n is A1.8's (and D4's) null replicate r at that size. Each sampled development event is moved by whole days (keeping local hour of day) so that its windows (outage and placebo counties together, hours -24..+72) lie in non-outage hours: main arm, any non-outage 2022-2024 hour (mostly L's training rows); validation_hours arm, non-outage hours in L's held-out weeks or 2024 (outside L's training rows, as 2019 is for C1). True surge: none (SR = 1). O = NFIRS 353 (panel y), E = muL, usable hours where both are finite. Per replicate: SR over hours -2..+1 at each floor F (v2_cal_common), percentile and BCa 95% intervals from 2,000 event-bootstrap resamples (A1.8's bootstrap seed of the replicate, columns = events in sorted id order).
- **Arms**: main — pseudo-windows in any non-outage 2022-2024 hour (mostly L's training rows; in-sample); validation_hours — pseudo-windows in non-outage hours of L's held-out weeks or 2024 (outside L's training rows; matches the out-of-sample 2019 block); the arm the selection rule reads.
- **Replicates**: 1,000 per arm and size; sizes 27, 30, 33, 36, 46 events; 2,000 event-bootstrap resamples per replicate.
- **Seeds**: null stream main SEED + 800 + n = 20261729 + n, validation_hours SEED + 850 + n = 20261779 + n (SEED = 20260929; A1.8's and D4's seeds); bootstrap: per replicate, the A1.8 stream's draw rng.integers(2**31) -> strengthen.boot_weights(n, seed, 2000); injection: numpy default_rng([20270329, arm index (main 0, validation_hours 1), n, r]); MC SE of medians: 1,000 replicate resamples, seed 20270429.
- **Injected surge (power)**: same replicates and bootstrap weights: Poisson counts added to outage windows only, hours -2..+1, mean x per 100,000 customers out over the four hours, allocated to windows in proportion to D3's customers-out measure (peak customers out of the window, the denominator of D3's excess per 100k; per usable hour x * 1e-5 * peak_out / 4). x = 0.47, 0.94, 1.43 (half of B1, B1, development D3 excess per 100k, O - E). Draws from a separate generator per replicate, default_rng([SEED + 9400, arm index, n, r]), so the null stream is untouched; the same injected counts serve every F and interval type.
- **Rates**: over all 1,000 replicates; a non-finite bound counts as the rule failing and as not covering; Monte Carlo SE sqrt(p(1 - p) / 1000); SR mean SE sd / sqrt(1000).
- **Selection rule**: (DRAFT research/confirmatory-preregistration-v2.md, 'Set before freezing, by rule'), read in the validation_hours arm (L out of sample, as for 2019) at each tabulated event count n: F: the smallest of 0.01, 0.02, 0.05 whose R1' false-positive rate (share of null replicates with lower 95% bound of SR > 1) is <= 6%; interval: percentile unless its false-positive rate exceeds 6% and BCa's does not; then BCa. Applied jointly as written: for F = 0.01, 0.02, 0.05 in turn, the interval rule sets the interval at that F and F is selected if that interval's rate is <= 6% (reading 'F-first'). The other order (F chosen for the percentile interval; BCa only if no F qualifies with the percentile interval) is evaluated beside it and any disagreement is reported. The rule reads the Monte Carlo point estimate of the rate (1,000 replicates). F = 0 is evaluated for disclosure only.
- **Data**: development block only: 2022-2024 panel y (row filter on local hours 2022-01-01 .. 2024-12-31), muL, non-outage and held-out-week masks, the development primary window set (147 events, 1,828 windows). No 2019 outcome, no B1 or B2 file read; B1/B2 figures quoted from diagnostics.md D3.

## Task 1: D3 reproduction

New code, F = 0, D3's inputs and bootstrap (seed 20268229, 2,000 event resamples, percentile): reproduces D3 exactly (every figure equal to full double precision): **True**.

| quantity | new code | D3 |
|---|---|---|
| outage O/E | 12.28 [9.89, 15.52] | 12.28 [9.89, 15.52] |
| placebo O/E | 0.98 [0.74, 1.28] | 0.98 [0.74, 1.28] |
| SR | 12.59 [8.83, 18.12] | 12.59 [8.83, 18.12] |

Development SR by floor (actual development onsets; disclosure only, does not enter the rule):

| F | SR | percentile | BCa | outage windows floored | placebo windows floored |
|---|---|---|---|---|---|
| 0 | 12.59 | [8.83, 18.12] | [9.36, 19.96] | 0 of 508 | 0 of 1320 |
| 0.01 | 12.49 | [8.78, 17.96] | [9.28, 19.80] | 115 of 508 | 272 of 1320 |
| 0.02 | 12.13 | [8.55, 17.38] | [9.03, 19.08] | 238 of 508 | 543 of 1320 |
| 0.05 | 10.73 | [7.74, 15.39] | [8.02, 16.39] | 340 of 508 | 824 of 1320 |

Machinery checks: per-arm shift levels and median eligible shifts equal A1.8's: True; the replicate stream reproduces D4's saved replicates (primary estimate and pre-trend Wald P, first 5 replicates at 47 events, both arms, bit for bit): True. Shift-0 data path (panel y and muL at the real onsets, usable hours needing only y and muL finite): SR 12.584 vs D3 12.586 (outage O 471 vs 466: D3's matrices also need T and G finite).

## Task 2: no-effect calibration

R1′ = false-positive rate (lower bound > 1); R2′ = rate of lower bound ≥ 3; coverage of SR = 1. Monte Carlo SE in parentheses.

### main arm, percentile interval

| n | F | mean null SR | median null SR | R1′ false-positive | R2′ pass | coverage of 1 | upper < 1 | mean width |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | 1.035 (0.017) | 0.971 (0.017) | 0.015 (0.004) | 0.000 (0.000) | 0.920 (0.009) | 0.065 (0.008) | 2.35 |
| 27 | 0.01 | 1.025 (0.017) | 0.959 (0.017) | 0.013 (0.004) | 0.000 (0.000) | 0.921 (0.009) | 0.066 (0.008) | 2.34 |
| 27 | 0.02 | 0.987 (0.016) | 0.919 (0.016) | 0.012 (0.003) | 0.000 (0.000) | 0.911 (0.009) | 0.077 (0.008) | 2.28 |
| 27 | 0.05 | 0.865 (0.015) | 0.797 (0.017) | 0.006 (0.002) | 0.000 (0.000) | 0.875 (0.010) | 0.119 (0.010) | 2.14 |
| 30 | 0 | 1.017 (0.015) | 0.945 (0.015) | 0.018 (0.004) | 0.000 (0.000) | 0.921 (0.009) | 0.061 (0.008) | 2.13 |
| 30 | 0.01 | 1.007 (0.015) | 0.936 (0.015) | 0.016 (0.004) | 0.000 (0.000) | 0.922 (0.008) | 0.062 (0.008) | 2.12 |
| 30 | 0.02 | 0.969 (0.015) | 0.898 (0.015) | 0.013 (0.004) | 0.000 (0.000) | 0.917 (0.009) | 0.070 (0.008) | 2.07 |
| 30 | 0.05 | 0.845 (0.013) | 0.779 (0.013) | 0.005 (0.002) | 0.000 (0.000) | 0.889 (0.010) | 0.106 (0.010) | 1.94 |
| 33 | 0 | 1.023 (0.014) | 0.972 (0.021) | 0.017 (0.004) | 0.000 (0.000) | 0.938 (0.008) | 0.045 (0.007) | 2.00 |
| 33 | 0.01 | 1.012 (0.014) | 0.960 (0.020) | 0.017 (0.004) | 0.000 (0.000) | 0.934 (0.008) | 0.049 (0.007) | 1.99 |
| 33 | 0.02 | 0.973 (0.013) | 0.920 (0.016) | 0.010 (0.003) | 0.000 (0.000) | 0.927 (0.008) | 0.063 (0.008) | 1.94 |
| 33 | 0.05 | 0.845 (0.012) | 0.798 (0.010) | 0.003 (0.002) | 0.000 (0.000) | 0.897 (0.010) | 0.100 (0.009) | 1.80 |
| 36 | 0 | 1.018 (0.014) | 0.951 (0.014) | 0.019 (0.004) | 0.000 (0.000) | 0.915 (0.009) | 0.066 (0.008) | 1.87 |
| 36 | 0.01 | 1.007 (0.013) | 0.940 (0.014) | 0.017 (0.004) | 0.000 (0.000) | 0.916 (0.009) | 0.067 (0.008) | 1.86 |
| 36 | 0.02 | 0.969 (0.013) | 0.904 (0.013) | 0.014 (0.004) | 0.000 (0.000) | 0.909 (0.009) | 0.077 (0.008) | 1.81 |
| 36 | 0.05 | 0.843 (0.012) | 0.782 (0.011) | 0.004 (0.002) | 0.000 (0.000) | 0.887 (0.010) | 0.109 (0.010) | 1.67 |
| 46 | 0 | 1.002 (0.011) | 0.962 (0.011) | 0.015 (0.004) | 0.000 (0.000) | 0.936 (0.008) | 0.049 (0.007) | 1.53 |
| 46 | 0.01 | 0.991 (0.011) | 0.951 (0.011) | 0.012 (0.003) | 0.000 (0.000) | 0.937 (0.008) | 0.051 (0.007) | 1.52 |
| 46 | 0.02 | 0.952 (0.011) | 0.917 (0.011) | 0.009 (0.003) | 0.000 (0.000) | 0.932 (0.008) | 0.059 (0.007) | 1.47 |
| 46 | 0.05 | 0.822 (0.010) | 0.786 (0.012) | 0.001 (0.001) | 0.000 (0.000) | 0.874 (0.010) | 0.125 (0.010) | 1.34 |

### main arm, BCa interval

| n | F | mean null SR | median null SR | R1′ false-positive | R2′ pass | coverage of 1 | upper < 1 | mean width |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | 1.035 (0.017) | 0.971 (0.017) | 0.018 (0.004) | 0.000 (0.000) | 0.950 (0.007) | 0.032 (0.006) | 2.44 |
| 27 | 0.01 | 1.025 (0.017) | 0.959 (0.017) | 0.018 (0.004) | 0.000 (0.000) | 0.948 (0.007) | 0.034 (0.006) | 2.42 |
| 27 | 0.02 | 0.987 (0.016) | 0.919 (0.016) | 0.010 (0.003) | 0.000 (0.000) | 0.952 (0.007) | 0.038 (0.006) | 2.35 |
| 27 | 0.05 | 0.865 (0.015) | 0.797 (0.017) | 0.005 (0.002) | 0.000 (0.000) | 0.923 (0.008) | 0.072 (0.008) | 2.14 |
| 30 | 0 | 1.017 (0.015) | 0.945 (0.015) | 0.019 (0.004) | 0.000 (0.000) | 0.950 (0.007) | 0.031 (0.005) | 2.24 |
| 30 | 0.01 | 1.007 (0.015) | 0.936 (0.015) | 0.018 (0.004) | 0.000 (0.000) | 0.950 (0.007) | 0.032 (0.006) | 2.22 |
| 30 | 0.02 | 0.969 (0.015) | 0.898 (0.015) | 0.013 (0.004) | 0.000 (0.000) | 0.950 (0.007) | 0.037 (0.006) | 2.16 |
| 30 | 0.05 | 0.845 (0.013) | 0.779 (0.013) | 0.006 (0.002) | 0.000 (0.000) | 0.927 (0.008) | 0.067 (0.008) | 1.96 |
| 33 | 0 | 1.023 (0.014) | 0.972 (0.021) | 0.019 (0.004) | 0.000 (0.000) | 0.956 (0.006) | 0.025 (0.005) | 2.08 |
| 33 | 0.01 | 1.012 (0.014) | 0.960 (0.020) | 0.019 (0.004) | 0.000 (0.000) | 0.953 (0.007) | 0.028 (0.005) | 2.06 |
| 33 | 0.02 | 0.973 (0.013) | 0.920 (0.016) | 0.014 (0.004) | 0.000 (0.000) | 0.954 (0.007) | 0.032 (0.006) | 1.99 |
| 33 | 0.05 | 0.845 (0.012) | 0.798 (0.010) | 0.006 (0.002) | 0.000 (0.000) | 0.929 (0.008) | 0.065 (0.008) | 1.80 |
| 36 | 0 | 1.018 (0.014) | 0.951 (0.014) | 0.023 (0.005) | 0.000 (0.000) | 0.942 (0.007) | 0.035 (0.006) | 1.93 |
| 36 | 0.01 | 1.007 (0.013) | 0.940 (0.014) | 0.021 (0.005) | 0.000 (0.000) | 0.942 (0.007) | 0.037 (0.006) | 1.91 |
| 36 | 0.02 | 0.969 (0.013) | 0.904 (0.013) | 0.019 (0.004) | 0.000 (0.000) | 0.936 (0.008) | 0.045 (0.007) | 1.85 |
| 36 | 0.05 | 0.843 (0.012) | 0.782 (0.011) | 0.006 (0.002) | 0.000 (0.000) | 0.913 (0.009) | 0.081 (0.009) | 1.67 |
| 46 | 0 | 1.002 (0.011) | 0.962 (0.011) | 0.017 (0.004) | 0.000 (0.000) | 0.948 (0.007) | 0.035 (0.006) | 1.58 |
| 46 | 0.01 | 0.991 (0.011) | 0.951 (0.011) | 0.016 (0.004) | 0.000 (0.000) | 0.948 (0.007) | 0.036 (0.006) | 1.57 |
| 46 | 0.02 | 0.952 (0.011) | 0.917 (0.011) | 0.009 (0.003) | 0.000 (0.000) | 0.945 (0.007) | 0.046 (0.007) | 1.52 |
| 46 | 0.05 | 0.822 (0.010) | 0.786 (0.012) | 0.003 (0.002) | 0.000 (0.000) | 0.900 (0.009) | 0.097 (0.009) | 1.36 |

### validation_hours arm, percentile interval

| n | F | mean null SR | median null SR | R1′ false-positive | R2′ pass | coverage of 1 | upper < 1 | mean width |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | 1.180 (0.022) | 1.059 (0.016) | 0.023 (0.005) | 0.000 (0.000) | 0.916 (0.009) | 0.061 (0.008) | 2.79 |
| 27 | 0.01 | 1.170 (0.022) | 1.049 (0.017) | 0.023 (0.005) | 0.000 (0.000) | 0.914 (0.009) | 0.063 (0.008) | 2.77 |
| 27 | 0.02 | 1.132 (0.021) | 1.014 (0.018) | 0.020 (0.004) | 0.000 (0.000) | 0.910 (0.009) | 0.070 (0.008) | 2.70 |
| 27 | 0.05 | 1.006 (0.019) | 0.882 (0.018) | 0.017 (0.004) | 0.000 (0.000) | 0.897 (0.010) | 0.086 (0.009) | 2.51 |
| 30 | 0 | 1.180 (0.020) | 1.075 (0.023) | 0.026 (0.005) | 0.000 (0.000) | 0.921 (0.009) | 0.053 (0.007) | 2.61 |
| 30 | 0.01 | 1.169 (0.020) | 1.060 (0.023) | 0.026 (0.005) | 0.000 (0.000) | 0.921 (0.009) | 0.053 (0.007) | 2.59 |
| 30 | 0.02 | 1.129 (0.019) | 1.020 (0.024) | 0.023 (0.005) | 0.000 (0.000) | 0.919 (0.009) | 0.058 (0.007) | 2.51 |
| 30 | 0.05 | 0.995 (0.017) | 0.900 (0.017) | 0.012 (0.003) | 0.000 (0.000) | 0.900 (0.009) | 0.088 (0.009) | 2.30 |
| 33 | 0 | 1.164 (0.018) | 1.073 (0.019) | 0.029 (0.005) | 0.000 (0.000) | 0.932 (0.008) | 0.039 (0.006) | 2.42 |
| 33 | 0.01 | 1.153 (0.018) | 1.060 (0.019) | 0.028 (0.005) | 0.000 (0.000) | 0.933 (0.008) | 0.039 (0.006) | 2.40 |
| 33 | 0.02 | 1.114 (0.017) | 1.021 (0.019) | 0.027 (0.005) | 0.000 (0.000) | 0.929 (0.008) | 0.044 (0.006) | 2.33 |
| 33 | 0.05 | 0.982 (0.015) | 0.895 (0.019) | 0.017 (0.004) | 0.000 (0.000) | 0.911 (0.009) | 0.072 (0.008) | 2.15 |
| 36 | 0 | 1.145 (0.017) | 1.078 (0.017) | 0.018 (0.004) | 0.000 (0.000) | 0.945 (0.007) | 0.037 (0.006) | 2.20 |
| 36 | 0.01 | 1.135 (0.017) | 1.071 (0.018) | 0.018 (0.004) | 0.000 (0.000) | 0.944 (0.007) | 0.038 (0.006) | 2.19 |
| 36 | 0.02 | 1.095 (0.016) | 1.040 (0.021) | 0.015 (0.004) | 0.000 (0.000) | 0.933 (0.008) | 0.052 (0.007) | 2.12 |
| 36 | 0.05 | 0.964 (0.015) | 0.907 (0.016) | 0.008 (0.003) | 0.000 (0.000) | 0.913 (0.009) | 0.079 (0.009) | 1.93 |
| 46 | 0 | 1.140 (0.015) | 1.095 (0.017) | 0.038 (0.006) | 0.000 (0.000) | 0.918 (0.009) | 0.044 (0.006) | 1.85 |
| 46 | 0.01 | 1.129 (0.015) | 1.084 (0.017) | 0.037 (0.006) | 0.000 (0.000) | 0.919 (0.009) | 0.044 (0.006) | 1.84 |
| 46 | 0.02 | 1.091 (0.014) | 1.047 (0.016) | 0.031 (0.005) | 0.000 (0.000) | 0.920 (0.009) | 0.049 (0.007) | 1.78 |
| 46 | 0.05 | 0.961 (0.013) | 0.916 (0.019) | 0.014 (0.004) | 0.000 (0.000) | 0.897 (0.010) | 0.089 (0.009) | 1.62 |

### validation_hours arm, BCa interval

| n | F | mean null SR | median null SR | R1′ false-positive | R2′ pass | coverage of 1 | upper < 1 | mean width |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | 1.180 (0.022) | 1.059 (0.016) | 0.038 (0.006) | 0.000 (0.000) | 0.940 (0.008) | 0.022 (0.005) | 3.09 |
| 27 | 0.01 | 1.170 (0.022) | 1.049 (0.017) | 0.036 (0.006) | 0.000 (0.000) | 0.941 (0.007) | 0.023 (0.005) | 3.06 |
| 27 | 0.02 | 1.132 (0.021) | 1.014 (0.018) | 0.033 (0.006) | 0.000 (0.000) | 0.941 (0.007) | 0.026 (0.005) | 2.96 |
| 27 | 0.05 | 1.006 (0.019) | 0.882 (0.018) | 0.020 (0.004) | 0.000 (0.000) | 0.935 (0.008) | 0.045 (0.007) | 2.67 |
| 30 | 0 | 1.180 (0.020) | 1.075 (0.023) | 0.042 (0.006) | 0.000 (0.000) | 0.935 (0.008) | 0.023 (0.005) | 2.86 |
| 30 | 0.01 | 1.169 (0.020) | 1.060 (0.023) | 0.041 (0.006) | 0.000 (0.000) | 0.935 (0.008) | 0.024 (0.005) | 2.83 |
| 30 | 0.02 | 1.129 (0.019) | 1.020 (0.024) | 0.035 (0.006) | 0.000 (0.000) | 0.939 (0.008) | 0.026 (0.005) | 2.74 |
| 30 | 0.05 | 0.995 (0.017) | 0.900 (0.017) | 0.014 (0.004) | 0.000 (0.000) | 0.942 (0.007) | 0.044 (0.006) | 2.45 |
| 33 | 0 | 1.164 (0.018) | 1.073 (0.019) | 0.039 (0.006) | 0.000 (0.000) | 0.947 (0.007) | 0.014 (0.004) | 2.65 |
| 33 | 0.01 | 1.153 (0.018) | 1.060 (0.019) | 0.038 (0.006) | 0.000 (0.000) | 0.947 (0.007) | 0.015 (0.004) | 2.62 |
| 33 | 0.02 | 1.114 (0.017) | 1.021 (0.019) | 0.031 (0.005) | 0.000 (0.000) | 0.946 (0.007) | 0.023 (0.005) | 2.53 |
| 33 | 0.05 | 0.982 (0.015) | 0.895 (0.019) | 0.013 (0.004) | 0.000 (0.000) | 0.946 (0.007) | 0.041 (0.006) | 2.26 |
| 36 | 0 | 1.145 (0.017) | 1.078 (0.017) | 0.033 (0.006) | 0.000 (0.000) | 0.951 (0.007) | 0.016 (0.004) | 2.40 |
| 36 | 0.01 | 1.135 (0.017) | 1.071 (0.018) | 0.032 (0.006) | 0.000 (0.000) | 0.952 (0.007) | 0.016 (0.004) | 2.38 |
| 36 | 0.02 | 1.095 (0.016) | 1.040 (0.021) | 0.027 (0.005) | 0.000 (0.000) | 0.953 (0.007) | 0.020 (0.004) | 2.30 |
| 36 | 0.05 | 0.964 (0.015) | 0.907 (0.016) | 0.011 (0.003) | 0.000 (0.000) | 0.949 (0.007) | 0.040 (0.006) | 2.06 |
| 46 | 0 | 1.140 (0.015) | 1.095 (0.017) | 0.045 (0.007) | 0.000 (0.000) | 0.928 (0.008) | 0.027 (0.005) | 2.00 |
| 46 | 0.01 | 1.129 (0.015) | 1.084 (0.017) | 0.039 (0.006) | 0.000 (0.000) | 0.934 (0.008) | 0.027 (0.005) | 1.97 |
| 46 | 0.02 | 1.091 (0.014) | 1.047 (0.016) | 0.034 (0.006) | 0.000 (0.000) | 0.934 (0.008) | 0.032 (0.006) | 1.91 |
| 46 | 0.05 | 0.961 (0.013) | 0.916 (0.019) | 0.018 (0.004) | 0.000 (0.000) | 0.927 (0.008) | 0.055 (0.007) | 1.70 |

## Task 3: selection by the preregistered rule (validation_hours arm)

| n | R1′ FPR pct / BCa, F = 0.01 | F = 0.02 | F = 0.05 | selected F | interval | other reading agrees | F = 0 (pct / BCa) | F = 0 would pass | main-arm FPR at selected |
|---|---|---|---|---|---|---|---|---|---|
| 27 | 0.023 / 0.036 | 0.020 / 0.033 | 0.017 / 0.020 | 0.01 | percentile | True | 0.023 / 0.038 | True | 0.013 |
| 30 | 0.026 / 0.041 | 0.023 / 0.035 | 0.012 / 0.014 | 0.01 | percentile | True | 0.026 / 0.042 | True | 0.016 |
| 33 | 0.028 / 0.038 | 0.027 / 0.031 | 0.017 / 0.013 | 0.01 | percentile | True | 0.029 / 0.039 | True | 0.017 |
| 36 | 0.018 / 0.032 | 0.015 / 0.027 | 0.008 / 0.011 | 0.01 | percentile | True | 0.018 / 0.033 | True | 0.017 |
| 46 | 0.037 / 0.039 | 0.031 / 0.034 | 0.014 / 0.018 | 0.01 | percentile | True | 0.038 / 0.045 | True | 0.012 |

The rule reads the Monte Carlo point estimate; at 1,000 replicates the SE of a 6% rate is 0.75 points.

## Task 4: power at the selected settings

Injected surge in outage windows, hours −2..+1, x per 100,000 customers out. 'Injected O/E' = mean over replicates of (O_out + injected) / E_out at F = 0 (the development null outage O/E is about 1).

| n | F | interval | arm | x | injected O/E | median SR | R1′ power | R2′ power |
|---|---|---|---|---|---|---|---|---|
| 27 | 0.01 | percentile | main | 0.47 | 5.2 | 4.95 | 0.969 (0.005) | 0.325 (0.015) |
| 27 | 0.01 | percentile | main | 0.94 | 9.4 | 8.91 | 1.000 (0.000) | 0.910 (0.009) |
| 27 | 0.01 | percentile | main | 1.43 | 13.8 | 13.13 | 1.000 (0.000) | 0.993 (0.003) |
| 27 | 0.01 | percentile | validation_hours | 0.47 | 5.1 | 5.18 | 0.976 (0.005) | 0.323 (0.015) |
| 27 | 0.01 | percentile | validation_hours | 0.94 | 9.1 | 9.21 | 1.000 (0.000) | 0.899 (0.010) |
| 27 | 0.01 | percentile | validation_hours | 1.43 | 13.2 | 13.55 | 1.000 (0.000) | 0.994 (0.002) |
| 30 | 0.01 | percentile | main | 0.47 | 5.2 | 4.94 | 0.990 (0.003) | 0.337 (0.015) |
| 30 | 0.01 | percentile | main | 0.94 | 9.4 | 9.09 | 1.000 (0.000) | 0.941 (0.007) |
| 30 | 0.01 | percentile | main | 1.43 | 13.8 | 13.31 | 1.000 (0.000) | 0.998 (0.001) |
| 30 | 0.01 | percentile | validation_hours | 0.47 | 5.1 | 5.23 | 0.983 (0.004) | 0.371 (0.015) |
| 30 | 0.01 | percentile | validation_hours | 0.94 | 9.1 | 9.36 | 1.000 (0.000) | 0.941 (0.007) |
| 30 | 0.01 | percentile | validation_hours | 1.43 | 13.4 | 13.74 | 1.000 (0.000) | 0.999 (0.001) |
| 33 | 0.01 | percentile | main | 0.47 | 5.2 | 5.03 | 0.996 (0.002) | 0.373 (0.015) |
| 33 | 0.01 | percentile | main | 0.94 | 9.3 | 8.96 | 1.000 (0.000) | 0.954 (0.007) |
| 33 | 0.01 | percentile | main | 1.43 | 13.7 | 13.24 | 1.000 (0.000) | 1.000 (0.000) |
| 33 | 0.01 | percentile | validation_hours | 0.47 | 5.1 | 5.27 | 0.995 (0.002) | 0.401 (0.015) |
| 33 | 0.01 | percentile | validation_hours | 0.94 | 9.1 | 9.45 | 1.000 (0.000) | 0.955 (0.007) |
| 33 | 0.01 | percentile | validation_hours | 1.43 | 13.4 | 13.82 | 1.000 (0.000) | 0.999 (0.001) |
| 36 | 0.01 | percentile | main | 0.47 | 5.2 | 5.01 | 0.998 (0.001) | 0.402 (0.016) |
| 36 | 0.01 | percentile | main | 0.94 | 9.4 | 8.99 | 1.000 (0.000) | 0.975 (0.005) |
| 36 | 0.01 | percentile | main | 1.43 | 13.7 | 13.32 | 1.000 (0.000) | 0.999 (0.001) |
| 36 | 0.01 | percentile | validation_hours | 0.47 | 5.0 | 5.21 | 0.997 (0.002) | 0.401 (0.015) |
| 36 | 0.01 | percentile | validation_hours | 0.94 | 9.1 | 9.44 | 1.000 (0.000) | 0.967 (0.006) |
| 36 | 0.01 | percentile | validation_hours | 1.43 | 13.3 | 14.00 | 1.000 (0.000) | 0.999 (0.001) |
| 46 | 0.01 | percentile | main | 0.47 | 5.2 | 5.05 | 1.000 (0.000) | 0.504 (0.016) |
| 46 | 0.01 | percentile | main | 0.94 | 9.4 | 8.99 | 1.000 (0.000) | 0.996 (0.002) |
| 46 | 0.01 | percentile | main | 1.43 | 13.8 | 13.23 | 1.000 (0.000) | 1.000 (0.000) |
| 46 | 0.01 | percentile | validation_hours | 0.47 | 5.1 | 5.26 | 1.000 (0.000) | 0.506 (0.016) |
| 46 | 0.01 | percentile | validation_hours | 0.94 | 9.1 | 9.36 | 1.000 (0.000) | 0.994 (0.002) |
| 46 | 0.01 | percentile | validation_hours | 1.43 | 13.3 | 13.91 | 1.000 (0.000) | 1.000 (0.000) |

Reference magnitudes (diagnostics.md D3, hours −2..+1; B1/B2 exploratory, post-unseal): excess per 100k (O − E) DEV 1.429, B1 0.940, B2 1.195; outage O/E DEV 12.28, B1 13.46, B2 19.33. On the development pseudo-windows an injection of 0.94 per 100k (B1's per-100k excess) gives a mean outage O/E of about 9, below B1's 13.46, because B1's windows had fewer expected rescues per customer out (E_out 13.45 over about 17.8 million customers out vs 37.94 over 30.0 million in development); B1's 13.5 in O/E terms corresponds to about 1.43 per 100k here. The draft's phrase 'B1, 13.5 outage O/E' should say which of the two scales the power statement uses.

## Task 4: power, every setting

### main arm

| n | F | interval | R1′ x=0.47 | R2′ x=0.47 | R1′ x=0.94 | R2′ x=0.94 | R1′ x=1.43 | R2′ x=1.43 |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | percentile | 0.970 | 0.328 | 1.000 | 0.913 | 1.000 | 0.993 |
| 27 | 0 | BCa | 0.972 | 0.329 | 1.000 | 0.890 | 1.000 | 0.989 |
| 27 | 0.01 | percentile | 0.969 | 0.325 | 1.000 | 0.910 | 1.000 | 0.993 |
| 27 | 0.01 | BCa | 0.969 | 0.322 | 1.000 | 0.894 | 1.000 | 0.990 |
| 27 | 0.02 | percentile | 0.969 | 0.295 | 1.000 | 0.898 | 1.000 | 0.992 |
| 27 | 0.02 | BCa | 0.965 | 0.286 | 1.000 | 0.875 | 1.000 | 0.986 |
| 27 | 0.05 | percentile | 0.946 | 0.170 | 1.000 | 0.815 | 1.000 | 0.988 |
| 27 | 0.05 | BCa | 0.931 | 0.158 | 0.999 | 0.783 | 1.000 | 0.979 |
| 30 | 0 | percentile | 0.990 | 0.343 | 1.000 | 0.941 | 1.000 | 0.998 |
| 30 | 0 | BCa | 0.984 | 0.355 | 1.000 | 0.926 | 1.000 | 0.995 |
| 30 | 0.01 | percentile | 0.990 | 0.337 | 1.000 | 0.941 | 1.000 | 0.998 |
| 30 | 0.01 | BCa | 0.983 | 0.345 | 1.000 | 0.920 | 1.000 | 0.994 |
| 30 | 0.02 | percentile | 0.988 | 0.299 | 1.000 | 0.934 | 1.000 | 0.998 |
| 30 | 0.02 | BCa | 0.981 | 0.298 | 1.000 | 0.918 | 1.000 | 0.993 |
| 30 | 0.05 | percentile | 0.977 | 0.168 | 1.000 | 0.872 | 1.000 | 0.995 |
| 30 | 0.05 | BCa | 0.956 | 0.151 | 1.000 | 0.840 | 1.000 | 0.984 |
| 33 | 0 | percentile | 0.995 | 0.386 | 1.000 | 0.960 | 1.000 | 1.000 |
| 33 | 0 | BCa | 0.996 | 0.388 | 1.000 | 0.957 | 1.000 | 0.999 |
| 33 | 0.01 | percentile | 0.996 | 0.373 | 1.000 | 0.954 | 1.000 | 1.000 |
| 33 | 0.01 | BCa | 0.994 | 0.372 | 1.000 | 0.954 | 1.000 | 0.999 |
| 33 | 0.02 | percentile | 0.994 | 0.334 | 1.000 | 0.946 | 1.000 | 0.999 |
| 33 | 0.02 | BCa | 0.991 | 0.322 | 1.000 | 0.942 | 1.000 | 0.998 |
| 33 | 0.05 | percentile | 0.986 | 0.196 | 1.000 | 0.892 | 1.000 | 0.999 |
| 33 | 0.05 | BCa | 0.975 | 0.179 | 1.000 | 0.875 | 1.000 | 0.994 |
| 36 | 0 | percentile | 0.998 | 0.412 | 1.000 | 0.976 | 1.000 | 0.999 |
| 36 | 0 | BCa | 0.996 | 0.422 | 1.000 | 0.963 | 1.000 | 0.999 |
| 36 | 0.01 | percentile | 0.998 | 0.402 | 1.000 | 0.975 | 1.000 | 0.999 |
| 36 | 0.01 | BCa | 0.996 | 0.413 | 1.000 | 0.962 | 1.000 | 0.999 |
| 36 | 0.02 | percentile | 0.997 | 0.358 | 1.000 | 0.971 | 1.000 | 0.999 |
| 36 | 0.02 | BCa | 0.993 | 0.369 | 1.000 | 0.953 | 1.000 | 0.998 |
| 36 | 0.05 | percentile | 0.992 | 0.198 | 1.000 | 0.911 | 1.000 | 0.998 |
| 36 | 0.05 | BCa | 0.981 | 0.187 | 1.000 | 0.897 | 1.000 | 0.994 |
| 46 | 0 | percentile | 1.000 | 0.515 | 1.000 | 0.997 | 1.000 | 1.000 |
| 46 | 0 | BCa | 1.000 | 0.529 | 1.000 | 0.993 | 1.000 | 1.000 |
| 46 | 0.01 | percentile | 1.000 | 0.504 | 1.000 | 0.996 | 1.000 | 1.000 |
| 46 | 0.01 | BCa | 1.000 | 0.513 | 1.000 | 0.993 | 1.000 | 1.000 |
| 46 | 0.02 | percentile | 1.000 | 0.447 | 1.000 | 0.997 | 1.000 | 1.000 |
| 46 | 0.02 | BCa | 1.000 | 0.458 | 1.000 | 0.993 | 1.000 | 1.000 |
| 46 | 0.05 | percentile | 1.000 | 0.235 | 1.000 | 0.965 | 1.000 | 1.000 |
| 46 | 0.05 | BCa | 0.998 | 0.235 | 1.000 | 0.955 | 1.000 | 1.000 |

### validation_hours arm

| n | F | interval | R1′ x=0.47 | R2′ x=0.47 | R1′ x=0.94 | R2′ x=0.94 | R1′ x=1.43 | R2′ x=1.43 |
|---|---|---|---|---|---|---|---|---|
| 27 | 0 | percentile | 0.977 | 0.328 | 1.000 | 0.899 | 1.000 | 0.993 |
| 27 | 0 | BCa | 0.974 | 0.339 | 1.000 | 0.886 | 1.000 | 0.986 |
| 27 | 0.01 | percentile | 0.976 | 0.323 | 1.000 | 0.899 | 1.000 | 0.994 |
| 27 | 0.01 | BCa | 0.972 | 0.325 | 1.000 | 0.886 | 1.000 | 0.986 |
| 27 | 0.02 | percentile | 0.973 | 0.300 | 1.000 | 0.887 | 1.000 | 0.994 |
| 27 | 0.02 | BCa | 0.973 | 0.304 | 1.000 | 0.872 | 1.000 | 0.984 |
| 27 | 0.05 | percentile | 0.960 | 0.210 | 1.000 | 0.830 | 1.000 | 0.988 |
| 27 | 0.05 | BCa | 0.949 | 0.190 | 1.000 | 0.784 | 1.000 | 0.973 |
| 30 | 0 | percentile | 0.984 | 0.375 | 1.000 | 0.942 | 1.000 | 0.999 |
| 30 | 0 | BCa | 0.987 | 0.381 | 1.000 | 0.936 | 1.000 | 0.997 |
| 30 | 0.01 | percentile | 0.983 | 0.371 | 1.000 | 0.941 | 1.000 | 0.999 |
| 30 | 0.01 | BCa | 0.987 | 0.366 | 1.000 | 0.934 | 1.000 | 0.997 |
| 30 | 0.02 | percentile | 0.982 | 0.336 | 1.000 | 0.933 | 1.000 | 0.999 |
| 30 | 0.02 | BCa | 0.985 | 0.324 | 1.000 | 0.924 | 1.000 | 0.996 |
| 30 | 0.05 | percentile | 0.974 | 0.196 | 1.000 | 0.888 | 1.000 | 0.996 |
| 30 | 0.05 | BCa | 0.964 | 0.199 | 1.000 | 0.860 | 1.000 | 0.991 |
| 33 | 0 | percentile | 0.995 | 0.410 | 1.000 | 0.955 | 1.000 | 0.999 |
| 33 | 0 | BCa | 0.994 | 0.420 | 1.000 | 0.944 | 1.000 | 0.998 |
| 33 | 0.01 | percentile | 0.995 | 0.401 | 1.000 | 0.955 | 1.000 | 0.999 |
| 33 | 0.01 | BCa | 0.994 | 0.411 | 1.000 | 0.944 | 1.000 | 0.998 |
| 33 | 0.02 | percentile | 0.994 | 0.371 | 1.000 | 0.945 | 1.000 | 0.999 |
| 33 | 0.02 | BCa | 0.993 | 0.371 | 1.000 | 0.939 | 1.000 | 0.998 |
| 33 | 0.05 | percentile | 0.986 | 0.239 | 1.000 | 0.903 | 1.000 | 0.995 |
| 33 | 0.05 | BCa | 0.986 | 0.224 | 1.000 | 0.884 | 1.000 | 0.993 |
| 36 | 0 | percentile | 0.996 | 0.411 | 1.000 | 0.968 | 1.000 | 0.999 |
| 36 | 0 | BCa | 0.995 | 0.439 | 1.000 | 0.960 | 1.000 | 1.000 |
| 36 | 0.01 | percentile | 0.997 | 0.401 | 1.000 | 0.967 | 1.000 | 0.999 |
| 36 | 0.01 | BCa | 0.994 | 0.432 | 1.000 | 0.960 | 1.000 | 1.000 |
| 36 | 0.02 | percentile | 0.996 | 0.360 | 1.000 | 0.962 | 1.000 | 0.999 |
| 36 | 0.02 | BCa | 0.993 | 0.375 | 1.000 | 0.954 | 1.000 | 0.999 |
| 36 | 0.05 | percentile | 0.986 | 0.224 | 1.000 | 0.919 | 1.000 | 0.998 |
| 36 | 0.05 | BCa | 0.984 | 0.233 | 1.000 | 0.907 | 1.000 | 0.997 |
| 46 | 0 | percentile | 1.000 | 0.515 | 1.000 | 0.994 | 1.000 | 1.000 |
| 46 | 0 | BCa | 1.000 | 0.544 | 1.000 | 0.993 | 1.000 | 1.000 |
| 46 | 0.01 | percentile | 1.000 | 0.506 | 1.000 | 0.994 | 1.000 | 1.000 |
| 46 | 0.01 | BCa | 1.000 | 0.535 | 1.000 | 0.993 | 1.000 | 1.000 |
| 46 | 0.02 | percentile | 1.000 | 0.458 | 1.000 | 0.994 | 1.000 | 1.000 |
| 46 | 0.02 | BCa | 1.000 | 0.488 | 1.000 | 0.991 | 1.000 | 1.000 |
| 46 | 0.05 | percentile | 0.999 | 0.294 | 1.000 | 0.972 | 1.000 | 1.000 |
| 46 | 0.05 | BCa | 0.998 | 0.300 | 1.000 | 0.967 | 1.000 | 1.000 |

Monte Carlo SE of a power p is sqrt(p(1 − p)/1000) ≤ 0.016.

## Absolute R2′ (added after peer match v3; replaces SR ≥ 3)

Status: complete. Rule: R2' (absolute): lower 95% bound of A >= 0.25 per 100,000 customers out, A = 1e5 (sum O_out - sum E_out rho_pl) / sum N over hours -2..+1, rho_pl = sum O_pl / sum E_pl, F = 0.01, N = outage-window peak customers out; also reported: lower bound of A > 0. Interval rule: percentile unless its false-positive rate for 'lower bound of A > 0' exceeds 6% and BCa's does not (validation_hours arm, F = 0.01, per n). Same replicates, bootstrap weights and injected counts as the SR calibration above (SR recomputed identically in every replicate: True). Code `v2_cal_abs.py`, functions `v2_measures.py`.

### Quotable paragraph (absolute R2′)

R2′ (materiality, absolute; replaces the ratio rule before freezing): the lower 95% bound of the placebo-adjusted excess A ≥ 0.25 rescues per 100,000 customers out in hours −2..+1, i.e. one excess rescue per 400,000-customer outage in the first four hours. A = 10^5 × (ΣO_out − ΣE_out × ρ_pl) / ΣN, ρ_pl = ΣO_pl / ΣE_pl over the block's placebo windows, E floored at 0.01 per window, N = outage-window peak customers out. Development A = 1.43 [1.01, 2.06] per 100,000 (percentile; 14.3 per million). Calibration on the same A1.8 placebo-onset null replicates as R1′ (1,000 × 2,000 event resamples; ranges over 27–36 events): the interval is percentile by the rule; A > 0 whenever SR > 1 (finite ratios), so with the percentile interval 'lower bound of A > 0' is in effect R1′ (same decision in 9,999 of the 10,000 null replicates across both arms and 27–46 events). In L's held-out-hours arm the lower bound of A exceeds 0 in 1.8–2.8% and reaches 0.25 in 0.0% of no-effect replicates (in-sample arm: > 0 in 1.4–1.7%), and the interval covers 0 in 91.4–94.4%. Power in the held-out arm (Poisson counts injected into the outage windows): R2′ 46.9–58.7% at 0.47 per 100,000, 98.5–99.9% at 0.94 (B1's size) and 100.0% at 1.43 (development); lower bound > 0: 97.7–99.7%, 100.0% and 100.0%. Source: `experiments/derived/confirm-v2/calibration/c1-calibration.json` (absolute_R2).

### Development A (D3 inputs and bootstrap, seed 20268229)

| F | A per 100k | percentile | BCa | ρ_pl |
|---|---|---|---|---|
| 0.01 | 1.431 | [1.013, 2.062] | [1.012, 2.058] | 0.972 |
| 0 | 1.432 | [1.014, 2.062] | [1.013, 2.059] | 0.976 |

### Interval selection (validation_hours arm, F = 0.01)

| n | 'lower > 0' FPR percentile | BCa | interval |
|---|---|---|---|
| 27 | 0.023 | 0.041 | percentile |
| 30 | 0.026 | 0.047 | percentile |
| 33 | 0.028 | 0.044 | percentile |
| 36 | 0.018 | 0.034 | percentile |
| 46 | 0.037 | 0.050 | percentile |

### No-effect null, F = 0.01

| arm | n | interval | mean A | median A | sd A | lower > 0 | lower ≥ 0.25 | coverage of 0 | upper < 0 |
|---|---|---|---|---|---|---|---|---|---|
| main | 27 | percentile | -0.004 | -0.005 | 0.057 | 0.014 (0.004) | 0.000 (0.000) | 0.923 (0.008) | 0.063 (0.008) |
| main | 27 | BCa | -0.004 | -0.005 | 0.057 | 0.018 (0.004) | 0.000 (0.000) | 0.934 (0.008) | 0.048 (0.007) |
| main | 30 | percentile | -0.005 | -0.008 | 0.052 | 0.016 (0.004) | 0.000 (0.000) | 0.922 (0.008) | 0.062 (0.008) |
| main | 30 | BCa | -0.005 | -0.008 | 0.052 | 0.020 (0.004) | 0.000 (0.000) | 0.931 (0.008) | 0.049 (0.007) |
| main | 33 | percentile | -0.004 | -0.005 | 0.049 | 0.017 (0.004) | 0.000 (0.000) | 0.934 (0.008) | 0.049 (0.007) |
| main | 33 | BCa | -0.004 | -0.005 | 0.049 | 0.019 (0.004) | 0.000 (0.000) | 0.943 (0.007) | 0.038 (0.006) |
| main | 36 | percentile | -0.005 | -0.007 | 0.047 | 0.017 (0.004) | 0.000 (0.000) | 0.918 (0.009) | 0.065 (0.008) |
| main | 36 | BCa | -0.005 | -0.007 | 0.047 | 0.022 (0.005) | 0.000 (0.000) | 0.926 (0.008) | 0.052 (0.007) |
| main | 46 | percentile | -0.005 | -0.005 | 0.039 | 0.012 (0.003) | 0.000 (0.000) | 0.937 (0.008) | 0.051 (0.007) |
| main | 46 | BCa | -0.005 | -0.005 | 0.039 | 0.016 (0.004) | 0.000 (0.000) | 0.939 (0.008) | 0.045 (0.007) |
| validation_hours | 27 | percentile | 0.008 | 0.005 | 0.065 | 0.023 (0.005) | 0.000 (0.000) | 0.914 (0.009) | 0.063 (0.008) |
| validation_hours | 27 | BCa | 0.008 | 0.005 | 0.065 | 0.041 (0.006) | 0.000 (0.000) | 0.918 (0.009) | 0.041 (0.006) |
| validation_hours | 30 | percentile | 0.009 | 0.008 | 0.060 | 0.026 (0.005) | 0.000 (0.000) | 0.923 (0.008) | 0.051 (0.007) |
| validation_hours | 30 | BCa | 0.009 | 0.008 | 0.060 | 0.047 (0.007) | 0.000 (0.000) | 0.909 (0.009) | 0.044 (0.006) |
| validation_hours | 33 | percentile | 0.010 | 0.006 | 0.055 | 0.028 (0.005) | 0.000 (0.000) | 0.933 (0.008) | 0.039 (0.006) |
| validation_hours | 33 | BCa | 0.010 | 0.006 | 0.055 | 0.044 (0.006) | 0.000 (0.000) | 0.927 (0.008) | 0.029 (0.005) |
| validation_hours | 36 | percentile | 0.008 | 0.008 | 0.051 | 0.018 (0.004) | 0.000 (0.000) | 0.944 (0.007) | 0.038 (0.006) |
| validation_hours | 36 | BCa | 0.008 | 0.008 | 0.051 | 0.034 (0.006) | 0.000 (0.000) | 0.941 (0.007) | 0.025 (0.005) |
| validation_hours | 46 | percentile | 0.008 | 0.009 | 0.048 | 0.037 (0.006) | 0.000 (0.000) | 0.919 (0.009) | 0.044 (0.006) |
| validation_hours | 46 | BCa | 0.008 | 0.009 | 0.048 | 0.050 (0.007) | 0.000 (0.000) | 0.915 (0.009) | 0.035 (0.006) |

### Power, F = 0.01 (target = injected excess per 100k on the rows used)

| arm | n | interval | x | mean target | median A | lower > 0 | lower ≥ 0.25 (R2′) | coverage of target |
|---|---|---|---|---|---|---|---|---|
| main | 27 | percentile | 0.47 | 0.469 | 0.466 | 0.969 (0.005) | 0.486 (0.016) | 0.917 (0.009) |
| main | 27 | percentile | 0.94 | 0.937 | 0.933 | 1.000 (0.000) | 0.995 (0.002) | 0.932 (0.008) |
| main | 27 | percentile | 1.43 | 1.426 | 1.409 | 1.000 (0.000) | 1.000 (0.000) | 0.933 (0.008) |
| main | 27 | BCa | 0.47 | 0.469 | 0.466 | 0.983 (0.004) | 0.527 (0.016) | 0.926 (0.008) |
| main | 27 | BCa | 0.94 | 0.937 | 0.933 | 1.000 (0.000) | 0.998 (0.001) | 0.949 (0.007) |
| main | 27 | BCa | 1.43 | 1.426 | 1.409 | 1.000 (0.000) | 1.000 (0.000) | 0.933 (0.008) |
| main | 30 | percentile | 0.47 | 0.469 | 0.462 | 0.990 (0.003) | 0.532 (0.016) | 0.928 (0.008) |
| main | 30 | percentile | 0.94 | 0.937 | 0.938 | 1.000 (0.000) | 0.997 (0.002) | 0.923 (0.008) |
| main | 30 | percentile | 1.43 | 1.426 | 1.410 | 1.000 (0.000) | 1.000 (0.000) | 0.923 (0.008) |
| main | 30 | BCa | 0.47 | 0.469 | 0.462 | 0.992 (0.003) | 0.585 (0.016) | 0.931 (0.008) |
| main | 30 | BCa | 0.94 | 0.937 | 0.938 | 1.000 (0.000) | 0.997 (0.002) | 0.925 (0.008) |
| main | 30 | BCa | 1.43 | 1.426 | 1.410 | 1.000 (0.000) | 1.000 (0.000) | 0.933 (0.008) |
| main | 33 | percentile | 0.47 | 0.469 | 0.460 | 0.996 (0.002) | 0.576 (0.016) | 0.921 (0.009) |
| main | 33 | percentile | 0.94 | 0.937 | 0.922 | 1.000 (0.000) | 0.998 (0.001) | 0.923 (0.008) |
| main | 33 | percentile | 1.43 | 1.426 | 1.420 | 1.000 (0.000) | 1.000 (0.000) | 0.935 (0.008) |
| main | 33 | BCa | 0.47 | 0.469 | 0.460 | 0.996 (0.002) | 0.608 (0.015) | 0.928 (0.008) |
| main | 33 | BCa | 0.94 | 0.937 | 0.922 | 1.000 (0.000) | 0.999 (0.001) | 0.931 (0.008) |
| main | 33 | BCa | 1.43 | 1.426 | 1.420 | 1.000 (0.000) | 1.000 (0.000) | 0.941 (0.007) |
| main | 36 | percentile | 0.47 | 0.469 | 0.464 | 0.998 (0.001) | 0.595 (0.016) | 0.929 (0.008) |
| main | 36 | percentile | 0.94 | 0.937 | 0.936 | 1.000 (0.000) | 0.998 (0.001) | 0.932 (0.008) |
| main | 36 | percentile | 1.43 | 1.426 | 1.421 | 1.000 (0.000) | 1.000 (0.000) | 0.923 (0.008) |
| main | 36 | BCa | 0.47 | 0.469 | 0.464 | 0.999 (0.001) | 0.650 (0.015) | 0.940 (0.008) |
| main | 36 | BCa | 0.94 | 0.937 | 0.936 | 1.000 (0.000) | 1.000 (0.000) | 0.942 (0.007) |
| main | 36 | BCa | 1.43 | 1.426 | 1.421 | 1.000 (0.000) | 1.000 (0.000) | 0.928 (0.008) |
| main | 46 | percentile | 0.47 | 0.469 | 0.462 | 1.000 (0.000) | 0.719 (0.014) | 0.943 (0.007) |
| main | 46 | percentile | 0.94 | 0.937 | 0.929 | 1.000 (0.000) | 1.000 (0.000) | 0.932 (0.008) |
| main | 46 | percentile | 1.43 | 1.426 | 1.415 | 1.000 (0.000) | 1.000 (0.000) | 0.927 (0.008) |
| main | 46 | BCa | 0.47 | 0.469 | 0.462 | 1.000 (0.000) | 0.767 (0.013) | 0.945 (0.007) |
| main | 46 | BCa | 0.94 | 0.937 | 0.929 | 1.000 (0.000) | 1.000 (0.000) | 0.945 (0.007) |
| main | 46 | BCa | 1.43 | 1.426 | 1.415 | 1.000 (0.000) | 1.000 (0.000) | 0.932 (0.008) |
| validation_hours | 27 | percentile | 0.47 | 0.469 | 0.475 | 0.977 (0.005) | 0.469 (0.016) | 0.922 (0.008) |
| validation_hours | 27 | percentile | 0.94 | 0.937 | 0.935 | 1.000 (0.000) | 0.985 (0.004) | 0.906 (0.009) |
| validation_hours | 27 | percentile | 1.43 | 1.426 | 1.432 | 1.000 (0.000) | 1.000 (0.000) | 0.920 (0.009) |
| validation_hours | 27 | BCa | 0.47 | 0.469 | 0.475 | 0.990 (0.003) | 0.536 (0.016) | 0.927 (0.008) |
| validation_hours | 27 | BCa | 0.94 | 0.937 | 0.935 | 1.000 (0.000) | 0.989 (0.003) | 0.915 (0.009) |
| validation_hours | 27 | BCa | 1.43 | 1.426 | 1.432 | 1.000 (0.000) | 1.000 (0.000) | 0.934 (0.008) |
| validation_hours | 30 | percentile | 0.47 | 0.469 | 0.478 | 0.983 (0.004) | 0.540 (0.016) | 0.933 (0.008) |
| validation_hours | 30 | percentile | 0.94 | 0.937 | 0.946 | 1.000 (0.000) | 0.999 (0.001) | 0.926 (0.008) |
| validation_hours | 30 | percentile | 1.43 | 1.426 | 1.431 | 1.000 (0.000) | 1.000 (0.000) | 0.937 (0.008) |
| validation_hours | 30 | BCa | 0.47 | 0.469 | 0.478 | 0.992 (0.003) | 0.588 (0.016) | 0.938 (0.008) |
| validation_hours | 30 | BCa | 0.94 | 0.937 | 0.946 | 1.000 (0.000) | 0.999 (0.001) | 0.929 (0.008) |
| validation_hours | 30 | BCa | 1.43 | 1.426 | 1.431 | 1.000 (0.000) | 1.000 (0.000) | 0.942 (0.007) |
| validation_hours | 33 | percentile | 0.47 | 0.468 | 0.478 | 0.995 (0.002) | 0.587 (0.016) | 0.938 (0.008) |
| validation_hours | 33 | percentile | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 0.996 (0.002) | 0.923 (0.008) |
| validation_hours | 33 | percentile | 1.43 | 1.425 | 1.440 | 1.000 (0.000) | 1.000 (0.000) | 0.935 (0.008) |
| validation_hours | 33 | BCa | 0.47 | 0.468 | 0.478 | 0.997 (0.002) | 0.645 (0.015) | 0.942 (0.007) |
| validation_hours | 33 | BCa | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 0.998 (0.001) | 0.926 (0.008) |
| validation_hours | 33 | BCa | 1.43 | 1.425 | 1.440 | 1.000 (0.000) | 1.000 (0.000) | 0.943 (0.007) |
| validation_hours | 36 | percentile | 0.47 | 0.468 | 0.471 | 0.997 (0.002) | 0.582 (0.016) | 0.936 (0.008) |
| validation_hours | 36 | percentile | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 0.999 (0.001) | 0.937 (0.008) |
| validation_hours | 36 | percentile | 1.43 | 1.425 | 1.438 | 1.000 (0.000) | 1.000 (0.000) | 0.924 (0.008) |
| validation_hours | 36 | BCa | 0.47 | 0.468 | 0.471 | 0.997 (0.002) | 0.656 (0.015) | 0.948 (0.007) |
| validation_hours | 36 | BCa | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 0.999 (0.001) | 0.940 (0.008) |
| validation_hours | 36 | BCa | 1.43 | 1.425 | 1.438 | 1.000 (0.000) | 1.000 (0.000) | 0.923 (0.008) |
| validation_hours | 46 | percentile | 0.47 | 0.469 | 0.472 | 1.000 (0.000) | 0.723 (0.014) | 0.913 (0.009) |
| validation_hours | 46 | percentile | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 1.000 (0.000) | 0.931 (0.008) |
| validation_hours | 46 | percentile | 1.43 | 1.426 | 1.431 | 1.000 (0.000) | 1.000 (0.000) | 0.940 (0.008) |
| validation_hours | 46 | BCa | 0.47 | 0.469 | 0.472 | 1.000 (0.000) | 0.778 (0.013) | 0.919 (0.009) |
| validation_hours | 46 | BCa | 0.94 | 0.937 | 0.943 | 1.000 (0.000) | 1.000 (0.000) | 0.929 (0.008) |
| validation_hours | 46 | BCa | 1.43 | 1.426 | 1.431 | 1.000 (0.000) | 1.000 (0.000) | 0.947 (0.007) |

F = 0 results are in the JSON (`absolute_R2.runs`). Development secondaries: `dev-secondaries.md`; null-record exclusion: `null-records.json` and `dev-secondaries.md`.

## Calibration at the realised C1 counts (26 primary, 19 null-record sensitivity)

Status: complete.
Calibration rerun at the realised C1 counts (26 primary, 19 null-record sensitivity), same machinery, runs under calibration/c1n/. F and the R1' interval by the preregistered rule at 26; the R2' (absolute) interval by its rule at the selected F. The 19-event sensitivity uses the primary's setting; the rule read at 19 is reported beside it. Same replicates as SR in the A runs: True. Runs: `c1n/runs`, `c1n/replicates`, `c1n/abs/`; code `v2_cal_sim.py`, `v2_cal_abs.py` (V2CAL_RUN_ROOT = c1n), ledger `v2_cal_sim_c1n`, `v2_cal_abs_c1n` and one record per arm and size.

### Quotable paragraph (C1 primary, 26 events)

Calibration at the realised C1 count (26 events; development 2022–2024 data only, `experiments/derived/confirm-v2/calibration/c1-calibration.json`, c1_realised_counts). Same A1.8 placebo-onset null as above (1,000 replicates × 2,000 event resamples at 26 and 19 events, both arms, F ∈ {0, 0.01, 0.02, 0.05}, percentile and BCa). By the preregistered rule, read in L's held-out-hours arm at 26 events, F = 0.01 with the percentile interval (the other reading of the rule agrees), and the percentile interval for A. No-effect replicates, held-out arm: R1′ (lower bound of SR > 1) false-positive rate 2.7% (other interval type 3.6%; in-sample arm 1.5%), the SR interval covers 1 in 91.7% (upper bound below 1 in 5.6%), median null SR 1.05; R2′ (lower bound of A ≥ 0.25 per 100,000) passes in 0.0% (in-sample arm 0.0%), the lower bound of A exceeds 0 in 2.6%, and the A interval covers 0 in 91.9%. Power (held-out arm, Poisson counts injected into the outage windows in hours −2..+1): R1′ 96.8%, 100.0% and 100.0% at x = 0.47, 0.94 (B1's excess) and 1.43 per 100,000 customers out (development); R2′ 47.6%, 98.8% and 100.0%. The pseudo-events are development events; the power figures assume C1 windows with development-like expected counts and sizes.

### Quotable paragraph (null-record sensitivity, 19 events)

Null-record sensitivity (19 events), at the primary's setting (F = 0.01, percentile for SR, percentile for A); the rule read at 19 events gives the same setting. No-effect replicates, held-out arm: R1′ (lower bound of SR > 1) false-positive rate 2.6% (other interval type 3.5%; in-sample arm 1.0%), the SR interval covers 1 in 90.2% (upper bound below 1 in 7.0%), median null SR 1.04; R2′ (lower bound of A ≥ 0.25 per 100,000) passes in 0.0% (in-sample arm 0.0%), the lower bound of A exceeds 0 in 2.6%, and the A interval covers 0 in 92.1%. Power (held-out arm, Poisson counts injected into the outage windows in hours −2..+1): R1′ 88.9%, 99.5% and 99.7% at x = 0.47, 0.94 (B1's excess) and 1.43 per 100,000 customers out (development); R2′ 35.4%, 94.0% and 99.7%. The pseudo-events are development events; the power figures assume C1 windows with development-like expected counts and sizes.

### Selection by the preregistered rule (validation_hours arm)

| n | R1′ FPR pct / BCa, F = 0.01 | F = 0.02 | F = 0.05 | F = 0 | selected F | SR interval | other reading agrees | A 'lower > 0' FPR pct / BCa at selected F | A interval |
|---|---|---|---|---|---|---|---|---|---|
| 26 | 0.027 / 0.036 | 0.023 / 0.031 | 0.021 / 0.023 | 0.029 / 0.038 | 0.01 | percentile | True | 0.026 / 0.039 | percentile |
| 19 | 0.026 / 0.035 | 0.020 / 0.029 | 0.013 / 0.021 | 0.026 / 0.035 | 0.01 | percentile | True | 0.026 / 0.037 | percentile |

### At the primary's setting

| n | arm | R1′ FPR | coverage of SR = 1 | median null SR | R2′ FPR | A lower > 0 | coverage of A = 0 | R1′ x=0.47 | R1′ x=0.94 | R1′ x=1.43 | R2′ x=0.47 | R2′ x=0.94 | R2′ x=1.43 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 26 | main | 0.015 (0.004) | 0.904 (0.009) | 0.96 | 0.000 (0.000) | 0.016 (0.004) | 0.905 (0.009) | 0.981 | 0.999 | 0.999 | 0.455 | 0.989 | 1.000 |
| 26 | validation_hours | 0.027 (0.005) | 0.917 (0.009) | 1.05 | 0.000 (0.000) | 0.026 (0.005) | 0.919 (0.009) | 0.968 | 1.000 | 1.000 | 0.476 | 0.988 | 1.000 |
| 19 | main | 0.010 (0.003) | 0.897 (0.010) | 0.92 | 0.000 (0.000) | 0.011 (0.003) | 0.906 (0.009) | 0.882 | 0.996 | 1.000 | 0.342 | 0.938 | 0.999 |
| 19 | validation_hours | 0.026 (0.005) | 0.902 (0.009) | 1.04 | 0.000 (0.000) | 0.026 (0.005) | 0.921 (0.009) | 0.889 | 0.995 | 0.997 | 0.354 | 0.940 | 0.997 |

### Every setting, no-effect null (R1′ FPR, coverage of 1; R2′ FPR, A lower > 0, coverage of 0)

| arm | n | F | interval | R1′ FPR | coverage of 1 | R2′ FPR | A lower > 0 | coverage of A = 0 |
|---|---|---|---|---|---|---|---|---|
| main | 26 | 0 | percentile | 0.015 (0.004) | 0.909 (0.009) | 0.000 (0.000) | 0.016 (0.004) | 0.911 (0.009) |
| main | 26 | 0 | BCa | 0.015 (0.004) | 0.953 (0.007) | 0.000 (0.000) | 0.022 (0.005) | 0.925 (0.008) |
| main | 26 | 0.01 | percentile | 0.015 (0.004) | 0.904 (0.009) | 0.000 (0.000) | 0.016 (0.004) | 0.905 (0.009) |
| main | 26 | 0.01 | BCa | 0.014 (0.004) | 0.952 (0.007) | 0.000 (0.000) | 0.021 (0.005) | 0.924 (0.008) |
| main | 26 | 0.02 | percentile | 0.013 (0.004) | 0.896 (0.010) | 0.000 (0.000) | 0.014 (0.004) | 0.897 (0.010) |
| main | 26 | 0.02 | BCa | 0.013 (0.004) | 0.946 (0.007) | 0.000 (0.000) | 0.019 (0.004) | 0.916 (0.009) |
| main | 26 | 0.05 | percentile | 0.008 (0.003) | 0.866 (0.011) | 0.000 (0.000) | 0.009 (0.003) | 0.868 (0.011) |
| main | 26 | 0.05 | BCa | 0.005 (0.002) | 0.922 (0.008) | 0.000 (0.000) | 0.007 (0.003) | 0.895 (0.010) |
| main | 19 | 0 | percentile | 0.010 (0.003) | 0.898 (0.010) | 0.000 (0.000) | 0.011 (0.003) | 0.907 (0.009) |
| main | 19 | 0 | BCa | 0.012 (0.003) | 0.936 (0.008) | 0.000 (0.000) | 0.011 (0.003) | 0.926 (0.008) |
| main | 19 | 0.01 | percentile | 0.010 (0.003) | 0.897 (0.010) | 0.000 (0.000) | 0.011 (0.003) | 0.906 (0.009) |
| main | 19 | 0.01 | BCa | 0.010 (0.003) | 0.937 (0.008) | 0.000 (0.000) | 0.011 (0.003) | 0.926 (0.008) |
| main | 19 | 0.02 | percentile | 0.006 (0.002) | 0.894 (0.010) | 0.000 (0.000) | 0.007 (0.003) | 0.901 (0.009) |
| main | 19 | 0.02 | BCa | 0.010 (0.003) | 0.932 (0.008) | 0.000 (0.000) | 0.009 (0.003) | 0.923 (0.008) |
| main | 19 | 0.05 | percentile | 0.004 (0.002) | 0.861 (0.011) | 0.000 (0.000) | 0.004 (0.002) | 0.875 (0.010) |
| main | 19 | 0.05 | BCa | 0.011 (0.003) | 0.900 (0.009) | 0.000 (0.000) | 0.008 (0.003) | 0.892 (0.010) |
| validation_hours | 26 | 0 | percentile | 0.029 (0.005) | 0.918 (0.009) | 0.000 (0.000) | 0.029 (0.005) | 0.919 (0.009) |
| validation_hours | 26 | 0 | BCa | 0.038 (0.006) | 0.925 (0.008) | 0.000 (0.000) | 0.044 (0.006) | 0.904 (0.009) |
| validation_hours | 26 | 0.01 | percentile | 0.027 (0.005) | 0.917 (0.009) | 0.000 (0.000) | 0.026 (0.005) | 0.919 (0.009) |
| validation_hours | 26 | 0.01 | BCa | 0.036 (0.006) | 0.926 (0.008) | 0.000 (0.000) | 0.039 (0.006) | 0.909 (0.009) |
| validation_hours | 26 | 0.02 | percentile | 0.023 (0.005) | 0.920 (0.009) | 0.000 (0.000) | 0.023 (0.005) | 0.921 (0.009) |
| validation_hours | 26 | 0.02 | BCa | 0.031 (0.005) | 0.930 (0.008) | 0.000 (0.000) | 0.036 (0.006) | 0.911 (0.009) |
| validation_hours | 26 | 0.05 | percentile | 0.021 (0.005) | 0.901 (0.009) | 0.000 (0.000) | 0.021 (0.005) | 0.905 (0.009) |
| validation_hours | 26 | 0.05 | BCa | 0.023 (0.005) | 0.929 (0.008) | 0.000 (0.000) | 0.025 (0.005) | 0.911 (0.009) |
| validation_hours | 19 | 0 | percentile | 0.026 (0.005) | 0.905 (0.009) | 0.000 (0.000) | 0.026 (0.005) | 0.922 (0.008) |
| validation_hours | 19 | 0 | BCa | 0.035 (0.006) | 0.910 (0.009) | 0.000 (0.000) | 0.038 (0.006) | 0.909 (0.009) |
| validation_hours | 19 | 0.01 | percentile | 0.026 (0.005) | 0.902 (0.009) | 0.000 (0.000) | 0.026 (0.005) | 0.921 (0.009) |
| validation_hours | 19 | 0.01 | BCa | 0.035 (0.006) | 0.911 (0.009) | 0.000 (0.000) | 0.037 (0.006) | 0.909 (0.009) |
| validation_hours | 19 | 0.02 | percentile | 0.020 (0.004) | 0.907 (0.009) | 0.000 (0.000) | 0.022 (0.005) | 0.920 (0.009) |
| validation_hours | 19 | 0.02 | BCa | 0.029 (0.005) | 0.913 (0.009) | 0.000 (0.000) | 0.030 (0.005) | 0.914 (0.009) |
| validation_hours | 19 | 0.05 | percentile | 0.013 (0.004) | 0.900 (0.009) | 0.000 (0.000) | 0.014 (0.004) | 0.914 (0.009) |
| validation_hours | 19 | 0.05 | BCa | 0.021 (0.005) | 0.918 (0.009) | 0.000 (0.000) | 0.023 (0.005) | 0.908 (0.009) |

### Every setting, power (R1′ / R2′)

| arm | n | F | interval | x=0.47 | x=0.94 | x=1.43 |
|---|---|---|---|---|---|---|
| main | 26 | 0 | percentile | 0.981 / 0.465 | 0.999 / 0.989 | 0.999 / 1.000 |
| main | 26 | 0 | BCa | 0.975 / 0.517 | 0.999 / 0.994 | 0.999 / 1.000 |
| main | 26 | 0.01 | percentile | 0.981 / 0.455 | 0.999 / 0.989 | 0.999 / 1.000 |
| main | 26 | 0.01 | BCa | 0.975 / 0.511 | 0.999 / 0.993 | 0.999 / 1.000 |
| main | 26 | 0.02 | percentile | 0.975 / 0.447 | 0.999 / 0.988 | 0.999 / 1.000 |
| main | 26 | 0.02 | BCa | 0.970 / 0.491 | 0.999 / 0.993 | 0.999 / 1.000 |
| main | 26 | 0.05 | percentile | 0.949 / 0.371 | 0.999 / 0.985 | 0.999 / 1.000 |
| main | 26 | 0.05 | BCa | 0.931 / 0.392 | 0.999 / 0.990 | 0.999 / 1.000 |
| main | 19 | 0 | percentile | 0.880 / 0.344 | 0.996 / 0.937 | 1.000 / 0.999 |
| main | 19 | 0 | BCa | 0.874 / 0.381 | 0.994 / 0.954 | 1.000 / 0.999 |
| main | 19 | 0.01 | percentile | 0.882 / 0.342 | 0.996 / 0.938 | 1.000 / 0.999 |
| main | 19 | 0.01 | BCa | 0.874 / 0.375 | 0.994 / 0.953 | 1.000 / 0.999 |
| main | 19 | 0.02 | percentile | 0.876 / 0.337 | 0.996 / 0.933 | 1.000 / 0.998 |
| main | 19 | 0.02 | BCa | 0.858 / 0.354 | 0.995 / 0.951 | 1.000 / 0.998 |
| main | 19 | 0.05 | percentile | 0.832 / 0.277 | 0.996 / 0.923 | 0.999 / 0.997 |
| main | 19 | 0.05 | BCa | 0.815 / 0.290 | 0.989 / 0.941 | 1.000 / 0.998 |
| validation_hours | 26 | 0 | percentile | 0.970 / 0.482 | 1.000 / 0.988 | 1.000 / 1.000 |
| validation_hours | 26 | 0 | BCa | 0.964 / 0.530 | 1.000 / 0.992 | 1.000 / 1.000 |
| validation_hours | 26 | 0.01 | percentile | 0.968 / 0.476 | 1.000 / 0.988 | 1.000 / 1.000 |
| validation_hours | 26 | 0.01 | BCa | 0.963 / 0.529 | 1.000 / 0.992 | 1.000 / 1.000 |
| validation_hours | 26 | 0.02 | percentile | 0.963 / 0.463 | 1.000 / 0.987 | 1.000 / 1.000 |
| validation_hours | 26 | 0.02 | BCa | 0.959 / 0.517 | 1.000 / 0.991 | 1.000 / 1.000 |
| validation_hours | 26 | 0.05 | percentile | 0.944 / 0.418 | 1.000 / 0.978 | 1.000 / 1.000 |
| validation_hours | 26 | 0.05 | BCa | 0.935 / 0.446 | 1.000 / 0.988 | 1.000 / 1.000 |
| validation_hours | 19 | 0 | percentile | 0.889 / 0.363 | 0.996 / 0.940 | 0.997 / 0.997 |
| validation_hours | 19 | 0 | BCa | 0.873 / 0.406 | 0.993 / 0.961 | 0.997 / 0.998 |
| validation_hours | 19 | 0.01 | percentile | 0.889 / 0.354 | 0.995 / 0.940 | 0.997 / 0.997 |
| validation_hours | 19 | 0.01 | BCa | 0.870 / 0.403 | 0.992 / 0.958 | 0.997 / 0.998 |
| validation_hours | 19 | 0.02 | percentile | 0.879 / 0.346 | 0.995 / 0.937 | 0.998 / 0.994 |
| validation_hours | 19 | 0.02 | BCa | 0.863 / 0.389 | 0.993 / 0.956 | 0.998 / 0.997 |
| validation_hours | 19 | 0.05 | percentile | 0.853 / 0.299 | 0.994 / 0.924 | 0.998 / 0.994 |
| validation_hours | 19 | 0.05 | BCa | 0.831 / 0.336 | 0.990 / 0.944 | 0.998 / 0.996 |

Pseudo-events are development events (A1.8), so the null and power figures carry development window structure (about 3.5 outage windows per event; E_out ≈ 0.13 per 100,000 customers out over hours −2..+1). C1 has 62 outage windows over 26 events (2.4 per event) and E_out 3.54 over 2.92 million customers out (0.12 per 100,000), with 27 of 62 outage windows below E = 0.01 (development: 115 of 508).

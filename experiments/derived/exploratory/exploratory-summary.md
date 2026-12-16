# EXPLORATORY analyses X1-X7 (development data only)

**EXPLORATORY. Development data only (2022-2024 pilot events; 2020-2021 and 2025 exposure-only in X7). Informs the confirmatory preregistration; not confirmatory evidence.**

Plan: `research/exploratory-plan.md`. Code: `experiments/code/exploratory.py`. Primary instrument G (pilot rule); T and L alongside. Intervals: 2,000 event-bootstrap resamples (percentile). Outcome counts were read only at the 2022-2024 pilot analysis-window rows; 2020-2021 and 2025 enter X7 through EAGLE-I exposure only.
Generated 2026-09-29T22:48:37Z.

Rows: 37,148 E1 rows over 150 events and 283 counties (E1 G beta_on reproduced: True).

## X1 Magnitude

| instrument | beta_on per 10k onset3 per h | excess per million newly-out customers | total onset-attributable excess (analysis rows) |
|---|---|---|---|
| T | 0.0130 [0.0049, 0.0420] | 3.90 [1.46, 12.59] | 183.4 [68.4, 591.6] |
| G | 0.0133 [0.0050, 0.0430] | 3.99 [1.50, 12.91] | 187.5 [70.6, 606.6] |
| L | 0.0131 [0.0047, 0.0433] | 3.94 [1.40, 12.99] | 185.1 [65.7, 610.7] |

Newly-out customers in the analysis windows: 46,796,956 (sum onset3 / newly-out = 3.013). Observed excess (G) over all analysis rows 776.2 [571.8, 1016.5] = intercept 590.4 + onset 187.5 + stock -1.7.
Observed excess (G) by window segment: pre_onset_-6_-1h 265.1 over 3,107 county-hours (0.0853/h vs mean mu 0.0190); 0_23h 430.6 over 12,420 county-hours (0.0347/h vs mean mu 0.0166); 24_47h 55.3 over 12,188 county-hours (0.0045/h vs mean mu 0.0158); 48h_plus 25.2 over 9,433 county-hours (0.0027/h vs mean mu 0.0164).
Extrapolated to all 226 pilot events' episode counties (77,372,096 newly-out customers; analysis windows hold 63.2%): 308.7 [116.3, 998.5] NFIRS-reporting-equivalent rescues (G). assumes every episode county reports like a reporting-adequate county at the pooled rate; NFIRS is voluntary, so this is an NFIRS-reporting-equivalent upper-scope figure, not a national count.

## X2 Elevator exposure (u_c = units in >= 20-unit structures per EAGLE-I customer)

283 counties; u_c median 0.058, 10-90% [0.026, 0.164], max 2.87 (2 counties > 1); correlation with share20 0.37.

| instrument | onset3 x u_c alone (per 10k units/h) | onset3 x u_c with onset3 | onset3 with onset3 x u_c |
|---|---|---|---|
| T | 0.0892 [0.0290, 0.3185] | 0.1199 [-0.0212, 0.4379] | -0.0055 [-0.0238, 0.0158] |
| G | 0.0909 [0.0295, 0.3261] | 0.1206 [-0.0240, 0.4418] | -0.0053 [-0.0239, 0.0167] |
| L | 0.0900 [0.0276, 0.3272] | 0.1209 [-0.0258, 0.4468] | -0.0055 [-0.0243, 0.0164] |

Held-out Poisson deviance differences (negative = better than onset3 alone):

| comparison | instrument | leave-one-event-out delta [95% CI] | events better | 10-fold delta |
|---|---|---|---|---|
| B_onset_x_uc_minus_A_onset | T | 47.69 [-71.10, 176.22] | 36% | 33.47 |
| B_onset_x_uc_minus_A_onset | G | 140.86 [-25.61, 402.53] | 29% | 109.38 |
| B_onset_x_uc_minus_A_onset | L | 100.05 [-29.19, 276.00] | 29% | 83.54 |
| C_both_minus_A_onset | T | 180.69 [26.86, 353.22] | 36% | 158.42 |
| C_both_minus_A_onset | G | 189.10 [55.06, 348.66] | 27% | 223.61 |
| C_both_minus_A_onset | L | 202.36 [59.07, 371.09] | 28% | 183.09 |
| A_onset_minus_base | T | -475.77 [-934.70, 109.27] | 73% | -352.79 |
| A_onset_minus_base | G | -355.68 [-607.89, -31.81] | 85% | -304.22 |
| A_onset_minus_base | L | -311.86 [-617.22, 126.58] | 85% | -253.27 |

Held-out predictions below 1e-6 were floored (G): A_onset 32 rows (1 with y > 0; deviance 54.0; events [1154]); B_onset_x_uc 62 rows (4 with y > 0; deviance 159.3; events [1154]); C_both 62 rows (3 with y > 0; deviance 105.3; events [809, 1154, 1216]).
Sensitivity floor 0.1 x mu (G): B - A delta 71.19 [-28.51, 180.95]; C - A 161.12 [44.38, 289.26].
Sensitivity with u_c main effect (G): B - A delta 135.68 [10.16, 314.45].
Sensitivity u_c <= 1 (G): B - A delta 140.88 [-25.60, 402.58].

## X3 Tiers of u_c

| tier | u_c range | counties | events | newly-out share | excess per 100k newly-out, G | T | L |
|---|---|---|---|---|---|---|---|
| tertile_1_low | [0.010, 0.045] | 95 | 67 | 14.2% | 0.295 [0.118, 0.628] | 0.310 | 0.294 |
| tertile_2_mid | [0.046, 0.081] | 94 | 93 | 33.6% | 0.201 [0.068, 0.980] | 0.187 | 0.203 |
| tertile_3_high | [0.082, 2.866] | 94 | 100 | 52.2% | 0.446 [0.140, 1.838] | 0.437 | 0.438 |
| top_decile | [0.164, 2.866] | 29 | 44 | 30.3% | 0.385 [0.093, 2.378] | 0.377 | 0.375 |

Tertile 3 minus tertile 1 (G): 0.150 [-0.099, 1.409] per 100k newly-out customers.

## X4 Event distribution

First-24 h excess (G) summed over 150 events: 430.6 [306.6, 575.7]; top five events 132.3 = 30.7% of the net total (29.7% of positive excess); 98 events positive, 51 negative; 11 events reach half the net total. Top-5 events carry 36.1% of first-24 h newly-out customers.

| event | start (UTC) | states | counties | newly-out 24 h | observed | expected (G) | excess (G) |
|---|---|---|---|---|---|---|---|
| 1216 | 2024-09-26 21:00:00 | FL,GA,IN,KY,NC,OH,SC,TN,VA,WV | 41 | 2,798,318 | 59 | 17.5 | 41.5 |
| 720 | 2022-12-23 12:00:00 | AL,KY,NC,SC,TN,VA | 13 | 383,676 | 31 | 3.0 | 28.0 |
| 660 | 2022-09-28 13:00:00 | FL | 19 | 4,250,308 | 36 | 12.6 | 23.4 |
| 1227 | 2024-10-09 20:00:00 | FL | 18 | 3,401,506 | 40 | 19.5 | 20.5 |
| 1250 | 2024-11-20 00:00:00 | WA | 2 | 731,757 | 23 | 4.2 | 18.8 |

Leave-one-event-out beta_on (G): 0.0108 to 0.0282 (-18.9% to +112.4% of 0.0133); min when dropping event 1102. Dropping the five most influential events: 0.0072; dropping the top-5 first-24 h events: 0.0104. T: 0.0107-0.0277; L: 0.0107-0.0284.

Onset3 leverage (share of centered sum of squares) and beta_on without the event (G): event 1154 (LA,TX, 2024-07-08) 55.0% -> 0.0282; event 1227 (FL, 2024-10-09) 8.5% -> 0.0134; event 660 (FL, 2022-09-28) 6.3% -> 0.0136; event 1232 (FL, 2024-10-12) 5.5% -> 0.0142; event 1102 (LA,TX, 2024-05-16) 4.0% -> 0.0108.

## X5 Time of day (local clock band of the increment)

| band | newly-out share | per million newly-out, G | diff vs 12-18, G | T | L |
|---|---|---|---|---|---|
| 00-06 | 20.0% | 0.22 [-0.60, 2.06] | -4.31 [-19.97, -0.13] | 0.46 | 0.22 |
| 06-12 | 25.1% | 3.16 [2.10, 9.72] | -1.37 [-13.14, 2.18] | 3.09 | 2.92 |
| 12-18 | 23.5% | 4.53 [0.32, 20.32] | +0.00 [0.00, 0.00] | 4.56 | 4.77 |
| 18-24 | 31.4% | 5.83 [1.10, 23.16] | +1.30 [-8.88, 10.71] | 5.55 | 5.79 |

## X6 Lag profile (excess in hour k after onset, per million newly-out customers)

| lag | G | T | L |
|---|---|---|---|
| 0 | 3.19 [1.85, 8.94] | 3.20 | 3.15 |
| 1 | 0.95 [-0.01, 3.88] | 0.80 | 0.92 |
| 2 | -0.05 [-0.42, 1.30] | 0.02 | -0.05 |
| 3 | 0.50 [-0.56, 0.76] | 0.50 | 0.52 |
| 4 | -0.22 [-0.45, 0.38] | -0.18 | -0.20 |
| 5 | -0.51 [-0.86, 0.12] | -0.58 | -0.47 |

Cumulative lags 0-5 (G): 3.85 [1.46, 12.40] per million; lags 0-2: 4.09 [1.49, 13.33]; V1-implied 6 h: 3.77.

### X6 diagnostic: leads -3..-1 h added (not a planned estimand)

added after the X1 window-segment breakdown showed excess peaking 1 h before the county's recorded episode onset; diagnostic for EAGLE-I recording delay, not a planned X6 estimand.

| hour from recorded onset | observed | expected (G) | excess (G) | newly-out customers |
|---|---|---|---|---|
| -6 | 16 | 9.6 | 6.4 | 197,214 |
| -5 | 14 | 9.7 | 4.3 | 365,183 |
| -4 | 22 | 9.8 | 12.2 | 363,498 |
| -3 | 32 | 9.9 | 22.1 | 630,528 |
| -2 | 74 | 10.0 | 64.0 | 1,059,520 |
| -1 | 166 | 10.0 | 156.0 | 2,950,375 |
| 0 | 150 | 9.8 | 140.2 | 11,347,328 |
| 1 | 82 | 9.5 | 72.5 | 5,153,476 |
| 2 | 46 | 9.0 | 37.0 | 2,247,717 |
| 3 | 37 | 8.6 | 28.4 | 1,807,343 |

| lag (h; negative = newly-out recorded after the rescue hour) | per million, G | T | L |
|---|---|---|---|
| -3 | 1.12 [-0.48, 3.98] | 1.07 | 1.14 |
| -2 | 1.12 [0.02, 3.38] | 1.15 | 1.14 |
| -1 | 2.87 [1.23, 10.02] | 2.79 | 2.83 |
| 0 | 2.49 [1.56, 5.71] | 2.51 | 2.46 |
| 1 | 0.52 [-0.31, 3.51] | 0.38 | 0.50 |
| 2 | -0.07 [-0.57, 0.78] | -0.00 | -0.08 |
| 3 | 0.13 [-0.52, 0.46] | 0.12 | 0.15 |
| 4 | -0.57 [-0.92, 0.12] | -0.51 | -0.55 |
| 5 | -0.42 [-1.01, 0.02] | -0.49 | -0.38 |

Cumulative leads 1-3 (G): 5.12 [2.64, 16.53]; leads + lags 0-5: 7.19 [3.52, 22.79] per million.

## X7 Power for confirmation (exposure only)

2020-2021: pilot-definition events {'2020': 62, '2021': 60}; with >= 1 eligible county {'2020': 50, '2021': 42}; 326 county windows, 204 unique eligible counties; eligible county-years {'2020': 471, '2021': 415}; 22,374 design rows (22,374 with a G prediction); rows overlapping pilot windows: 0.
2025: 231 events, 66 pilot-definition, 46 with >= 1 eligible county; 97 county windows, 81 unique eligible counties (1 not in the pilot panel); 509 eligible county-years from 2024 aggregates; 35 counties with >= 12 type-353 in 2024 lack a 2024 all-incident pull (eligibility unknown). Checks: {'pilot_definition_2024_events_in_2024_2025_rebuild': 92, 'pilot_2024_events': 92, 'eligibility_rule_reimplementation_agreement_2024': 1.0, 'gap_hours_2024_2025': 10}.

Power columns: effect = pilot estimate / half of it / pilot lower bound (G).

| block | events | coefficient | pilot width | design-scaled width | resampling width (median) | power, design-scaled | power, resampling | power, normal approx. |
|---|---|---|---|---|---|---|---|---|
| pilot_self_check | 150 | beta_on | 0.0380 | 0.0380 | 0.0381 (0.0143) | 0.78 / 0.45 / 0.40 | 0.80 / 0.44 / 0.39 | 0.28 / 0.11 / 0.08 |
| pilot_self_check | 150 | onset3 x u_c (with onset3) | 0.4658 | 0.4658 | 0.4668 (0.1460) | 0.45 / 0.31 / 0.18 | 0.40 / 0.30 / 0.16 | 0.17 / 0.08 / 0.05 |
| pilot_self_check | 150 | onset3 x u_c (alone) | 0.2966 | 0.2966 | 0.2969 (0.0994) | 0.70 / 0.42 / 0.38 | 0.72 / 0.43 / 0.39 | 0.23 / 0.09 / 0.07 |
| block_2020_2021 | 92 | beta_on | 0.0380 | 0.0898 | 0.0484 (0.0156) | 0.41 / 0.35 / 0.34 | 0.61 / 0.45 / 0.41 | 0.09 / 0.06 / 0.06 |
| block_2020_2021 | 92 | onset3 x u_c (with onset3) | 0.4658 | 0.0688 | 0.5530 (0.1618) | 1.00 / 1.00 / 0.05 | 0.40 / 0.31 / 0.17 | 1.00 / 0.93 / 0.28 |
| block_2020_2021 | 92 | onset3 x u_c (alone) | 0.2966 | 0.1177 | 0.3284 (0.1356) | 1.00 / 0.87 / 0.57 | 0.52 / 0.47 / 0.45 | 0.86 / 0.33 / 0.17 |
| block_2025 | 46 | beta_on | 0.0380 | 0.0595 | 0.0772 (0.0242) | 0.51 / 0.38 / 0.36 | 0.54 / 0.42 / 0.39 | 0.14 / 0.07 / 0.06 |
| block_2025 | 46 | onset3 x u_c (with onset3) | 0.4658 | 1.0299 | 0.7482 (0.1895) | 0.30 / 0.26 / 0.19 | 0.32 / 0.25 / 0.16 | 0.07 / 0.06 / 0.05 |
| block_2025 | 46 | onset3 x u_c (alone) | 0.2966 | 0.9118 | 0.5151 (0.2063) | 0.39 / 0.37 / 0.37 | 0.53 / 0.41 / 0.37 | 0.07 / 0.05 / 0.05 |
| combined_2020_2021_2025 | 138 | beta_on | 0.0380 | 0.0496 | 0.0415 (0.0148) | 0.60 / 0.40 / 0.37 | 0.70 / 0.44 / 0.41 | 0.18 / 0.08 / 0.07 |
| combined_2020_2021_2025 | 138 | onset3 x u_c (with onset3) | 0.4658 | 0.0684 | 0.4954 (0.1597) | 1.00 / 1.00 / 0.05 | 0.41 / 0.30 / 0.16 | 1.00 / 0.93 / 0.28 |
| combined_2020_2021_2025 | 138 | onset3 x u_c (alone) | 0.2966 | 0.1167 | 0.3110 (0.1056) | 1.00 / 0.88 / 0.57 | 0.63 / 0.46 / 0.44 | 0.86 / 0.33 / 0.17 |

power = probability the block's 95% interval excludes 0 when the true coefficient is the pilot estimate, half of it, or the pilot lower bound. Replicates (design-scaled pilot bootstrap, or stratified resamples) are shifted exactly to the assumed effect; a replicate's interval = estimate - (median - 2.5th pct) to estimate + (97.5th pct - median) of the replicate distribution. The normal approximation (SE = width/3.92) is reported only as power_normal_approx: it gives 0.28 for the pilot itself although the pilot interval excludes 0, because the pilot bootstrap is strongly right-skewed. All methods assume block events resemble pilot events (same size strata or same residual variation per unit of design) and NFIRS reporting like the pilot's.

Interaction projections restricted to u_c <= 1 (u_c > 1 (more >= 20-unit housing units than EAGLE-I modelled customers) marks an implausibly small MCC denominator; Henderson NC (u_c 60) dominated the 2020-2021 interaction design, so these projections drop counties with u_c > 1 in pilot and blocks; counties with u_c > 1: {'pilot': 3, 'block_2020_2021': [37063, 37089, 37119, 37129, 37183], 'block_2025': [37063, 37119]}):

| block | events | coefficient | pilot width | design-scaled width | resampling width | power, design-scaled | power, resampling |
|---|---|---|---|---|---|---|---|
| pilot_self_check | 150 | onset3 x u_c (with onset3) | 0.4659 | 0.4659 | 0.4668 | 0.45 / 0.31 / 0.18 | 0.40 / 0.30 / 0.16 |
| pilot_self_check | 150 | onset3 x u_c (alone) | 0.2966 | 0.2966 | 0.2969 | 0.70 / 0.42 / 0.38 | 0.72 / 0.43 / 0.39 |
| block_2020_2021 | 91 | onset3 x u_c (with onset3) | 0.4659 | 0.8622 | 0.5583 | 0.32 / 0.27 / 0.19 | 0.39 / 0.29 / 0.16 |
| block_2020_2021 | 91 | onset3 x u_c (alone) | 0.2966 | 0.8031 | 0.3356 | 0.39 / 0.37 / 0.37 | 0.53 / 0.47 / 0.45 |
| block_2025 | 46 | onset3 x u_c (with onset3) | 0.4659 | 1.1690 | 0.7618 | 0.29 / 0.25 / 0.20 | 0.32 / 0.24 / 0.16 |
| block_2025 | 46 | onset3 x u_c (alone) | 0.2966 | 0.9406 | 0.5192 | 0.38 / 0.37 / 0.37 | 0.53 / 0.40 / 0.37 |
| combined_2020_2021_2025 | 137 | onset3 x u_c (with onset3) | 0.4659 | 0.6363 | 0.5053 | 0.36 / 0.29 / 0.19 | 0.42 / 0.31 / 0.18 |
| combined_2020_2021_2025 | 137 | onset3 x u_c (alone) | 0.2966 | 0.6107 | 0.3124 | 0.42 / 0.38 / 0.37 | 0.66 / 0.46 / 0.44 |

block_2020_2021 design leverage (share of sum of squares): onset3 Harris, TX ev 317 2021-02-14 13%; Brazoria, TX ev 317 2021-02-14 5%; Wayne, MI ev 418 2021-08-10 4%. onset3 x u_c Henderson, NC (u_c 60.29) ev 166 2020-04-12 51%; Henderson, NC (u_c 60.29) ev 271 2020-10-28 31%; New Hanover, NC (u_c 4.80) ev 222 2020-08-04 12%.

block_2025 design leverage (share of sum of squares): onset3 San Bernardino, CA ev 281 2025-01-09 57%; Ventura, CA ev 280 2025-01-08 37%; Allegheny, PA ev 355 2025-04-29 2%. onset3 x u_c San Bernardino, CA (u_c 0.07) ev 281 2025-01-09 38%; Ventura, CA (u_c 0.07) ev 280 2025-01-08 23%; San Francisco, CA (u_c 0.60) ev 495 2025-12-20 22%.

## Flags and problems

- Leverage: event 1154 (LA,TX, 2024-07-08, Hurricane Beryl) holds 55% of the centered onset3 sum of squares; without it beta_on (G) is 0.0282 vs 0.0133. The pilot bootstrap is bimodal (resamples with or without this event), so percentile intervals, projections and power are all shaped by one event. A leverage-robust confirmatory estimator (for example an event-weighted ratio or a pre-set cap on per-event weight) should be considered.
- Timing: excess (G) is 156 in the hour before the county's recorded episode onset and 140 in the onset hour, with 2,950,375 vs 11,347,328 newly-out customers; consistent with EAGLE-I recording outages about 1 h after they start (in the pilot's Moore County trace the first EAGLE-I rise is at 20:15 local, about an hour after the attack reported just after 19:00), and also with momentary interruptions or the hazard itself preceding the recorded sustained outage; the data here cannot separate these. onset3 (lags 0-2) then misses excess that lands in lead hours, which the E1 intercept absorbs; the confirmatory onset window should be set with this in mind (e.g., include lead 1), decided before any 2020-2021 or 2025 outcome is read.
- Intercept: of 776 observed excess rescues (G) in the analysis rows, the onset term accounts for 188 and the intercept for 590; the pre-onset and first-24 h segments hold most of the intercept part, so 'total excess' and 'onset-attributable excess' differ by a factor of about four.
- u_c denominator: counties with u_c > 1 (EAGLE-I modelled customers implausibly small): pilot 3, 2020-2021 [37063, 37089, 37119, 37129, 37183], 2025 [37063, 37119]; all are North Carolina counties, where EAGLE-I's modelled customer counts are far below housing units (Mecklenburg 28,172 vs 491,721 units; Durham 6,008 vs 149,150; Henderson 24; NC median customers/units 0.50 vs 1.09 nationally). Henderson NC (u_c ~60) alone drives the unrestricted 2020-2021 interaction design. The same undercount affects the pilot's fraction-based episode threshold (10% of customers) and the 0.5% non-outage flag in those counties. The confirmatory u_c needs a robust denominator (e.g., ACS occupied units) or a cap.
- 2025 design: two January 2025 Southern California county-events (San Bernardino, CA 57%, Ventura, CA 37% of the onset3 sum of squares; likely wind/fire de-energization) dominate the 2025 block; 35 counties with >= 12 type-353 in 2024 have no 2024 all-incident pull, so 2025 eligibility is a lower bound until that aggregate query is run.
- Power: the normal approximation fails the pilot self-check (0.28 for a pilot whose interval excludes 0); the design-scaled bootstrap and stratified-resampling projections agree with each other on the pilot (0.78-0.80).
- X2 deviance: held-out predictions below zero were floored; they fall in events [1154] and inflate the onset3 x u_c penalty; the 0.1 x mu floor sensitivity keeps the ranking.


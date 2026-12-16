# OLERS — Supplementary material

This supplement accompanies the camera-ready paper "OLERS, a Framework for Measuring and Forecasting the Surge in Elevator Rescues When the Power Fails". It holds material summarised in the main text. Section numbers in brackets refer to the paper. Every number is filled from the same values registry as the paper.

## S1. Baseline model settings [IV-A]

L used a learning rate of 0.1, at most 500 iterations, 63 leaves, at least 200 rows per leaf and an L2 penalty of 1.0, with early stopping on 10% of rows after 20 rounds. The all-incident lag count includes type 353. Without weather inputs, development A was 1.43.

With the negative binomial variance, L's false-alarm share was 5.1% in held-out weeks and 7.5% in 2024. Under three prespecified alternative variance estimates it ranged from 7.0% to 7.8%. G met the coverage and simulated-onset criteria, and T met coverage. The validation hours were reused after the variance amendment, so passing the amended criteria is not a fresh validation of storm-period performance.

A false alarm is a 79-hour window whose standardized excess z = Σ(y − μ) / (ΣVar)^1/2 exceeds 1.96 in absolute value, where y is observed and μ is expected. Simulated onsets lack storms.

## S2. Post hoc benchmark of expected-count models [IV-B]

A planned and amended benchmark refitted L on the same rows and inputs and fitted nine alternatives. A tuned L tried eight settings on held-out training weeks and chose a learning rate of 0.05, 127 leaves and 100 rows per leaf. Another L used squared-error loss. The others were a Poisson random forest (100 trees on 10% subsamples), a Poisson neural network with two hidden layers (stopped at epoch 3 of 6) and five versions of L, each missing one input group. Each model had its own dispersion estimate. SR and A were computed over hours −2 to +1 for the 147 development events and the 54 events in 2024, with 2,000 resamples. The refitted L reproduced its original predictions over 11.8 million county-hours.

Table S1. Validation and post hoc benchmark of expected-count models

| Model | Deviance | Slope | Coverage | Alarms | SR | A |
|:--|--:|--:|--:|--:|--:|--:|
| Trailing T† | 0.1927 | 0.484 | 0.891 | 10.4% | 10.02 | 1.40 |
| Poisson G | 0.1354 | 0.865 | 0.900 | 5.8% | 13.09 | 1.44 |
| Boosted L | 0.1249 | 0.933 | 0.899 | 6.9% | 12.49 | 1.43 |
| L tuned | 0.1243 | 0.945 | 0.899 | 7.3% | 12.31 | 1.43 |
| L squared | 0.1304 | 0.898 | 0.900 | 6.6% | 13.55 | 1.44 |
| Random forest | 0.1299 | 0.974 | 0.900 | 7.1% | 11.21 | 1.42 |
| Network† | 0.1245 | 0.949 | 0.901 | 4.6% | 11.29 | 1.42 |
| L −weather | 0.1255 | 0.924 | 0.899 | 7.6% | 12.55 | 1.43 |
| L −lags | 0.1342 | 0.854 | 0.899 | 7.3% | 12.66 | 1.43 |
| L −T | 0.1248 | 0.933 | 0.899 | 7.0% | 12.66 | 1.43 |
| L −mean† | 0.1380 | 0.905 | 0.898 | 2.8% | 6.49 | 1.32 |
| L −calendar† | 0.1310 | 0.940 | 0.898 | 10.4% | 11.68 | 1.42 |

Criteria were fixed in advance for T, G and L; the other rows are descriptive. Alarms is the false-alarm share. † means the 95% interval for mean simulated excess excluded zero. A minus sign marks a removed input group: lags are all-incident counts, mean is the county training mean, and calendar is hour of week, day of year, holiday and trend. Deviance is per held-out county-hour. SR and A cover hours −2 to +1 in development. Deviance ranked all twelve models; L and L −T met every other criterion, and each of the other 10 models missed at least one.

Across the twelve models, development A stayed between 1.32 and 1.44 while SR ranged from 6.49 to 13.55; in 2024, A ranged from 1.28 to 1.38 and SR from 8.98 to 24.12. Every model follows equation (3) of the paper (figure file: figures/fig1-excess-ratio-v2.png). This is algebraic stability given fixed counts and outage dose, not validation of exposure classification.

## S3. Evaluation details [V]

The study logs record withholding 2019 test outcomes except for the excluded Manhattan check. T used 2019 non-outage counts computed before the freeze and at least one week from each window. The simulated upward shift under the null for 2020–2021 was 0.189 rescues per 100,000 (Monte Carlo SE 0.006); Test 1 subtracted 0.189 from the 2020–2021 estimate and interval and 0.184 from the pooled estimate and interval, so the unadjusted pooled estimate of 1.54 becomes 1.36. The unshifted 2020–2021 estimate was 3.02.

## S4. Test 2 chronology [V-B]

On 30 September 2026, the study records show the Test 2 rules locked at 09:16:33 UTC, the code-freeze file written at 09:17:08, the manifest digest submitted to OpenTimestamps at 09:18:14, and the recorded analyses starting at 09:19:04 for C1 and 09:19:42 for C2. The calendar services group submissions before recording a commitment on Bitcoin.

The proof commits the 66-line freeze manifest to Bitcoin block 969288. A check on 15 December 2026 retrieved that block's header from two public explorers (blockstream.info and mempool.space). The header hashes to the recorded block hash with valid proof of work, carries the Merkle root recorded in the proof and has a block time of 09:31:14 UTC, 12 minutes 10 seconds after the logged C1 start; the block then had 10,991 confirmations. The replay in Evidence.zip checks that the proof path from the manifest digest ends in that Merkle root. Together these establish that the manifest, including the plan and decision rules, existed no later than 09:31:14 UTC. They do not establish that it existed before 09:19:04 or when outcomes were first seen.

The two analysis-start lock files refer to the same frozen file list. They and the freeze log are self-recorded, not independent access records. All 66 manifest entries were rehashed against the full study tree by the authors; 62 of the 66 files are included unchanged in Evidence.zip, and the inventory explains the other four. The study records describe the dispatch calls as sealed until analysis; first access is not independently verified.

## S5. Calibration and power audit [V-C, VI-E]

Percentile false-positive rates were 2.7% for R1′, 0.0% for R2′ and 5.5% for R3′. Null coverage was 91.7% for C1 and 91.9% for C2. The P value for SR inverts the percentile interval at SR = 1, so it cannot fall much below 0.001.

A post hoc audit (folder paper-icccit/revision/inference-check in Evidence.zip) reproduced 42 archived calibration figures from the saved placebo replicates. For C1 SR, two-sided null coverage was 91.7%, but the lower-bound rule's false-positive rate was 2.7%, close to nominal; most undercoverage was on the upper side. The dispatch rule's false-positive rate was 5.5% (95% binomial CI 4.2%–7.1%) against nominal 2.5%. Multiplying each interval arm until at most 24 of 1,000 placebo replicates missed on that side, and never narrowing an interval, gave C1 SR 8.25–21.03, C1 A 0.90–7.67 and dispatch excess 6.44–25.70. The rule passes held across 18 audit variants; R2′ had the smallest margin (least favourable lower bound 0.37). Split-sample checks passed, but C1 cross-size transport checks failed narrowly and C2 transport could not be assessed. The 2019 comparison expected total was 78.6 against a placebo median of 23.9. We therefore make no corrected-coverage claim. The C2 calibration used 42 onsets and 73 controls, against 71 usable observed controls, and development-placebo calibration does not account for choosing the four-hour window after Test 1.

For Test 1, the 12.45% rate is the false-positive rate of the unshifted BCa interval at 90 events; its null coverage was 87.55%, and 89.65% was the coverage of an injected effect. Saved aggregates do not allow the shifted interval used for R1 to be recalibrated. The Wald pre-trend test rejected at nominal 5% in 47.5%–51.3% of 90-event null samples and 94.5%–95.9% of 47-event samples; no matched 39-event simulation exists for 2025. R2 and R3 fail independently of R4.

In the saved injection simulations, R3′ had 13.4% (11.3%–15.7%) power at 0.94 extra calls per 100,000, and R2′ had 47.6% (44.5%–50.7%) power at 0.47 extra rescues per 100,000. These describe a simulated homogeneous excess, not future power.

## S6. Onset analysis details [VI-B, VI-C]

On average, a 2019 comparison window expected 6.0 times as many rescues as an outage window. The Colorado blizzard supplied 3.6% of dose N. In hours −6 to −3, outage counties recorded 8 rescues against 3.22 expected, and every hour with a rescue had an interval including the comparison level. The seven-day placebo shift had comparison ratio 1.53. With T and G, SR intervals were 9.50–52.57 and 7.71–18.79; NWS-matched A was 2.70. Removing onsets that followed an earlier partial outage left 19 events, with SR 11.75 and A 1.68 (0.72–2.87). Leave-one-event-out stability measures influence, not power or representativeness.

The 302-event check used the C1 estimator with the 0.01 floor; the 155 events outside the development years gave A 1.17 (0.81–1.71).

Dispatch: the simulated false-positive rate of R3′ was 5.5%. At three New York City onsets, dispatchers recorded nine occupied-car calls and six unoccupied-car alarms, with excesses of 21.8 and 16.9 per 100,000. Keeping original start times and restricting to outages with at least 10,000 customers out for four hours gave 14 onsets and 7.25 excess calls per 100,000; 5,000 for eight hours gave 20 and 14.28; 10,000 for eight hours gave 5 and 5.39. These subsets change which outages qualify, not when they start, and five onsets cannot establish a trend with outage size. CAD and NFIRS rates are not directly comparable because their outcomes, thresholds and denominators differ.

## S7. Outage-definition and missing-data sensitivity [VI-D]

For the 12 one-at-a-time rebuilds, 2019 A ranged from 1.38 to 2.89, and 20 of 26 events had controls at 150 km. Test 1 unshifted three-day excess stayed between 2.85 and 3.24 for 2020–2021, and the pooled value ranged from 1.27 to 3.13. The 2025 reporting checks were available for 329 of 539 eligible counties; filtered variants excluded windows without those records. Without the reporting filter, the 2025 estimates ranged from −2.60 to +2.36. These post hoc estimates do not replace the original rules.

For missing data, one-hour carry-forward kept 219 of 222 2019 controls and reported-only means kept 217. Requiring complete 97-hour control reports left six events (A 2.11, 95% CI −0.15 to 9.68). Requiring all 16 onset reports kept 50 outage and 112 comparison windows. In Test 1, the averaging checks and removal of controls affected by national gaps left the unadjusted pooled estimate between 1.50 and 1.56 and dispatch excess between 15.52 and 15.77 per 100,000; the paired restriction lowered the unadjusted pooled estimate from 1.54 to 0.47. These replays keep the original candidate events and clocks, so they cannot find hidden outages or replacement controls.

## S8. Forecast details [VI-F]

Five-fold cross-validation kept each event's counties together. Penalized Poisson regression and boosting estimated a multiplier from the same inputs; direct boosting predicted counts, adding county mean, month, weather and population; the size-only model applied the training rescue rate per customer without power. Relative to outage size alone, the forest reduced deviance by 26%–29% in the 2024, 2023 and leave-one-year-out checks. The 2024 test had 54 events; 2024 also contributed to event-design development and baseline validation.

In 2019 the forest predicted 33.64 rescues against 58 (O/P 1.72, 1.34–1.98); O/P was 1.05 (0.63–1.40) in 2020–2021 and 1.07 (0.62–1.63) in 2025, where the deviance improvement was uncertain (0.91, −0.05 to 2.77). Four of 201 onsets in 2024 and five of 72 in 2025 lacked a fitted county baseline and used a near-zero base; excluding the five 2025 onsets left O/P at 1.07. Only the forest, not L, was trained entirely outside 2020–2021.

Splitting the 433 further onsets at the training median of 20,670 customers out at onset gave O/P of 0.89 and 1.24; splitting by eventual peak (29,168 customers) gave 0.53 and 1.35, though the peak is known only later. Counties with no onset in the forest's training set did not differ clearly from those with one in 2024 (difference in deviance reduction −0.300, 95% CI −1.349 to 0.821); in the additional years the difference was 0.560 (0.030–1.322). L already covered 66 of 70 and 139 of 143 such counties, so this measures counties new to the forest, not transfer to an independent region.

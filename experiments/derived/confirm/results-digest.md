# Confirmatory results digest (B1, B2, pooled)

Written 2026-09-30 by the read-only monitor, after the `c28unseal` chain finished. The monitor did not rerun,
edit or repair anything. Every number below is copied from the runner's JSON outputs. Values are rounded to 4
decimal places (P values to 3 significant figures) unless shown in full. The full-precision value is at the
cited key. Rules: `research/confirmatory-preregistration.md` (R1–R4, A1, A2).

File abbreviations (all under `experiments/derived/confirm/`):

- **B1S** = `B1/block-summary.json`
- **B2S** = `B2/block-summary.json`. The B2 result (the one R2 reads) is under `with_completeness_rule.*`; the
  version reported without the A1.1 rule is under `without_completeness_rule.*`
- **P** = `pooled.json` (pooled B1 + B2; its `per_block` equals B1S and B2S `with_completeness_rule`, checked)
- **CMP** = `B2/completeness.json`; **SR** = `B2/staging-rule-2025.json`; **SC** = `B2/staging-comparators-2025.json`
- **ICF** = `interval-config.json`; **OSF** = `offset-shift.json`

Primary endpoint throughout: event_rho, learned counterfactual L, excess NFIRS 353 per 100,000 customers out,
k = −6..+72. Development value: 2.81 [2.20, 3.60].

## 1. Run status

| step | status line | chain times (UTC; IST) | lock | notes |
|---|---|---|---|---|
| unseal_B1 | `B1 exit 0` | 02:18:26Z–02:33:26Z (07:48:26–08:03:26) | `B1/unseal-lock.json`: status `completed`, repairs 0 | `B1/block-summary.json` `windows_equal_frozen_prep` = true |
| unseal_B2 | `B2 exit 0` | 02:33:26Z–02:44:48Z (08:03:26–08:14:48) | `B2/unseal-lock.json`: status `completed`, repairs 0 | `B2/windows-check.json` `windows_equal_frozen_prep` = true |
| pooled | `pooled exit 0` | 02:44:48Z–02:44:57Z (08:14:48–08:14:57) | — | wrote `pooled.json`, `pooled-summary.md` |

Both locks carry `code_freeze_sha256` = `d5b7a0e23418b1ff9433d871da7224a6fad60a00535bbff1ab4411bd2d74eed4`.
Status lines are in `logs/unseal_chain.status`; times are from `logs/confirm_chain.status`.

## 2. Primary estimate, rule-read interval, P value (A1.11, A2.1, A2.2)

| | B1 | B2 (with A1.1 rule; R2 result) | Pooled B1 + B2 (R3) |
|---|---|---|---|
| events | 90 | 39 | 129 |
| unshifted estimate | 3.0181038526743333 | −3.7839271850603886 | 1.543230065242906 |
| percentile 95% CI | [1.613683466336027, 4.195891130103271] | [−19.692487240907482, 3.161398872938199] | [−1.9438474902441727, 3.55096858754318] |
| BCa 95% CI (unshifted) | [1.9330508636790882, 4.553624295273569] | [−32.22233836000826, 2.181229508075409] | [−3.104549283520478, 3.3304447036924314] |
| A2.2 shift | 0.189 | 0.0 | 0.18391304347826087 |
| shifted estimate | 2.8291038526743333 | (no shift) | 1.359317021764645 |
| **interval the rule reads** | **BCa shifted: [1.7440508636790881, 4.364624295273569]** | **percentile, unshifted: [−19.692487240907482, 3.161398872938199]** | **BCa shifted: [−3.288462326998739, 3.1465316602141704]** |
| interval type key | `primary_interval_method` = `bca` | `primary_interval_method` = `percentile` | `primary_pooled_A1.interval_method` = `bca` |
| P, two-sided (rule interval) | 2.0824602189843227e-09 (A1.11 format: P < .001) | 0.6966516741629185 | 0.4889558240771371 |
| P, unshifted | 2.0824602189843227e-09 | 0.6966516741629185 | 0.43805285127673943 |
| lower bound > 0 | true | false | — |

Keys:

- B1 and B2: B1S / B2S `with_completeness_rule` → `primary_event_rho_L_per_100k_customers_out.est`,
  `primary_ci95_percentile`, `primary_ci95_bca`, `primary_offset_shift_A2_2`, `primary_est_shifted`,
  `primary_ci95_used`, `primary_p_two_sided`, `primary_p_two_sided_unshifted` and `lower_bound_gt_0`.
- Pooled: P `primary_pooled_A1` → `est`, `ci95_percentile`, `ci95_bca`, `offset_shift`, `est_shifted`, `ci95`,
  `p_two_sided`, `p_two_sided_unshifted` and `n_events`.

B2 without the A1.1 rule (47 events; reported, not the result):

- Estimate −2.3831 with percentile [−14.8278, 3.3706] (the interval the rule reads). BCa is [−27.4482, 2.4500].
  P = 0.717; lower > 0 is false.
- Keys: B2S `without_completeness_rule` → `primary_event_rho_L_per_100k_customers_out`, `primary_ci95_bca`,
  `primary_p_two_sided` and `lower_bound_gt_0`.

Pooled with B2 without the rule (137 events):

- Estimate 1.6237, shift 0.187, shifted estimate 1.4367.
- Shifted BCa [−2.8048, 3.0296]; P = 0.455 (unshifted 0.400).
- R3 = false; `verdict_if_rule_not_applied` = `NOT CONFIRMED`.
- Keys: P `B2_without_completeness_rule` → `pooled_primary.{est, offset_shift, est_shifted, ci95, p_two_sided, p_two_sided_unshifted}`,
  `R3` and `verdict_if_rule_not_applied`.

## 3. Pre-trend (R4; joint Wald test, −24..−7 h)

| | joint p | R4 pass | interpretable | level-shift-adjusted estimate [95% CI] |
|---|---|---|---|---|
| B1 | 6.15e-06 | false | false | 1.5908 [0.4068, 2.3893] |
| B2 (rule) | 1.43e-06 | false | false | −4.7628 [−20.9564, 1.7880] |
| B2 (no rule) | 2.88e-05 | false | false | −3.2597 [−16.0800, 2.1487] |
| pooled (not an R4 rule) | 0.0321 | `pass` = false | — | 0.2179 [−3.1414, 2.0025] |

Keys:

- Blocks: B1S / B2S → `R4_pretrend_joint_wald_p_-24_-7`, `R4_pass_p_gt_0.05`, `interpretable` and
  `level_shift_adjusted_per_100k_customers_out`.
- Pooled: P `detail.item3_pooled.event_rho.pretrend.L.{joint_wald_p, pass}` and
  `detail.item3_pooled.event_rho.pooled.L.level_shift_adjusted_per_100k_customers_out`.

## 4. Events, windows, customers out

| | events | outage windows | placebo windows | customers out (sum of peaks) |
|---|---|---|---|---|
| B1 | 90 | 299 | 819 | 17833864.5 |
| B2 (rule) | 39 | 72 | 306 | 4918712.0 |
| B2 (no rule) | 47 | 97 | 389 | 6190772.75 |
| pooled | 129 | not stored as a pooled key | 1125 (A1.4 `placebo_windows_total`) | 22752576.5 |

Keys:

- Blocks: `n_events`, `n_outage_windows`, `n_placebo_windows` and `customers_out_peak_sum`.
- Pooled: P `detail.item3_pooled.event_rho.pooled.{n_events, customers_out_peak_sum}` and
  `A1_4_hazard_matched_placebo_pooled.placebo_windows_total`.

## 5. A1.1 completeness rule (B2)

From CMP:

- Windows: 988, of which 841 kept. Primary outage windows: 97, of which 72 kept. Primary placebo windows: 389, of
  which 306 kept.
- Events: 47 without the rule, 39 with it (`minimum_events` = 8), so `B2_uninformative` = false.
- `national_months_failing_b` = `["2025-12"]`.
- `consequence`: "B2 result (R2, pooled estimands) uses the windows kept by the rule".

Effect on the headline quantities (with the rule, then without it; sections 2, 3 and 13 give the keys):

- B2 primary: −3.7839 [−19.6925, 3.1614], then −2.3831 [−14.8278, 3.3706].
- Pooled rule-read: 1.3593 [−3.2885, 3.1465], then 1.4367 [−2.8048, 3.0296].
- Verdict: NOT CONFIRMED under both.
- Staging rule success: true under both.

## 6. Leave-one-event-out (leverage)

| | LOEO min (event dropped) | LOEO max (event dropped) | median event rate [95% CI] |
|---|---|---|---|
| B1 | 2.2919 (317) | 3.1313 (271) | 1.1079 [0.0438, 1.8695] |
| B2 (rule) | −5.4016 (20250281) | 1.4549 (20250310) | 1.5797 [0.0, 2.7118] |
| B2 (no rule) | −3.1205 (20250281) | 1.7876 (20250310) | 1.8172 [0.0, 2.8663] |
| pooled | 0.7489 (317) | 2.6842 (20250310) | — |

Keys:

- Blocks: `leverage_event_rho_L.loeo_per_100k.{min, max, min_dropped_event, max_dropped_event}` and
  `leverage_event_rho_L.median_event_rate_per_100k`.
- Pooled: P `detail.item3_pooled.event_rho.leverage_robust.L.loeo_per_100k`.

Event 20250310 (OK, TX; start 2025-03-04 11:00 UTC) has `customers_out_share` 0.0314 in B2
(`B2/completeness_rule/item3_did.json` `event_rho.leverage_robust.L.most_influential_events`) and 0.0068 in the
pooled set (P `detail.item3_pooled.event_rho.leverage_robust.L.most_influential_events`).

## 7. Instrument invariance (event_rho, per 100k; flag rule: G or T differs from L by > 25%, pooled)

| | T | G | L |
|---|---|---|---|
| B1 | 3.2306 [1.7511, 4.4520] | 2.9747 [1.5217, 4.1669] | 3.0181 [1.6137, 4.1959] |
| B2 (rule) | 1.2495 [0.5174, 3.0437] | −3.5344 [−18.0101, 2.7951] | −3.7839 [−19.6925, 3.1614] |
| B2 (no rule) | 1.5581 [0.7882, 3.0568] | −2.2748 [−13.7156, 3.0321] | −2.3831 [−14.8278, 3.3706] |
| pooled | 2.8046 | 1.5656 | 1.5432 |

Keys: blocks `instruments_event_rho_per_100k.{T,G,L}`; pooled P `instrument_invariance.pooled_per_100k`.

Pooled flag: `pct_vs_L` is T +81.7343 and G +1.4486, so `instrument_sensitive` = **true** (P `instrument_invariance`).

## 8. Bounds (A1.3) and estimator sensitivities (L, per 100k)

| | observed − expected (no placebo adj.) | eb_rho |
|---|---|---|
| B1 | 2.8584 [1.5068, 4.0304] | 2.8260 [1.4694, 4.0057] |
| B2 (rule) | 1.8664 [0.6032, 4.9768] | 1.6496 [0.4895, 4.4968] |
| B2 (no rule) | 2.0690 [0.9098, 4.4725] | 1.8918 [0.8375, 4.1764] |
| pooled | 2.6439 [1.4990, 3.7540] | 2.5971 [1.4368, 3.7062] |

Keys: blocks
`A1_3_bounds.{observed_minus_expected_no_placebo_adjustment_L_per_100k, eb_rho_L_per_100k}`; pooled
`A1_3_bounds_pooled`. Development values: 2.59 and 2.88.

Estimator sensitivities. Keys: blocks `estimators_L_per_100k`, `sensitivities_L_per_100k`; pooled
`estimator_sensitivity_L_per_100k`.

| | pooled_rho | no DQ rule, event_rho | no DQ rule, eb_rho | 150 km radius, event_rho | 150 km radius, eb_rho |
|---|---|---|---|---|---|
| B1 | 2.8198 [1.4563, 3.9944] | 2.9748 [1.6205, 4.1019] | 2.7711 [1.4510, 3.9257] | 2.8469 [1.3973, 4.0669] | 2.8489 [1.4219, 4.0624] |
| B2 (rule) | 1.6551 [0.4921, 4.4817] | −3.7364 [−19.3873, 3.0636] | 1.6541 [0.5302, 4.2914] | 1.4065 [0.4746, 3.5145] | 1.5600 [0.4402, 4.1205] |
| pooled | 2.5758 [1.4249, 3.6935] | 1.5579 [−1.8014, 3.5316] | 2.5598 [1.4030, 3.6235] | 2.5459 [1.3304, 3.6536] | 2.6062 [1.3811, 3.7015] |

## 9. A1.4 hazard-matched placebo (event_rho, L; reported, not a claim rule)

| | estimate [95% CI] |
|---|---|
| B1 | 3.0018 [1.7109, 4.0433] |
| B2 (rule) | −3.3525 [−20.0052, 4.5660] |
| B2 (no rule) | −2.0859 [−14.0617, 3.9578] |
| pooled | 1.6224 [−2.0029, 3.5583] |

Keys: blocks `A1_4_hazard_matched_event_rho_L`; pooled `A1_4_hazard_matched_placebo_pooled.event_rho.L`.

Pooled matching details:

- 129 events: 104 warned and 25 not warned.
- Placebo windows: 1125 in total, of which 690 kept (497 warned).
- 24 events had no placebo window left after matching.

## 10. Decision rules and verdict (P `decision_rules`)

| rule | value | reads |
|---|---|---|
| R1 (B1 lower > 0) | `R1_B1_lower_gt_0` = **true** | B1 shifted BCa lower 1.7441 |
| R2 (B2 lower > 0) | `R2_B2_lower_gt_0` = **false** | B2 percentile lower −19.6925 |
| R3 (pooled lower ≥ 1.0) | `R3_pooled_lower_ge_1.0` = **false** | pooled shifted BCa lower −3.2885 |
| R4 (pre-trend p > 0.05, each block) | `R4_pretrend_p_gt_0.05` = {B1: **false**, B2: **false**} | p 6.15e-06 and 1.43e-06 |

The remaining fields in P `decision_rules`:

- `intervals_used`: B1 `bca`, B2 `percentile`, pooled `bca`.
- `B2_uninformative_A1_1` = false.
- `blocks_failing_R1_R2_R4` = [B1, B2].

**VERDICT (as computed): `NOT CONFIRMED`** (P `decision_rules.verdict`).

Check against the rules as written: CONFIRMED needs R1–R4 all to pass. PARTIAL needs exactly one block to fail
R1, R2 or R4, with R3 passing. Here both blocks fail (B1 on R4; B2 on R2 and R4) and R3 fails, so the text also
gives NOT CONFIRMED. This is consistent.

## 11. Secondary claims in the A1.5 fixed sequence (P `A1_5_fixed_sequence_claims`)

| step | quantity (pooled) | criterion met | claim made |
|---|---|---|---|
| S1 density gradient T3 − T1 (event_rho, L; not shifted) | 0.7958 [−7.7631, 4.2101] | false | **false** |
| S2 no-active-warning events (n = 25 ≥ 10; shifted BCa) | 0.7422 [−0.2463, 2.2772] | false | **false** |
| S3 EMS 321 (Gm, eb_rho; not shifted, not calibrated) | 25.7092 [10.0512, 38.8403]; pre-trend p 0.1744, pass = true | **true** | **false** (S1 not claimed) |
| S4 two-clock | 353 share (k −6..23) 1.2524 [−10.2766, 8.9487]; 321 share (k 24..72) 0.5770 [0.2315, 0.7109] | false | **false** |

Keys:

- S1: P `density_gradient_T3_minus_T1_event_rho_L`.
- S2: P `no_active_warning.estimate_event_rho_L.{est_shifted, ci95}`. Unshifted: 0.9261 [−0.0624, 2.4611]
  (`est`, `ci95_unshifted`).
- S3: P `ems_321_eb_rho_Gm.{per_100k_customers_out, pretrend}`.
- S4: P `two_clock_A1_6`. Development values: 0.86 and 0.83.

Supporting detail:

- **S1 per block** (`density_T3_minus_T1_event_rho_per_100k.L`): B1 3.3443 [0.8789, 4.5411]; B2 (rule) −23.1094
  [−73.0984, 6.3366].
- **S2 composition**: B1 contributes 18 no-warning events and B2 (rule) 7 (`no_active_warning_events`).
- **S2 A1.9 sensitivity** (red-flag warnings ignored): 28 events; shifted 0.6938 [−0.2177, 1.9827], unshifted
  0.8777 [−0.0338, 2.1666] (P `no_active_warning.A1_9_red_flag_ignored.estimate_event_rho_L`).
- **S3 per block** (`ems_321.eb_rho`):
  - B1: 24.5947 [6.1201, 39.5818]; pre-trend p 0.7850, pass = true; 65 events.
  - B2 (rule): 31.9048 [0.9071, 64.5427]; pre-trend p 1.96e-10, pass = false; 27 events.
- **Reporting-drift diagnostics** (S3): B1S `drift` covers 2019–2022 national, state and county totals. B2S
  `with_completeness_rule.drift` gives national `n_all` 32747952.0 (2024) and 30013322.0 (2025), and the county
  321 `total_ratio` for 2024→2025 of 0.9036.

## 12. Rescue-unit-hours (descriptive; event_rho, L, per 100k)

B1: 3.1009 [1.2467, 4.6579]. B2 (rule): −14.0063 [−65.6477, 3.9705]. B2 (no rule): −10.5688 [−47.2797, 3.4886].
Key: `rescue_unit_hours_event_rho_per_100k.L`. The runner computes no pooled rescue-unit-hours; `pooled.json`
carries them per block only.

## 13. Staging rule (B2, scored once) and A1.7 comparators

The frozen rule is scored at SR. It uses `rule_sha256` `40db277b…5792c`, which matches the preregistration. The
scoring covers 72 county onsets in 39 events; 4 onsets in 3 counties had no frozen cmean and were scored
excess-only.

`success_criteria` (quoted from SR): "O/E 95% CI contains 1 AND the triggered-minus-non-triggered share
difference has a 95% CI above 0".

| population | triggered | triggered O/E [95% CI] | share difference [95% CI] | rule succeeds |
|---|---|---|---|---|
| with rule (SR) | 12 | 0.3700 [0.0690, 1.1589] (observed 15.0 vs predicted 40.5433) | 0.4833 [0.0584, 0.8013] | **true** |
| without rule | 16 | 0.4373 [0.1245, 1.1266] | 0.5023 [0.1774, 0.7714] | true |

Keys: `performance.primary_E6.{n_triggered, triggered.O_over_E, triggered.observed_0_5h, triggered.predicted_0_5h, share_difference_triggered_minus_not}`
and `success`. The without-rule figures are in `B2/staging-rule-2025-without-completeness-rule.json`.

Comparators, with the rule (SC). 19 onsets had ≥ 1 rescue in hours 0–5.

| rule | triggers | captured onsets | triggers per captured onset |
|---|---|---|---|
| frozen rule E6 | 12 | 8 | 1.5 [1.0, 4.0] |
| (a) customers-out threshold | 13 | 8 | 1.625 [1.1, 4.0] |
| (b) baseline-only | 8 | 6 | 1.3333 [1.0, 2.5] |
| (c) stage-always | 72 | 19 | 3.7895 [2.6538, 6.4174] |

Paired captured-onset difference, frozen minus comparator (`paired_captured_difference_frozen_minus_comparator`):

- vs (a): **0.0 [−3.0, 3.0]**
- vs (b): 2.0 [−2.0, 7.024999999999864]
- vs (c): −11.0 [−18.0, −5.0]

Result: `frozen_rule_adds_value_beyond_outage_size` = **false**, so `operational_rule_reported` = "customers-out
threshold (comparator a)".

Without the rule (`B2/staging-comparators-2025-without-completeness-rule.json`), 26 onsets had a rescue:

- Triggers and captured onsets: frozen 16 / 11, (a) 17 / 11, (b) 15 / 11, (c) 97 / 26.
- Paired differences: vs (a) 0.0 [−3.0, 3.0]; vs (b) 0.0 [−6.0, 6.0]; vs (c) −15.0 [−22.025, −8.0].
- Adds value: false.

## 14. Calibration disclosure (A2.3)

| | arm | calibrated sizes | interval used | false-positive rate of the interval used | coverage | power (lower > 0) | coverage < 0.90 disclosed | realised events |
|---|---|---|---|---|---|---|---|---|
| B1 (B1S `calibration_A2_3`) | main | 90 | bca (switch_to_bca true; percentile FPR 0.1205) | 0.1245 | 0.8965 | 0.99 | true | 90 |
| B2 (B2S `with_completeness_rule.calibration_A2_3`) | sensitivity_validation_hours | 46, 47 | percentile (switch_to_bca false; BCa FPR 0.119, 0.108) | 0.096, 0.092 | 0.904, 0.922 | 0.934, 0.952 | false | 39 |
| pooled (ICF `decisions.pooled`; P `coverage_below_0.90_disclosed` = true) | main | 136, 137 | bca (percentile FPR 0.1205, 0.1165) | 0.116, 0.1135 | 0.8925, 0.8945 | 0.9995, 0.9985 | true | 129 |

## 15. Outcome-access ledger (`logs/outcome-access.jsonl`)

The ledger holds 14,048 entries. 4,700 are timestamped at or after the unseal start, 2026-09-30T02:18:26Z (07:48:26
IST), running from 02:19:52Z to 02:43:39Z. Every one of those falls inside the B1 or B2 step window and carries a
purpose tag starting "CONFIRM B1 (unsealed)" or "CONFIRM B2 (unsealed)". The pooled step logged no queries.

- **B1 step (2,789 entries)**:
  - 2020/2021 outage-window queries (311/321 county × local-hour counts, time-filtered): 1,905 (1,157 for 2020,
    748 for 2021). This equals `B1/pulls.json` `med_queries` 1905.
  - Other 2020/2021 entries: 2 row pulls (353 time/apparatus fields, one per year) and 776 drift totals (386
    county queries per year plus 2 state queries per year).
  - Drift on development years: 53 for 2019 and 53 for 2022.
  - In all, 2,683 entries touched the 2020/2021 layers.
- **B2 step (1,911 entries)**, 1,868 of them on the 2025 layer:
  - 746 outage-window counts (= `B2/pulls.json` `med_queries`).
  - 488 daily all-incident counts (= `allinc_2025_counties`).
  - 329 county and 1 national completeness counts.
  - 300 county and 2 state drift totals.
  - 1 row pull (all 2025 353 incidents) and 1 layer-definition re-check.
  - Also 1 service-catalog re-check (no layer) and 42 drift totals on the 2024 development layer.
- **Before the unseal**:
  - No time-filtered (outage-window) query on the 2020 or 2021 layers. Those layers' pre-unseal entries are the
    pilot pulls of 2026-09-29 (09:30Z–10:34Z; disclosed in A1): 1,300 full-year daily all-incident counts and 3
    full-year 353 row pulls.
  - The only 2025 access was 2 metadata requests at 2026-09-30T01:22:35Z and 01:22:36Z (06:52 IST): the service
    catalog and the layer schema. These were the prep step `prep_layer_2025`, labelled "metadata only: no
    records, counts or statistics". There were no 2025 records, counts or statistics.

## 16. Things that look inconsistent or worth flagging (reported, not reinterpreted)

1. **Realised block sizes differ from the calibrated sizes.** A1.8 calibrated 46 events for B2 and 136 for pooled;
   B2 realised 39 after the A1.1 rule, and pooled realised 129.
   - A2.1 justifies B2's percentile interval by false-positive rates of 9.6% and 9.2% at 46 and 47 events. No
     rate is tabulated at 39, so the A2.3 disclosure for B2 and pooled is reported at the calibrated sizes, not
     the realised ones.
   - The pooled shift 0.18391 is the OSF linear interpolation between the 90-event (0.189) and 136-event (0.183)
     entries, as OSF `interpolation` specifies.
   - No rule outcome depends on the interval choice, reading the alternative intervals already in the JSON: B2
     BCa lower −32.2223; pooled shifted percentile lower −2.1278 (P `primary_pooled_A1.ci95_percentile_shifted`);
     B1 shifted percentile lower 1.4247 (`B1/a1-block.json`
     `primary_event_rho_L_per_100k_customers_out.ci95_percentile_shifted`).
2. **B1's P value is below the stated resolution.** It is 2.08e-09. A1.11 sets a resolution of 1/2,000, with
   anything below reported as "P < .001". `pooled-summary.md` prints it as "0.0000". The shifted and unshifted
   BCa P values are identical, and the shifted percentile-inversion P is 0.0009995 (2/2001).
3. **S3 is not claimed even though its criterion is met.** EMS 321 has an interval excluding 0 and a pooled
   pre-trend pass, but no claim is made because S1 failed earlier in the fixed sequence. This is consistent with
   A1.5. Separately, B2's own 321 pre-trend fails (p 1.96e-10); the S3 rule reads the pooled pre-trend.
4. **Both blocks fail R4.** Both are therefore "not interpretable", and the runner reports the level-shift-adjusted
   estimates, as R4 requires. The pooled pre-trend p (0.0321) is also below 0.05, but R4 is defined per block only.
5. **B2's primary estimate points the other way from several of its reported estimators.** B2 event_rho L is
   −3.7839, while these are all positive with lower bounds above 0: eb_rho 1.6496, pooled_rho 1.6551, observed −
   expected 1.8664, T 1.2495 and event_rho at 150 km 1.4065. Leave-one-event-out spans −5.4016 to 1.4549.
   Dropping event 20250310 (3.1% of B2 customers out) gives 1.4549 in B2 and 2.6842 pooled.
6. **The staging rule "succeeds" only through its wide O/E interval.** The written criteria are met, but the
   triggered O/E point estimate is 0.3700 (observed 15.0 vs predicted 40.5433); success comes from its interval
   [0.0690, 1.1589] containing 1. Comparator (a) captures the same 8 onsets with 13 triggers, so A1.7 reports the
   customers-out threshold as the operational rule.
7. **Summary and JSON agree.** `pooled-summary.md` matches `pooled.json`, and `pooled.json` `per_block` equals
   B1S and B2S `with_completeness_rule` exactly.

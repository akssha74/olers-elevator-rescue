# Post hoc calibration audit and empirical-null sensitivity (inference check)

Post hoc, 2026-12-15, written after every outcome was known. `PLAN.md` was fixed before any new calculation;
changes made while the script was developed are logged in its section 8. Nothing here changes an original
rule, interval or decision: Test 1 stays NOT CONFIRMED, and C1 (R1', R2') and C2 (R3') stay met as published.

## Read first: failed checks and what is not claimed

- **Not every held-out or transport check passed, and no general corrected-95%-coverage claim is made.**
  - Primary method (arm multipliers, C1 `validation_hours` n = 26): held-out random-split coverage passes its
    pre-specified label (94.1% SR, 95.5% A), but transport fails one check. Multipliers fitted on the pooled
    n = 27-46 replicates and evaluated at n = 26 leave an upper-tail miss of 4.2% (SR) and 4.1% (A) against a
    4.0% limit. Both C1 estimands are therefore "not transport-checked".
  - The secondary studentized pivot fails its random-split label for SR (upper-tail miss 3.7% against 3.5%) and
    two size-transport checks for SR. For A it passes all checks.
  - C2 transport cannot be assessed (one placebo pool; replicate-level injected-effect data were not saved).
  - Two of 200 random splits for C1 SR gave an unbounded upper multiplier (counted, not dropped).
- Test 1 intervals are not recalibrated: per-replicate limits were not saved (section 5).
- Required with any cited number: post hoc; calibrated only against the placebo-shift null (C1: 26 of 147
  development-year events moved by whole days; C2: the same 42 outage and 73 control units moved by whole
  weeks); **does not account for the four-hour window (hours -2 to +1) having been chosen after Test 1**;
  simulation held-out coverage is **not independent data validation** and not transport to other years or
  regions; does not repair observational bias, confounding, reporting gaps or the unverifiable first-access
  chronology; calibrated intervals are sensitivity intervals, never narrower than the original ones.

## 1. Calibration audit of the original null simulations (no correction)

1,000 placebo replicates per cell, percentile 95% intervals, exact Clopper-Pearson 95% CIs in brackets. "Lower
tail" is the false-positive direction of a lower-bound rule (nominal one-sided 2.5%).

| Cell | Coverage of null | Lower-tail miss (rule false positive) | Upper-tail miss | Null bias of estimate |
|---|---|---|---|---|
| C1 SR, n = 26, L out of sample | 91.7% [89.8, 93.3] | 2.7% [1.8, 3.9] (R1') | 5.6% [4.3, 7.2] | mean +0.21, median +0.05 |
| C1 A, n = 26, same replicates | 91.9% [90.0, 93.5] | 2.6% [1.7, 3.8] (R2' at 0.25: 0.0%) | 5.5% [4.2, 7.1] | +0.01 per 100,000 |
| C1 SR, n = 26, L in sample | 90.4% [88.4, 92.2] | 1.5% [0.8, 2.5] | 8.0% [6.4, 9.9] | median -0.04 |
| C2 A_CAD (42 outage, 73 control units) | 91.9% [90.0, 93.5] | **5.5% [4.2, 7.1]** (R3'; 2.2x nominal) | 2.6% [1.7, 3.8] | +0.19 per 100,000 |
| C2, BCa (not used) | 90.6% [88.6, 92.3] | 6.5% [5.1, 8.2] | 2.9% [2.0, 4.1] | |

Undercoverage in C1 sits on the upper-limit side (the interval falls below the null), so the lower-bound
rule R1' is near nominal; in C2 it sits on the rule's side. The preregistered screen allowed 6% for a one-sided
nominal 2.5%, which is why C2 at 5.5% passed it. All 56 C1 cells (n = 19-46, both arms, percentile and BCa) are in
`audit_null_calibration.csv`; percentile coverage ranges 89.7%-94.4% (BCa 90.9%-95.3%) and the percentile
lower-tail miss 1.0%-3.7%.

## 2. Original power (injected effects, nrep = 1,000 each)

C2, R3' (A_CAD lower bound > 0), percentile (BCa in `power_injected.csv`):

| Injected x per 100,000 | 0.47 | 0.94 | 1.43 | 2.86 | 4.7 | 6.84 | 9.4 | 11.77 |
|---|---|---|---|---|---|---|---|---|
| Pass rate | 8.4% | **13.4%** [11.3, 15.7] | 19.8% | 43.4% | 73.2% | 93.3% | 99.0% | 99.9% |

Null pass rate 5.5%. At the preregistered 0.94 the 0.80 criterion was missed (BCa 14.9%), hence "supportive". The
80% point lies between the tested 4.7 (73.2%) and 6.84 (93.3%); linear interpolation about 5.4, probit line about
5.3 (approximate; inside the tested range; not a sample-size calculation). The observed A_CAD, 15.9, exceeds the
largest tested effect.

C1 (n = 26, L out of sample; mean injected A target 0.469 / 0.937 / 1.426 per 100,000):

| Rule | null | 0.47 | 0.94 | 1.43 |
|---|---|---|---|---|
| R1' (SR lower > 1) | 2.7% | 96.8% [95.5, 97.8] | 100% | 100% |
| R2' (A lower >= 0.25, "min A 0.25") | 0.0% | **47.6% [44.5, 50.7]** | 98.8% [97.9, 99.4] | 100% |
| A lower > 0 | 2.6% | 96.8% | 100% | 100% |

R2' reaches 80% between the tested 0.47 and 0.94 (interpolation about 0.77). R1' and A > 0 already exceed 80% at
the lowest tested effect, so their 80% point is below the tested range and is not determined. No injection at
A = 0.25 exists; a lower-bound rule's pass rate at its own threshold is its size by construction. Power is for a
homogeneous Poisson excess added to the observed outage windows. Replicate-level C2 power was not saved, so C2
size-corrected power is unavailable.

## 3. Null-calibrated sensitivity (primary: arm multipliers; never narrower than the original)

Each arm of the original percentile interval is multiplied by max(1, k*), where k* is the multiplier at which at
most 24 of 1,000 placebo replicates remain a miss on that side. Pools: C1 `validation_hours` n = 26 (primary),
`main` n = 26, and both arms pooled over n = 27-46; C2 its own 1,000 replicates. A second method (studentized
pivot) is in `calibrated_rules.csv`. 5,000 resamples of the replicates give the uncertainty of the correction
(Monte Carlo only).

| Rule | Original 95% interval | Calibrated (primary) | k lower / upper | Least-favourable calibrated lower bound over variants | Resamples keeping the rule met |
|---|---|---|---|---|---|
| C1 R1' SR, lower > 1 | 8.36 to 17.37 | 8.25 to 21.03 | 1.02 / 1.88 | 8.25 (8 variants) | 100% |
| C1 R2' A, lower >= 0.25 | 0.97 to 5.87 | 0.90 to 7.67 | 1.04 / 1.57 | **0.37** (pivot, n = 27-46 pool) | 98.0% at worst |
| C2 R3' A_CAD, lower > 0 | 8.33 to 25.56 | 6.44 to 25.70 | 1.25 / 1.01 | 5.88 (2 variants) | 100% |

All 18 pre-specified variants keep the original rules met; R2' (threshold 0.25) is the least robust.
Empirical-null location (studentized, resolution floor 0.001): C1 SR <= 0.001 (t 5.3 against a placebo maximum
2.6), C1 A 0.011 (t 2.2 against 3.4), C2 0.002 (t 3.6 against 4.6). Unstudentized, every observed estimate lies
beyond the placebo maximum (SR 13.2 against 8.9; A 2.69 against 0.33; A_CAD 15.9 against 5.6). These locate the
observed values against placebo noise only. The 2019 sample lies partly outside the C1 placebo pool: its
comparison-window expected count is 78.6 (placebo median 23.9, 97.5th percentile 59.2) and its comparison
observed/expected ratio 1.75 (placebo median 0.96).

## 4. Held-out and transport checks (`heldout_checks.csv`)

Random 50/50 splits (200), primary method, held-out half: calibrated coverage 94.1% (SR), 95.5% (A), 95.3% (C2)
against 91.5%, 91.9%, 91.9% uncorrected; each tail miss about 2.2%-2.5%. Cross-arm (main to validation and back),
cross-size (n = 26 to each of n = 27-46) and effect-size (null fit, coverage of injected A at 0.47, 0.94, 1.43:
95.2%, 96.4%, 96.2%) checks pass, except the pooled-size check above. All replicates in a pool share one
development (C1) or one confirm-unit (C2) pool, so these bound Monte Carlo, arm and size sensitivity, not
transport to other years, counties or regions. The "validated within the simulation" label means exactly that.

## 5. Test 1 (B1, B2, pooled): audit and limitation only

Only aggregates were saved, so no Test 1 interval is recalibrated (it needs a rerun of the A1.8 and D4 placebo
machinery with limits saved). Widening outcome intervals cannot make failed R2 or R3 pass; it could change the
positive R1 decision. R4 is a separate, poorly calibrated Wald test and is not recalibrated here.

- B1 BCa interval, in-sample arm n = 90: false-positive rate 12.45% [11.03, 13.98] (two-sided; one-sided lower > 0
  12.25%); null coverage 87.55%; coverage of the injected effect 89.65% (the 0.8965 quoted for B1 is this one);
  null mean estimate +0.189, which the offset shift removes. The 12.4% is for the unshifted interval; the shifted
  rule that decided R1 cannot be re-evaluated. Out-of-sample arm, n = 90: 5.5%, coverage 94.5%.
- B2 percentile, out-of-sample n = 46/47: false positive 9.6%/9.2%. Pooled BCa, n = 136/137: 11.6%/11.35%.
- Observed Test 1 interval widths are 2.2x (B1), 10.3-11.1x (B2) and 6.5-6.6x (pooled) the placebo mean widths, so
  placebo-based rates and power do not transfer to the real blocks.
- R4 pre-trend Wald test under the placebo null (nominal 5%): false rejection 94.5%-95.9% (n = 47), 47.5%-51.3%
  (n = 90), 18.6%-21.8% (n = 147). Observed B1 P 6.2e-06 sits at empirical-null P 0.023-0.038; observed B2 P
  1.4e-06 at 0.029-0.066. The B2 comparison is unmatched (39 observed events against 47-event arrays), so this is
  not a calibrated B2 P value and its error direction is not established. The nominal Wald P values are unreliable.

## 6. What follows and what does not

Follows: the nominal intervals under-cover in the study's own placebo simulations (C2's rule-side miss is 2.2x the
nominal 2.5%; B1's one-sided rate is about 4.9x); under a null-calibrated widening every Test 2 rule is still met,
R2' with the smallest margin; the C2 design had low power for small effects, and C1's materiality rule R2' about
48% power at A = 0.47.
Does not follow: corrected coverage for real data; repair of observational bias, selection or reporting gaps;
accounting for the four-hour window chosen after Test 1; independent or regional validation; any Test 1
recalibration; a sample size or future power claim.

## Files

`results.json` (schema v1; keys `meta`, `verification`, `audit`, `power`, `calibration`, `comparability`, `test1`,
`summary`, `limitations`, `provenance`; `summary.formatted` holds ready-rounded strings, `summary.headline_flags`
the failed checks, `summary.required_qualifiers` the qualifiers), `audit_null_calibration.csv`,
`power_injected.csv`, `calibrated_rules.csv`, `heldout_checks.csv`, `test1_audit.csv`, `inputs.json` (43 inputs,
16.6 MB, SHA-256), `PLAN.md`, `run.py`.

Reproduce from the study root, about 6 s: `../../.venv/bin/python -B paper-icccit/revision/inference-check/run.py`
(`--study-root PATH` to read inputs from another tree). It first reproduces 42 published calibration figures and
stops on any mismatch. The saved replicate arrays it needs (C1 `.npz`, C2 `null.csv`, D4 `.npy`) are untracked
local records and are not in this folder; `results.json` carries the output and `inputs.json` the hashes.

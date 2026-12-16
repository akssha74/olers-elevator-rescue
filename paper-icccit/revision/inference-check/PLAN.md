# Post hoc calibration audit and empirical-null sensitivity: plan written before any new calculation

Written 2026-12-15, 16:52 IST (11:22 UTC), after every confirmatory result was unsealed and known. This is
a post hoc sensitivity analysis. It is not a new test, it does not replace or re-adjudicate any frozen decision,
and no result of it can change the published Test 1 (NOT CONFIRMED) or Test 2 (C1 and C2 rules met) decisions.

## 1. Question

The study's own null simulations show imperfect interval calibration: C1 and C2 null coverage 91.7% and 91.9%
against a nominal 95%; the C2 rule R3' false-positive rate 5.5% against a nominal one-sided 2.5%; the 2020-2021
(B1) interval false-positive rate 12.4%. Two questions, answered only as far as saved local records allow:

1. How large are the miscalibration and the low power, with exact uncertainty and the limits of the simulation?
2. Do the saved null replicates support an honest held-out / split-calibration or empirical-null correction and,
   if applied, would any original decision rule change? Where a defensible correction is not feasible, the
   deliverable for that block is the quantified audit plus a precisely justified limitation.

## 2. What was inspected before this plan (disclosure)

Read only: file structure, array shapes and field names of the saved calibration records; the published aggregate
figures in `c1-calibration.json`, `c2-calibration.json`, `a1_8-calibration.json` and `pooled.json`; column summaries
(mean, SD, quantiles) of the saved C2 null replicates; column means and SDs of the saved D4 placebo arrays; the
frozen observed C1, C2 and Test 1 results. No calibrated interval, multiplier, split result or decision outcome has
been computed. The method below is fixed first and is deliberately restricted so that no calibrated interval can be
narrower than the original one.

## 3. Constraints

- Originals are read-only. New files only in `paper-icccit/revision/inference-check/`. No edits to the manuscript,
  `expand.py`, frozen artifacts or original code; no network, commits, publishing or charts.
- The script imports no frozen study code; it reads saved arrays, JSON and CSV only. Run with `-B`.
- Outputs contain study-relative paths only; inputs are fingerprinted (SHA-256) in `inputs.json`.
- Execution location: the analysis was run from an isolated worktree that lacks the study tree; inputs were read
  from the primary workspace through `--study-root`, and the folder is copied back unchanged.
- Calibrated quantities are labelled `calibrated_*` or "sensitivity"; original quantities `original_*`; the
  frozen intervals and decisions are echoed unchanged beside them.

## 4. Inputs (study-root relative)

- C1 null and injected replicates (1,000 each; fields est, percentile and BCa limits; floor 0.01 is used):
  SR `experiments/derived/confirm-v2/calibration/{c1n/,}replicates/{main,validation_hours}_n{19,26,27,30,33,36,46}.npz`;
  A `.../calibration/{c1n/,}abs/replicates/` (same names; has the injected `target`). Primary cell:
  `validation_hours`, n = 26 (L out of sample, the arm the C1 selection rule read, the C1 realised count).
- C1 frozen observed result `experiments/derived/confirm-v2/C1/results.json`; published calibration
  `.../calibration/c1-calibration.json`.
- C2 null replicates `experiments/scratch/confirm-v2/C2/calibration/null.csv` (1,000 rows: A, percentile and BCa
  limits, SR, E totals); published `experiments/derived/confirm-v2/C2/c2-calibration.json` (power table) and
  frozen `.../C2/results.json`. Replicate-level C2 power and C2 SR_CAD limits were not saved.
- Test 1: `experiments/derived/confirm/a1_8-calibration.json`, `.../confirm/pooled.json`; D4 placebo pre-trend
  arrays `experiments/scratch/post-unseal/d4/{main,validation_hours}_{47,90,147}_replicates.npy` (columns: Wald p,
  chi2, pass, sum CI lo, sum CI hi, primary estimate) and their `.json`. Replicate-level Test 1 interval limits
  were not saved.
- Many of these (npz, npy, scratch) are untracked local records; the SHA-256 manifest is the provenance.

## 5. Analyses (all fixed here)

Seeds: `numpy.random.default_rng([20261215, stream, cell])`; stream 1 = splits, 2 = bootstrap over replicates.
One-sided tail level alpha = 0.025; j = floor(alpha R); the "upper order statistic" is the (R - j + 1)-th smallest
value, so at most j - 1 of R values lie above it (24 of 1,000).

### 5.1 Verification gate
Recompute from the saved arrays: C1 n = 26 `validation_hours` coverage of SR = 1 (published 0.917) and R1' false
positive rate (0.027); n = 26 `main` coverage (0.904); C2 R3' rate (0.055) and coverage of 0 (0.919); injection
pass rates against the published run summaries. Stop and report if any differs by more than 1e-9.

### 5.2 Calibration audit (all null simulations, original rules, no correction)
Per cell: replicates R; finite intervals; coverage of the null truth (non-finite counts as not covering, as in the
originals); lower-tail miss (interval above truth = false positive of "lower > truth"); upper-tail miss (interval
below truth); rule rates R1' (SR lower > 1), A lower > 0, R2' (A lower >= 0.25), R3' (A_CAD lower > 0);
Clopper-Pearson 95% CI for each; ratio to nominal (one-sided 2.5%, two-sided 5%); null bias (mean, median, SD of
estimate minus truth; Monte Carlo SE). Percentile (used) and BCa (shown) intervals. Cells: C1 SR and A, both arms,
n = 19, 26, 27, 30, 33, 36, 46; C2 A_CAD. Test 1 from saved aggregates only (5.5).

### 5.3 Original power (extraction; size-corrected power where replicate-level data exist)
C1 (n = 26, both arms, floor 0.01, percentile and BCa): pass rates of R1', R2' (A lower >= 0.25, "minA 0.25") and
A lower > 0 under the null and under injected x = 0.47, 0.94, 1.43 per 100,000 customers out (the mean A target is
recorded per replicate), with Clopper-Pearson CIs and nrep. C2: R3' pass rates at x = 0.47, 0.94 (the preregistered
decisive/supportive point, "CAD 0.94"), 1.43, 2.86, 4.7, 9.4 and the development lower bound 6.84 and estimate 11.77;
nrep 1,000; the preregistered 0.80 criterion. Approximate minimum effect with 80% power for C2: linear interpolation
between the bracketing simulated x, and a probit least-squares line through the points with 0.05 <= power <= 0.95;
both labelled interpolations. No injection at A = 0.25 exists; the pass probability of a lower-bound rule at its own
threshold equals its size by construction and is not simulated. Limits recorded: Poisson injection into the
observed outage windows only, homogeneous effect, no confounding, one development (C1) or confirm-unit (C2) pool.

### 5.4 Null-calibrated sensitivity (C1 SR, C1 A, C2 A_CAD; percentile intervals only)
Truth theta0: SR 1; A 0; A_CAD 0. For null replicate r with estimate e and limits (L, U): lower arm a = e - L,
upper arm b = U - e, floored at zero (a+ = max(a, 0), b+ = max(b, 0)). Every calibrated interval contains the
original interval, so calibration can only widen.

- Primary method, arm multipliers. Calibrated limits [min(L, e - k_lo a+), max(U, e + k_hi b+)]. z_lo = (e - theta0)/a
  if a > 0 and e > theta0, +inf if a <= 0 and e > theta0, otherwise -inf; z_hi = (theta0 - e)/b if b > 0 and
  e < theta0, +inf if b <= 0 and e < theta0, otherwise -inf; non-finite replicates -inf (counted). k_lo*, k_hi* are
  the upper order statistics of z_lo, z_hi (at most 24 of 1,000 null replicates beyond). Applied k = max(1, k*);
  raw k* also reported. Decision test: calibrated lower bound against the frozen rule threshold (SR > 1; A >= 0.25;
  A_CAD > 0).
- Secondary method, studentized empirical-null pivot. s = (U - L)/(2 x 1.959964); t = (e - theta0)/s for s > 0
  (others excluded, counted); c_hi = upper order statistic of t, c_lo = j-th smallest; limits
  [min(L, e - c_hi s), max(U, e - c_lo s)]; the unclipped pivot interval is also reported.
- Calibration pools: C1 primary `validation_hours` n = 26; secondary `main` n = 26 and both arms pooled over
  n = 27-46; C2 single pool. All pool x method variants are reported; the decision statement uses the least
  favourable variant (smallest calibrated lower bound).
- Uncertainty: 5,000 bootstrap resamples of the replicates (within pool) re-estimate the multipliers; report the
  2.5/50/97.5 percentiles of the calibrated bounds applied to the frozen observed interval and the share of
  resamples in which the original rule would still be met (Monte Carlo uncertainty of the correction only).
- Empirical-null location (reported, not a new test): studentized p = (1 + #{t_r >= t_obs})/(R + 1) with t_obs from
  the frozen interval (resolution floor 1/1001), the unstudentized analogue, and the observed estimate against the
  null maximum; observed interval width and expected-count scale against the null replicates' (descriptive: widths
  grow with a real effect, so a ratio above 1 is expected).

Held-out and transport checks (fit on one set, evaluate on another; original versus calibrated):
H1 200 random 50/50 splits of the 1,000 replicates (mean, 2.5th, 97.5th percentile across splits); H2 C1 cross-arm at
n = 26 (main to validation_hours and back); H3 C1 cross-size (n = 27-46 pooled to n = 26, and n = 26 to each of
n = 27-46); H4 C1 A effect-size transport (null calibration, then coverage of the injected target at x = 0.47, 0.94,
1.43); H5 size-corrected C1 power of the calibrated rules. C2 has H1 only. All replicates in a pool share one
development (C1) or one confirm-unit (C2) pool, so none of these is independent evidence about 2019, other years or
other regions; they bound Monte Carlo, arm and size sensitivity only.

Labelling rule fixed in advance: a calibration is called "validated within the simulation" only if H1 mean held-out
coverage >= 94.0% and each mean held-out tail miss <= 3.5%; "transport-checked" only if every H2-H4 evaluation has
coverage >= 93.0% and each tail miss <= 4.0%. Otherwise the report names the failing checks.

### 5.5 Test 1 (B1, B2, pooled): audit and justified limitation
Only aggregates were saved. Report from `a1_8-calibration.json`, for each block's size and arm: percentile and BCa
false-positive rates (one-sided lower > 0; two-sided excludes 0), coverage, mean interval width, null mean and SD,
injected power, the interval used, the null bias that the offset shift (B1 0.189, pooled 0.184) removes, and that
the reported 12.4% belongs to the unshifted BCa interval, not to the shifted rule that decided R1 (its false-positive
rate cannot be recomputed from saved data). Observed interval width against the placebo mean width. D4: false
rejection rate of the frozen joint pre-trend Wald test under the placebo null (nominal 5%), and the observed B1
(6.15e-06, n = 90 arrays) and B2 (1.43e-06) P values against the saved null P distribution (empirical P, resolution
1/1001; B2 had 39 events against the 47-event arrays, which makes its empirical P anti-conservative). No Test 1
interval is recalibrated: that needs per-replicate limits, i.e. a rerun of the A1.8 and D4 machinery. A wider
interval cannot turn a failed Test 1 rule into a pass; it can only affect whether R1 (B1) stays met.

## 6. Outputs

`results.json` (schema v1; keys `meta`, `provenance`, `verification`, `audit`, `power`, `calibration`, `test1`,
`summary`, `limitations`; every number the manuscript needs is reachable under `summary`),
`audit_null_calibration.csv`, `power_injected.csv`, `calibrated_rules.csv`, `heldout_checks.csv`, `test1_audit.csv`,
`inputs.json`, `run.py`, `README.md`. From the study root:
`../../.venv/bin/python -B paper-icccit/revision/inference-check/run.py` (a few minutes at most; `--study-root` to
read inputs from another location).

## 7. Claims fixed in advance

Will not be claimed: that the calibration repairs observational bias, confounding, selection or reporting gaps; that it
restores first-access chronology or independent confirmation; that coverage is corrected for the real 2019, 2025 or
other-region data (only the placebo-shift null is calibrated); independent regional validation; Test 1 interval
recalibration; anything about SR_CAD intervals (not saved). Whatever the numbers, the original decisions stand as
published and this report is labelled post hoc.

## 8. Deviations from this plan and additions (logged 2026-12-15 17:05 IST, before the final run)

Development runs of the script (between about 16:57 and 17:05 IST) reproduced all 42 published values; the changes
below were made during them and are listed for transparency. No change to the analysis methods, seeds, tail level,
resample counts, thresholds or labelling rules.

1. Reporting additions requested while the script was being written: a list of qualifiers that must accompany any
   cited number (post hoc; placebo-shift null only; the four-hour window chosen after Test 1 is not accounted for;
   simulation held-out coverage is not independent validation; no repair of observational bias or first-access
   chronology; no general corrected-95%-coverage claim), a `headline_flags` block that states failed or unassessable
   held-out/transport checks first, and ready-rounded strings under `summary.formatted`.
2. Power interpolation restricted to brackets inside the tested effects: C1 reports an 80% point only between two
   tested effects (none when power already exceeds 80% at the lowest tested effect); the C2 probit line is reported
   only when its 80% point lies inside the fitted range. Nothing is extrapolated and nothing is a sample-size
   calculation.
3. Implementation clarifications: a zero-length arm stays zero for any multiplier (k x 0 = 0); splits whose fitted
   multiplier is infinite are counted (`splits_with_infinite_multiplier`).
4. Test 1 audit also lists the BCa coverage of the injected effect, because the B1 coverage quoted in the
   manuscript (0.8965) is that quantity, not the null coverage.
5. The C1 pool-comparability diagnostic covers the expected-count totals, comparison-window ratio, outage observed
   count and customers out (planned as "expected-count scale").

# Machine-learning benchmark of the expected-count baseline (post hoc, exploratory)

Written 2026-10-03, before any computation in this plan. Status: POST HOC and EXPLORATORY. Nothing here can change a
preregistered verdict, the primary model (L, frozen), or any confirmatory number. It answers ICCCIT review round 1
(the learned model's role, ablations, reimplementation detail) with new runs on data that no confirmatory block uses.

## Data (no confirmatory block is read)

- Training rows, validation rows, the 1,000 simulated onsets, the county volume tiers and the dispersion procedure are
  exactly those of `experiments/code/instruments.py` and `instruments_var.py` (same split, seed and draw sequence).
- Downstream estimates use only the development block (2022-2024, 147 events): the saved windows
  `scratch/confirm/dryrun/pool_353_primary.parquet` and the development panel. No 2019 (C1), dispatch (C2),
  2020-2021 or 2025 outcome is read.

## Models

All learned models use the training rows only, and the inputs of L (`instruments.LF`): county training mean rate,
hour of week, day of year, holiday, trend, daily minimum and maximum temperature, precipitation and wind, T, and the
county's all-incident count seven days earlier with its 7- and 28-day trailing means (all lagged at least 7 days).

- T, G, L: existing predictions (`scratch/panel/predictions.parquet`), unchanged.
- L-refit: L refitted with identical settings, to confirm that the pipeline reproduces the frozen predictions.
- HGB-SE: L's settings with squared-error loss (predictions floored at 1e-4); isolates the Poisson loss.
- RF-P: random forest with the Poisson split criterion; 100 trees, each on a 10% subsample, at least 200 rows per
  leaf, half the inputs per split.
- NN-P: multilayer perceptron with a Poisson log-likelihood and log link: standardized numeric inputs with missing
  indicators, an 8-dimensional hour-of-week embedding, two hidden layers of 64 ReLU units, the log county mean as an
  offset; Adam (learning rate 2e-3, batch 8,192), at most 20 epochs, early stopping (patience 3) on Poisson deviance
  in a random 10% of training weeks withheld from fitting.
- L-tuned: histogram gradient boosting with Poisson loss and the hyperparameters chosen from a 2 x 2 x 2 grid
  (learning rate 0.05 or 0.2; 31 or 127 leaves; at least 100 or 1,000 rows per leaf) by Poisson deviance in the same
  withheld training weeks, then refitted on all training rows.
- Ablations of L (same settings and seed), each dropping one input group: weather; lagged all-incident counts; T;
  county mean; calendar (hour of week, day of year, holiday, trend).

Inputs with missing values are passed as missing to gradient boosting; for RF-P and NN-P they are filled with the
training mean and flagged by indicators.

## Metrics

On the validation rows, for every model: mean Poisson deviance; mean NB2 log score; NB calibration slope; NB 90%
interval coverage; and, at the same 1,000 simulated onsets, the share with |z| > 1.96 under the NB window-tier variance
and the mean simulated excess with its 95% interval. Dispersion is re-estimated for each model on training rows,
exactly as for T, G and L. The prespecified criteria (slope 0.9-1.1, coverage 0.87-0.93, false alarms 3-7%,
simulated-excess interval containing zero) are applied as descriptions; deviance is reported against L. Fit time and
hardware are recorded. Permutation importance of L-refit: increase in Poisson deviance on a fixed sample of one million
validation rows when each input group is permuted (3 repeats).

## Downstream estimates (development block)

For each model: SR and A over hours -2 to +1 as defined for C1 (window expected count floored at 0.01, pooled
comparison ratio, dose = peak customers out), with 2,000 event-bootstrap percentile intervals (seed SEED + 9100, the
same weights for every model), for all 147 events and for the 2024 events alone (outside every model's training
years).

## Questions (descriptive; no test is claimed)

1. Does A vary less across models than SR (max/min across models)?
2. Does a model's departure of SR from L's grow with its calibration error |1 - slope| (Spearman correlation across
   models)?
3. Which inputs carry L's accuracy (ablation deviance and false alarms; permutation importance)?

## Amendment 1 (written 2026-10-04, before any computation it describes)

Status: POST HOC and EXPLORATORY, as above. Prompted by ICCCIT peer review round 2, which noted that with observed
counts and dose fixed, the onset estimands obey A = A_max (1 - 1/SR), where A_max = 1e5 sum(O_out) / sum(N), so that a
change in the expected outage count moves A by 1/(SR - 1) times as much, relatively, as it moves SR; question 1 above
is therefore answered by algebra at onset, where SR is large. The amendment asks where the learner does matter. Same
data, saved predictions of every model, event weights and definitions as above; no confirmatory block is read and no
model is refitted. Output: `experiments/derived/ml-benchmark/ml-benchmark-amendment1.json` (the original output file is
not modified).

1. Identity check: for each model and block, A_max and the largest |A - A_max (1 - 1/SR)|.
2. Three-day window: SR and A with C1's definitions (window expected count floored at 0.01, pooled comparison ratio,
   dose = peak customers out) over hours -6 to +72 (Test 1's hours), for all 147 development events and for the 2024
   events alone, with the same 2,000 event-bootstrap weights. Reported: per-model estimates, ranges across models and
   max/min ratios, as for the onset window. Comparison windows of 2022-2023 can lie in training hours, which favours
   flexible learners there; the 2024 events are outside every model's training years and are reported separately.
3. Calibration and departures: Spearman correlation across the 11 models other than L of |log(SR / SR_L)| with held-out
   Poisson deviance (in addition to |1 - slope|), for the onset and three-day windows, all events and 2024.
4. Volume-stratified comparison ratio (onset and three-day windows): each window's county is assigned the quartile tier
   of its training mean rate (the tiers of the dispersion procedure); rho_t = sum(O_cmp) / sum(E_cmp) within tier t,
   with the pooled rho used for a tier without comparison expected counts; SR_strat = sum(O_out) / sum_t rho_t
   sum(E_out,t) and A_strat = 1e5 (sum(O_out) - sum_t rho_t sum(E_out,t)) / sum(N), with the same bootstrap weights,
   for every model. Also reported: the share of outage-window and comparison-window expected counts in each tier.

**Amendment 1, note A (written 2026-10-04, before the computation it describes).** Prompted by ICCCIT peer review
round 3, which asked for the uncertainty of item 3's correlations. Each Spearman correlation in item 3 is also reported
with its n (11) and a two-sided permutation P: the share of 100,000 random permutations (seed 20261004) of the
deviance or |1 - slope| vector whose |correlation| is at least the observed one, with the observed permutation counted
((count + 1) / (100,000 + 1)). Nothing else in the amendment changes; the rerun must reproduce every other value.

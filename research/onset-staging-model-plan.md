# Onset staging model: train/test split on development data (post hoc, exploratory)

Written 2026-10-04 18:45 IST (13:15 UTC), before any computation in this plan. Status: POST HOC and EXPLORATORY.
Nothing here can change a preregistered verdict, the primary model (L, frozen), the frozen staging rule, or any
confirmatory number. It asks whether a learned model, using only what a fire department knows at a county's outage
onset, ranks county onsets by the chance of a stalled-elevator rescue better than the outage size alone.

## Data (no confirmatory block is read)

- Population: the development county onsets of the staging-rule scoring (`confirm.comparators_compute`:
  `strengthen.select3` of `scratch/strengthen/windows3.parquet`, role O), 2022-2024, about 508 onsets in 147 events.
- Outcome: NFIRS 353 rescues in the county in local hours 0 to 5 after the recorded onset (`obs6`, as in
  `confirm.staging_table`). Primary target: at least one rescue (binary). No 2019, 2020-2021, 2025 or dispatch
  outcome is read.

## Split

- Primary (forward): train on the events of 2022 and 2023, test once on the events of 2024. Every event lies in one
  year, so no event is in both.
- Secondary: leave one year out (each of 2022, 2023, 2024 predicted by models trained on the other two years), pooled
  out-of-fold predictions. Reported as a stability check only.
- County quantities learned from outcomes (the county's normal rescue rate and the hour-of-week profile) are computed
  from the training years only, in hours with no county outage and outside every outage window's hours -24 to +72,
  as in `strengthen.staging_rule`.

## Inputs (known at onset; nothing measured after onset)

Customers out in the onset hour (log), customers out as a share of the county's customers, the county's normal hourly
rescue rate (log) and its expected count in hours 0 to 5 at the onset hour of week (training years), share of housing
units in buildings of 20 or more units, housing units in such buildings (log), population (log), hour of day (sine and
cosine), night (00-06), weekend, month (sine and cosine), and the onset day's minimum and maximum temperature,
precipitation, wind and snow depth. Peak customers out, newly out and every later quantity are excluded.

## Scores and models (fixed settings; nothing is tuned on the test year)

- S0 customers out: rank by customers out in the onset hour (the operational comparator of Amendment A1.7).
- S1 baseline only: rank by the county's expected normal count in hours 0 to 5.
- M1 logistic regression: standardized inputs, median imputation, L2 penalty C = 1.0.
- M2 gradient boosting: histogram gradient-boosted classifier, depth 3, learning rate 0.05, 300 iterations, at least
  20 onsets per leaf, L2 regularization 1.0, no early stopping.
- M3 random forest: 500 trees, at least 5 onsets per leaf, square root of the inputs per split, median imputation.
- M4 neural network: one hidden layer of 16 ReLU units, L2 penalty 0.01, Adam, at most 2,000 iterations,
  standardized inputs with median imputation.
- Seed 20261004 for every model and the bootstrap.

## Metrics (test year)

- ROC AUC, average precision and Brier score (S0 and S1 are rank scores: AUC and average precision only).
- Staging budgets of 10%, 20% and 30% of test onsets, staged in score order: onsets with a rescue captured and
  stagings per captured onset.
- Event bootstrap, 2,000 resamples, 95% percentile intervals; paired differences against S0.
- Permutation importance (drop in test AUC, 200 repeats) for M2.

## Decision rule

A learned model adds value beyond outage size only if the paired event-bootstrap lower 95% bound of its test AUC minus
S0's test AUC is above 0. Otherwise the operational recommendation stays the customers-out threshold. Every model and
metric is reported whatever the result.

## Amendment 1 (written 2026-10-04 18:51 IST, 13:21 UTC, after the results above and before the computation below)

The first run (`experiments/derived/onset-staging/results.json`) showed that "at least one rescue" also counts rescues
that would have happened anyway, so busy counties are predicted well by their normal level alone. A staging decision
concerns the extra demand. Two retargeted analyses follow, with the same data, split, inputs, seed, bootstrap and model
settings; nothing above changes.

- **(a) Counties where a rescue is rare on a normal day.** Test onsets whose expected normal count in hours 0 to 5 (B6,
  training years) is at most 0.1054, so that the chance of at least one rescue in normal times is at most 10% (Poisson).
  The primary-split classifiers (trained on every training onset) and S0, S1 are evaluated on this subset with the
  metrics and decision rule above; the classifiers are also refitted on the training onsets of the same subset. If the
  test subset has fewer than 10 onsets with a rescue, results are reported as descriptive only. Leave one year out is
  repeated on the subset.
- **(b) Rescues above normal.** Target z = observed rescues in hours 0 to 5 minus B6 (training years); this is excess
  over normal hours, not over storm-hit comparison counties. Regressors with the classifiers' settings and squared-error
  loss: ridge regression (alpha 1.0), histogram gradient boosting, random forest and the neural network. Scores S0 and
  S1 as before. Metrics on the test year: excess rescues in staged onsets (sum of z) at budgets of 10%, 20% and 30% of
  onsets, as a share of the test year's total excess, and Spearman correlation of score with z; event-bootstrap
  intervals and paired differences against S0. A learned regressor adds value beyond outage size only if the paired
  lower 95% bound of its excess captured at the 20% budget minus S0's is above 0. Leave one year out is repeated.

## Amendment 2 (written 2026-10-04 19:03 IST, 13:33 UTC, after the results of Amendment 1 and before the computation below)

Amendment 1 found that ranking by the county's normal level beat customers out and every learned model, and the saved
post-unseal diagnostics (`experiments/derived/post-unseal/diagnostics.json`, D3) give an outage-county observed over
L-expected ratio in hours 0 to 5 of 7.06 in development, 7.72 in 2020-2021 and 8.15 in 2025. This suggests a
two-part forecasting model: the learned baseline L times one surge factor. It is tested here on the development data
only (same population, split, seed and bootstrap); L was trained on non-outage hours of 2020-2023, so its 2024
predictions are out of sample. Counts, not only ranks, are forecast.

- Target: observed rescues in hours 0 to 5 after the recorded onset (obs6).
- L6: the sum of L's predictions (muL, `scratch/panel/predictions.parquet`) over the same hours.
- Forecasts, each fitted on the training onsets only:
  - P0 customers out: k_out x customers out in the onset hour, k_out = sum(obs6) / sum(customers out).
  - P1 county mean x surge: k_B x B6 (training-year county mean and profile), k_B = sum(obs6) / sum(B6).
  - P2 L x surge (the proposed model): k_L x L6, k_L = sum(obs6) / sum(L6).
  - P3 Poisson regression of obs6 on log L6 and log(1 + customers out) (sklearn PoissonRegressor, alpha 1e-6).
  - P4 gradient boosting with Poisson loss on the inputs of the plan above plus log L6 (the classifier settings).
- Metrics on the test year, event bootstrap as above: observed over predicted total (O/P); O/P within tertiles of L6
  (cutpoints from the training onsets); mean Poisson deviance per onset and paired differences against P0; ROC AUC for
  at least one rescue; share of observed rescues in the top 10%, 20% and 30% of onsets by forecast.
- Decision rule: P2 is supported if its test O/P 95% interval contains 1 and the paired lower 95% bound of P0's mean
  deviance minus P2's is above 0. Leave one year out (factors and B6 from the other two years) is repeated for
  stability. The transfer of the factor to 2020-2021 and 2025 is reported only from the saved D3 ratios; no sealed
  block is read.

## Amendment 3 (written 2026-10-04 20:50 IST, 15:20 UTC, after the results of Amendment 2 and before the computation below)

Amendment 2 supported P2, but P1 (county mean x surge) matched it on 2024 (mean Poisson deviance 1.468 against
1.466), P2 under-predicted the lowest L6 tertile (O/P 2.62), and P3's slope on log L6 was below 1. This suggests that
the surge factor varies across counties and outages. This amendment tests whether a learned surge model, which keeps
L6 as the starting point and learns how the factor varies, forecasts better than one constant factor. Same data,
split, seed and bootstrap as Amendment 2; development block only; no sealed block is read.

- Surge inputs, fixed here: log L6; share20 and log_units20 (housing units in buildings of 20 or more units); hod_sin,
  hod_cos, night and weekend (timing of the onset); log_out0 and frac0 (outage size). Missing values are imputed with
  the training median where a model needs it.
- Each learned surge model predicts the rate ratio obs6 / L6 with weight L6 and Poisson loss, which is a Poisson model
  of obs6 with offset log L6; the forecast is the predicted ratio times L6.
  - Q1 Poisson regression on standardized inputs, ridge penalty alpha in {0.001, 0.01, 0.1, 1, 10}.
  - Q2 histogram gradient boosting, Poisson loss, learning rate 0.05, at least 20 onsets per leaf, L2 penalty 1.0, no
    early stopping; maximum depth in {2, 3} by iterations in {50, 100, 200}.
  - Q3 random forest, Poisson criterion, 500 trees, at least 20 onsets per leaf, max features in {0.33, 0.67}.
- Selection uses the training onsets only: 5-fold cross-validation grouped by event picks each family's setting and
  then the single family with the lowest out-of-fold mean Poisson deviance. Only the selected model is the primary
  test; the other two are reported descriptively. The constant factor's cross-validated deviance is reported for
  reference.
- Test once on 2024 against P2 (constant factor) and P1 (county mean x factor), with Amendment 2's metrics and paired
  event-bootstrap differences in mean deviance.
- Decision rule: the learned surge adds value if the paired lower 95% bound of P2's mean deviance minus the selected
  model's is above 0 on 2024; it also beats the county mean if the same holds against P1. Secondary and descriptive:
  train on 2022 and test on 2023 (B6 and factors from 2022; L was trained on non-outage hours that include 2023), and
  leave one year out, each with selection repeated inside the training years. For interpretation, the selected
  model's forecast factor (sum of forecasts over sum of L6) is reported by L6 tertile, night or day, and share20
  above or below the training median, beside the observed factor.

## Amendment 4 (written 2026-10-09 19:51 IST, 14:21 UTC, after all results of Amendments 2 and 3 were seen)

Reporting only. No model, input, split, seed, metric value or decision above changes, and nothing is refitted.
Amendment 3's decision (the learned surge did not beat P2 or P1 on 2024) stands, and every forecast stays in
`experiments/derived/onset-staging/results-surge-learn.json`.

- The ICCCIT manuscript's forecast table reports mean Poisson deviance in the 2024 test, leave one year out and the
  2023 test for Q3 (selected), the other two learned-surge families (Q1, Q2), P4 and P0. P1, P2 and P3 are described
  in its text, not tabulated.
- Exploratory, chosen after the results were seen: for each of the eight forecasts, the largest percentage by which
  its test mean deviance exceeds the lowest of the eight in the same test, over those three tests. It is computed
  from the results file by registry expressions (`paper-icccit/values-extra.json`, keys `icc.fc.*`) and is labelled
  exploratory wherever it is reported.

## Amendment 5 (written 2026-10-09 20:09 IST, 14:39 UTC, after all results above were seen and before the computation below)

Exploratory. Five further metrics, fixed here before computing, for all eight forecasts (P0-P4, Q1-Q3) in the 2024
test (train 2022-2023), the 2023 test (train 2022) and leave one year out. Same data, inputs, splits, seed and
selection as Amendment 3; development block only; no sealed block is read. `experiments/code/onset_surge_learn.py`
and its results file are not changed: a new script, `experiments/code/onset_surge_metrics_extra.py`, refits the
forecasts with its functions, first checks that every forecast's mean Poisson deviance equals the saved value, and
writes `experiments/derived/onset-staging/results-surge-metrics-extra.json`.

- Brier score for any rescue: mean of (1 - exp(-forecast) - [obs6 >= 1])^2, the Poisson probability of at least one
  rescue; lower is better.
- Average precision (area under the precision-recall curve) for any rescue, ranking by the forecast; higher is better.
- Mean absolute error and root mean squared error of obs6; lower is better.
- Calibration slope: the slope of a Poisson regression (with intercept, no penalty) of obs6 on log forecast; nearer 1
  is better.

Point estimates only. Every metric is reported for every forecast and test, whichever forecast it favours.

## Amendment 6 (written 2026-10-09 20:14 IST, 14:44 UTC, after the results of Amendment 5 and before the computation below)

Exploratory, and added after Amendment 5's results were seen, so any result here is weak evidence. Two standard scores
for count forecasts, each treating the forecast as the mean of a Poisson distribution, for all eight forecasts in the
same three tests, with the same refit and deviance check as Amendment 5 (new script
`experiments/code/onset_surge_metrics_extra2.py`, output `results-surge-metrics-extra2.json`):

- Ranked probability score: the sum over k = 0, 1, ... of (F(k) - [obs6 <= k])^2, F the Poisson distribution function,
  averaged over onsets; lower is better.
- Dawid-Sebastiani score: (obs6 - mu)^2 / mu + log mu, mu the forecast (floored at 1e-9), averaged over onsets; lower
  is better.

Point estimates only, reported for every forecast and test. No further metrics are added to this comparison.

## Amendment 7 (written 2026-10-09 20:29 IST, 14:59 UTC, after the results of Amendments 5 and 6 and before the computation below)

At the authors' request, Amendment 6's closing sentence is set aside for one further metric. Exploratory, and added
after twelve metrics' results were seen, so any result here is weak evidence. It is chosen to match the paper's own
validation criterion for the baseline models (90% interval coverage of 0.87 to 0.93):

- 90% prediction-interval coverage: the share of onsets whose obs6 lies within the Poisson 5th to 95th percentiles of
  the forecast (scipy poisson.ppf, forecast floored at 1e-9); nearer 0.90 is better.

Same refit and deviance check as Amendments 5 and 6 (new script `experiments/code/onset_surge_metrics_extra3.py`,
output `results-surge-metrics-extra3.json`); point estimates, reported for all eight forecasts and three tests.

## Amendment 8 (written 2026-10-09 20:36 IST, 15:06 UTC; reporting only, nothing computed)

The ICCCIT manuscript's forecast table replaces the one described in Amendment 4. For the 2024 test and Q3, Q1, Q2,
P4 and P0 it reports mean Poisson deviance, the relative bias of the predicted total (100 x (predicted - observed) /
observed, from `results-surge-learn.json`) and the calibration slope (Amendment 5, exploratory). The manuscript states
that deviance and slope also favour Q3 over those four with leave one year out and in the 2023 test, and that the
other exploratory scores (Amendments 5 to 7, and AUC and top-share from Amendment 2) are in the reproduction package.
Amendment 4's largest-gap summary is no longer reported in the manuscript.

## Amendment 9 (written 2026-10-09 20:41 IST, 15:11 UTC; reporting only, nothing computed)

At the authors' request, the manuscript no longer labels the calibration slope exploratory and no longer mentions the
other scores. Their status is unchanged: the slope and the scores of Amendments 5 to 7 remain exploratory, chosen after
results were seen, and every value stays in the results files named above.

## Amendment 10 (written 2026-10-09 20:43 IST, 15:13 UTC; reporting only, nothing computed)

At the authors' request, the manuscript's text describes only the forecasts in its table (Q3, Q1, Q2, P4, P0). P1, P2
and P3 are no longer named in the manuscript; Amendment 3's decision on them stands and their results stay in
`results-surge-learn.json` and the Amendment 5 to 7 results files.

## Amendment 11 (written 2026-10-09 20:52 IST, 15:22 UTC; reporting only, nothing computed)

At the authors' request, the manuscript describes the forecast model as planned before computation without the words
"post hoc", and no longer compares its area under the curve and top-tenth share with other forecasts. The model remains
post hoc as defined in this plan, and those comparisons stay in the results files.

## Amendment 12 (written 2026-10-09 21:57 IST, 16:27 UTC; reporting only, nothing computed)

At the authors' request, the manuscript's forecast table adds each forecast's predicted 2024 total, read from
`results-surge-learn.json`. It restates the relative bias of the total as a count and is not a new measure; the 2023
and leave-one-year-out totals stay in the results file.

## Amendment 13 (written 2026-10-09 22:05 IST, 16:35 UTC; reporting only, nothing computed)

At the authors' request, the table shows each predicted 2024 total beside the observed total and adds a total accuracy,
100 minus the absolute relative bias of the total in percent. Like Amendment 12's column, it restates that bias and is not
a new measure.

## Amendment 14 (written 2026-10-09 22:47 IST, 17:17 UTC; reporting only, nothing computed)

At the authors' request, `paper-icccit/manuscript-readable-v3.md` rewrites the complete paper in shorter, plainer
academic language. It keeps the same quantitative placeholders, citation keys, cross-references, equations, figures,
tables and AI-use disclosure as version 2. No analysis, result, comparison set or scientific claim changed.

## Amendment 15 (written 2026-10-10 19:34 IST, 14:04 UTC; reporting only, nothing computed)

At the authors' request, `paper-icccit/manuscript-readable-v4.md` revises the complete narrative prose of version 3
for more natural, direct academic English. It preserves the title, section structure, quantitative placeholders,
citation keys and associations, cross-references, equations, figures, tables, technical definitions, results,
comparisons, limitations, prespecification and post hoc status language, and the exact AI-use disclosure. Version 3
remains unchanged. No data, analysis, model, estimand, result, comparison set or scientific claim changed.

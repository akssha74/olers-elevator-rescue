# Post hoc geographic check — recorded before subgroup calculation

Use forecast-ext loaders and frozen Q3 setting, fitting once on the same
307 outage onsets (2022–23), plus P0 and P2 training ratios. Verify both
overall cohorts against results_by_year.csv before splitting by county FIPS
membership in these training onsets (zero vs ≥1). Keep 2024 (201) separate
from pooled 2019, 2020–21 and completeness-rule 2025 (433); retain missing L
as in forecast-ext. No retuning, exclusions or new data.

Primary: mean Poisson deviance and paired reductions P0−Q3 and P2−Q3,
including the difference in reductions (zero minus recurring). Also report
counts, observed/predicted totals, O/P and any-rescue AUC. Use forecast-ext
full-cohort event resamples and seeds (+6, +108), shared across strata and
models, percentile 95% intervals on finite draws. Describe L coverage.
Exploratory within-source comparison, not independent external validation.

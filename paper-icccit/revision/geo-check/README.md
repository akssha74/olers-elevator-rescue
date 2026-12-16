# Post hoc county overlap check

From the study root, with the original local experiment inputs:

```sh
TMPDIR="$PWD/paper-icccit/revision/geo-check" ../../.venv/bin/python -B paper-icccit/revision/geo-check/check.py
```

`PLAN.md` precedes subgroup calculation. The run reproduced all numeric
overall fields in `../forecast-ext/results_by_year.csv` for both cohorts
and all three models (relative tolerance 1e−12), and both frozen training
factors. Q3 uses the frozen forest setting fitted once on 307 onsets in
208 counties, 2022–23. Zero means no such training onset for the county
FIPS; recurring means at least one, regardless of test year.

## Findings

Positive reductions in mean six-hour Poisson deviance favor Q3 over the comparator.

- **2024** (54 events): zero vs recurring, 82 vs 119 onsets. Q3 deviance
  1.601 vs 1.442; reduction against customers-out P0 was 0.399
  (95% CI −0.232 to 1.252) vs 0.699 (0.142 to 1.408). Difference in
  reductions −0.300 (−1.349 to 0.821).
- **Additional years** (2019, 2020–21, completeness-rule 2025; 155 events):
  242 vs 191 onsets. Q3 deviance 1.058 vs 1.038; P0 reduction 0.885
  (0.399 to 1.608) vs 0.325 (0.127 to 0.515). Difference 0.560
  (0.030 to 1.322). The larger relative gain does not imply lower Q3 error.
- In both cohorts Q3 underpredicted zero-group totals (observed/predicted
  ≈1.24; both intervals include 1). All four subgroup intervals for
  improvement over constant-multiplier P2 include zero.

`results.csv` gives onset-weighted metrics; `contrasts.csv` gives zero
minus recurring reductions. Percentile intervals use 2,000 whole-event
draws per cohort (forecast-ext seeds +6/+108), shared across models and
groups. Events may span groups, so event counts need not sum. Intervals
condition on fitted models, omit nonfinite draws and do not correct for
multiple comparisons, case mix or county dependence across events.

## Why this is not external validation

P2 scales L and Q3 uses L as both feature and scale. L learned from
non-outage hours in 2020–23, overlapping 2020–21 in calendar time. Its
602 training county means (`confirm.load_l`) cover 66/70 and 139/143
zero-group counties, respectively, and every recurring county. Four and
five onsets with missing L were retained as in forecast-ext (L6 summed
as zero for all-missing hours; Q3 scale floored at 1e−6). These are
same-source subgroups, not counties withheld from the entire pipeline.

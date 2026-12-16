# C2 dispatch sensitivity (post hoc)

From the study root run `../../.venv/bin/python -B paper-icccit/revision/cad-check/run.py`.
`PLAN.md` precedes the replay. `results.csv` gives full precision, sample sizes,
dose sums, unadjusted observed/expected totals and 95% percentile limits.
`exposures.csv` records each usable onset's first eight county UTC hourly
means and inclusion flags.

The frozen `experiments/derived/confirm-v2/C2/confirm-hourly.csv` supplies
both groups. `v2_c2_analysis` keeps hours −2 to +1 with finite observed
and expected counts, excluding one outage and eight controls without usable
hours. Baseline counts, totals, both estimates and percentile limits matched
`results.json` (relative tolerance 1e−12). All scenarios use seed 20290429
and 2,000 within-source bootstrap resamples of outage county-days and
individual controls; no nonfinite estimates occurred.

For 2015–18 the script uses the local raw EAGLE-I CSV reader in
`../missing-other-blocks/replay.py`; later years use study scratch hourly
parquet and national gap lists (2025 under `exploratory`). Missing county
reports contribute zero at nationally observed snapshots; national gap
hours carry forward. All 42 onset windows matched frozen hours 0–24 peaks
and met the original four-hour rule. The eight-hour 5,000 classifications
also matched first-episode durations in `episodes_5k.csv` for all 42.

## Findings
Each line gives adjusted excess dispatches per 100,000 attributed customers
(A) and observed/control-adjusted expected ratio (SR), with 95% limits.
All cutoff rows retain 71 controls, original expected counts and frozen
cluster-peak × share doses. Each hourly mean must reach the cutoff from
hour zero onward.

- 5,000 × 4 h, n=42: A 15.91 [8.33, 25.56]; SR 4.96 [2.64, 9.66].
- 10,000 × 4 h, n=14: A 7.25 [3.98, 11.65]; SR 4.75 [2.50, 11.31].
- 5,000 × 8 h, n=20: A 14.28 [6.32, 26.46]; SR 7.19 [3.38, 17.43].
- 10,000 × 8 h, n=5: A 5.39 [2.03, 10.12]; SR 7.50 [3.52, 23.19].

Separately dropping each source's outages and controls and recalculating
control ratios (pool sources with control expected total below five)
gave A 12.21–19.02 (omit Montgomery–Seattle) and SR 4.61–5.82 (omit
Montgomery–Cincinnati). Everett contributed only two usable controls;
its omission left point estimates unchanged but changed bootstrap draws.

Higher count cutoffs substantially reduced absolute excess. These subsets
change agency mix and exclude later threshold crossings; they do not
redetect episodes, rematch controls or establish a dose response. Only
Seattle (3), Ramsey (1) and Cincinnati (1) remain at the strictest cutoff;
singleton strata cannot express within-source outage variability.
Intervals are descriptive, without multiplicity correction. Dispatch
labels do not establish individual entrapments or causal effects.

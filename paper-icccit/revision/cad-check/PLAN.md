# Post hoc C2 dispatch sensitivity plan

Written before running the checks, after unsealing. Reproduce both frozen C2
point estimates and percentile intervals from confirm-hourly with the original
estimator, seed and 2,000 source-stratified bootstrap replicates. Stop on mismatch.

Require county hourly mean customers out to meet the cutoff in every hour
starting at each frozen UTC onset: 5,000 × 4 h (verify all), 10,000 × 4 h,
5,000 × 8 h and 10,000 × 8 h. Use the study gap convention; flag absent
exposure rather than assuming duration from cluster span. Keep controls,
outcome window (−2 through +1), expectations and original doses fixed.
Separately remove each agency's outages and controls from baseline, recalculating
control pooling. Report support, adjusted excess per 100,000 attributed
customers and standardized ratio with descriptive percentile intervals.
These are conditional subsets, not redetected episodes or new confirmation.

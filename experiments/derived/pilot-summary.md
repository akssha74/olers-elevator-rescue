# Development pilot result: outage onset and fire-department elevator rescues (NFIRS 353)

Development data only (NFIRS 2019-2024; 2025 untouched). Generated 2026-09-29T21:43:54Z.

**Overall: PASS.** K1 PASS; K3 invariant; S1 CLAIM; S2 NO CLAIM; S3 CLAIM; CO UNDERPOWERED.

## Execution validity

- UTC convention, Moore County NC substation attack, 3 Dec 2022: raw 2022-12-04 01:45:00 = 2022-12-03 20:45:00 local if UTC; pass True.
- UTC convention, Pierce County WA substation sabotage, 25 Dec 2022: raw 2022-12-25 11:00:00 = 2022-12-25 03:00:00 local if UTC; pass True.
- Manhattan 13 Jul 2019 353 peak local hour 19 (81 incidents in hours 19-21); pass True.
- Smoke run on event 1216: pass True.

## Counts

- Pilot events (2022-2024, a county >= 20k out): 226 ({'2022': 57, '2023': 77, '2024': 92}); with >= 1 reporting-adequate outage county: 152 ({'2022': 35, '2023': 59, '2024': 58}).
- Reporting-adequate county-years: {'2020': 471, '2021': 415, '2022': 422, '2023': 516, '2024': 498}; E1 rows 37148 over 150 events.

## Instrument validity (held-out non-outage hours)

| | deviance | calib. slope | PI90 cov. (randomized / naive) | pseudo-onset share abs(z)>1.96 | pseudo-excess 95% CI |
|---|---|---|---|---|---|
| T | 0.1927 | 0.487 | 0.890 / 0.986 | 0.128 | [-0.332, -0.078] |
| G | 0.1354 | 0.857 | 0.900 / 0.991 | 0.074 | [-0.273, 0.025] |
| L | 0.1249 | 0.930 | 0.899 / 0.991 | 0.084 | [-0.111, 0.103] |

L tests: {'test1_deviance_L_le_T_and_G': True, 'test2_calibration_slope_0.9_1.1': True, 'test2_pi90_coverage_0.87_0.93': True, 'test3_pseudo_onset_share_3_7pct': False, 'test3_pseudo_excess_ci_contains_0': True} -> primary instrument **G**.

## E1 (excess 353 per 10,000 customers; 2,000 event-bootstrap 95% CI)

- L: beta_on 0.0131 [0.0047, 0.0433]; beta_st 0.0001 [-0.0014, 0.0009]
- G: beta_on 0.0133 [0.0050, 0.0430]; beta_st -0.0000 [-0.0016, 0.0007]
- T: beta_on 0.0130 [0.0049, 0.0420]; beta_st -0.0000 [-0.0018, 0.0007]
- E1-FE (PPML log-rate per 10k): onset 0.0373 [0.0114, 0.0631]; stock 0.0074 [0.0037, 0.0110]
- K3: max deviation from primary 2.2%; E1-FE sign agrees True -> invariant.
- Placebo ratio R = -0.218 [-0.411, -0.048] (outage 0.0105, placebo -0.0023 per 100k per h).

## Secondary rules

- S1 ratio beta_st/beta_on = -0.001 [-0.049, 0.137] -> CLAIM.
- S2 onset x share(>=20 units) z = 0.0064 [-0.0037, 0.0357] -> NO CLAIM.
- S3 non-weather events: 122; CLAIM; beta_on 0.0128 [0.0043, 0.0505].
- CO arm: 15 events; beta_age 0.180 [0.089, 0.428] (width 0.338); snowstorm placebo/outage excess ratio 0.456 -> UNDERPOWERED.

## Development variants (decision unchanged)

- V1 (onset lags 0-5): beta_on G 0.0063 [0.0025, 0.0194]
- V2 (>= 25 353/yr): beta_on G 0.0131 [0.0048, 0.0438] (140 events)
- V3 (placebo radius 150 km): R = -0.107 [-0.384, 0.112]

## Deviations and operational notes

- DEVIATION: Execution-validity check 1, second non-weather event: Manhattan 13 Jul 2019 was the planned second UTC-convention event, but EAGLE-I 2019 has no customers_out values for New York County (field empty on all 2,838 rows), so it is unobservable. Replaced (before inspecting its data) by the Pierce County WA substation sabotage of 25 Dec 2022 with a pre-stated window (first 15-min rise >= 5,000 at 02:30-05:45 PST). The protocol names only 'one other equipment-failure or sabotage outage', so the substitution stays within the rule, but it is recorded here as a change from the plan.
- DEVIATION: Instrument training years: the protocol says 2019-2023, but a reporting-adequate county-year requires prior-year NFIRS and the 2018 layer is not available, so no 2019 county-year can be classified as reporting-adequate. Training therefore uses 2020-2023. (EAGLE-I 2019-2021 were all downloaded, md5-verified, and used for exposure, non-outage flags and T history.)
- DEVIATION: Weather access route: the Open-Meteo archive API's free-tier rate limits (HTTP 429 after one 10-location x 6-year request; ~10,000 weighted calls/day) cannot serve 632 county centroids within the budget. The same Open-Meteo ERA5-based archive was read from Open-Meteo's official open-data mirror (s3://openmeteo .om files) with the era5_seamless composition (ERA5-Land 2 m temperature and snow depth; ERA5 precipitation and 10 m wind), aggregated locally to county local calendar days (tmin, tmax, precipitation sum, max wind speed, max snow depth). Checked against API output: ERA5 precipitation and wind identical; ERA5-Land tmin within ~0.1 C and snow depth identical at a test point. Weather covers 2020-2024 only (2019 rows are never used).
- DEVIATION: Wall-time budget: the preregistered cap was 12 h; the pipeline ran 2026-09-29 08:35Z to 21:42Z (about 13.1 h) because of repeated agent-session drops, a lost estimation run (recorded as estimates_lost), and CPU contention from other sessions (load average up to ~310 on 16 cores). No step was repeated with different settings; the rerun used the unchanged primary specification.
- Note: ACS 2019-2023 B01003/B25024 read from the Census table-based summary files (the Census data API now requires a key); identical estimates. Connecticut: EAGLE-I uses the eight legacy counties, so 2020 boundaries/gazetteer are used and the CT counties take ACS 2017-2021.
- Note: County time zone: IANA zone of the 2020 gazetteer internal point via timezone-boundary-builder 2024a polygons (timezonefinder not installable offline).
- Note: EAGLE-I hourly mean = sum of 15-min snapshots / number of national snapshots in the hour; hours with no national snapshot (collection gaps, 83 in 2019-2024) carried forward so they do not create artificial onsets. No DQI-based exclusion (not in the pilot preregistration).
- Note: Event year = UTC start year. Pilot population has no geographic restriction (226 events, 174 CONUS-only); non-CONUS events enter only through reporting-adequate counties.
- Note: Analysis windows truncated at 2024-12-31 23:00 local so no 2025 outcome is needed.
- Note: NFIRS: 82 type-353 points geocoded into a county of a different state than STATE were kept as geocoded (point-in-polygon rule); 2,037 type-353 rows unassignable (no point, no ZIP match) excluded.
- Note: Reporting adequacy 'incident of any type' measured by county-polygon aggregate queries (geocoded incidents only).
- Note: T floored at 0.1 x county training mean rate only where a Poisson likelihood is needed (deviance, calibration, intervals, z); excess uses unfloored T. Sensitivity with an absolute floor of 1e-4 reported.
- Note: Calibration slope = coefficient on log(mu) in a Poisson GLM of y on log(mu). 90% PI coverage = randomized-PIT coverage (the discrete Poisson quantile interval over-covers mechanically at county-hour counts); naive coverage also reported.
- Note: Pseudo-onsets: real pilot county onsets drawn with replacement; pseudo-onset in the same county, same local hour and season, window -6..+72 h wholly in validation non-outage hours (fallback: any county with such a window).
- Note: E1-FE: PPML over all hours of reporting-adequate county-years 2022-2024 (FE county x hour-of-week, census division x local date), county-clustered SE; only its sign enters K3.
- Note: K3 deviation = max |beta_on(x) - beta_on(primary)| / |beta_on(primary)| over the two other instruments.
- Note: R: first 24 h after event start; placebo counties reporting-adequate, within 250 km of the mean episode-county centroid, not episode counties, peak fraction out < 1% over start-6h..start+72h.
- Note: S3: event is non-weather if no episode county had an active VTEC warning (significance W; county UGC or zone UGC mapped by NWS zone-county correlation files) within +/-12 h of its onset.
- Note: CO arm: single-onset = all episode onsets within 24 h of event start and one episode per county; event day = 24-h block from start; Poisson with event FE, day, tmin, snow depth, offset log(still-out customer-days); snowstorm placebo and outage excess against the county's mean daily 424 over the previous 28 non-outage days, per 100,000 residents per day.
- Note: V1 pairs onset lags 0-5 with stock = customers out 6 h earlier. V2 restricts the analysis rows to counties with >= 25 type-353 in the prior year; instruments are not retrained. V3 changes only the placebo radius.
- Note: 2026-09-29 ~21:00 IST: repeated agent resumes had launched three concurrent 'estimate.py run' processes (started ~19:58, 20:10, 20:29 IST) writing to the same outputs. The parent stopped the two newer ones (pids 64932, 71079) before any of them had written estimates.json; the oldest (pid 56830) was left to complete. Their ledger records show the terminated runs. No estimate was read or chosen between runs.
- Note: Instrument validity (instruments_v2, before any estimate): L passed deviance, calibration and PI-coverage tests and its pseudo-excess CI contained 0, but its pseudo-onset |z|>1.96 share was 8.4% (> 7%), so by the preregistered rule the primary instrument is G. The v2 rerun only floored T for counties with zero training mean (max(0.1 x county mean, 1e-4)); it changed no G/L fit.
- Note: Total download volume was not tracked by the pipeline; experiments/raw holds 3.2 GB (EAGLE-I 2019-2021 CSVs and NFIRS row extracts), weather .om reads were streamed; well under the 25 GB cap.

## Budget

- Downloaded not tracked by the pipeline (experiments/raw holds 3.2 GB) (limit 25 GB); wall time 2026-09-29T08:35:12Z to 2026-09-29T21:43:54Z; spend $0.

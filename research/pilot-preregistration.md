# Development-pilot preregistration (frozen 2026-09-29, before any pilot run)

Status: developmental (critic union, unanimous). This pilot uses development
data only. Its numbers decide whether the study proceeds to contract lock;
they are not confirmatory evidence. The 2025 NFIRS outcome block stays
untouched: no 2025 incident-level or code-level NFIRS query of any kind.

Origin records: `studies/_ideation-2026-09-28-gapfirst/novelty/C28.json`,
`critics/adjudication.md`, `critics/{opus,gpt,glm}-C28.json`.

## Question

Does losing power produce an excess of fire-department stalled-elevator
rescues at outage onset, separable from the storm that often causes the
outage, and does that excess follow customers newly losing power rather than
customers still out?

## Data

| Source | Use | Access |
|---|---|---|
| NFIRS PDR Lite ArcGIS layers 2019–2024 (`NFIRS_PDR_Light_Service_{2019,2020,2022,2023,2024}`, `NFIRS_PDR_Light_2021`) | Outcomes, reporting-coverage filter | Open, public domain |
| EAGLE-I county 15-minute customers out, 2019–2024, and modelled county customer counts (Figshare, CC BY 4.0) | Exposure, events | Open |
| EAGLE-I × NWS VTEC harmonised dataset (Zenodo 18472460) or IEM VTEC archive | Non-weather outage arm | Open |
| Census 2023 gazetteer; ACS 2019–2023 5-year B25024 (units in structure); county population | Geography, housing stock, rates | Open |
| Open-Meteo archive (ERA5-based) daily tmin, tmax, precipitation, wind, snow depth at county centroids | Covariates | Open, CC BY 4.0 |
| Census ZCTA–county relationship file | Fallback geolocation | Open |

## Definitions

- **Outcome.** NFIRS `INC_TYPE == "353"` (removal of victims from stalled
  elevator). Keep `AID` received or none; drop aid given (codes 3, 4, 5).
  County by point-in-polygon of the geocoded point; fallback to the ZCTA with
  the largest county share. Hour from `ALARM`, which stores local wall-clock
  time in a UTC epoch.
- **Time alignment.** EAGLE-I timestamps are treated as UTC and converted to
  each county's local time (IANA zone from the county centroid, DST-aware).
  This convention must be confirmed on two non-weather events before any
  estimate (see execution validity).
- **County outage episode.** Hourly mean customers out ≥ max(5,000; 10% of
  the county's customers) for ≥ 4 consecutive hours.
- **Event (independence unit).** Episodes linked when county centroids are
  within 250 km and onsets within 24 h. All uncertainty resamples events.
- **Pilot population.** 2022–2024 events with at least one county reaching
  ≥ 20,000 customers out (≈ 186 events).
- **Reporting-adequate county-year.** In the previous calendar year the
  county had at least one NFIRS incident of any type on ≥ 95% of days and
  ≥ 12 type-353 incidents. (Aggregate prior-year totals only; disclosed as
  outcome-informed eligibility.)
- **Exposure per county-hour.** `out` = hourly mean customers out;
  `onset3` = Σ over lags 0–2 h of max(0, out_h − out_{h−1});
  `stock` = out_{h−3} (customers already out for ≥ 3 h).
- **Analysis window.** From 6 h before the county's first outage hour to
  72 h after the event start.

## Counterfactual instruments

Trained only on non-outage county-hours (county fraction out < 0.5% within
±72 h) of reporting-adequate county-years, 2019–2023, excluding a random 10%
of weeks held out for validation.

- **T** — trailing 28-day same-hour-of-week mean over non-outage hours.
- **G** — Poisson GLM: county FE + hour-of-week FE + month + US federal
  holiday + daily tmin, tmax, precipitation, wind + linear trend.
- **L** (the learned instrument) — gradient-boosted Poisson regression with
  county long-run mean, hour-of-week, day of year, holiday, trend, daily
  weather, T as a feature, and county all-incident counts lagged ≥ 7 days.

**Validity tests** on held-out non-outage periods (the held-out weeks plus all
2024 non-outage hours):

1. Poisson deviance of L ≤ that of T and of G.
2. Calibration slope 0.9–1.1; 90% predictive-interval coverage 0.87–0.93.
3. 1,000 pseudo-onsets at random non-outage times (hour- and season-matched):
   share with |z| > 1.96 in 3–7%; mean pseudo-excess 95% CI contains 0.

**Primary instrument rule.** Use L if it passes tests 1–3; otherwise use G
and report that the learned instrument added nothing.

## Estimands

- **E1 (primary).** β_on: excess type-353 incidents per 10,000 newly-out
  customers, from a linear regression over outage-county analysis-window
  hours of excess = observed − counterfactual on `onset3/10k` and
  `stock/10k`, with 95% intervals from 2,000 event-level bootstrap
  resamples.
- **E1-FE (instrument-free check).** Poisson regression of observed counts on
  `onset3` and `stock` with county × hour-of-week FE and census-division ×
  date FE (absorbing each day's regional hazard).
- **S1 (onset, not stock).** Ratio β_st / β_on.
- **S2 (housing stock).** Interaction of `onset3` with the county share of
  housing units in structures of ≥ 20 units (ACS B25024), standardised.
- **S3 (non-weather arm).** β_on on events with no active NWS warning in the
  county within ±12 h of onset.
- **Placebo ratio R.** During each event's first 24 h: mean excess per 100,000
  residents per hour in hazard-only placebo counties (within 250 km of the
  event centroid, peak fraction out < 1%) divided by the same in outage
  counties.
- **CO arm (secondary).** Type-424 incidents per still-out customer-day over
  event days 1–10 for single-onset events with ≥ 50,000 still-out
  customer-days after day 2: log-rate slope β_age per event day, with event
  FE, daily tmin and snow depth. Placebo: snowstorm days (county snow-depth
  increase ≥ 10 cm) with fraction out < 0.5%.
- **Dropped:** invalid assists (554).

## Decision rules

- **K1 — primary claim.** KILL if the E1 95% interval includes 0, or if R ≥ 0.5.
- **K3 — instrument invariance.** β_on under L, G and T (and the E1-FE sign)
  must agree within ±15%. 15–25%: report as instrument-sensitive. > 25%:
  KILL the primary claim as instrument-dependent.
- **S1.** Claim "onset, not stock" only if β_st / β_on < 0.5 with the
  interval's upper bound < 1.
- **S2.** Claim housing-stock moderation only if its interval excludes 0.
- **S3.** Claim the non-weather result only if ≥ 10 such events exist and
  its interval excludes 0; otherwise report "insufficient".
- **CO arm.** KILL "no decay" if β_age ≤ −0.10/day with upper 95% bound < 0;
  UNDERPOWERED if interval width > 0.20/day; supported only if the interval
  lies within (−0.05, +∞) and the snowstorm placebo excess is < 50% of the
  outage excess.
- **Pilot outcome.** PASS → design the locked contract and the one-time 2025
  confirmation. KILL → archive as an honest stop.

## Bounded development variants (at most three, all reported)

V1 onset window lags 0–5 h; V2 eligibility ≥ 25 type-353/yr; V3 placebo
radius 150 km. Decisions use the primary specification only.

## Execution validity (before any estimate)

1. Confirm the EAGLE-I UTC convention on two non-weather events (Moore
   County, NC, 3 Dec 2022 substation attack; one other equipment-failure or
   sabotage outage).
2. Recover the Manhattan 13 July 2019 blackout surge: type-353 peak in local
   hours 19–21 in the blackout ZIP codes.
3. A software smoke run of the full pipeline on one event.

A crash before any estimate is an implementation failure and may be repaired.

## Budget

≤ 25 GB downloaded, ≤ 12 h wall time, zero spend. Every NFIRS query is logged
to `experiments/logs/outcome-access.jsonl` with layer, filter and row count.

## Modal-outcome pre-mortem

Most likely: E1 positive and hazard-separated; L ties G and T (primary
instrument G); S1 supported; S2 uncertain; CO arm underpowered. That outcome
supports an exposure-response paper at a disaster-medicine venue, with the
learned instrument reported as adding nothing.

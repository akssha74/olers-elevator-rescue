# Strengthening plan v2 (development data only; written 2026-09-30)

Trigger: adversarial peer match at *Prehospital and Disaster Medicine*
(`reviews/peer-match-pdm.md`) = **below** (18/30). Design exceeds every PDM
peer; consequence and several estimand choices do not. The author fixed the
study and venue; this plan lifts the study to parity before any contract
lock. Scope and seals are as in `exploratory-plan.md`: 2022–2024 events only
for outcomes; 2020–2021 outage windows and all 2025 NFIRS data sealed.

## Defects to fix first

1. **S3 warnings coverage.** The warnings file covers Dec 2021–Dec 2022 only,
   mislabelling 2023–2024 hurricanes as non-weather. Rebuild warnings for
   2019–2025 from the IEM VTEC archive (county/zone UGC, significance W, all
   hydro-meteorological phenomena), verify coverage by year, and rerun S3.
2. **Instrument variance model.** G fails the calibration (0.857) and
   pseudo-onset (7.4%) tests; L fails only the pseudo-onset share (8.4%),
   consistent with Poisson z-scores under overdispersion. Fit a dispersion
   model on training non-outage hours only (negative binomial or
   quasi-Poisson by county size), recompute the validity tests on held-out
   non-outage periods, and choose the primary instrument by the unchanged
   rule. No event-window outcome may inform this step.

## New estimands (explore on 2022–2024; confirm later)

3. **Event-study DiD (candidate primary).** Excess (observed − instrument) by
   hour relative to each county's onset, −24 to +72 h, in outage counties
   versus hazard-only placebo counties of the same event; pre-trend test on
   −24 to −7 h; total outage-attributable excess per event and per 100,000
   customers out. This replaces the onset-only regression whose constant
   carried 76% of the excess and captures the 34% pre-onset excess seen by
   the peer match (EAGLE-I timing lag or sub-threshold early outages).
4. **Dense-metro estimand.** Counties in the top decile of housing units in
   ≥ 20-unit structures per customer, with a relaxed outage definition
   (≥ 1% of customers and ≥ 2,000 out for ≥ 2 h). Report excess per 100,000
   customers out and per event.
5. **Operational translation.** From NFIRS ALARM, ARRIVAL and LU_CLEAR:
   excess rescue-unit-hours per 100,000 customers out, by density tier; a
   simple staging rule ("expected elevator rescues in the first 6 h ≥ 1")
   frozen on development data for one-time scoring on 2025.
6. **Medical co-outcome.** NFIRS 321 (EMS call excluding vehicle accident)
   and 311 (medical assist) with the same design, as a secondary outcome that
   gives the study medical meaning for PDM readers; report reporting-drift
   diagnostics by year.
7. **Robustness.** Leave-one-event-out and hurricanes-excluded estimates;
   per-event effect distribution with a prediction interval.
8. **Power.** Simulate interval widths and power for the confirmation blocks
   (2020–2021, 2025) from the development event-level variance, before any
   unseal.

## v2.1 refinements after the exploratory run (2026-09-30)

Source: `experiments/derived/exploratory/exploratory-summary.md`.

- **Primary candidate is total excess, not the onset slope.** Of 776
  [572, 1,017] excess rescues in outage windows, the onset term explains 188;
  the event-study DiD (item 3) must estimate total outage-attributable excess
  per event and per 100,000 customers out, against placebo counties.
- **Recording lag.** Excess peaks 1 h before EAGLE-I's recorded onset
  (Moore County shows the same ~1 h lag). The event-study window starts at
  −6 h; hours −6 to −1 count toward the outage effect; the pre-trend test uses
  −24 to −7 h. Fixed now, before any sealed block is read.
- **Leverage.** Beryl holds 55% of onset leverage. Report pooled DiD with
  event bootstrap, leave-one-event-out range, estimate without the top
  leverage event, and the median of event-level excess per 100,000 customers
  out. The confirmatory estimator must be named before unsealing.
- **Denominator quality.** EAGLE-I modelled customers are implausibly low in
  several NC counties. Add a data-quality rule: exclude county-years whose
  EAGLE-I customers are < 50% of ACS occupied housing units; report how many
  are excluded. Use ACS share of units in ≥ 20-unit structures (not u_c) for
  the dense-metro tier.
- **High-rise gradient absent.** Keep dense-metro (item 4) as secondary,
  descriptive; do not promote it to co-primary.
- **Time of day.** Stratify excess and rescue-unit-hours by onset band
  (00–06, 06–12, 12–18, 18–24); overnight excess is near zero.
- **Power.** Item 8 must project power for the DiD total-excess estimand and
  for the medical co-outcome, per block and combined (2020–2021 + 2025).

## Reporting obligations for PDM (manuscript stage)

STROBE checklist; ethics statement (public de-identified data; a formal
not-human-subjects determination from the author's institution is required
before submission); ≤ 4,000 words; 375-word structured abstract; Word file.

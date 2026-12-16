# Confirmatory preregistration (frozen 2026-09-30, before either sealed block is read)

Development evidence (2022–2024) is in `experiments/derived/pilot-summary.md`,
`experiments/derived/exploratory/`, and `experiments/derived/strengthen/`.
Nothing below was chosen after reading any 2020–2021 outage-window outcome or
any 2025 NFIRS outcome; none has been read.

## Blocks (each evaluated exactly once)

| Block | Events | Role | Instrument overlap |
|---|---|---|---|
| B1 | 2020–2021 | Internal replication | Counterfactual models were trained on 2020–2023 non-outage hours, so B1 is out-of-window but not out-of-time. Disclosed. |
| B2 | 2025 | Final out-of-time confirmation | None; fully out-of-time. Last NFIRS year. |

Event, episode, eligibility, data-quality, window and placebo definitions are
those used in `experiments/code/strengthen.py` for the development block
(pilot definitions; county ≥ 20,000 customers out; EAGLE-I customers ≥ 50%
of ACS occupied units; placebo counties within 250 km with peak fraction out
< 1%). Eligibility uses the previous year's NFIRS all-incident totals.

## Primary endpoint

Total outage-attributable excess stalled-elevator rescues (NFIRS 353, aid
given excluded) per 100,000 customers out, over hours −6 to +72 relative to
each outage county's recorded onset, from the event-study DiD against
same-event placebo counties with the **per-event placebo ratio**
(`event_rho`), using the **learned counterfactual L** (the only instrument
passing all validity tests, `derived/strengthen/instrument-validity-v2.json`).
Customers out = sum over outage counties of peak customers out in hours
0–72. Intervals: 2,000 event-level bootstrap resamples, percentile.

Development value: 2.81 [2.20, 3.60] per 100,000 customers out.

## Decision rules

- **R1 (replication, B1):** lower 95% bound > 0.
- **R2 (confirmation, B2):** lower 95% bound > 0.
- **R3 (materiality):** pooled B1 + B2 lower 95% bound ≥ 1.0 per 100,000
  customers out. Derivation: 1.0 per 100,000 means a 1-million-customer
  outage adds 10 elevator rescues, about 8 rescue-unit-hours at the
  development burden of 0.84 unit-hours per rescue — the scale at which
  pre-staging one technical-rescue unit per affected dense county is a
  meaningful choice.
- **R4 (pre-trend):** joint pre-trend test over −24 to −7 h has p > 0.05 in
  each block. If it fails, report the level-shift-adjusted estimate and
  downgrade that block's result to "not interpretable".
- **Verdict:** CONFIRMED if R1–R4 all pass. PARTIAL if exactly one block
  fails R1/R2/R4 but R3 passes on the pooled estimate. NOT CONFIRMED
  otherwise.

## Pre-specified secondary analyses (claims only as stated)

- **Instrument invariance:** report G and T. If either differs from L by more
  than 25%, flag the pooled estimate as instrument-sensitive.
- **Estimator sensitivity:** EB-shrunk placebo ratio (`eb_rho`), pooled
  placebo ratio, no data-quality rule, 150 km placebo radius.
- **Density gradient:** top-minus-bottom tertile of the county share of
  housing units in ≥ 20-unit structures (ACS B25024), pooled B1 + B2. Claim
  only if the interval excludes 0.
- **Rescue-unit-hours:** excess per 100,000 customers out (descriptive).
- **EMS calls (NFIRS 321):** same design with the weather-clamped Gm
  counterfactual and EB placebo ratio, pooled B1 + B2; claim only if the
  interval excludes 0 and the pre-trend passes. Report reporting-drift
  diagnostics for 2020–2021 and 2025.
- **No active warning:** events with no NWS warning in any outage county
  within ±12 h of onset, using the rebuilt 2019–2025 IEM VTEC warnings
  table; estimate the primary endpoint if ≥ 10 such events exist in pooled
  B1 + B2; claim only if the interval excludes 0.
- **Staging rule (B2 only):** score the frozen rule
  `derived/strengthen/staging-rule-frozen.json` (sha256
  `40db277bf9d1fd11b6c53d6a0beb447a2eb3ff915090ef41518e6ed4bcc5792c`)
  once on 2025 against its written success criteria.
- **Leverage:** leave-one-event-out range and median event rate per block.

Dropped from confirmatory claims: CO (424) arm (underpowered in
development), medical assists (311; pre-trend failed), invalid assists (554).

## Execution safeguards

1. **Dry-run reproduction first.** The confirmation runner must reproduce the
   development numbers for 2022–2024 exactly (primary estimate and interval
   to four decimals) before either sealed block is read. Any difference stops
   the run.
2. **Code freeze.** SHA-256 hashes of every script the runner imports are
   written to `experiments/derived/confirm/code-freeze.json` before
   unsealing; the runner refuses to start if any hash changes.
3. **One read per block.** All NFIRS queries for 2020–2021 outage windows and
   2025 are logged in `experiments/logs/outcome-access.jsonl`; each block's
   estimates are computed once and written immediately.
4. **Crash rule.** A failure before any estimate is written may be repaired
   once, with the incident recorded and a second dry run; a failure after an
   estimate exists may not be rerun with changed settings.

## Power (from development, `derived/strengthen/item8_power.json`)

Primary endpoint at the development effect: 1.00 (B1), 1.00 (B2); at half the
effect 0.94 (B1), 0.72 (B2), 0.99 (pooled). EMS co-outcome pooled at the
development effect: 0.73.

## Amendment A1 (dated 2026-09-30, before either block is read)

Source: `reviews/peer-match-pdm-v2.md`. Nothing here changes the primary
endpoint, the decision rules R1–R4, or the verdict definitions.

**Disclosures.**
- The 2020–2021 NFIRS 353 rows and daily all-incident counts were
  downloaded during the pilot to train the counterfactuals on non-outage
  hours; the trailing feature T is masked to non-outage hours
  (`panel.py`). No estimate on a 2020–2021 outage window has been computed.
  B1 sealing is therefore procedural (code guard and access ledger), not
  physical.
- L's variance model (negative-binomial dispersion) was revised after L
  failed its first pseudo-onset test; the revised L is the one frozen here.
  Its pass is marginal (pseudo-onset false-positive share 6.9% against a 7%
  ceiling; prespecified variants 7.8%, 7.0%, 7.2%), which is why G and T
  invariance is reported beside every primary estimate.
- The 2025 EMS test has no hurricane landfall (NOAA), so the pooled EMS
  test rests mainly on 2020–2021.

**A1.1 2025 reporting completeness (B2 only; NFIRS's final year, NERIS
transition).** The B2 read also retrieves 2025 daily incident counts
excluding INC_TYPE 321 and 353 (needed anyway for L's lagged features). A
B2 outage-county window is kept only if (a) the county's count over days −35
to −8 before onset is ≥ 70% of the same calendar days one year earlier, and (b) the
layer's national count for the onset month is ≥ 70% of the same 2024 month.
Placebo counties must pass (a). B2 is also reported without this rule. If
fewer than 8 events remain, B2 is declared uninformative; the verdict can
then be at most "REPLICATED (B1); 2025 UNINFORMATIVE", never CONFIRMED.

**A1.2 2025 prediction-path dry run.** Before unsealing B2, the runner must
rebuild the 2024 L predictions from raw inputs through the exact code path
that 2025 will use (panel extension, lagged features, weather, frozen model),
and match the existing 2024 predictions to 1e-6 relative error.

**A1.3 Bounds reported beside the primary.** The unadjusted
observed-minus-expected rate (no placebo adjustment; development 2.59) and
the EB-shrunk placebo ratio (development 2.88) are reported next to the
primary estimate in the abstract and results.

**A1.4 Hazard-matched placebo sensitivity.** Placebo counties restricted to
those whose NWS warning status (any VTEC W within ±12 h of onset) matches the
event's outage counties. Reported, not a claim rule.

**A1.5 Fixed-sequence secondary claims.** Secondary claims are tested in this
order, and a claim is made only if every earlier one was made: (S1) density
gradient; (S2) no-active-warning events on the primary endpoint; (S3) EMS
calls (321); (S4) two-clock contrast. Later items are reported with
intervals only. Instrument invariance, estimator sensitivities, bounds,
rescue-unit-hours and leverage are robustness reports, not claims. Only the
primary endpoint carries a P value.

**A1.6 Two-clock contrast (S4).** On pooled B1 + B2: share of the total
excess 353 in hours −6 to +24, and share of the total excess 321 in hours +24
to +72 (development: 0.86 and 0.83). Claim only if S3 was claimed and both
shares have event-bootstrap lower 95% bounds > 0.5.

**A1.7 Naive staging comparators (B2, scored once with the frozen rule).**
(a) Customers-out threshold: stage if OUT0 ≥ τ, with τ set on development so
its development trigger count equals the frozen rule's. (b) Baseline-only:
stage if B6_c ≥ τ_b, matched the same way. (c) Stage-always. Metric: onsets
with ≥ 1 observed rescue in hours 0–5 captured by triggers, with triggers
per captured onset. The frozen rule "adds value beyond outage size" only if
its captured-onset count minus comparator (a)'s has an event-bootstrap lower
95% bound > 0; otherwise the paper reports the operational rule as the
customers-out threshold. Thresholds are frozen in
`derived/confirm/staging-comparators-frozen.json` before unsealing.

**A1.8 Calibration of the interval (development only, before unsealing).**
Placebo-onset simulation on 2022–2024: each event's onset is moved to a
random non-outage time in the same counties, the primary estimate and
interval are recomputed (≥ 200 replicates, ≥ 500 bootstrap resamples each),
and the false-positive rate is reported. A second arm adds a known Poisson
excess at the development magnitude and reports interval coverage and power
under L. Both arms run at the block sizes that R1–R3 use, by resampling
development events without replacement: 46 (B2), 90 (B1) and 136 (pooled),
plus the full 147. BCa intervals are reported as a sensitivity. If the
false-positive rate at a block's size exceeds 10%, that block's rule uses the
BCa interval instead of the percentile interval (decided here, before
unsealing). Coverage below 0.90 at a block's size is disclosed beside that
block's result.

**A1.9 Warning definition across blocks.** The no-active-warning subgroup
(S2) and the hazard-matched placebo (A1.4) use the rebuilt table
`scratch/warnings_full_W_county.parquet` (all VTEC W warnings, zone-to-county
mapping by the zone file in force at warning start). Fire-weather zone data
are incomplete for 2019–2021, so red-flag warnings are under-mapped in B1. A
sensitivity that ignores red-flag warnings in every block is reported beside
S2; the development result is unchanged by it (19 of 152 events either way).

**A1.10 External calibration (descriptive).** Rates per 100,000 households
or customers from Tokyo 2006, Japan 2011, Madrid/Iberia 2025 and Manhattan
2019 are plotted against the pooled densest-decile estimate, with
denominator caveats. Not a test.

**A1.11 P values.** The primary endpoint's two-sided P value per block and
pooled is obtained by inverting the event-bootstrap percentile interval: the
smallest α for which the 100(1 − α)% interval excludes 0 (resolution 1/2,000;
reported as P < .001 below that). If A1.8 switches a block to BCa, the same
inversion uses BCa. The pre-trend tests (R4) are design diagnostics: the main
text reports pass or fail, and their P values appear only in the supplement.
No other P values are reported.

## Amendment A2 (dated 2026-09-30, after the A1.8 calibration, before either block is read)

Source: `experiments/derived/confirm/a1_8-calibration.json` (development data
only). With no true effect, the primary estimator reads about +0.18 to +0.19
per 100,000 customers out at every block size when the placebo windows lie in
L's training rows, giving a 10–12% false-positive rate that BCa does not fix.
When every window lies outside L's training rows, the offset is about 0, the
false-positive rate is 5–6% at ≥ 90 events and 9–10% at 46–47 events, and
coverage is 0.90–0.95. The offset is attributed to in-sample prediction of
placebo windows. L's training rows include 2020–2023 non-outage hours, so the
offset applies to B1 and to development; every 2025 hour is outside them.
The primary endpoint and the pass/fail structure of R1–R4 are unchanged; only
the interval each rule reads changes, and never in the lenient direction for
B1 or the pooled estimate.

**A2.1 Block-matched calibration arm.** Each block's A1.8 switch rule reads
the calibration arm that matches its relation to L's training rows: B1 the
main (in-sample) arm; B2 the out-of-sample (validation-hours) arm; pooled the
main arm. B2 therefore uses the percentile interval (false-positive rate 9.6%
and 9.2% at 46 and 47 events, below 10%); B1 and pooled keep BCa.

**A2.2 Offset-shifted intervals for rules on B1 and pooled.** R1 and R3, and
the S2 claim (no-active-warning events, pooled), are evaluated on the BCa
interval shifted down by the main-arm null mean at the block's size (B1:
0.189 at 90 events; pooled: 0.183 at 136, 0.187 at 137; for other sizes,
linear interpolation between the tabulated sizes). The unshifted estimate
and interval are reported beside it. The development estimate is reported
the same way (shift 0.180 at 147 events). The density gradient (S1) is a
difference between tertiles and the two-clock shares (S4) are ratios, so
they are not shifted. The EMS arm (S3) uses a different counterfactual that
was not calibrated; this is disclosed. The A1.11 P value inverts the same
interval the rule reads (shifted BCa for B1 and pooled, percentile for B2).

**A2.3 Disclosure.** The manuscript reports, beside each block's result, the
calibration arm used, its false-positive rate and its coverage at that size.

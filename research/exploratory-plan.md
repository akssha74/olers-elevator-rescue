# Exploratory strengthening plan (development data only; written 2026-09-30)

Everything here is **exploratory**, uses only the 2022–2024 pilot events and
the fitted instruments, and informs the confirmatory preregistration. It may
not be reported as confirmation.

Sealed and not to be read for outcomes: outage windows of **2020–2021**
events (reserved as an internal replication block) and all **2025** NFIRS
data (final confirmation block). Exposure-only enumeration of 2020–2021 and
2025 events (EAGLE-I) is allowed.

## Analyses

- **X1 Magnitude.** Translate β_on into excess rescues per newly-out
  customer, accounting for the three-hour onset aggregation, per million
  newly-out customers, and the implied total excess across the pilot, with
  event-bootstrap intervals (instrument G).
- **X2 Elevator exposure.** u_c = housing units in structures of ≥ 20 units
  (ACS B25024) per EAGLE-I customer. Compare `onset3` alone against
  `onset3 × u_c` (and both together) by leave-events-out predictive Poisson
  deviance of excess counts; report the coefficient on `onset3 × u_c`.
- **X3 Tiers.** Excess per 100,000 newly-out customers by tertile and top
  decile of u_c, with intervals.
- **X4 Event distribution.** Per-event excess in the first 24 h after onset;
  share of total excess from the top five events; leave-one-event-out range
  of β_on.
- **X5 Time of day.** Excess by local onset-hour band (00–06, 06–12, 12–18,
  18–24).
- **X6 Lag profile.** Distributed-lag coefficients for onset lags 0–5 h.
- **X7 Power for confirmation.** Enumerate 2020–2021 and 2025 events with the
  pilot definitions (exposure only) and eligible county counts; project the
  interval width for β_on and for the X2 coefficient in each block from the
  pilot's event-level variance.

## Outputs

`experiments/derived/exploratory/` (one JSON per analysis plus
`exploratory-summary.md`), ledger records for each step.

# Post hoc CAD label-specificity and multi-year pooled NFIRS onset-window checks

Strictly post hoc checks using frozen local data only (no edits to frozen artifacts or manuscript), addressing Reviewer 1 #4 (2019 sample size: 26 events) and #5 (CAD elevator calls vs. confirmed entrapments).

Reproduce from study root:

```bash
../../.venv/bin/python -B paper-icccit/revision/cad-and-pooled/run.py
```

## 1. CAD label-specificity and NYC breakdown (Reviewer 1 #5)

- **Baseline verification (`rtol = 1e-12`)**: All 7 agencies (6 with outage onsets; 42 outage onsets, 71 controls, 80 outage calls): `A_CAD = 15.9078` (95% percentile CI `[8.3309, 25.5637]`), `SR_CAD = 4.9596 [2.6420, 9.6573]`.
- **Agency classification (`experiments/derived/confirm-v2/C2/crosswalk.json`)**:
  - *Explicit entrapment / occupied-car / rescue (5 agencies)*: `seattle` (`Rescue Elevator`), `sf` (`Elevator / Escalator Rescue`), `ramsey` (`ELV - Elevator Rescue`), `nyc` (`Elevator Emergency - Occupied` + `Undefined`, excluding `Unoccupied`), `cincinnati` (`STUCK`, `=STUCK`, IAED Fire Protocol-56 Elevator/Escalator Rescue `STUCK*`/`TRAP*`/`INVEST*`). In C2-confirm outage onset windows, all 9 NYC primary calls were `Occupied` (0 `Undefined`) and all 11 Cincinnati calls were `STUCK`/`=STUCK`/`STUCK - 56B1` (0 `INVEST`).
  - *General elevator malfunction / response (2 agencies)*: `montgomery` (`ELEVATOR MALFUNCTION*` + `ESCALATOR ENTRAPMENT`; 2 onsets, 21 outage calls: 20 `ELEVATOR MALFUNCTION-FIRE ROUTINE RESPONSE`, 1 `ELEVATOR MALFUNCTION`), `everett` (`ELEV` = `'ELEVATOR RESPONSE'`; 0 outage onsets, 2 controls).
- **Restricted subsets** (2,000 stratified-bootstrap resamples, seed `20290429`):

| Subset | Onsets | Controls | Outage O | A_CAD per 100k (95% CI) | SR_CAD (95% CI) |
|---|---:|---:|---:|---|---|
| Baseline (all 7 agencies) | 42 | 71 | 80 | 15.91 [8.33, 25.56] | 4.96 [2.64, 9.66] |
| Explicit entrapment/rescue (5 agencies) | 40 | 54 | 59 | 12.21 [5.74, 21.31] | 4.61 [2.23, 10.62] |
| Explicit 5 (NYC Occupied-only) | 40 | 54 | 59 | 12.21 [5.92, 21.21] | 4.61 [2.29, 10.63] |
| Strict rescue-only (3 agencies: ramsey, seattle, sf) | 24 | 20 | 39 | 12.68 [4.54, 24.51] | 5.99 [2.09, 25.32] |
| Strict rescue-only 3 + NYC Occupied-only | 27 | 39 | 48 | 13.69 [5.96, 25.67] | 5.63 [2.32, 18.12] |

- **NYC occupied vs. unoccupied breakdown** (3 outage onsets, 19 controls):
  - `Occupied` only: O = 9 (E = 2.45), control O = 16 (E = 19.33); `A_CAD = 21.83 [9.13, 47.02]`, `SR_CAD = 4.45 [1.61, 25.57]`. (Identical to NYC primary `Occupied + Undefined` because `Undefined` had 0 outage and 0 control calls.)
  - `Unoccupied` (verified exact against frozen `C2/results.json`): O = 6 (E = 0.72), control O = 7 (E = 8.40); `A_CAD = 16.91 [11.14, 23.64]`, `SR_CAD = 10.05 [2.56, 69.63]`.
  - Both occupied-car emergencies and unoccupied elevator alarms surge at outage onset in NYC, confirming that CAD includes both mechanisms while the explicit entrapment/rescue subset remains strongly positive.

## 2. Consistent 4-hour onset window across all NFIRS blocks (Reviewer 1 #4)

- **Baseline verifications (`rtol = 1e-12`)**: `2019 (C1)` reproduces `SR = 13.2048 [8.3557, 17.3663]`, `A = 2.6920 [0.9733, 5.8715]`; `2022–2024 (Dev)` reproduces `SR = 12.4897 [8.7587, 18.4611]`, `A = 1.4312 [1.0112, 2.0864]`.
- **Same estimand across all blocks** (hours −2 to +1, frozen counterfactual `L`, floor `F = 0.01`, 2,000 event-bootstrap resamples, percentile 95% CIs):

| Block | Events | Outage win. | Outage O | SR (95% CI) | A per 100k (95% CI) |
|---|---:|---:|---:|---|---|
| 2019 (C1) | 26 | 62 | 85 | 13.20 [8.36, 17.37] | 2.69 [0.97, 5.87] |
| 2020–2021 (B1) | 90 | 299 | 181 | 10.66 [7.35, 14.69] | 0.92 [0.65, 1.23] |
| 2022–2024 (Dev) | 147 | 508 | 466 | 12.49 [8.76, 18.46] | 1.43 [1.01, 2.09] |
| 2025 (B2, A1.1 rule) | 39 | 72 | 62 | 15.53 [9.61, 25.32] | 1.18 [0.38, 3.12] |
| **Pooled 2019–2025 (all 4 blocks)** | **302** | **941** | **794** | **11.32 [9.09, 14.08]** | **1.30 [1.01, 1.69]** |
| Pooled OOS (2019, 2020–2021, 2025; excl. Dev) | 155 | 433 | 328 | 11.70 [8.78, 15.27] | 1.17 [0.81, 1.71] |
| 2025 (B2, no A1.1 rule; sensitivity) | 47 | 97 | 81 | 16.71 [11.40, 26.93] | 1.23 [0.55, 2.65] |
| Pooled 2019–2025 (with B2_norule; sensitivity) | 310 | 966 | 813 | 11.45 [9.28, 14.42] | 1.30 [1.01, 1.69] |

## Files

- `PLAN.md` — analysis plan written before execution.
- `run.py` — reproducible script.
- `cad_agency_classification.csv`, `cad_label_specificity.csv`, `cad_nyc_breakdown.csv` — Check 1 tables.
- `nfirs_onset_by_block.csv` — Check 2 table.
- `results.json` — full JSON output including BCa intervals and raw label audits.
- `inputs.json` — SHA-256 manifest of frozen inputs.

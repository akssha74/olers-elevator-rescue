# CONFIRM-v2 block C1 (2019 NFIRS): exposure-side preparation

CONFIRM-v2 C1 PREP (exposure and eligibility only), for `research/confirmatory-preregistration-v2.md`.

- No type-353 or 321 count of a 2019 outage or placebo window was read, tabulated, plotted or written.
- No outcome statistic was computed.
- The type-353 counts that T needs were held in memory by the frozen `confirm.build_b2_panel`; its y panel file was a symlink to `/dev/null`.
- Machine-readable twin: `prep-summary.json`. Code: `experiments/code/v2_c1_*.py`. Every run has a ledger record with the `v2_c1_` prefix.

## Result

| C1 block (rule E19) | Value | Audit S2 stand-in |
|---|---|---|
| Eligible counties, 2019 | 396 | 415 |
| Events in 2019 under the B1 event rule (any county ≥ 20,000 customers out) | 46 | 46 |
| **Events with a DQ-pass outage window (C1 events)** | **26** | 27 |
| DQ-pass outage windows (counties) | 62 (53) | 66 (56) |
| Placebo windows (events) | 222 (26) | 298 (27) |
| Outage windows lost to the DQ rule | 5 | 5 |
| Sum of peak customers out, outage windows | 2.92 M | 3.03 M |
| No-active-warning events (red flag ignored) | 3 (4) | 3 (4) |

These are expected counts over hours −2..+1: sums of the regenerated 2019 predictions (model outputs, not outcomes):

| Instrument | Outage windows (62) | Placebo windows (222) |
|---|---|---|
| muL (primary) | 3.543 | 78.427 |
| muG | 2.371 | 54.785 |
| muT (muTf) | 2.500 (2.735); 1 window missing | 98.333 (100.214) |

Per-window muL over hours −2..+1 ranges from 0.0015 to 1.06 in outage windows (median 0.0129). Candidate floors F from the preregistration:

| F | Outage windows below F | Placebo windows below F |
|---|---|---|
| 0.01 | 27 | 44 |
| 0.02 | 35 | 76 |
| 0.05 | 50 | 124 |

Over hours 0..+5, muL sums to 4.961 (outage) and 90.675 (placebo). For the clean-onset sensitivity, 30 outage windows have at least 1% of customers out at some hour from −24 to −3.

## Files (sha256)

| File | sha256 |
|---|---|
| `derived/confirm-v2/C1/windows.csv` (284 windows: event, county, role, local onset, tz, peak customers out and other exposure; no outcome) | `a9955f0887973192782b0596a8704f1ae1e19b8e445a87e461e0abb12191959d` |
| `derived/confirm-v2/C1/windows-expected.csv` (E over k −2..+1 and 0..+5 from muL, muG, muT, muTf; lag-edge hours) | `a7835e07eb20a8df3dfc777f5362ef1de8e4899f90ca0c766b09705d0f346af6` |
| `derived/confirm-v2/C1/eligibility-E19.csv` | `ffabf1962f13e633d8b91b4a306ff81a5df6e378da091cab9a20cd9939b0523a` |
| `derived/confirm-v2/C1/windows-summary.json` | `e75cd36c1f2ff2974c27e5ae0bba84b64b525da973f2e337be09c222a8fc6f42` |
| `derived/confirm-v2/C1/windows-build/windows3.json` | `0728e906ab690cb07dc6829095770b0bb4cde76c12e8ce3ed55c78147fddd0d8` |
| `derived/confirm-v2/C1/windows-flags.csv` (per-window prereg-v2 flags; see the last section) | `ea3b93d82196f012c4073e9ab91545903161af004949ec4a86ffbe41499b08b2` |
| `derived/confirm-v2/C1/flags-summary.json` | `9d22a08ca1c82042ad2e20a63ec23c28a8064c567f7eeb8e9fb829c789d22af2` |
| `derived/confirm-v2/C1/windows-path-check-S2.json` | `31b2af2b8366fa13f763813c7151243c178eed2202dfc8270e4cc444a5fb6785` |
| `derived/confirm-v2/C1/weather-2019.json` | `8c0a1916147357a25092ca9154f4fc38df4a0c55a5780cd3a73f6c729e097d99` |
| `derived/confirm-v2/C1/predictions-2019.json` | `1f311ccf17fa1350f31a1a06de3fc9e9e5883c17e27747c16af3061f589442e9` |
| `derived/confirm-v2/C1/predictions-2019-index.json` | `8e00ffc5423c88f4f503aaa056baa2320e2b9adae6cf31580fb01c9d55297897` |
| `derived/confirm-v2/C1/predict-check-2024.json` | `b2179e8271c6dda7d81fb3a867141a3d40b6fea58d938854638d0e1da8fc8530` |
| `derived/confirm-v2/C1/predict-frozen-inputs-2019.json` | `5304a6497380d5e11c06de604fb318b972078990317de33ab1724c874f5e69f4` |
| `derived/confirm-v2/C1/eligibility-E19.json` | `2c773b5a282901f1dd1ce70b6a497a6c5125d2d37cc503584de16af75625d8e3` |
| `derived/confirm-v2/C1/prep-summary.json` | `99965dccf82e9fdfcffb0df2351b5360d5f1dfee3688da7cb7ef7c3a1020efb9` |
| `scratch/confirm-v2/C1/panel_2019/predictions.parquet` (muT, muTf, muG, muL; 632 counties × 8,928 local hours from 2019-01-01) | `dfd065d16f38a9fbd9d9fca53e738d3cc81dd2c9da42ccd67d10128334c55716` |
| `scratch/confirm-v2/C1/panel_2019/exposure.parquet` | `31bd0462c7f6e32a38daa5d567edaaf8c5c13a569ac1063ddd38a529f641d5fa` |
| `scratch/confirm-v2/C1/panel_2019/pred_G.parquet` | `99df48499916be7d65224aceaa4444cbbc44694d7e6397e47f40724e1d3e7c99` |
| `scratch/confirm-v2/C1/weather_daily_2019.parquet` | `9e9343ece001b3d82cd64c79aa377cdfa5c6cffa50ae48a5a6cd1d312d6c2a46` |
| `scratch/confirm-v2/C1/windows-build/windows3.parquet` (all candidate windows before `select3`) | `09d236dfc6fab4a05b6b6c9149f7704e3a1735e60553e7589d22017f6fa4a263` |

| Code file | sha256 |
|---|---|
| `code/v2_c1_common.py` | `da3e73859dd7b6d71ca88dc17b7cfc4a736e7cf2a6bfdbd644da5ce463082d9a` |
| `code/v2_c1_weather.py` | `616dff184cfb443f60c2f723337eea8d1e0d4d68e2f1b0d17ba4a64107956ce3` |
| `code/v2_c1_predict.py` | `0d7e8ce4618f0d273ccbb652e0bb4ba28e84748c310480dcfe3b7396964ac1eb` |
| `code/v2_c1_eligibility.py` | `d3bf70d933d62e06d45a108b5e793945c8a583b1a4cbd99e2cdb1be93891a9b5` |
| `code/v2_c1_windows.py` | `0c74827dab680300f8d63cc14f73f1f93ebef39fc4d65ba35513686daac69673` |
| `code/v2_c1_summary.py` | `9d3dffdd38470c12a01ddfab79800ef88b88cba8d0c1e89ab5e03cd173acc3c3` |

## What was done

1. **2019 weather** (`v2_c1_weather.py`)
   - Source: Open-Meteo `year_2019` and `year_2020` files for all five inputs, for the 632 development-panel counties, read with the frozen `weather_om` reader and `daily` aggregation.
   - `year_2020` completes local 2019-12-31 and is the reader-path check.
   - No 2018 context is needed. The G and L weather features are same-day values, and every panel time zone's local 2019-01-01 starts at or after 05:00 UTC.
2. **2019 predictions** (`v2_c1_predict.py c1`)
   - Exposure panel: the statements of `confirm.prep_b2`, with block years as arguments; EAGLE-I 2019 + 2020; `holidays.US` 2019–2020.
   - G: frozen coefficients (`instrument_G.npz`).
   - T and L: `confirm.build_b2_panel` itself, with `B2_EXPOSURE`, `B2_P0`, `B2_END` and `B2_PREDG` pointed at the C1 panel. `ai_daily` reads the 2019–2020 all-incident pulls (`scratch/allinc`, 632 of 632 counties).
   - Models: saved L (`instrument_L.pkl`); its training means equal `instrument_L_cmean.csv` at float32.
   - Local hours 2019-01-01 .. 2020-01-07.
3. **Rule E19** (`v2_c1_eligibility.py`)
   - 422 county-polygon statistics queries on the 2019 layer, `(INC_TYPE IS NULL OR INC_TYPE NOT IN ('321','353'))`, grouped by `INC_DATE`, through `confirm._excl_job`.
   - Days counted by `confirm._alldays` over 365 days.
   - Part (b) from `eligibility.csv` (year-2021 rows, 2020 AID-filtered type-353 counts).
4. **Windows** (`v2_c1_windows.py`)
   - The feasibility script's path: frozen events with the B1 rule on 2019; `strengthen.build_windows3` through `set_block`, with `block_cfg('B1')` adapted to 2019 and the frozen share20 cut points; DQ and placebo rules; `select3`.
   - Changes from the audit: E19 eligibility, `PRED = None`, and the New York County 2019-07-13 exclusion.

## Verification

- **Weather reader path: PASS.**
  - Every `year_2020` source array fetched here is bitwise equal to the frozen cache (`scratch/weather_om/src_*_year_2020.npz`, 5 inputs × 632 counties).
  - Daily tmin, tmax, precip, wind and snow_depth for local 2020-01-01..31 equal `weather_daily.parquet` exactly: 0 mismatches in 19,592 county-days per column, all 632 counties.
  - Example, New York County 2020-01-15: tmin 1.95, tmax 9.65, wind 11.726 in both.
- **2024 prediction path (A1.2 type): PASS.**
  - Scope: all 632 counties, local hours 2024-09-01 .. 2024-12-28 (1,789,824 rows).
  - muL and muT: bitwise equal to `predictions.parquet`.
  - muG: maximum relative difference 1.19e-7 (A1.2 had the same).
  - Finite-pattern mismatches: 0.
- **2019 path with the frozen inputs** (2019 weather missing, as in the development panel):
  - These columns equal `panel.parquet` on every 2019 hour: out, frac, nonout, calendar, weather, T, ai_lag7 and ai_lag7_7d.
  - muT and muTf are bitwise equal to `predictions.parquet`, and muG is within 1.2e-7.
  - The one difference is ai_lag7_28d on local 2019-01-01..03. `panel.py` gives NaN, while the B2 path's `ai_features` zero-fills (both zero-fill the missing 2018 days). This changes muL on those 72 hours only.
  - From 2019-01-04, muL is bitwise equal. No C1 window hour falls on 2019-01-01..03.
  - So the regenerated C1 predictions differ from the frozen 2019 ones only through the new 2019 weather.
  - Effect of the new weather on the sum over all 2019 hours: muL × 0.960, muG × 1.003 relative to the frozen 2019 values.
- **Window path: PASS.** With the audit's S2 eligibility, the C1 configuration reproduces the audit's `windows3.parquet` exactly (frame-equal), along with all its task-2 counts.
- **Frozen files: unchanged.** The 11 frozen code files match the pre-run hashes and `code-freeze.json`. All 109 files under `derived/confirm/` are unchanged.
- **Outcome-column scan:** no outcome column in any of the 17 C1 parquet or CSV files. No y file is left.

## NFIRS queries (access log)

- 422 entries carry the purpose prefix `CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321):`, from 2026-09-30 05:55:29Z to 06:16:01Z.
- All 422 are layer 2019, `stats`, excluding 321 and 353, grouped by `INC_DATE`, with the county polygon.
- 0 row pulls, 0 other layers.
- One further query failed after 6 SSL attempts in run `v2_c1_eligibility`, during the concurrent weather download. It returned no data, and `nfirs.py` does not log failures. The rerun's retry wrapper recorded no failures.

## Deviations from the audit's expectations

- **C1 events:** 26 events have a DQ-pass outage window. That is one fewer than the S2 stand-in and just below the audit's 27–36 range.
- **Eligibility:** E19 differs from S2 by 6 E19-only and 25 S2-only counties. Among the 422 queried counties, 26 fail part (a); the lowest day share is 0.518.
- **Placebo windows:** fewer placebo windows (222 against 298), because placebo counties must be E19-eligible.
- **Stand-alone power:** with 26 events and 3 no-active-warning events, the audit's warning that a 2019-only block is underpowered still stands.
- **January 2019 lags** (frozen behaviour kept):
  - 5 windows are affected: event 1 on 12 Jan 2019, with 1 outage and 4 placebo windows.
  - They have 20 hours in k −2..+1 (485 in −24..+72) where T uses fewer than 4 lag weeks and the 7- and 28-day all-incident means are partly zero-filled.
  - No window hour uses a fully zero-filled ai_lag7.
  - No other event starts before 29 Jan. The 26 C1 events include 1 January and 2 February events.
- **Missing muT:** one outage window (event 72) has no muT in k −2..+1 (no non-outage lag hours). muL and muG are finite in every window hour.
- **Weather:**
  - The frozen weather table's 2019-12-31 row is a partial day; C1 uses the full day. Tmax differs in 607 of the 626 counties that have a temperature cell.
  - 6 counties have no ERA5-Land temperature cell, as in 2020–2024. For them, G imputes the training mean and L takes its missing-value branch.
- **Failed and rerun steps (ledger):**
  - `v2_c1_eligibility`: SSL failure; 10 county files kept; rerun as `_r2`.
  - `v2_c1_predict_check2024`: my float32 cmean assertion; rerun as `_r2`.
  - `v2_c1_windows`: timedelta arithmetic failed after `windows.csv` was written; `_r2` and `_r3` produced identical files.

## Risks to sealing

- **T uses outcome counts (frozen design).** T takes 2019 type-353 counts at non-outage hours 1–12 weeks earlier, and these can include hours inside placebo windows. L uses T as a feature.
  - Those counts were in memory only and never summarised.
  - `build_b2_panel`'s y file was a symlink to `/dev/null`.
- **L's lag features include 353 and 321.** `ai_lag7*` use the 2019 daily all-incident pulls, which count 353 and 321, at lags of at least 7 days. This is the frozen feature definition.
- **E19 query files hold window-day counts.** `scratch/confirm-v2/C1/e19/county/*.json` are 2019 daily counts excluding 321 and 353, window days included. They are outcome-blind by rule but must not be combined with all-incident pulls to infer 353 or 321.
- **New York County is clean.**
  - Its 7 candidate windows include none that touches local 2019-07-13 (nothing was dropped), and none touches 2019-07-06.
  - 4 placebo windows remain (events 58, 75, 86, 124). None of their T lag hours, 4-week or 12-week fallback, falls on either pilot check-2 day, even though New York County's 2019 non-outage mask is broken (audit 1b).
- **The seal is procedural** (audit 1c). The full 2019 type-353 record set is on disk (raw file, `rows_353.parquet`, the y column of `panel.parquet`).
- **Other workstreams share the logs.** `v2c2-*` and `v2cal-sim` ran concurrently and write to the same access log and ledger. The C1 counts above use the C1 purpose prefix only.

## Prereg-v2 follow-up flags (null-record rule, secondary measures 1, 2, 3, 9)

Run `v2_c1_flags` (`code/v2_c1_flags.py`, tmux `v2c1-flags`, log `logs/v2_c1_flags.log`). Exposure, NWS warnings and model predictions only; no outcome column was read. One row per window in `windows-flags.csv`, keyed by `window_id` as in `windows.csv`; totals in `flags-summary.json`.

- **Null-record rule (primary text: UTC hours −24..+24 around onset).**
  - Raw file `raw/eaglei/eaglei_outages_2019.csv`: 24,074,122 rows, 1,366,771 with null `customers_out` (same as the audit), in 2,991 counties. All C1 onsets fall between 2019-01-12 and 2019-11-01, so every ±24 h span lies inside the 2019 file; the 2018 file was not needed.
  - A window is flagged if its county has ≥1 null record with `run_start_time` in [onset hour − 24 h, onset hour + 25 h).
  - ±24 h: 69 windows flagged (18 outage, 51 placebo). **19 of 26 events survive** (43 outage and 148 placebo windows). Events lost: 57, 94, 99, 112, 121 (all outage windows flagged), 65 and 125 (all placebo windows flagged).
  - **19 < 25, so for C1 the null-record rule is a sensitivity analysis, not the primary exclusion.**
  - ±6 h, for context: 47 windows flagged (14 outage, 33 placebo); 21 events survive (47 outage and 172 placebo windows).
- **Type-353 2019 file integrity.** sha256 of `raw/nfirs/nfirs_353_2019.jsonl.gz` = `38852f40…d196a1cc`, which **matches** the pilot record in `derived/pilot-result.json` `data_provenance[9]` (3,297,663 bytes). The file was hashed, not opened.
- **Hazard-matched placebo (A1.4).** Uses the frozen `confirm.window_warned` (any VTEC W, never-active excluded, within ±12 h of onset) and the keep rule of `confirm.hazard_matched`; `confirm.warn_coverage` passed (11 months). 23 events warned, 3 not. 139 of 222 placebo windows are warned; **149 placebo windows are kept** (133 in warned events, 16 in unwarned events). 24 events keep a placebo window; 2 fall back to the pooled placebo rho.
- **Clean onset.** **30 of 62 outage windows** had ≥1% of MCC customers out at some local hour −24..−3; 19 events keep a clean outage window. No placebo window is flagged (placebo rule already requires < 1%).
- **Placebo-in-time (same county, t0 − 168 h).** muL is finite at all k −2..+1 for **all 284 shifted windows** (62 outage, 222 placebo). Sum of muL over k −2..+1: 3.353 (outage), 76.467 (placebo). Shifted windows overlapping (k −24..+72) a C1 candidate outage window or a 2019 EAGLE-I episode window of the same county: 0 outage, 1 placebo. For context, 13 outage and 48 placebo shifted windows have peak fraction out ≥ 1% over their own k −24..+72. None touches the New York County pilot days.
- **Day/night and size.** Local onset hour (`local_onset_hour`, 07:00–21:59 = day): outage 27 day, 35 night; placebo 170 day, 52 night. Window peak customers out (k 0..72) is present for all 284 windows (`peak_customers_out_k0_72`, unchanged from `windows.csv`).

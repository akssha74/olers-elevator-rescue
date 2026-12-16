# Next-test audit: 2019 NFIRS contamination, 2019 feasibility, city-county onsets

POST-UNSEAL AUDIT for a new, separately preregistered test of the outage-onset surge. The preregistered confirmation
is NOT CONFIRMED (`reviews/confirmation-verdict.json`); nothing here reopens it. This audit computed no NFIRS outcome
statistic (353, 321 or anything derived) inside any outage window. It reads NFIRS metadata (the access log), file
listings, and exposure data only (EAGLE-I, weather, warnings). Machine-readable twin:
`research/next-test-2019-audit.json`. Scripts: `experiments/code/post_unseal_audit_*.py`. Each run has a ledger record
(`run_id` prefix `post_unseal_audit_`) with its log in `experiments/logs/`. Intermediate EAGLE-I hourly files for
2014-2018 are in `/tmp/post_unseal_audit/`, outside the study tree, so they can be regenerated.

## 1. Prior contact with 2019 NFIRS data

Source: `post_unseal_audit_2019_contamination.py` (JSON `task1`). Earlier values quoted from derived files are masked.

### 1a. Access log (`experiments/logs/outcome-access.jsonl`), layer 2019: 1,186 of 14,048 entries

| Purpose (as logged) | Queries | Content |
|---|---|---|
| pilot outcome rows: all INC_TYPE 353 incidents 2019 with geocoded point (2026-09-29 09:33Z) | 1 (51 pages) | **every 2019 type-353 incident record**, all counties |
| pilot eligibility + L feature: daily all-incident counts, 650 candidate counties | 650 | daily counts of all incident types, including 353 and 321 |
| strengthen item 6 drift: annual 311/321 totals, county | 480 | annual county 311/321 totals |
| strengthen item 6 drift: state 311/321 and state all-incident annual totals | 2 | annual state totals |
| CONFIRM B1 (unsealed): drift, annual 311/321 totals, county | 53 | annual county 311/321 totals (2019 labelled a development year) |

None of the 2019 queries has a time-window filter (no `ALARM` or `INC_DATE` range), and there are no correction
records for layer 2019.

### 1b. What the 2019 data fed (code and derived outputs)

- **Full 2019 type-353 file on disk.** It sits in `raw/nfirs/nfirs_353_2019.jsonl.gz`. It is also in the
  county-assigned `scratch/nfirs/rows_353.parquet` and in the panel outcome column `y` (`scratch/panel/panel.parquet`,
  local hours 2019-01-01 to 2024-12-31). This is `pull_nfirs_rows.py` (its docstring gives the purpose as "instrument
  training, validation, execution-validity check, analysis windows"), then `nfirs_county.py`, then `panel.py`.
- **Eligibility.**
  - The 2020 reporting-adequacy flags in `scratch/eligibility.csv` come from 2019 annual county 353 counts and the
    2019 daily all-incident day share.
  - `scratch/nfirs/candidates.csv` lists counties with at least 12 type-353 incidents in any of 2019-2023.
  - `derived/nfirs-assignment-diagnostics.json` holds the national 2019 total. These are annual aggregates, not
    window-specific.
- **Instrument T (panel lags).** T is the mean of `y` over non-outage hours at the same hour of week, 1-4 weeks
  earlier (12-week fallback). So every 2019 row's T, and T for January-March 2020, is built from 2019 non-outage 353
  counts. L takes T and the lagged all-incident counts (`ai_lag7*`, from the 2019 daily pulls) as features. L was
  trained on 2020-2023 rows, so the January-March 2020 training rows carry 2019-derived lag features. G does not use
  2019 data.
- **Non-outage mask leak (New York County).** EAGLE-I has no usable 2019 exposure for New York County (36061). The
  panel's maximum `out` for 2019 is 273, and it is 0 throughout the 13 Jul 2019 blackout. As a result, `nonout` is
  True for 100% of the blackout hours (99.2% of all 2019 hours). The blackout-hour 353 counts therefore entered New
  York County's T lags until about 2019-10-05. This touches only 2019 T/L predictions, which no estimate used. It
  shows that the non-outage mask fails wherever EAGLE-I coverage is missing.
- **Drift diagnostics.** 2019 annual county and national 311/321 totals appear under `drift` in
  `derived/strengthen/item6_medical.json`, `derived/confirm/{B1,B2}/item6_medical.json`, `block-summary.json` and
  `pooled.json` (development, dry run, rehearsal and unsealed copies). They also appear in `strengthen-summary.md`.
  These are annual aggregates.
- **Pilot execution-validity check 2 (Manhattan, 13 Jul 2019).** `exec_validity.py manhattan353` (ledger
  `ev_check2_manhattan353`, 2026-09-29 09:38Z) read the 2019 type-353 file. It tabulated AID-filtered 353 counts by
  local ALARM hour in 7 Con Ed blackout ZIPs on the blackout day and on 2019-07-06, then recorded the peak hour and the
  total for hours 19-21. The results are stored in `derived/execution-validity.json` (`check2_manhattan_353`) and
  repeated in `derived/pilot-result.json` and `derived/pilot-summary.md` line 11.
- **EAGLE-I 2019 exposure (not outcome).** Used in the 2019-2024 event build (`events-summary.json`: 139 events start
  in 2019), in the panel exposure columns, in the pilot UTC check (Manhattan attempt: unusable), and as the B1 build
  context. `warnings-coverage.json` covers 2019 warnings (exposure).
- **Non-outcome references.** Prediction-equality checks (`prep/instrument-G.json`, `instrument-L-refit.json` and
  `dry-run.json` by-year maxima), freeze manifests, and the 2025 layer catalog name list.
- **Not 2019.** Every estimation window starts after 2019:
  - pilot E1 windows start at 2022-01-02 22:00 local at the earliest;
  - development item-3 onsets at 2022-01-02, item-4 at 2022-01-01;
  - B1 onsets at 2020-01-16 13:00 local, B2 onsets at 2025-01-05;
  - item-6 intervals start on or after the block start (2020-01-01 for B1).

  No window's pre-period reaches before its block start, apart from one item-4 window. Its pre-2022 hours are NaN by
  construction; they fall in 2021, not 2019. Pseudo-onsets and instrument validation used 2020-2023 held-out weeks and
  2024 only. A concurrent `post_unseal_diag_*.py` workstream (created 2026-09-30) reads the blocks' saved pooled
  inputs and has no 2019 layer reference at audit time.

### 1c. Verdict

**No excess, DiD, rescue-unit-hour, 321 co-outcome or exploratory estimate was ever computed on a 2019 outage
window.** 2019 events were enumerated from EAGLE-I, but none was flagged as a pilot or block event. No 2019 county-year
is eligible, and no estimation window, interval or time-filtered query touches 2019.

**One outcome statistic was computed inside a 2019 outage window:** the Manhattan 13 Jul 2019 blackout-ZIP hourly
353 profile (execution-validity check 2). That event must be excluded from, or declared in, any 2019 test. EAGLE-I
cannot see it in any case: New York County has no usable 2019 exposure.

2019 is not "untouched data" in the strict sense. The complete 2019 type-353 record set has been on disk since the
pilot, and 2019 annual 353, 311/321 and daily all-incident aggregates were used. A 2019 test would be a test on data
that was **downloaded but never analysed in its outage windows**, not on unread data. The new preregistration should
say so, freeze the file hash (`raw/nfirs/nfirs_353_2019.jsonl.gz`, recorded in `pilot-result.json` provenance), and
exclude the Manhattan 2019-07-13 window.

A minor correction to the pilot record: the note that the New York County 2019 `customers_out` field is "empty on all
2,838 rows" is inaccurate. 115 of the 2,838 rows are null and the rest are at most 273 customers. The conclusion that
the blackout is invisible in EAGLE-I is unchanged.

## 2. 2019 feasibility (exposure only)

Source: `post_unseal_audit_2019_feasibility.py` (JSON `task2`). It runs the study's own code paths:
- events: the frozen 2019-2024 `events.episodes/link` build with the B1 event rule applied to year 2019;
- windows: `strengthen.build_windows3` through `strengthen.set_block` (the `confirm.block_cfg('B1')` settings with
  2019 years, hours and offsets, and the frozen development share20 cut points);
- data-quality rule, placebo rule and `strengthen.select3` as in the study.

Window outputs went to `/tmp/post_unseal_audit/block2019/`.

### 2a. Events and windows

- **Events.** 139 events start in 2019. **46 meet the pilot definition** (a county at or above 20,000 customers out),
  all in CONUS. They have 302 episodes in 167 counties; the median event peak is 36,152 customers. The busiest months
  are June and October (8 each) and May (6). This compares with 62 in 2020, 60 in 2021 and 66 in 2025.
- **Year edges.** Rebuilding with EAGLE-I 2018 context gives the same 46 events (no truncation at the 2019-01-01 edge).
  The raw 2019 file ends at 2019-12-31 00:00, so 23 of the 29 collection-gap hours are 2019-12-31. They are carried
  forward, and no event starts that day.
- **EAGLE-I 2019 data quality.** 1,366,771 null `customers_out` rows (`build_eaglei` treats them as zero). 3,025
  counties have at least one row and 2,967 have a non-null row, against 3,040 in 2020.

2019 has no prior-year (2018) PDR Lite layer, so eligibility is replaced by three scenarios:

| 2019 eligibility scenario | Eligible counties | Events with a DQ-pass outage window | DQ-pass outage windows (counties) | Placebo windows (events) | Outage windows lost to DQ | Sum of peak customers out (outage windows) | No-active-warning events (red flag ignored) |
|---|---|---|---|---|---|---|---|
| S0: every panel county (upper bound) | 632 | 36 | 103 (78) | 553 (36) | 7 | 3.96 M | 3 (7) |
| S1: 2020 flag (uses 2019 aggregates, so not outcome-blind) | 471 | 33 | 86 (64) | 312 (33) | 7 | 3.55 M | 3 (7) |
| S2: 2021 flag (2020 aggregates; outcome-blind stand-in for rule E19) | 415 | **27** | 66 (56) | 298 (27) | 5 | 3.03 M | **3 (4)** |
| *reference: B1 2020-2021* | 471/415 | 90 | 299 (191) | 819 (78) | | 17.8 M | 18 (20) |
| *reference: B2 2025* | 539 | 47 | 97 (80) | 389 (41) | | 6.19 M | 8 (9) |

Across these scenarios, a 2019 block has **27-36 events**. That is fewer than B2's 47, whose primary interval was
[-19.69, 3.16]. It has **3 no-active-warning events**, against a prereg minimum of 10 for that subgroup. A 2019-only
test of the pilot-scale surge would therefore be underpowered. It is more useful as an additional block in a pooled
design than as a stand-alone confirmation.

### 2b. Outcome-blind 2019 eligibility (proposed rule E19; no query run)

A county is eligible in 2019 if both of the following hold:
- (a) in 2019, at least 95% of days have at least one NFIRS incident, counting only incidents other than INC_TYPE 321
  and 353 (`(INC_TYPE IS NULL OR INC_TYPE NOT IN ('321','353'))`, grouped by `INC_DATE`, county polygon; this is the
  A1.1 completeness query form);
- (b) the county had at least 12 AID-filtered type-353 incidents in 2020 (already in `scratch/eligibility.csv`,
  2021 rows).

Query budget on the 2019 layer:
- 422 county queries for the full eligibility table (panel counties passing (b));
- or 197 for the minimum set (S0-selected outage and placebo counties passing (b));
- plus 1 optional national reference query.

The 650 existing 2019 daily all-incident pulls cannot stand in, because they include 353 and 321.

### 2c. Instruments, T lags, weather, warnings (2019 panel rows)

- **Predictions exist for 2019 rows** (`scratch/panel/predictions.parquet`). Finite shares over all 2019 county-hours:
  muT 94.4%, muTf 90.2%, muG 95.3%, muL 95.3% (2020: 97.9%, 93.6%, 95.3%, 95.3%). At the S2 outage-window hours
  (k from -24 to 72): muT 98.2%, muG and muL 100%.
- **2019 G/L predictions are not usable as frozen.** They were computed with 2019 weather missing: G imputes the
  training means and L uses its missing-value branches. The `trend` feature (0-1 in 2019) is also outside the
  2020-2023 training range. The L lag features `ai_lag7*` are zero-filled before 2019-01-08 (7-day lag) and partly
  before 2019-02-04 (28-day mean), and they include 353 and 321 counts. A 2019 test needs 2019 predictions
  regenerated from the frozen G coefficients and the saved L model (the B2 path, `confirm.prep_b2`/`build_b2_panel`)
  with 2019 weather.
- **T lag coverage, January-March 2019.** Week 1 (Jan 1-7) has no lag at all and muT is 0% finite. Weeks 2-4 use 1-3
  lag weeks instead of 4 (finite 39%, 81%, 91%). From 29 Jan it is at the full 4 weeks (94-99%). January 2019 muT is
  56% finite. Of the 46 events, 2 start in January and 5 in February.
- **Weather.** The panel's 2019 weather is 99.7% NaN. `weather_daily.parquet` starts 2019-12-31, because
  `weather_om.sources()` starts at 2020. The Open-Meteo mirror's `year_2019.om` files exist for all five inputs (HTTP
  200, 1.0-9.5 GB each), so 2019 weather can be fetched with the same reader. That is a code change and needs its own
  freeze.
- **Warnings.** The IEM VTEC county table covers 2019 (125,143 rows; the lowest month is December with 3,524, above
  the fail-closed threshold of 2,106). The no-active-warning classification ran for all scenarios (table above).

## 3. City-county outage onsets from EAGLE-I, 2014-2025

Source: `post_unseal_audit_city.py` (JSON `task3`; final run `post_unseal_audit_city_v3`).

**Hourly data.** County by UTC-hour means from the `build_eaglei` method: study scratch for 2019-2024, the
exploratory build for 2025, and `post_unseal_audit_hourly.py` for 2014-2018. National collection gaps are carried
forward.

**Onset definitions** (all via `strengthen.relaxed_episodes`, i.e. `events.episodes` with explicit thresholds):
- **≥20k**: hourly mean customers out ≥ 20,000 for ≥ 4 consecutive hours.
- **≥5k**: the same with 5,000.
- Episodes of one county whose onsets are within 24 h of each other count as one onset.
- JSON-only variants: a 2-hour minimum duration, and the study's own episode rule (≥ max(5,000; 10% of MCC
  customers)).

**Usage flags.** Each onset's candidate window (local onset −24 h to +72 h) is flagged when it:
- overlaps an analysed outage or placebo window of that county (pilot E1 `analysis_windows`, development item 3
  `windows3` and item 4 `windows4`, B1 and B2 `windows3` after `select3`); or
- overlaps an item-6 321/311 pull interval; or
- falls in an eligible 2022-2024 county-year (pilot E1-FE used every hour); or
- contains G/L training or validation rows, meaning eligible non-outage hours in 2020-2024.

The last flag matters here because "non-outage" is a fraction rule (below 0.5% out). For Los Angeles that cutoff is
about 18,800 customers, so many city-scale onsets were inside instrument training data.

**Fresh** means none of these flags applies. Cells show "all/fresh" where the two differ.

### 3a. Onsets with ≥ 20,000 customers out for ≥ 4 h

| County | In study panel | 2014† | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | Total | In analysed window | Other outcome use | **Fresh** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| San Francisco CA | yes | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1/0 | 0 | 1/0 | 2 | 2 | 0 | **0** |
| King WA | yes | 0 | 3 | 1 | 2 | 2 | 2 | 2 | 4/3 | 3/0 | 0 | 5/0 | 2/1 | 26 | 10 | 0 | **16** |
| New York (Manhattan) NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| Kings (Brooklyn) NY | yes | 0 | 0 | 0 | 0 | 0 | 1 | 1/0 | 0 | 0 | 0 | 0 | 0 | 2 | 1 | 0 | **1** |
| Queens NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 1/0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | **0** |
| Bronx NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 1/0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | **0** |
| Richmond (Staten Island) NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 1/0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | **0** |
| Montgomery MD | yes | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 2/0 | 1/0 | 0 | 1/0 | 5 | 3 | 1 | **1** |
| Hamilton OH | yes | 0 | 0 | 0 | 1 | 1 | 0 | 1 | 0 | 2/0 | 0 | 1/0 | 0 | 6 | 3 | 0 | **3** |
| Travis TX | yes | 0 | 1 | 0 | 0 | 1 | 0 | 0 | 4/1 | 0 | 1/0 | 0 | 1 | 8 | 3 | 1 | **4** |
| Dallas TX | yes | 0 | 0 | 0 | 0 | 0 | 3 | 2 | 3/1 | 1/0 | 1/0 | 2/0 | 1 | 13 | 6 | 0 | **7** |
| Suffolk MA | yes | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| Cook IL | yes | 0 | 1 | 1 | 0 | 1 | 0 | 1/0 | 1 | 1/0 | 0 | 3/0 | 3 | 12 | 5 | 0 | **7** |
| Honolulu HI | yes | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 1 | 0 | 1 | 4 | 0 | 0 | **4** |
| Multnomah OR | **no** | 0 | 0 | 1 | 0 | 0 | 0 | 1 | 3 | 2 | 0 | 3 | 0 | 10 | 0 | 0 | **10** |
| Denver CO | yes | 0 | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 1/0 | 0 | 1/0 | 0 | 4 | 2 | 0 | **2** |
| Hennepin MN | yes | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 2/0 | 2/0 | 2/0 | 1 | 9 | 6 | 0 | **3** |
| Los Angeles CA | yes | 2 | 2 | 2 | 3 | 4 | 1 | 3/2 | 4/3 | 3/0 | 2/0 | 2/0 | 4 | 32 | 5 | 4 | **23** |
| San Diego CA | yes | 0 | 0 | 1 | 2 | 1 | 2 | 1 | 0 | 0 | 0 | 1/0 | 1 | 9 | 1 | 0 | **8** |
| Harris TX | yes | 0 | 1 | 0 | 0 | 0 | 1 | 1 | 2/1 | 2/0 | 4/0 | 9/0 | 2 | 22 | 16 | 0 | **6** |
| Miami-Dade FL | yes | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 1/0 | 1/0 | 0 | 0 | 3 | 2 | 0 | **1** |
| Allegheny PA | yes | 1 | 0 | 0 | 0 | 1 | 1 | 2 | 2 | 0 | 1/0 | 2/0 | 1/0 | 11 | 3 | 1 | **7** |
| Philadelphia PA | yes | 0 | 1 | 0 | 0 | 1 | 0 | 1/0 | 1/0 | 0 | 0 | 0 | 0 | 4 | 0 | 2 | **2** |
| District of Columbia | yes | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | **1** |
| **All 24** | | 3 | 10 | 6 | 11 | 14 | 13 | 20/13 | 24/15 | 20/2 | 15/1 | 31/3 | 19/15 | **186** | 69 | 11 | **106** |

† 2014 covers 1 Nov to 31 Dec only.

### 3b. Onsets with ≥ 5,000 customers out for ≥ 4 h

| County | In study panel | 2014† | 2015 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | Total | In analysed window | Other outcome use | **Fresh** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| San Francisco CA | yes | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 3/0 | 1/0 | 1/0 | 7 | 5 | 0 | **2** |
| King WA | yes | 1 | 7 | 5 | 6 | 4 | 6 | 6/5 | 8/7 | 9/0 | 6/0 | 12/0 | 5/4 | 75 | 27 | 3 | **45** |
| New York (Manhattan) NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | **0** |
| Kings (Brooklyn) NY | yes | 0 | 0 | 0 | 0 | 0 | 1 | 1/0 | 0 | 0 | 0 | 0 | 1 | 3 | 1 | 0 | **2** |
| Queens NY | yes | 0 | 0 | 0 | 0 | 1 | 2 | 1/0 | 0 | 1 | 1/0 | 0 | 1 | 7 | 0 | 2 | **5** |
| Bronx NY | yes | 0 | 0 | 0 | 0 | 0 | 0 | 1/0 | 0 | 0 | 0 | 1/0 | 0 | 2 | 1 | 1 | **0** |
| Richmond (Staten Island) NY | yes | 0 | 1 | 0 | 0 | 0 | 0 | 1/0 | 0 | 0 | 0 | 0 | 2 | 4 | 1 | 0 | **3** |
| Montgomery MD | yes | 0 | 2 | 1 | 0 | 1 | 1 | 0 | 3/2 | 4/0 | 1/0 | 1/0 | 3/2 | 17 | 6 | 2 | **9** |
| Hamilton OH | yes | 2 | 2 | 4 | 2 | 4 | 4 | 2 | 1 | 2/0 | 1/0 | 2/0 | 3 | 29 | 5 | 0 | **24** |
| Travis TX | yes | 0 | 1 | 3 | 1 | 3 | 2 | 0 | 5/1 | 2/0 | 3/0 | 3/0 | 4 | 27 | 11 | 1 | **15** |
| Dallas TX | yes | 0 | 9 | 0 | 0 | 3 | 12 | 4 | 5/4 | 9/0 | 4/0 | 6/0 | 7 | 59 | 16 | 4 | **39** |
| Suffolk MA | yes | 0 | 0 | 0 | 0 | 1 | 1 | 0 | 0 | 0 | 1/0 | 0 | 1 | 4 | 0 | 1 | **3** |
| Cook IL | yes | 0 | 8 | 3 | 4 | 5 | 8 | 4/0 | 8 | 4/0 | 4/0 | 3/0 | 3 | 54 | 12 | 3 | **39** |
| Honolulu HI | yes | 0 | 0 | 0 | 2 | 1 | 3 | 1 | 5 | 2/0 | 2 | 4/0 | 1 | 21 | 6 | 0 | **15** |
| Multnomah OR | **no** | 2 | 6 | 3 | 3 | 0 | 1 | 2 | 6 | 6 | 2 | 3 | 3 | 37 | 0 | 0 | **37** |
| Denver CO | yes | 0 | 1 | 1 | 0 | 1 | 1 | 1 | 2/1 | 1/0 | 0 | 3/0 | 1 | 12 | 4 | 1 | **7** |
| Hennepin MN | yes | 0 | 1 | 1 | 2 | 3 | 1 | 3 | 1 | 3/0 | 2/0 | 5/0 | 4 | 26 | 10 | 0 | **16** |
| Los Angeles CA | yes | 10 | 63 | 17 | 28 | 20 | 21 | 19/6 | 25/5 | 29/0 | 32/0 | 21/0 | 30 | 315 | 48 | 67 | **200** |
| San Diego CA | yes | 0 | 3 | 5 | 3 | 4 | 3 | 4 | 4 | 2/0 | 3/0 | 4/0 | 6/4 | 41 | 7 | 4 | **30** |
| Harris TX | yes | 1 | 4 | 0 | 0 | 2 | 9 | 10 | 7/5 | 6/0 | 10/0 | 14/0 | 13 | 76 | 29 | 3 | **44** |
| Miami-Dade FL | yes | 0 | 3 | 3 | 3 | 2 | 1 | 2 | 1 | 3/0 | 2/0 | 3/0 | 3 | 26 | 5 | 3 | **18** |
| Allegheny PA | yes | 1 | 1 | 2 | 7 | 4 | 4 | 6/5 | 5 | 5/0 | 4/0 | 9/0 | 4/2 | 52 | 18 | 3 | **31** |
| Philadelphia PA | yes | 0 | 1 | 1 | 1 | 1 | 0 | 2/0 | 1/0 | 0 | 1/0 | 0 | 2 | 10 | 2 | 2 | **6** |
| District of Columbia | yes | 0 | 1 | 1 | 0 | 1 | 1 | 0 | 0 | 0 | 2/0 | 0 | 0 | 6 | 2 | 0 | **4** |
| **All 24** | | 17 | 114 | 50 | 62 | 61 | 82 | 70/45 | 89/58 | 88/7 | 84/4 | 95/3 | 98/91 | **910** | 216 | 100 | **594** |

### 3c. What the counts mean

- **Where the fresh onsets are** (24 counties). At ≥20k, 106 of 186 onsets are fresh: 44 in 2014-2018, 13 in 2019,
  28 in 2020-2021, 6 in 2022-2024 and 15 in 2025. At ≥5k, 594 of 910 are fresh: 304 in 2014-2018, 82 in 2019, 103 in
  2020-2021, 14 in 2022-2024 and 91 in 2025. Development 2022-2024 is almost fully used.
- **Which analyses used them** (≥5k; onsets can be in several). Item 4, the dense-metro analysis with relaxed
  ≥ max(2,000; 1%) episodes, contains 194. The item-6 321 intervals contain 51 (development), 34 (B1) and 7 (B2). Item
  3 contains 22, pilot E1 16, B1 16 and B2 5. At ≥20k: item 4 contains 56, item-6 intervals 23/16/4, E1 16, item 3
  16, B1 10 and B2 3.
- **The study's own county rule barely reaches large cities.** Under the study's rule (≥ max(5,000; 10% of MCC
  customers)), the threshold is 376,260 customers for Los Angeles, 216,200 for Cook and 182,768 for Harris. Only 40
  onsets over 12 years qualify in these counties at peak ≥20k, and 15 of them are fresh (JSON `study_min4h`). A
  city-scale test needs an absolute or much lower fractional threshold, which is a new definition that needs its own
  preregistration.
- **"Fresh" does not mean usable.**
  - Multnomah OR is in no year's NFIRS eligibility (not in the study panel), so its 37 fresh ≥5k onsets have no
    usable outcome series in this frame.
  - The five NYC counties are ineligible in 2022 and 2025, Philadelphia in 2024, Honolulu in 2023 and DC in 2022.
  - 2014-2018 have no PDR Lite layer in the service the study uses. The 2018 layer's absence is what forced 2020-2023
    training. 2014-2018 outcomes would need a different NFIRS source, not verified here.
  - For 2020-2021 and 2025, "fresh" means outside every analysed window and instrument row. The type-353 records of
    those years are nevertheless already on disk: 2020-2021 since the pilot, 2025 since the B2 unseal, which also
    formed B2-panel annual totals and T lags.
- **Remaining contamination in fresh 2019 onsets.** 23 of the 82 fresh 2019 ≥5k onsets have non-outage-classified
  hours that feed T lags for 2019 rows (flag `t_lag_input_hours`, JSON).

### 3d. EAGLE-I coverage caveats, 2014-2017 (and later gaps)

- **National coverage.** EAGLE-I's own coverage record (`coverage_history.csv`) starts in 2018, so 2014-2017 have no
  official customer-coverage figures. Proxies from the raw files are below (counties with a non-null row, collection
  gap hours):

  | Year | Counties with a non-null row | Gap hours |
  |---|---|---|
  | 2014 (Nov-Dec only) | 2,152 | n/a |
  | 2015 | 2,498 | 55 |
  | 2016 | 2,405 | 66 |
  | 2017 | 2,803 | 68 |
  | 2018 | 2,815 | 55 |
  | 2019 | 2,967 | 29 |
  | 2020-2024 | 3,001-3,061 | 0-23 |

  2018 state coverage for the audited states ranges from 0.52-0.91 (CA), 0.61 (HI), 0.63-0.71 (MN) and 0.71 (WA) to
  0.98 (NY, MD) and 1.00 (DC). EAGLE-I omits zero rows, so a missing county-hour reads as zero outage. A county whose
  utility was not yet covered therefore looks calm, and could be picked as a placebo.
- **Utility onboarding gaps.** Harris TX and Dallas TX have almost no rows from January to October 2017. Harris peaks
  at 1,082 customers in August 2017, during Hurricane Harvey. Both have partial coverage in 2015-2016 (Dallas on 2
  days in 2016). Their 2015-2017 zeros are missing data, not calm years.
- **San Francisco and Honolulu.** San Francisco has no rows in 2014-2016, 1 day in 2017 and rows from mid-2018.
  Honolulu has no rows before 2017.
- **Other thin years.** Denver has non-null rows on 239-259 days per year in 2015-2017, Suffolk MA on 26 days in 2014
  and 218 in 2015.
- **New York County and Richmond County.** No rows at all in 2018 and rows on 103-104 days in 2019. New York County's
  15-minute maximum is at most 2,213 customers in every year 2014-2025 except a single-hour 2020 spike (62,524 hourly
  mean on 2020-08-07 10:00 UTC), which the 4-hour rule excludes. EAGLE-I does not observe Manhattan-scale outages in
  any year, so Manhattan cannot enter an EAGLE-I-defined test.
- **Null `customers_out` rows.** These occur nationally in 2017 (0.16 M rows) and in 2018-2021 and 2025 (1.1-2.1 M
  rows per year); `build_eaglei` reads them as zero. They are concentrated in the city counties in some years, for example Honolulu
  2018 (3,985), Suffolk 2025 (1,860) and San Francisco 2020 (1,865).
- **Fixed denominators.** MCC customer counts are one modern snapshot applied to every year. Fraction-based rules
  (10% episode rule, 0.5% non-outage, 1% placebo) are therefore approximate in 2014-2017.

## Runs (ledger)

| Run | Result |
|---|---|
| `post_unseal_audit_hourly_2014_2016_2018`, `post_unseal_audit_hourly_2015_2017` | EAGLE-I 2014-2018 hourly builds, to `/tmp` |
| `post_unseal_audit_rawstats_2014_2025` | Failed at 2023: that file names the column `sum`. Years 2014-2022 were written before the failure. |
| `post_unseal_audit_rawstats_2023_2025` | Rerun of 2023-2025 after the fix |
| `post_unseal_audit_2019_contamination` | Section 1 |
| `post_unseal_audit_2019_feasibility` | Section 2 |
| `post_unseal_audit_city`, `_v2`, `_v3` | Section 3. v2 added panel membership and eligibility; v3 added the instrument-row and T-lag flags and is the version reported. |
| `post_unseal_audit_summary` | JSON `summary` section |

No NFIRS query was issued by any audit run (`outcome-access.jsonl` is unchanged by this audit).

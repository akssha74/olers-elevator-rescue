# Confirmatory preregistration v2: the outage-onset surge

Status: FROZEN, 2026-09-30. This text is hashed with the code and inputs in
`experiments/derived/confirm-v2/code-freeze.json`, and the freeze manifest
(`freeze-manifest-v2.txt`) is time-stamped with OpenTimestamps before any
outcome inside a C1 or C2 confirmation window is analysed. Revised after
the adversarial peer match (`reviews/peer-match-pdm-v3.md`), before any
confirmation read.

## Why a second preregistration

The first preregistration (`confirmatory-preregistration.md`, A1–A2) tested
total outage-attributable excess over hours −6 to +72 and returned NOT
CONFIRMED (`reviews/confirmation-verdict.json`). That verdict stands and is
reported as the study's first confirmatory result. Post-unseal diagnostics
(`experiments/derived/post-unseal/diagnostics.md`, exploratory) showed the
frozen pre-trend test rejects 19–96% of no-effect replicates, the per-event
placebo ratio breaks on tiny expected counts, and exposure onset missed
earlier partial outages. They also showed a sharp surge at recorded onset in
every block. The surge was visible in development before unsealing
(`reviews/peer-match-pdm-v2.md`: about 12 times expected around onset) but
was not chosen as the first primary, which targeted total workload. The B1
and B2 surge figures were seen after unsealing; they are descriptive and are
never pooled into a confirmatory estimate. This branch tests the surge on
data whose outage windows no analysis has touched.

## Hypothesis

H2: in the hours around a county's recorded outage onset, fire-department
elevator rescues rise far above their expected level, by an amount that
scales with the number of customers out, and the rise is absent from
same-event counties without an outage (C1) or from same-city warned storm
periods without an outage (C2).

## Confirmation blocks (each read once)

| Block | Outcome data | Units | Status of outcome data |
|---|---|---|---|
| C1 | NFIRS PDR Lite 2019, INC_TYPE 353, aid given excluded | 2019 events under the study's frozen event, window, data-quality and placebo definitions; eligibility by rule E19 | Downloaded at the pilot and never analysed in an outage window (`research/next-test-2019-audit.md`). The seal is procedural; the file hash is checked against the pilot record. The Manhattan 13 Jul 2019 window is excluded. |
| C2 | City dispatch (CAD) elevator calls: Seattle, Cincinnati, Ramsey County MN, Everett WA, NYC (from 2019-08-16), San Francisco, Montgomery County MD (`research/fresh-sources-survey.md`; labels in `derived/confirm-v2/C2/crosswalk.json`) | County outage onsets ≥ 5,000 customers out for ≥ 4 h in the CAD county, inside CAD coverage, not overlapping any window analysed in this study | Never analysed. Onsets already used in NFIRS analyses form C2-dev (pipeline validation and calibration only). Sealed hours: `derived/confirm-v2/C2/sealed-intervals.csv`. |

E19 (outcome-blind 2019 eligibility): NFIRS incidents other than types 321
and 353 on ≥ 95% of 2019 days, and ≥ 12 type-353 incidents in 2020. Result
(422 logged county queries, no row pulls): 396 eligible counties; C1 has 26
events, 62 outage windows (53 counties) and 222 placebo windows; expected
counts in hours −2 to +1 sum to 3.54 (outage) and 78.43 (placebo) under L
(`derived/confirm-v2/C1/prep-summary.md`). The regenerated 2024 predictions
match the frozen ones (muL, muT bitwise; muG within 1.2e-7).

**Null-record rule (both blocks).** EAGLE-I rows with a null customers-out
value are read as zero. A window (outage, placebo or control) is excluded if
its county has any null customers-out record in UTC hours −24 to +24 around
onset. If this leaves fewer than 25 C1 events, the rule becomes a C1
sensitivity analysis instead. Result (exposure only,
`derived/confirm-v2/C1/windows-flags.csv`): 69 of 284 C1 windows are flagged
(18 outage, 51 placebo) and 19 of 26 events survive, so **for C1 the rule is
a sensitivity analysis** (19 events, 43 outage and 148 placebo windows). For
C2 it stays an exclusion rule.

C1 integrity and flags (exposure only): the sha256 of
`raw/nfirs/nfirs_353_2019.jsonl.gz` matches the pilot record
(`derived/pilot-result.json`, `data_provenance[9]`, `38852f40…`). Hazard
matching keeps 149 of 222 placebo windows (3 events have no active warning).
30 of 62 outage windows had ≥ 1% of customers out at some hour from −24 to
−3; the clean-onset sensitivity keeps 19 events. The windows shifted 7 days
earlier all have L predictions (expected 3.35 outage, 76.47 placebo).

## C1 endpoints (NFIRS 2019)

E = expected counts from the frozen learned counterfactual L
(`derived/confirm/instruments/instrument_L.pkl`), 2019 weather fetched and
2019 predictions regenerated from the frozen model; each window's E over
hours −2 to +1 floored at F = 0.01. Intervals: 2,000 event-level bootstrap
resamples, percentile. Seeds: SEED + 19000 (primary, secondaries 1–8 and the
T and G sensitivities), + 19001 (placebo in time, non-outage shifted hours),
+ 19002 (null-record rule), + 19003 (hazard-matched placebo), + 19004
(clean onset); SEED = 20260929. Code: `experiments/code/confirm_v2.py`
(`c1_analysis`) calling `v2_measures.py` unchanged. 2019 counts: AID-filtered
type-353 rows per county and local hour through `confirm.dev_rows_since`
and `confirm.b2_y`, the path the frozen v1 code uses.

Disclosure: L takes the T instrument as an input, and T at each hour is the
county's mean count at the same hour of week over earlier weeks'
non-outage hours (1 to 12 weeks back). The frozen `confirm.build_b2_panel`
therefore used 2019 non-outage counts, held in memory and never written,
to produce the 2019 predictions, as v1 did for B2 in 2025. E in a window
depends on counts at least one week away from that window, not on its own
counts. The E sums quoted above were seen before freezing; no observed
count in a C1 window was.

- **Primary, surge ratio:** SR = [ΣO_out / ΣE_out] ÷ [ΣO_pl / ΣE_pl], hours
  −2 to +1, pooled over outage-county (out) and placebo-county (pl) windows.
- **Materiality, absolute excess:** A = 10⁵ × (ΣO_out − ΣE_out × ρ_pl) ÷ ΣN,
  where ρ_pl = ΣO_pl / ΣE_pl (hours −2 to +1) and N = window peak customers
  out.

## C2 endpoint (dispatch)

- **Units and dose.** Each C2-confirm onset carries attributed customers out
  D = peak county customers out × s, where s is the dispatch area's share of
  the county population (Census 2020 P1; 1 where the dispatch area is the
  whole county; `derived/confirm-v2/C2/dose-shares.json`). Shares: San
  Francisco, Montgomery County and the five New York boroughs 1; Ramsey
  County 0.993; Cincinnati 0.372; Seattle 0.325; Everett 0.134.
- **Units (exposure only, `derived/confirm-v2/C2/onsets.csv`,
  `controls.csv`).** C2-confirm: 43 outage onsets in 43 county-day clusters
  (Seattle 19, Cincinnati 13, Ramsey 4, New York 3, Montgomery 2, Everett 1,
  San Francisco 1), ΣD = 403,259 attributed customers out; 79 confirmation
  controls (New York 19, Cincinnati 15, Montgomery 15, Seattle 13, Everett
  10, Ramsey 6, San Francisco 1). C2-dev: 33 onsets (ΣD = 955,639) and 104
  controls. Sealed set S: 122 intervals (`sealed-intervals.csv`, sha256
  `2e205a83…`).
- **Expected calls.** E per hour = level × shape. An hour is eligible if its
  count exists (not in S, not a dropped daylight-saving hour, inside CAD
  coverage, not in an incomplete all-call month) and it is not within ±72 h
  of any ≥ 5,000 onset in the county. Shape = hour-of-day factor ×
  day-of-week factor (each averaging 1) from the source's eligible hours, all
  its counties pooled, in the three calendar years centred on the onset
  year. Level = the county's eligible-hour call total ÷ the sum of shape over
  the same hours, from 56 days to 25 hours before onset (the eight weeks
  before the window, which starts at hour −24); E is undefined if fewer than
  336 level hours are eligible. The separable shape replaces a 168-cell
  hour-of-week profile because the six single-county sources average
  0.001–0.16 calls per hour (non-sealed hours; New York boroughs 0.05–1.0),
  too few for 168 cells. E for every
  C2-confirm unit is computed from non-sealed hours before S is read and is
  frozen (`derived/confirm-v2/C2/confirm-expected.csv`). An hour counts only
  if both O and E exist; a unit with no usable hour in −2 to +1 is dropped
  with its dose.
- **Controls.** First active hour of an NWS VTEC W warning (red-flag
  excluded) in the same county, of a warning phenomenon present at one or
  more of that county's C2 outage onsets, merged within 24 h, with no
  ≥ 5,000 onset within ±72 h, fewer than 1,000 customers out at every hour
  −24 to +24, and no null records. Controls are split into development and
  confirmation halves by a seeded hash; only the confirmation half enters
  C2.
- **Estimand.** A_CAD = 10⁵ × Σ(O − E × ρ_ctrl) ÷ ΣD over C2-confirm onsets,
  hours −2 to +1, where ρ_ctrl = ΣO/ΣE over the same source's confirmation
  controls; sources whose control ΣE < 5 share one ratio pooled over all
  such sources' controls (decided from E, before any O is read).
- **Interval.** Stratified bootstrap, 2,000 resamples (seed SEED + 29500):
  outage onsets (clustered by county and local calendar day) and controls
  resampled separately within source; every sum and ρ_ctrl recomputed per
  resample. Interval type by the calibration rule (below: percentile).
  Code: `experiments/code/v2_c2_analysis.py`, called unchanged by the
  runner.

## Decision rules

- **R1′ (C1 existence):** lower 95% bound of SR > 1.
- **R2′ (C1 materiality):** lower 95% bound of A ≥ 0.25 excess rescues per
  100,000 customers out in hours −2 to +1. Justification, fixed before any
  C1 read: development events have a 90th-percentile size of 399,031
  customers out (exposure only), so 0.25 is the smallest effect at which a
  top-decile outage produces at least one outage-attributable rescue in the
  onset window, the smallest payoff for pre-alerting one rescue company for
  that window.
- **R3′ (C2 independent replication):** lower 95% bound of A_CAD > 0.
- **Verdict:** CONFIRMED if R1′, R2′ and R3′ pass. CONFIRMED IN NFIRS,
  DISPATCH NOT REPLICATED if R1′ and R2′ pass and R3′ fails. SURGE PRESENT,
  BELOW MATERIALITY if R1′ passes and R2′ fails (R3′ stated). NOT CONFIRMED
  if R1′ fails.
- If C2 power at x = 0.94 is below 0.80 (calibration below), this file states
  before freezing that C2 is supportive rather than decisive, and the
  verdict label for a failed R3′ says so. Result: power 13.4%, so C2 is
  **supportive**; a failed R3′ reads "CONFIRMED IN NFIRS, DISPATCH NOT
  REPLICATED (C2 supportive, not decisive)", and a passed R3′ still counts
  toward CONFIRMED.
- Only SR carries a P value (test inversion of the interval the rule reads,
  as in A1.11): two-sided, at SR = 1, from the percentile interval.

## Secondary and consequence measures (intervals; no claims)

Computed by `experiments/code/v2_measures.py`, frozen with the runner and
first run on development (`derived/confirm-v2/calibration/dev-secondaries.md`):

1. Placebo in time: SR for the same windows shifted 7 days earlier (expected
   near 1).
2. Day (07:00–21:59 local onset) versus night.
3. Dose-response: SR and A by tertile of window peak customers out
   (development cut points).
4. Duration: hourly outage and placebo O/E, hours −6 to +12; first hour
   whose outage interval includes the placebo level.
5. Share of the hours −6 to +72 placebo-adjusted excess that falls in hours
   −2 to +1.
6. Per-event excess in hours −2 to +1: median, IQR, 90th percentile, share
   of events with ≥ 1 and ≥ 5.
7. Probability of ≥ 1 rescue in hours 0 to +5 at events with ≥ 100,000
   customers out, observed versus expected.
8. Onset-window rescues as a multiple of the expected daily count.
9. C1 sensitivities (SR and A for each): null-record rule (19 events);
   hazard-matched placebo (A1.4 rule); clean onset (exclude outage windows
   with ≥ 1% of customers out at any hour −24 to −3); T and G instead of L.
10. C2: SR_CAD = ΣO ÷ Σ(E × ρ_ctrl) over outage onsets; A_CAD restricted
    to whole-county dispatch areas (s = 1); per-city A_CAD; Montgomery's
    share of onset-window calls with a "sick person" label against the same
    share in its non-sealed calls; NYC's "unoccupied" elevator class (A_CAD
    and SR_CAD with its own level × shape baseline), reported as a comparison
    class rather than a negative control because a power failure can also
    set off alarms in empty cars. Cincinnati injury determinants are not
    computed: the dispatch codes do not identify injury without the
    protocol codebook, which is not public. Seeds: SEED + 29501
    (whole-county), SEED + 29502 onward (cities in alphabetical order),
    SEED + 29550 (NYC unoccupied class); percentile intervals.

Development values, known before freezing (descriptive; 147 events): A 1.43
[1.01, 2.06] per 100,000 (placebo ratio 0.972); placebo in time SR 1.30
[0.86, 1.93] (1.07 [0.57, 1.88] where the shifted hours hold no outage); day
÷ night SR 2.11 [1.05, 4.12]; SR by size tertile 11.9, 13.1, 12.4 (cut
points 22,171 and 47,065 customers out); hourly O/E peaks at hour −1 (17.1)
and first meets the placebo level at +10; share of the −6 to +72 excess in
hours −2 to +1 0.49 [0.40, 0.59]; per-event excess median 0.96 (IQR −0.02
to 3.34), 44% of events ≥ 1 and 16% ≥ 5; P(≥ 1 rescue in hours 0 to +5 |
≥ 100,000 out) 0.88 observed versus 0.41 expected; onset-window rescues
2.41 [1.83, 3.22] times the expected count of the preceding 24 h. The
development raw EAGLE-I files have no null customers-out values, so the
null-record rule changes nothing there.

## Set before freezing, by rule

- **Floor F (C1):** the smallest of {0.01, 0.02, 0.05} at which the
  development placebo-onset null false-positive rate of R1′ is ≤ 6%.
- **Interval type:** percentile unless its null false-positive rate exceeds
  6% and BCa's does not.
- **Calibration:** every decision rule is simulated under the no-effect
  placebo-onset null on development data (C1) and on C2-confirm onsets and
  controls shifted by whole weeks into non-sealed, non-outage hours (C2;
  C2-dev serves as the pipeline check), ≥ 1,000 replicates at the realised
  block sizes, and under an
  injected surge on the absolute scale: x excess per 100,000 customers out
  (C2: attributed customers out) in hours −2 to +1, x = 0.94 (B1, the
  smallest block estimate), 0.47 and 1.43 (development).

### C1 calibration result (development only; `derived/confirm-v2/calibration/c1-calibration.md`)

New code reproduces the development surge ratio exactly (SR 12.59 [8.83,
18.12], F = 0). 1,000 no-effect replicates per setting, each with 2,000
event resamples, at 27, 30, 33, 36 and 46 events. In the held-out-hours arm
(which matches 2019, outside L's training years), F = 0.01 with the
percentile interval gives an R1′ false-positive rate of 1.8–2.8% (BCa
3.2–4.1%) and coverage of SR = 1 of 91.4–94.4%. The rule selects **F = 0.01,
percentile** at every size (F = 0 would also pass). R1′ power: 100% at
x = 0.94, 98–100% at x = 0.47. The first draft's ratio materiality rule
(lower bound of SR ≥ 3; power 90–97% at x = 0.94, 32–40% at x = 0.47) was
replaced by R2′ above before freezing.

**At the realised C1 size (26 events; held-out-hours arm, in-sample arm in
brackets).** The rule again selects F = 0.01 with the percentile interval,
for SR and A. R1′ false-positive rate 2.7% (1.5%; BCa 3.6%), coverage of
SR = 1 91.7%; R2′ false-positive rate 0.0% (0.0%), coverage of A = 0 91.9%.
Power: R1′ 96.8% at x = 0.47 and 100% at x = 0.94; R2′ 47.6% and 98.8%. For
the 19-event null-record sensitivity: R1′ false-positive rate 2.6%, power
88.9% and 99.5%; R2′ power 35.4% and 94.0%. Caveat: the simulated events are
development events. C1 has fewer outage windows per event and more
low-expected windows (expected 3.54 over 62 outage windows, against about
6.7 for a typical 26-event development subsample), so its interval may be
wider than simulated. Development A under the new rule: 1.43 [1.01, 2.06]
(passes both bounds). With the percentile interval, "lower bound of A > 0"
agreed with R1′ in 9,999 of 10,000 null replicates, so R2′ uses the 0.25
floor.

### C2 calibration result (C2-dev units and non-sealed hours only; `derived/confirm-v2/C2/c2-calibration.json`)

Development (C2-dev: 33 onsets used in NFIRS analyses and 104 development
controls, of which 30 and 95 have a usable onset hour): A_CAD 11.77 [6.84,
18.05] excess elevator calls per 100,000 attributed customers out, SR_CAD
4.37 [2.54, 7.52]. On development controls
the level × shape baseline gives O/E 1.06 over hours −24 to +72 (cell means
1.06), 1.00 over +25 to +72 and 1.24 over −2 to +1, the storm-day rise that
ρ_ctrl removes. Dispatch elevator calls run about 8 times the NFIRS rescue
rate per 100,000 customers out. In C2-confirm, 42 of 43 onsets (ΣD =
401,499) and 71 of 79 controls have a usable onset hour; the pooled control
ratio covers Cincinnati, Everett, Ramsey and San Francisco (control ΣE < 5),
and Montgomery, New York and Seattle have their own (decided from E).

Null: each C2-confirm onset and control moved to a random whole-week shift
(±1 to ±52 weeks) whose hours −24 to +72 hold no sealed hour and no hour
within ±72 h of a ≥ 5,000 onset (10,359 admissible positions; 7 of 122
units have none and are left out of the simulation), 1,000 replicates, each
with 2,000 stratified resamples. R3′ false-positive rate 5.5% with the
percentile interval (BCa 6.5%); coverage of A_CAD = 0 91.9%. The rule
selects the **percentile interval**.

Power (same replicates, Poisson(x × 10⁻⁵ × D) extra calls per onset over
hours −2 to +1): 8.4% at x = 0.47, 13.4% at x = 0.94, 19.8% at x = 1.43.
**C2 is therefore supportive, not decisive**, by the rule above. On the
dispatch scale the picture differs: power is 43% at x = 2.86, 73% at
x = 4.7, 93% at the development lower bound (x = 6.84) and 99.9% at the
development estimate (x = 11.77). A failed R3′ thus weighs against the
surge in dispatch data if the dispatch effect is near its development size.
Only the NFIRS-scale reference (x = 0.94) sets the label.

## Safeguards

Dry run on development (reproduces the D3 surge figures), synthetic
rehearsal of the sealed paths, code freeze, freeze manifest time-stamped with
OpenTimestamps, one read per block, crash rule as in v1.

Results before freezing (`experiments/derived/confirm-v2/dryrun/`,
`rehearsal/`): the C1 analysis run on development with the development
seeds reproduces every number of `dev-secondaries.json` (535 values) and the
D3 surge ratio exactly. The C1 rehearsal on the real 2019 windows with
synthetic outcomes (2019 outcome readers disabled) gives SR 0.76 [0.00,
1.68] and A −0.03 without an injected effect (R1′ and R2′ fail) and SR 7.57
[3.15, 20.90], A 0.89 [0.38, 1.49] with x = 0.94 injected (both pass; the
interval contains 0.94). Two ratio secondaries in `v2_measures.py` (day ÷
night, top ÷ bottom tertile) were changed to numpy division so that a
stratum with no rescue gives an infinite ratio instead of stopping the run;
the dry run was repeated after the change and still reproduces exactly.
The C2 rehearsal first runs the unseal path on C2-dev with the sealed calls
removed: observed counts equal the development counts in all 13,149
non-sealed hours compared, and A_CAD equals the calibration value (11.77)
exactly. With the CAD readers then disabled, C2-confirm units with
synthetic Poisson(E) outcomes give A_CAD 1.33 [−1.24, 3.90] (R3′ fails)
and, with x = 11.77 injected, 16.85 [12.61, 21.75] (R3′ passes). Outcome access is
logged (`experiments/logs/outcome-access.jsonl`). A public registry entry
(for example OSF Registries) needs the author's account and is prepared as a
package for the author; the time-stamp is the pre-read proof.

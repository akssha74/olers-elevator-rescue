# C1 (2019 NFIRS) results: onset surge

*CONFIRM-v2 C1 (2019 NFIRS), read once under research/confirmatory-preregistration-v2.md (frozen, time-stamped).* Written 2026-09-30T09:19:13Z; 65 frozen files verified.

Events 26; outage windows 62; placebo windows 222.

- SR (hours −2 to +1, F = 0.01): 13.20 [8.36, 17.37]; P = 0.0009995 (test inversion at SR = 1). Outage O/E 85/3.67; placebo O/E 138/78.65.
- A: 2.692 [0.973, 5.872] excess rescues per 100,000 customers out (ρ_pl 1.755).
- R1′ (SR lower bound > 1): **PASS**; R2′ (A lower bound ≥ 0.25): **PASS**.

## Secondaries (descriptive)

- (1) Placebo in time: SR 0.56 [0.00, 1.30]; shifted hours non-outage only 0.93 [0.00, 4.51].
- (2) Day ÷ night SR: 2.31 [0.86, 10.65].
- (3) Dose tertiles SR: T1_low 1.96 [0.00, 4.33], T2_mid 17.08 [9.51, 23.91], T3_high 13.41 [7.24, 19.05].
- (4) Duration: first hour ≥ 0 at the placebo level 3.
- (5) Share of the −6..+72 excess in −2..+1: 0.749 [0.444, 1.087].
- (6) Per-event excess median 0.81 [-0.03, 0.95]; share ≥ 1 0.31 [0.15, 0.50].
- (7) P(≥ 1 rescue, hours 0..+5 | ≥ 100,000 out): 0.89 [0.62, 1.00] vs 0.29 [0.14, 0.49] expected.
- (8) Onset-window rescues ÷ expected 24 h: 4.46 [2.42, 6.08].

## Sensitivities (item 9)

- null_record_rule_pm24: SR 14.00 [8.57, 18.64]; A 3.629 [1.266, 8.148].
- hazard_matched_placebo: SR 13.84 [8.16, 18.90]; A 2.702 [0.910, 5.877].
- clean_onset: SR 11.75 [7.53, 18.73]; A 1.679 [0.720, 2.870].
- instrument_T: SR 20.00 [9.50, 52.57]; A 2.767 [1.021, 6.061].
- instrument_G: SR 13.42 [7.71, 18.79]; A 2.696 [0.969, 5.913].

# Post-unseal diagnostics — EXPLORATORY, post-unseal; cannot change the verdict

**EXPLORATORY, post-unseal; cannot change the verdict.** The preregistered verdict (`reviews/confirmation-verdict.json`) is **NOT CONFIRMED** and final. Every
number below is exploratory, computed after both sealed blocks were read, and cannot change R1–R4, the verdict or
any preregistered estimate. Sections are written one at a time as each diagnostic finishes; the JSON twin is
`diagnostics.json` (same section keys). Scripts: `experiments/code/post_unseal_diag_*.py`. No NFIRS query was made
unless a section says so (every such query would be in `experiments/logs/outcome-access.jsonl` with purpose
"post-unseal diagnostic").

Primary endpoint used throughout: event_rho, learned counterfactual L, excess NFIRS 353 per 100,000 customers out,
k = −6..+72 (segments: pre −24..−7, lead −6..−1, h0_23, h24_47, h48_72).

## D1. Most influential events (leave-one-event-out) and the forensic of B2 event 20250310

*EXPLORATORY, post-unseal; cannot change the verdict.*

Influence = full-block primary minus the primary with the event dropped (frozen LOEO: bootstrap-free deletion weights). Counts are NFIRS 353 (aid given excluded) in the event's primary windows; E = L-expected; rho = the event's own placebo relative excess (placebo O/E − 1) in that segment, which event_rho multiplies by the outage expected count and subtracts. Warnings: VTEC W active within ±12 h of each county's onset.

### B1: B1 2020-2021 (confirmatory block, unsealed)

Primary 3.0181 over 90 events (loaded matrices reproduce the frozen estimate and interval exactly: True; top five equal the frozen `most_influential_events`: True).

| event | start (UTC) | outage counties (peak customers out) | customers out | warnings (outage) | placebo counties | rate without | change if dropped | event rate /100k |
|---|---|---|---|---|---|---|---|---|
| 317 | 2021-02-14 02:00 | Calcasieu, LA (42,158); East Baton Rouge, LA (52,821); Bexar, TX (318,558); Brazoria, TX (315,932); Brazos, TX (43,895); Cameron, TX (43,042); Collin, TX (138,517); Dallas, TX (352,421); Denton, TX (113,682); Fort Bend, TX (170,730); Galveston, TX (164,013); Harris, TX (370,343); Hays, TX (52,844); Hidalgo, TX (124,325); Jefferson, TX (32,028); McLennan, TX (40,792); Montgomery, TX (123,232); Nueces, TX (52,754); Smith, TX (42,302); Tarrant, TX (366,554); Travis, TX (270,880); Williamson, TX (129,165) | 3,360,986 | FL,FZ,HZ,WC,WS | 0 | 2.29 | -0.73 | 6.15 |
| 226 | 2020-08-10 14:00 | Cook, IL (279,784); DeKalb, IL (10,586); DuPage, IL (64,584); Kankakee, IL (26,784); Rock Island, IL (56,445); Will, IL (98,007); Winnebago, IL (24,370); Lake, IN (34,637); Johnson, IA (50,252); Linn, IA (108,986); Polk, IA (113,690); Scott, IA (55,698); Story, IA (35,141); Douglas, NE (48,107); Racine, WI (14,088) | 1,021,159 | HW,SV,TO | 3 | 2.80 | -0.22 | 6.68 |
| 271 | 2020-10-28 22:00 | Baldwin, AL (48,836); Montgomery, AL (28,785); Escambia, FL (20,993); Carroll, GA (26,049); Cherokee, GA (32,651); Clayton, GA (16,322); Cobb, GA (62,923); DeKalb, GA (134,525); Floyd, GA (18,328); Fulton, GA (177,696); Gwinnett, GA (97,683); Jefferson, LA (180,368); St. Tammany, LA (80,308); Harrison, MS (97,083); Gaston, NC (7,782); Anderson, SC (16,706); Greenville, SC (71,032); Pickens, SC (27,555); Spartanburg, SC (29,180); Danville, VA (12,945) | 1,187,752 | FA,FF,FL,HU,SS,SU,SV,TO,TR | 2 | 3.13 | +0.11 | 1.43 |
| 418 | 2021-08-10 09:00 | Kane, IL (21,904); Elkhart, IN (22,998); Kent, MI (49,086); Macomb, MI (63,512); Oakland, MI (159,346); Washtenaw, MI (67,932); Wayne, MI (262,790); Lake, OH (10,563); Waukesha, WI (32,452) | 690,584 | FF,SV | 2 | 3.13 | +0.11 | 0.21 |
| 298 | 2021-01-13 08:00 | Clackamas, OR (36,071); King, WA (213,557); Kitsap, WA (26,803); Pierce, WA (103,836); Snohomish, WA (84,506); Thurston, WA (38,968); Whatcom, WA (14,061) | 517,801 | FL,SV | 0 | 3.11 | +0.09 | 0.04 |

Segments (outage O / E; placebo O / E; rho; subtraction E×rho; event tau):

- **317**: pre 28/6.42, P 0/0.000, rho 0.01*, E×rho 0.09, tau 21.49; lead 13/1.67, P 0/0.000, rho 0.09*, E×rho 0.14, tau 11.19; h0_23 104/8.43, P 0/0.000, rho 0.04*, E×rho 0.30, tau 95.27; h24_47 74/8.38, P 0/0.000, rho 0.06*, E×rho 0.54, tau 65.08; h48_72 43/8.23, P 0/0.000, rho -0.03*, E×rho -0.24, tau 35.00; **post −6..72**: O 234, E 26.71, tau 206.54
- **226**: pre 5/7.64, P 0/0.943, rho -1.00, E×rho -7.64, tau 5.00; lead 37/5.11, P 0/0.484, rho -1.00, E×rho -5.11, tau 37.00; h0_23 21/12.16, P 0/1.396, rho -1.00, E×rho -12.16, tau 21.00; h24_47 14/12.19, P 1/1.308, rho -0.24, E×rho -2.87, tau 4.68; h48_72 14/12.40, P 1/1.468, rho -0.32, E×rho -3.95, tau 5.55; **post −6..72**: O 86, E 41.86, tau 68.23
- **271**: pre 4/4.27, P 0/0.231, rho -1.00, E×rho -4.27, tau 4.00; lead 3/0.70, P 0/0.027, rho -1.00, E×rho -0.70, tau 3.00; h0_23 16/5.40, P 0/0.305, rho -1.00, E×rho -5.40, tau 16.00; h24_47 7/5.28, P 1/0.330, rho 2.03, E×rho 10.72, tau -9.00; h48_72 7/5.85, P 0/0.348, rho -1.00, E×rho -5.85, tau 7.00; **post −6..72**: O 33, E 17.23, tau 17.00
- **418**: pre 3/1.84, P 0/0.200, rho -1.00, E×rho -1.84, tau 3.00; lead 9/1.01, P 0/0.041, rho -1.00, E×rho -1.01, tau 9.00; h0_23 2/2.94, P 1/0.234, rho 3.27, E×rho 9.62, tau -10.56; h24_47 2/1.89, P 0/0.243, rho -1.00, E×rho -1.89, tau 2.00; h48_72 1/1.86, P 0/0.257, rho -1.00, E×rho -1.86, tau 1.00; **post −6..72**: O 14, E 7.71, tau 1.44
- **298**: pre 1/1.88, P 0/0.000, rho 0.01*, E×rho 0.03, tau -0.91; lead 1/0.61, P 0/0.000, rho 0.09*, E×rho 0.05, tau 0.34; h0_23 5/2.24, P 0/0.000, rho 0.04*, E×rho 0.08, tau 2.68; h24_47 0/2.20, P 0/0.000, rho 0.06*, E×rho 0.14, tau -2.34; h48_72 2/2.52, P 0/0.000, rho -0.03*, E×rho -0.07, tau -0.45; **post −6..72**: O 8, E 7.57, tau 0.23

(* = pooled-rho fallback.) Placebo-ratio screen (post segment with own placebo expected count < 0.5 and |rho| >= 5 (rho = placebo O/E - 1)): 3 event-segments in 3 events: 227 lead (placebo 2/0.236, rho 7.5, E×rho 0.0, change if dropped +0.01); 403 lead (placebo 2/0.105, rho 18.1, E×rho 1.0, change if dropped +0.04); 465 lead (placebo 1/0.023, rho 42.0, E×rho 6.0, change if dropped +0.04).

### B2_rule: B2 2025 with the A1.1 completeness rule (the R2 result)

Primary -3.7839 over 39 events (loaded matrices reproduce the frozen estimate and interval exactly: True; top five equal the frozen `most_influential_events`: True).

| event | start (UTC) | outage counties (peak customers out) | customers out | warnings (outage) | placebo counties | rate without | change if dropped | event rate /100k |
|---|---|---|---|---|---|---|---|---|
| 20250310 | 2025-03-04 11:00 | Collin, TX (81,940); Denton, TX (60,900); McLennan, TX (11,733) | 154,574 | HW,SV | 1 (Wichita, TX) | 1.45 | +5.24 | -165.25 |
| 20250281 | 2025-01-09 15:00 | Riverside, CA (103,456); San Bernardino, CA (1,383,556) | 1,487,012 | FW,HW | 2 | -5.40 | -1.62 | -0.05 |
| 20250280 | 2025-01-08 21:00 | Ventura, CA (1,077,426) | 1,077,426 | FW,HW | 1 (Santa Barbara, CA) | -4.85 | -1.06 | 0.00 |
| 20250468 | 2025-10-25 14:00 | King, WA (114,473); Pierce, WA (49,646); Thurston, WA (50,000) | 214,120 | HW | 3 | -4.43 | -0.65 | 10.44 |
| 20250396 | 2025-06-19 21:00 | Bucks, PA (74,221); Chester, PA (49,708); Delaware, PA (72,722); Montgomery, PA (68,187) | 264,838 | SV,TO | 30 | -4.19 | -0.40 | 3.30 |

Segments (outage O / E; placebo O / E; rho; subtraction E×rho; event tau):

- **20250310**: pre 1/0.93, P 0/0.004, rho -1.00, E×rho -0.93, tau 1.00; lead 0/0.08, P 0/0.001, rho -1.00, E×rho -0.08, tau 0.00; h0_23 5/0.99, P 0/0.004, rho -1.00, E×rho -0.99, tau 5.00; h24_47 5/1.08, P 1/0.004, rho 245.81, E×rho 265.35, tau -261.43; h48_72 1/1.21, P 0/0.005, rho -1.00, E×rho -1.21, tau 1.00; **post −6..72**: O 11, E 3.35, tau -255.43
- **20250281**: pre 2/0.57, P 1/3.023, rho -0.67, E×rho -0.38, tau 1.81; lead 1/0.16, P 0/0.796, rho -1.00, E×rho -0.16, tau 1.00; h0_23 0/0.79, P 1/4.586, rho -0.78, E×rho -0.62, tau -0.17; h24_47 1/0.83, P 7/4.767, rho 0.47, E×rho 0.39, tau -0.22; h48_72 0/0.84, P 8/4.932, rho 0.62, E×rho 0.52, tau -1.36; **post −6..72**: O 2, E 2.63, tau -0.76
- **20250280**: pre 1/0.07, P 0/0.143, rho -1.00, E×rho -0.07, tau 1.00; lead 0/0.03, P 0/0.066, rho -1.00, E×rho -0.03, tau 0.00; h0_23 0/0.10, P 0/0.187, rho -1.00, E×rho -0.10, tau 0.00; h24_47 0/0.10, P 0/0.234, rho -1.00, E×rho -0.10, tau 0.00; h48_72 0/0.12, P 0/0.267, rho -1.00, E×rho -0.12, tau 0.00; **post −6..72**: O 0, E 0.36, tau 0.00
- **20250468**: pre 6/2.72, P 0/0.387, rho -1.00, E×rho -2.72, tau 6.00; lead 23/1.28, P 0/0.099, rho -1.00, E×rho -1.28, tau 23.00; h0_23 8/3.25, P 2/0.449, rho 3.45, E×rho 11.21, tau -6.46; h24_47 6/3.18, P 0/0.384, rho -1.00, E×rho -3.18, tau 6.00; h48_72 8/3.39, P 1/0.414, rho 1.42, E×rho 4.81, tau -0.20; **post −6..72**: O 45, E 11.10, tau 22.34
- **20250396**: pre 0/0.73, P 14/11.951, rho 0.17, E×rho 0.13, tau -0.86; lead 2/0.51, P 16/8.151, rho 0.96, E×rho 0.50, tau 0.99; h0_23 8/1.26, P 29/20.949, rho 0.38, E×rho 0.48, tau 6.25; h24_47 1/1.50, P 28/22.904, rho 0.22, E×rho 0.33, tau -0.84; h48_72 4/1.47, P 27/23.897, rho 0.13, E×rho 0.19, tau 2.34; **post −6..72**: O 15, E 4.74, tau 8.75

(* = pooled-rho fallback.) Placebo-ratio screen (post segment with own placebo expected count < 0.5 and |rho| >= 5 (rho = placebo O/E - 1)): 4 event-segments in 4 events: 20250310 h24_47 (placebo 1/0.004, rho 245.8, E×rho 265.4, change if dropped +5.24); 20250326 lead (placebo 1/0.104, rho 8.6, E×rho 0.5, change if dropped -0.16); 20250374 h0_23 (placebo 2/0.238, rho 7.4, E×rho 0.6, change if dropped -0.01); 20250422 h0_23 (placebo 1/0.064, rho 14.7, E×rho 1.6, change if dropped -0.03).

### B2_norule: B2 2025 without the A1.1 completeness rule (reported)

Primary -2.3831 over 47 events (loaded matrices reproduce the frozen estimate and interval exactly: True; top five equal the frozen `most_influential_events`: True).

| event | start (UTC) | outage counties (peak customers out) | customers out | warnings (outage) | placebo counties | rate without | change if dropped | event rate /100k |
|---|---|---|---|---|---|---|---|---|
| 20250310 | 2025-03-04 11:00 | Collin, TX (81,940); Denton, TX (60,900); McLennan, TX (11,733) | 154,574 | HW,SV | 1 (Wichita, TX) | 1.79 | +4.17 | -165.25 |
| 20250281 | 2025-01-09 15:00 | Riverside, CA (103,456); San Bernardino, CA (1,383,556) | 1,487,012 | FW,HW | 2 | -3.12 | -0.74 | -0.05 |
| 20250468 | 2025-10-25 14:00 | King, WA (114,473); Pierce, WA (49,646); Thurston, WA (50,000) | 214,120 | HW | 4 | -2.90 | -0.51 | 11.98 |
| 20250280 | 2025-01-08 21:00 | Ventura, CA (1,077,426) | 1,077,426 | FW,HW | 1 (Santa Barbara, CA) | -2.89 | -0.50 | 0.00 |
| 20250355 | 2025-04-29 20:00 | Jefferson, OH (19,018); Allegheny, PA (268,475); Beaver, PA (26,972); Butler, PA (14,552); Cambria, PA (27,960); Centre, PA (36,577); Washington, PA (34,869); Westmoreland, PA (65,503) | 493,927 | SV,TO | 13 | -2.69 | -0.31 | 1.20 |

Segments (outage O / E; placebo O / E; rho; subtraction E×rho; event tau):

- **20250310**: pre 1/0.93, P 0/0.004, rho -1.00, E×rho -0.93, tau 1.00; lead 0/0.08, P 0/0.001, rho -1.00, E×rho -0.08, tau 0.00; h0_23 5/0.99, P 0/0.004, rho -1.00, E×rho -0.99, tau 5.00; h24_47 5/1.08, P 1/0.004, rho 245.81, E×rho 265.35, tau -261.43; h48_72 1/1.21, P 0/0.005, rho -1.00, E×rho -1.21, tau 1.00; **post −6..72**: O 11, E 3.35, tau -255.43
- **20250281**: pre 2/0.57, P 1/3.023, rho -0.67, E×rho -0.38, tau 1.81; lead 1/0.16, P 0/0.796, rho -1.00, E×rho -0.16, tau 1.00; h0_23 0/0.79, P 1/4.586, rho -0.78, E×rho -0.62, tau -0.17; h24_47 1/0.83, P 7/4.767, rho 0.47, E×rho 0.39, tau -0.22; h48_72 0/0.84, P 8/4.932, rho 0.62, E×rho 0.52, tau -1.36; **post −6..72**: O 2, E 2.63, tau -0.76
- **20250468**: pre 6/2.72, P 0/0.450, rho -1.00, E×rho -2.72, tau 6.00; lead 23/1.28, P 0/0.105, rho -1.00, E×rho -1.28, tau 23.00; h0_23 8/3.25, P 2/0.526, rho 2.81, E×rho 9.12, tau -4.37; h24_47 6/3.18, P 0/0.444, rho -1.00, E×rho -3.18, tau 6.00; h48_72 8/3.39, P 1/0.487, rho 1.06, E×rho 3.58, tau 1.03; **post −6..72**: O 45, E 11.10, tau 25.66
- **20250280**: pre 1/0.07, P 0/0.143, rho -1.00, E×rho -0.07, tau 1.00; lead 0/0.03, P 0/0.066, rho -1.00, E×rho -0.03, tau 0.00; h0_23 0/0.10, P 0/0.187, rho -1.00, E×rho -0.10, tau 0.00; h24_47 0/0.10, P 0/0.234, rho -1.00, E×rho -0.10, tau 0.00; h48_72 0/0.12, P 0/0.267, rho -1.00, E×rho -0.12, tau 0.00; **post −6..72**: O 0, E 0.36, tau 0.00
- **20250355**: pre 0/0.58, P 0/2.316, rho -1.00, E×rho -0.58, tau 0.00; lead 5/0.37, P 2/1.265, rho 0.58, E×rho 0.22, tau 4.41; h0_23 3/0.97, P 5/3.747, rho 0.33, E×rho 0.32, tau 1.71; h24_47 2/0.98, P 4/3.612, rho 0.11, E×rho 0.11, tau 0.91; h48_72 0/1.17, P 4/4.258, rho -0.06, E×rho -0.07, tau -1.10; **post −6..72**: O 10, E 3.50, tau 5.93

(* = pooled-rho fallback.) Placebo-ratio screen (post segment with own placebo expected count < 0.5 and |rho| >= 5 (rho = placebo O/E - 1)): 4 event-segments in 4 events: 20250310 h24_47 (placebo 1/0.004, rho 245.8, E×rho 265.4, change if dropped +4.17); 20250326 lead (placebo 1/0.104, rho 8.6, E×rho 0.5, change if dropped -0.11); 20250374 h0_23 (placebo 2/0.238, rho 7.4, E×rho 0.6, change if dropped +0.00); 20250422 h0_23 (placebo 1/0.064, rho 14.7, E×rho 1.6, change if dropped -0.02).

### Forensic: B2 event 20250310 (OK/TX, 2025-03-04)

Outage counties: Collin, TX, Denton, TX, McLennan, TX; the only primary placebo county: Wichita, TX.

| segment | outage O | outage E | placebo O | placebo E | P(Poisson ≥ placebo O) | rho | E×rho | tau |
|---|---|---|---|---|---|---|---|---|
| pre | 1 | 0.932 | 0 | 0.0037 | 1 | -1.00 | -0.93 | 1.00 |
| lead | 0 | 0.079 | 0 | 0.0007 | 1 | -1.00 | -0.08 | 0.00 |
| h0_23 | 5 | 0.987 | 0 | 0.0043 | 1 | -1.00 | -0.99 | 5.00 |
| h24_47 | 5 | 1.080 | 1 | 0.0041 | 0.00404 | 245.81 | 265.35 | -261.43 |
| h48_72 | 1 | 1.208 | 0 | 0.0053 | 1 | -1.00 | -1.21 | 1.00 |

- **353 rows** in the four counties, onset −26..+74 h: 13 (by county {48085: 7, 48121: 4, 48309: 1, 48485: 1}); duplicate rows (same FDID, alarm time, ZIP, property use): 0; duplicate OBJECTID: 0. Placebo hours with a 353: P_48485: k=[36].
- **NFIRS reporting (daily counts excluding 321/353)**, window days −1..+3 vs the day −35..−8 median: Collin, TX: median 124, window [118.0, 469.0, 161.0, 146.0, 124.0], min ratio 0.95; Denton, TX: median 123, window [96.0, 351.0, 129.0, 94.0, 131.0], min ratio 0.76; McLennan, TX: median 58, window [67.0, 95.0, 52.0, 49.0, 65.0], min ratio 0.85; Wichita, TX: median 25, window [37.0, 41.0, 19.0, 25.0, 18.0], min ratio 0.72.
- **EAGLE-I hourly (2025 build)**, onset −24..+72 h: Collin, TX: 96/97 hours with a record, duplicates 0, max out 81,940; Denton, TX: 94/97 hours with a record, duplicates 0, max out 60,900; McLennan, TX: 96/97 hours with a record, duplicates 0, max out 11,733; Wichita, TX: 67/97 hours with a record, duplicates 0, max out 286. National collection-gap hours in the window: none.
- **L calibration by county** (observed 353 / summed L-expected per year): Collin, TX: 2019 231/202.22, 2020 157/158.88, 2021 265/192.67, 2022 238/229.01, 2023 277/246.97, 2024 367/266.69, 2025 427/272.75; Denton, TX: 2019 91/91.05, 2020 58/73.59, 2021 97/83.08, 2022 83/97.94, 2023 118/111.71, 2024 111/119.28, 2025 170/118.14; McLennan, TX: 2019 15/20.67, 2020 14/18.61, 2021 44/25.48, 2022 34/29.01, 2023 31/29.85, 2024 58/29.88, 2025 56/29.48; Wichita, TX: 2019 8/1.72, 2020 9/1.47, 2021 12/1.49, 2022 1/1.42, 2023 0/1.37, 2024 19/1.51, 2025 12/1.51.
- **What-if (exploratory)**: B2 (rule) primary -3.7839; with this event's placebo ratio replaced by the block's pooled ratio 1.5509 [0.55, 3.97]; event dropped 1.4549 [0.51, 3.94]. Event tau: event_rho -255.43, eb_rho 5.35, observed − expected 7.65.
- **Verdict of the forensic**: placebo-ratio blow-up, not a data defect found here. In h24_47 the single placebo county has 1 observed 353 against L-expected 0.0041 (rho 245.8); multiplied by the outage expected count 1.080 this subtracts 265.4, against 11 observed and 3.35 expected rescues in the outage counties over −6..72. The tiny placebo expectation is partly an L miscalibration in that county: Wichita, TX has 12 observed vs 1.51 L-expected 353 in 2025 and 61 vs 10.49 over 2019-2025 (ratio 5.8). Reporting gap in the window days (every county's daily non-321/353 count ≥ 50% of its baseline median): none found; duplicated 353 rows: 0; duplicated EAGLE-I county-hours: 0.

## D2. B1 pre-onset (−24..−7 h) excess: drivers, staggered exposure, warnings

*EXPLORATORY, post-unseal; cannot change the verdict.*

B1 frozen pre-trend: joint Wald p 6.15e-06, pre-period excess (event_rho, L) 58.00 (recomputed from the saved matrices: p 6.15e-06, sum 58.00); outage O/E in −24..−7: 84/53.17; placebo O/E 1.01. 24 of 90 events have a positive pre excess; the top 3 events give 50% of it and 12 give 100%.

**Top contributors (B1)**

| event | start (UTC) | states | pre tau | share | outage O/E pre | placebo O/E pre | max pre fraction out | windows pre ≥ 1% out | windows onset lag > 7 h | windows warned pre | pre warnings |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 317 | 2021-02-14 02:00 | AL,LA,MS,NM,TX | 21.49 | 0.37 | 28/6.42 | 0/0.00* | 0.063 | 0.41 | 1.00 | 1.00 | FL,FZ,HZ,WC,WS |
| 222 | 2020-08-04 02:00 | CT,DE,MA,MD,ME,NC,NH,NJ,NY,PA,RI,VA,VT | 6.90 | 0.12 | 9/8.24 | 1/3.92 | 0.095 | 0.04 | 0.94 | 0.92 | HU,SS,SV,TO,TR |
| 226 | 2020-08-10 14:00 | IA,IL,IN,MI,NE,WI | 5.00 | 0.09 | 5/7.64 | 0/0.94 | 0.038 | 0.07 | 0.47 | 0.07 | SV |
| 271 | 2020-10-28 22:00 | AL,FL,GA,LA,MS,NC,SC,VA | 4.00 | 0.07 | 4/4.27 | 0/0.23 | 0.047 | 0.05 | 0.75 | 1.00 | HU,SS,SU,TO,TR |
| 230 | 2020-08-16 10:00 | CA | 4.00 | 0.07 | 4/0.08 | 0/0.05 | 0.392 | 0.50 | 0.00 | 0.50 | EH,FW |
| 289 | 2020-12-24 23:00 | TN | 3.00 | 0.05 | 3/0.06 | 0/1.89 | 0.039 | 1.00 | 0.00 | 1.00 | HW |
| 418 | 2021-08-10 09:00 | IL,IN,MI,OH,WI | 3.00 | 0.05 | 3/1.84 | 0/0.20 | 0.089 | 0.22 | 1.00 | 0.44 | SV |
| 282 | 2020-11-15 19:00 | MI,NY,OH,PA | 3.00 | 0.05 | 3/1.08 | 0/0.02 | 0.024 | 0.33 | 0.00 | 0.50 | HW,LS |

(* no placebo county: pooled pre rho.)

**Frozen Wald test after removing events (B1; bootstrap redrawn, seed SEED + 300)**: drop top 1 (317): p 3.74e-06, pre sum 36.50; drop top 3 (317, 222, 226): p 1.12e-06, pre sum 24.58; drop top 5 (317, 222, 226, 271, 230): p 8.58e-06, pre sum 16.58. Leave-one-event-out: max p 2.52e-05 (drop 468), median 6.06e-06; events whose single removal gives p ≥ 0.05: 0.

**Staggered exposure and warnings (outage windows; pre = hours −24..−7 before the county's recorded onset)**

| block | windows | any pre hour ≥ 0.5% out | ≥ 1% out | ≥ episode threshold | onset lag behind event start > 7 h (median lag h) | warned in pre | pre O/E, windows ≥ 1% out vs not | pre O/E, lag > 7 h vs not | pre O/E, warned vs not |
|---|---|---|---|---|---|---|---|---|---|
| B1 | 299 | 0.33 | 0.20 | 0.05 | 0.47 (6) | 0.57 | 4.38 vs 1.03 | 1.68 vs 1.44 | 1.91 vs 1.12 |
| DEV | 508 | 0.35 | 0.24 | 0.02 | 0.31 (4) | 0.58 | 1.87 vs 1.03 | 1.55 vs 1.13 | 1.28 vs 1.13 |
| B2_rule | 72 | 0.26 | 0.15 | 0.06 | 0.17 (2) | 0.28 | 2.75 vs 1.54 | 2.02 vs 1.46 | 2.55 vs 1.36 |

**Mechanism of the event_rho pre excess** (sum over events of O − E, minus E × rho; rho = −1 when the event's placebo counties record no 353 in the segment, so the event's excess equals its observed count):

| block | O − E (outage) | −E×rho, placebo zero (events) | −E×rho, placebo non-zero (events) | −E×rho, no placebo (events) | event_rho pre excess |
|---|---|---|---|---|---|
| B1 | 30.83 | 23.15 (34) | 4.18 (44) | -0.16 (12) | 58.00 |
| DEV | 32.98 | 46.58 (51) | -115.24 (77) | 1.30 (19) | -34.38 |
| B2_rule | 7.19 | 6.13 (15) | -2.29 (19) | -0.05 (5) | 10.97 |

**Frozen Wald test, exploratory variants** (p; pre sum):

| block | frozen (event_rho) | eb_rho | pooled_rho | event_rho, outage windows with pre ≥ 1% out removed | … ≥ 0.5% removed | … onset lag > 7 h removed |
|---|---|---|---|---|---|---|
| B1 | 6.15e-06; 58.00 | 0.000884; 30.05 | 0.000884; 30.05 | 0.000356; 27.64 (61 windows) | 1.57e-05; 24.80 (98) | 4.68e-06; 16.15 (140) |
| DEV | 0.134; -34.38 | 0.069; 21.41 | 0.0538; 40.36 | 0.0322; -34.28 (121 windows) | 1.86e-06; -30.53 (177) | 0.613; -24.19 (160) |
| B2_rule | 1.43e-06; 10.97 | 0.00741; 5.79 | 0.0355; 4.68 | 4.59e-06; 9.92 (11 windows) | 0.00023; 1.82 (19) | 8.16e-07; 3.58 (12) |

B1 top-5 pre contributors' windows: 110 windows, pre O/E 1.88 (excess 23.3); other windows pre O/E 1.28 (excess 7.5). Their pre-period warnings: {'TR': 64, 'WS': 22, 'HZ': 14, 'WC': 14, 'SV': 12, 'SS': 7, 'TO': 4, 'HU': 4, 'FZ': 3, 'SU': 2, 'EH': 1, 'FW': 1, 'FL': 1}.

## D3. Onset surge (hours −2..+1 and 0..+5) in development, B1 and B2

*EXPLORATORY, post-unseal; cannot change the verdict.*

Outage and placebo windows of each block's primary set; O = observed NFIRS 353, E = L-expected. 95% intervals: 2,000 event-bootstrap resamples (percentile). "Profile" = the frozen event_rho hourly profile (placebo ratio of the segment: lead for −2..−1, h0_23 for 0..+5). Relative to pre: the block's own −24..−7 h per-hour level.

### Hours -2..+1

| block | events | outage O / E | outage O/E | placebo O / E | placebo O/E | outage ÷ placebo O/E | excess /100k (O − E) | excess /100k (profile) | per-hour excess ÷ pre per-hour | level-shift-adj. /100k (O − E) | level-shift-adj. /100k (profile) | O/E ÷ pre O/E |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DEV | 147 | 466 / 37.94 | 12.28 [9.89, 15.52] | 246 / 252.07 | 0.98 [0.74, 1.28] | 12.59 [8.83, 18.12] | 1.429 [1.015, 2.059] | 1.461 [1.046, 2.086] | 58.4 [28.5, 264.2] | 1.405 [0.991, 2.031] | 1.487 [1.072, 2.122] | 9.91 [7.53, 13.47] |
| B1 | 90 | 181 / 13.45 | 13.46 [9.75, 17.54] | 269 / 220.56 | 1.22 [1.02, 1.42] | 11.03 [7.69, 15.44] | 0.940 [0.677, 1.248] | 0.941 [0.676, 1.248] | 24.5 [-259.7, 292.1] | 0.901 [0.606, 1.231] | 0.869 [0.587, 1.184] | 8.52 [5.55, 14.59] |
| B2_rule | 39 | 62 / 3.21 | 19.33 [11.56, 26.66] | 47 / 38.13 | 1.23 [0.84, 1.53] | 15.68 [9.85, 25.29] | 1.195 [0.428, 3.027] | 1.180 [0.428, 2.976] | 36.8 [-78.3, 235.5] | 1.163 [0.407, 2.936] | 1.130 [0.401, 2.847] | 11.61 [6.68, 18.98] |
| B2_norule | 47 | 81 / 4.04 | 20.07 [12.99, 26.78] | 48 / 40.75 | 1.18 [0.79, 1.46] | 17.04 [11.30, 27.49] | 1.243 [0.525, 2.639] | 1.224 [0.520, 2.579] | 39.8 [-78.9, 282.9] | 1.212 [0.506, 2.578] | 1.180 [0.498, 2.490] | 12.47 [7.58, 19.23] |

### Hours 0..+5

| block | events | outage O / E | outage O/E | placebo O / E | placebo O/E | outage ÷ placebo O/E | excess /100k (O − E) | excess /100k (profile) | per-hour excess ÷ pre per-hour | level-shift-adj. /100k (O − E) | level-shift-adj. /100k (profile) | O/E ÷ pre O/E |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| DEV | 147 | 360 / 51.00 | 7.06 [5.98, 8.38] | 307 / 328.44 | 0.93 [0.77, 1.10] | 7.55 [5.98, 9.84] | 1.032 [0.775, 1.385] | 1.050 [0.791, 1.397] | 28.1 [13.7, 131.0] | 0.995 [0.733, 1.345] | 1.088 [0.819, 1.456] | 5.70 [4.49, 7.40] |
| B1 | 90 | 145 / 18.79 | 7.72 [4.64, 10.35] | 352 / 310.65 | 1.13 [0.98, 1.35] | 6.81 [4.01, 9.42] | 0.708 [0.435, 0.925] | 0.730 [0.457, 0.953] | 12.3 [-100.5, 115.0] | 0.650 [0.400, 0.890] | 0.621 [0.356, 0.864] | 4.89 [3.27, 7.62] |
| B2_rule | 39 | 31 / 3.80 | 8.15 [4.81, 12.83] | 43 / 40.47 | 1.06 [0.68, 1.59] | 7.67 [3.82, 14.19] | 0.553 [0.222, 1.338] | 0.518 [0.203, 1.271] | 11.4 [-39.4, 111.5] | 0.504 [0.177, 1.277] | 0.443 [0.111, 1.201] | 4.90 [2.56, 10.59] |
| B2_norule | 47 | 48 / 5.07 | 9.47 [5.96, 13.84] | 45 / 44.51 | 1.01 [0.67, 1.50] | 9.36 [4.97, 16.18] | 0.693 [0.297, 1.411] | 0.666 [0.290, 1.349] | 14.8 [-35.4, 123.6] | 0.647 [0.257, 1.349] | 0.599 [0.229, 1.264] | 5.88 [3.35, 10.78] |

Pre-period (−24..−7 h) reference per block: DEV O/E 1.24 [1.04, 1.42], O − E per hour 1.832; B1 O/E 1.58 [0.96, 2.43], O − E per hour 1.713; B2_rule O/E 1.66 [0.96, 2.35], O − E per hour 0.399; B2_norule O/E 1.61 [0.99, 2.27], O − E per hour 0.484.

## D4. False-rejection rate of the frozen pre-trend Wald test under the placebo-onset null

*EXPLORATORY, post-unseal; cannot change the verdict.*

Placebo-onset null of A1.8 on development 2022–2024 (each event moved by whole days to non-outage hours; replicate r is A1.8's null replicate r). Frozen `strengthen.pretrend` on the frozen `profile_fit` (event_rho, L), 2,000 event-bootstrap resamples per replicate. Rate = share of replicates with joint Wald p < 0.05; nominal 0.05. MC SE in parentheses.

| arm | events | replicates | Wald p < 0.05 | frozen R4 `pass` = false (Wald or sum CI) | sum −24..−7 CI excludes 0 |
|---|---|---|---|---|---|
| main | 47 | 1000 | 0.959 (0.006) | 0.966 (0.006) | 0.127 (0.011) |
| main | 90 | 1000 | 0.475 (0.016) | 0.542 (0.016) | 0.144 (0.011) |
| main | 147 | 1000 | 0.186 (0.012) | 0.297 (0.014) | 0.143 (0.011) |
| validation_hours | 47 | 1000 | 0.945 (0.007) | 0.951 (0.007) | 0.146 (0.011) |
| validation_hours | 90 | 1000 | 0.513 (0.016) | 0.581 (0.016) | 0.130 (0.011) |
| validation_hours | 147 | 1000 | 0.218 (0.013) | 0.310 (0.015) | 0.114 (0.010) |

Machinery check: mean null primary estimate per size (this run vs A1.8's): main 47: 0.187 vs 0.192; main 90: 0.192 vs 0.189; main 147: 0.186 vs 0.180; validation_hours 47: 0.028 vs 0.028; validation_hours 90: -0.000 vs -0.000; validation_hours 147: 0.017 vs 0.017.
Events with a valid shift: main 147, validation_hours 147 (so the 147 size uses every such event).

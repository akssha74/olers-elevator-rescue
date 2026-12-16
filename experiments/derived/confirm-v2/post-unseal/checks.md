# CONFIRM-v2 post-unseal execution checks

*POST-UNSEAL EXECUTION CHECKS (exploratory; the confirmatory estimates and verdict are fixed and are not re-estimated).* Written 2026-09-30T09:43:53Z.

## C1 (2019 NFIRS)

- Reproduction of the primary point estimates: True (SR 13.2048, A 2.6920).
- 15 of 26 events have ≥ 1 rescue in an outage onset window. Largest event: 44% of outage-window rescues and 45% of the excess; largest three: 69% and 70%.
- Leave one event out: SR 10.77 (without 24) to 14.38; A 1.547 (without 24) to 3.065.
- Hourly alignment: outage O/E peaks at hour -1; hours −24 to −3 outage O/E 1.62 (O 28, E 17.28), placebo 1.33.
- Incident records, outage onset windows: 85 rescues (equal to the primary O: True); 85 unique record ids; 5 share a department and alarm time with another; 32 departments (largest 42%) in 20 counties; multi-family residential (NFIRS 42x–43x) 40% against 64% in placebo onset windows (138 rescues).
- Property-use classes, outage onset windows: {"residential": 53, "mercantile_business": 20, "health_care_detention": 8, "assembly": 2, "educational": 1, "other": 1}; placebo: {"residential": 103, "mercantile_business": 16, "outside_special": 5, "health_care_detention": 5, "assembly": 3, "none": 2, "educational": 1, "unknown": 1, "other": 1, "storage": 1}.
- Null-record sensitivity, protocol-text count: {"note": "Protocol text counted events keeping both an outage and a comparison window (19 events, 43 outage windows); the frozen runner keeps every event with an outage window (20 events, 44 outage windows). Point estimates for the protocol-text set.", "events": 19, "outage_windows": 43, "placebo_windows": 148, "SR": 13.94688736517951, "A": 3.6468174207161486}.
- Largest event: {"event_id": "24", "outage_windows": 2, "onset_utc": ["2019-03-13 17:00:00", "2019-03-13 18:00:00"], "counties": [8001, 8031], "peak_customers_out": {"8001": 45702.0, "8031": 58366.75}, "outage_O": 37.0, "outage_E": 1.1137818098068237}.
- Largest department: {"STATE": "CO", "FDID": "01601", "rescues": 36, "events": ["24"], "counties": [8031], "distinct_alarm_minutes": 33, "alarm_first": "2019-03-13 10:53:00", "alarm_last": "2019-03-13 13:33:00", "max_rescues_same_alarm_minute": 2, "property_use": {"429": 11, "599": 9, "449": 5, "500": 2, "331": 2, "419": 1, "439": 1, "241": 1, "000": 1, "400": 1, "340": 1, "592": 1}}.

## C2 (city dispatch)

- Reproduction of A_CAD: True (15.9078).
- 29 onsets have ≥ 1 call in hours −2 to +1; the largest single onset holds 19% of the outage calls.
- Per source (onsets, O, E × ρ, excess, share of excess): cincinnati 13, 11, 4.07, 6.93, 11%; montgomery 2, 21, 3.32, 17.68, 28%; nyc 3, 9, 2.02, 6.98, 11%; ramsey 4, 8, 0.67, 7.33, 11%; seattle 19, 29, 5.44, 23.56, 37%; sf 1, 2, 0.59, 1.41, 2%.
- Leave one source out (A_CAD, SR_CAD): without cincinnati 18.36, 5.82; without montgomery 12.21, 4.61; without nyc 15.40, 5.03; without ramsey 16.62, 4.83; without seattle 19.02, 4.77; without sf 15.69, 4.76.
- Hourly alignment: outage O/(E × ρ) peaks at hour 0; hours −24 to −3 1.36; hours +2 to +72 1.44; controls −24 to −3 O/E 0.96.

# Fresh outcome-source survey: city/county fire and EMS CAD open data with an elevator-rescue call type

Purpose: find a fresh outcome source, independent of the NFIRS PDR Lite layers, for a new and separately preregistered test of the outage-onset surge in elevator rescues.

Access date: 2026-09-30. Surveyor: agent (metadata-only pass).

Rules followed: metadata only. We read dataset metadata, column schemas, distinct call-type lists, overall row counts, and overall first/last timestamps. For a few sources we also read the first/last timestamp of the elevator label, to document when the label is in use. We did not count incidents in any date window. We downloaded no incident rows. We intended not to count elevator calls at all. One deviation: a single Ramsey County query (section 7) returned the overall, all-years count of distinct elevator incidents, 2,474 for 2017-01 to 2026-08. It carries no date-window or outage-window information, and we ran no further elevator counts.

"Annual volume" means the approximate number of ALL calls per year: overall distinct calls (or rows) divided by the covered years. It is a rough mean, not a per-year figure.

"Reports into NFIRS" is a judgement about overlap with the failed NFIRS-based test. "Likely yes" means the department publishes NFIRS incident-type codes or is known to report. "Unknown" means we could not determine it from metadata.

---

## 1. San Francisco, CA (San Francisco Fire Department, via the Department of Emergency Management CAD)

- **Status:** USABLE
- **Name:** Fire Department and Emergency Medical Services Dispatched Calls for Service (Socrata id `nuek-vuh3`)
- **URL / API:** https://data.sf.gov/resource/nuek-vuh3.json (the old host data.sfgov.org now returns HTTP 301 for `/api/views` and HTTP 403 for `/resource`; use data.sf.gov)
- **Licence / terms:** Open Data Commons Public Domain Dedication and License (PDDL 1.0)
- **Coverage (overall received_dttm):** 2000-04-12 21:00 to 2026-09-29 03:25; updates daily
- **Elevator call-type label (field `call_type`):** `Elevator / Escalator Rescue` (single label; first seen 2000-04-13, last seen 2026-09-28)
- **Other call types (32 in total):** Administrative; Aircraft Emergency; Alarms; Assist Police; Citizen Assist / Service Call; Confined Space / Structure Collapse; Electrical Hazard; Elevator / Escalator Rescue; Explosion; Extrication / Entrapped (Machinery, Vehicle); Fuel Spill; Gas Leak (Natural and LP Gases); HazMat; High Angle Rescue; Industrial Accidents; Lightning Strike (Investigation); Marine Fire; Medical Incident; Mutual Aid / Assist Outside Agency; Odor (Strange / Unknown); Oil Spill; Other; Outside Fire; Smoke Investigation (Outside); Structure Fire / Smoke in Building; Suspicious Package; Traffic Collision; Train / Rail Fire; Train / Rail Incident; Vehicle Fire; Watercraft in Distress; Water Rescue
- **Timestamp fields:** `received_dttm` (call received at 911), `entry_dttm`, `dispatch_dttm`, `response_dttm`, `on_scene_dttm`, `available_dttm`; also `call_date` and `watch_date` (08:00 to 08:00 shift day). Resolution is to the second.
- **Time zone:** Socrata floating timestamps with no offset, so local wall-clock time (America/Los_Angeles, with DST). The repeated fall-back hour is ambiguous.
- **Geography:** City and County of San Francisco, county FIPS 06075. Row-level `zipcode_of_incident`, `battalion`, `station_area`, `box`, `supervisor_district`, neighbourhood, and an obfuscated point (`case_location`).
- **Volume:** 7,449,270 rows (one row per responding unit); 3,466,270 distinct `call_number` values. That is about 130,000 calls per year on average over 26.5 years.
- **Reports into NFIRS:** Likely yes. SFFD's companion dataset "Fire Incidents" (`wr8u-xric`, 2003-01-01 to 2026-09-24, 733,061 rows) carries NFIRS primary-situation codes, including `353 Removal of victim(s) from stalled elevator`. So SF incidents probably also appear in the NFIRS PDR Lite layers. For independence, the new test should either exclude any SF overlap from the prior NFIRS sample or treat SF as a within-source replication, not a fresh population.
- **Caveats:**
  - Rows are unit responses; dedupe by `call_number` (or `incident_number`) before counting calls.
  - Elevator and escalator are merged in one label; escalator entrapments cannot be split out in CAD.
  - Only 32 distinct call types across 26 years suggests the portal maps historical CAD codes onto a harmonised list. The mapping and its change history are not documented in the metadata. It is also unclear whether `call_type` is the initial or the final call type (there is no separate final-type field).
  - Addresses are obfuscated to an intersection or call-box point.
  - The data may be sparse or incomplete in 2000 to 2002; overall volume by year was not checked (window counts are prohibited in this pass).

## 2. Seattle, WA (Seattle Fire Department)

- **Status:** USABLE
- **Name:** Seattle Real Time Fire 911 Calls (Socrata id `kzjm-xkqj`)
- **URL / API:** https://data.seattle.gov/resource/kzjm-xkqj.json
- **Licence / terms:** Public Domain (portal licence field)
- **Coverage (overall `datetime`):** 2003-11-07 09:30 to 2026-09-29 21:56; updated every 5 minutes
- **Elevator call-type label (field `type`, "Response Type"):** `Rescue Elevator` (first seen 2003-11-08, last seen 2026-09-29). It is the only one of 271 distinct types that matches ELEV, ESCAL or STUCK.
- **Adjacent labels (not elevator, listed for exclusion rules):** `Rescue Lock In/Out`, `Rescue Lock In/Out Yellow`, `Rescue Standby`, `Rescue Confined Space`, `Rescue Extrication`, `Rescue Heavy`, `Rescue Heavy Major`, `Tunnel Rescue*`, plus several water-rescue variants
- **Timestamp field:** `datetime` (time of call), to the second. There is no dispatch or arrival time.
- **Time zone:** Floating timestamp, local wall-clock (America/Los_Angeles, with DST). Check: the latest value (2026-09-29 21:56) matched Pacific time at query time (about 22:00 PDT, 05:00 UTC). It was not UTC.
- **Geography:** City of Seattle (King County, FIPS 53033). Rows have `address`, `latitude`, `longitude` and `report_location`.
- **Volume:** 2,210,934 rows, which equals the distinct `incident_number` count, so there is one row per incident. That is about 96,000 calls per year on average over 22.9 years.
- **Reports into NFIRS:** Unknown. Washington is an NFIRS state (it reports through the State Fire Marshal), but we did not verify SFD's participation or its presence in PDR Lite.
- **Caveats:**
  - `type` is a free-text response type with 271 variants. Many labels were renamed over time (for example the water-rescue family). `Rescue Elevator` looks stable across the whole span, but no code-change log is published.
  - It is unclear whether `type` is the initial or the final dispatch type.
  - "Real Time" feed: records can be edited or backfilled; an early-period completeness check is needed.
  - Some calls may be mutual aid outside city limits; filter by coordinates.

## 3a. New York City, NY (FDNY Starfire CAD): Fire Incident Dispatch Data

- **Status:** USABLE only from 2019-08-16 onward
- **Name:** Fire Incident Dispatch Data (Socrata id `8m42-w767`)
- **URL / API:** https://data.cityofnewyork.us/resource/8m42-w767.json
- **Licence / terms:** No licence field in the portal metadata. NYC Open Data Terms of Use apply (free public access, no account, under the NYC Open Data Law).
- **Coverage (overall `incident_datetime`):** 2005-01-01 00:00 to 2026-06-30 23:56. Updates are periodic and lag by about 3 months (latest value 2026-06-30 at the 2026-09-30 check).
- **Elevator labels (field `incident_classification`; group `NonMedical Emergencies`):**
  - `Elevator Emergency - Occupied` (first 2019-08-16, last 2026-06-30)
  - `Elevator Emergency - Unoccupied` (first 2019-08-23, last 2026-06-30)
  - `Elevator Emergency - Undefined` (first 2019-08-16, last 2026-06-30)
- **Classification recoding (from grouped first/last dates, no counts):** All three elevator classes start on 2019-08-16, together with `Medical - Breathing / Ill or Sick`, `Medical - Serious Life Threatening` and `Medical - Victim Deceased`. So a new classification set began then. Before 2019-08-16, elevator calls were filed under some pre-existing class, probably `Assist Civilian - Non-Medical` or `Undefined Emergency` (both 2005 to 2026), which cannot be separated. Other breaks: `Alarm System - Other/Recorded/Unwarranted` end 2010-08-17 when `Alarm System - Testing/Unnecessary` begin; `Downed Tree`, `Maritime Emergency` and `Remove Civilian - Non-Fire` begin 2020-06; several classes end 2021-07. There are 82 classifications in total.
- **Useful adjacent labels:** `Elevator Emergency - Unoccupied` is a natural negative or mechanism control (stalled cars with no one trapped). `Utility Emergency - Electric` (2005 to 2026) is a possible independent outage-exposure check. Both should be declared in the preregistration before use.
- **Timestamp fields:** `incident_datetime` (incident created in CAD), `first_assignment_datetime`, `first_activation_datetime`, `first_on_scene_datetime`, `incident_close_datetime`, plus response-interval seconds. Resolution is to the second.
- **Time zone:** Floating timestamps, local wall-clock (America/New_York, with DST). Not independently verified against a live feed because the portal lags.
- **Geography:** The five boroughs: Bronx 36005, Kings 36047, New York 36061, Queens 36081, Richmond 36085. The field is `incident_borough`. Rows also have `zipcode`, police precinct, council, community and school districts, and alarm box. There are no coordinates.
- **Volume:** 11,991,436 rows and 11,966,804 distinct `starfire_incident_id`, so nearly one row per incident (about 25,000 duplicate ids to drop). That is about 557,000 incidents per year on average over 21.5 years.
- **Reports into NFIRS:** Likely yes. FDNY's NYFIRS system (see 3b) is built to feed NFIRS. The CAD file itself is a separate dispatch record, not an NFIRS extract.
- **Caveats:**
  - Only about 6.9 years (2019-08 to 2026-06) have separable elevator labels.
  - HIPAA masking applies to some fields per the description.
  - The classification is the CAD incident class (probably the final one); the initial and final distinction is not documented.
  - Updates lag by about one quarter.

## 3b. New York City, NY (FDNY NYFIRS): Incidents Responded to by Fire Companies

- **Status:** USABLE AS A CROSS-CHECK ONLY. It is NFIRS-structured, so it is not an independent outcome source.
- **Name:** Incidents Responded to by Fire Companies (Socrata id `tm6d-hbzd`)
- **URL / API:** https://data.cityofnewyork.us/resource/tm6d-hbzd.json
- **Licence / terms:** No licence field. NYC Open Data Terms of Use apply.
- **Coverage (overall `incident_date_time`):** 2013-01-01 00:00 to 2025-09-30 23:57
- **Elevator labels (field `incident_type_desc`, NFIRS 5.0 incident type plus FDNY suffixes):** `353 - Removal of victim(s) from stalled elevator`; `353S - Stalled occupied elevator-removal via hoistway door`; `353T - Stalled occupied elevator-removal via top hatch`; `353U - Stalled occupied elevator in blind shaft-removal via top hatch`; `353V - Stalled occupied elevator in blind shaft-removal via wall breach`
- **Timestamp fields:** `incident_date_time`, `arrival_date_time`, `last_unit_cleared_date_time`, all to the second. Floating local time (America/New_York).
- **Geography:** `borough_desc` (the same five county FIPS as 3a), `zip_code`, `street_highway`, `fire_box`
- **Volume:** 6,033,991 rows, about 474,000 per year over 12.75 years. Fire (non-EMS) units only.
- **Reports into NFIRS:** Likely yes. The description says NYFIRS "is structured by the FDNY to provide data to the National Fire Incident Reporting System".
- **Caveats:** This file shares its reporting pipeline with NFIRS, so it would not be a fresh source for the new test. Its value is as a within-NYC validation of the CAD labels in 3a (CAD `Elevator Emergency - Occupied` against NFIRS 353/353S–V) on an overlapping period, which a preregistration can specify.

## 4. Cincinnati, OH (Cincinnati Fire Department CAD)

- **Status:** USABLE, with three coding eras that must be harmonised
- **Name:** Cincinnati Fire Incidents (CAD) (including EMS: ALS/BLS) (Socrata id `vnsz-a3wp`)
- **URL / API:** https://data.cincinnati-oh.gov/resource/vnsz-a3wp.json
- **Licence / terms:** Public Domain (portal licence field)
- **Coverage (overall `create_time_incident`):** 2015-01-01 00:02 to 2026-09-28 23:50; updated daily
- **Elevator labels (field `incident_type_id`, with `incident_type_desc`, `cfd_incident_type_group`), with first and last seen dates.** These look like IAED Fire Priority Dispatch Protocol 56 (Elevator/Escalator) determinants.
  - **Era 1 (legacy code):** `STUCK`, desc "STUCK ELEVATOR", group "STUCK IN ELEVATOR" (2015-01-01 to 2023-09-19)
  - **Era 2 (first protocol-56 codes, from 2022-08):**
    - `STUCK     56A1` "ELEVATOR ALARM" (2022-08-30 to 2023-09-05)
    - `STUCK     56B1` "ELEVATOR MALFUNCTION W/OCCUPANTS" (2022-09-28 to 2023-09-07)
    - `TRAP (C)     56D1` "ELEVATOR/ESCALATOR ACCIDENT W/INJ" (2022-09-01 to 2023-07-31)
    - `INFOF     56O1` "ELEVATOR MALFUNCTION" (no dispatch; 2022-08-03 to 2023-08-07)
    - `INVEST - STUCK     56B3` (2022-10-03 to 2023-09-07)
    - `INVEST - STUCK     56O2` (a single date, 2023-02-09)
  - **Era 3 (reformatted after the CAD change, from 2023-09-07):**
    - `STUCK - 56A1` (to 2026-09-28)
    - `STUCK - 56A2` (2023-09-09 to 2026-09-22)
    - `STUCK - 56B1` (2023-10-10 to 2026-09-25)
    - `TRAP - 56D2 ELEVATOR` (2023-10-27 to 2024-11-01)
    - `INVEST - 56B3 ELEV/ESCALATOR` (2023-09-08 to 2026-09-20)
    - `INVEST - 56O2 ELEV/ESCALATOR` (2024-04-13 to 2026-04-25)
    - `REF - 56O1 MALF, NOTIFY CO/B&I` (referral, no dispatch; 2023-09-30 to 2026-09-16)
  - **Not elevator (exclude):** `OUTDR 67C1/67C2` and `STILL 67D1` (elevated structure or grain elevator/silo fires) and `STILL - (C) 57D13F LGELEV EXPL`.
- **Timestamp fields:** `create_time_incident`, `dispatch_time_primary_unit`, `arrival_time_primary_unit`, `closed_time_incident`, all to the second.
- **Time zone:** Floating local wall-clock (America/New_York, with DST). Not live-verified.
- **Geography:** City of Cincinnati (Hamilton County, FIPS 39061). Rows have `address_x`, `latitude_x`/`longitude_x`, `neighborhood`, `community_council_neighborhood` and `beat`.
- **Volume:** 1,054,607 rows, about 90,000 per year over 11.75 years. A distinct `event_number` count timed out; rows are assumed to be about one per incident (unverified).
- **Reports into NFIRS:** Likely yes. The same portal publishes "NFIRS Cincinnati Fire Department Incident Data" for 2018 to 2021 (`7jji-tfi9`, `q9kf-y7ft`, `85d8-a2w3`, `8qc8-gfum`).
- **Caveats:**
  - There are three code eras, with overlap between 2022-08 and 2023-09 when the legacy `STUCK` still appears. A preregistered crosswalk is needed. The broadest stable definition is any `STUCK*` or `TRAP*56*` code plus Era-1 `STUCK`.
  - A/B/D determinant levels exist only from 2022-08, so "occupied" entrapment cannot be separated before then.
  - `INFOF`/`REF` codes are no-dispatch records and should be excluded from rescue outcomes.
  - `cfd_incident_type_group` mapping is inconsistent: `TRAP (C) 56D1` is sometimes grouped "ENTRAPMENT - AUTO ACCIDENT".
  - Related: the "CPD & CFD Calls For Service" dataset (`qiik-bpks`) holds only the current day. "ECC Calls" (`5f3f-hgt9`, `xurf-36t2`) has no call nature and so is unusable for outcomes.

## 5. Austin / Travis County, TX (Austin Fire Department; CTECC)

- **Status:** UNUSABLE
- **Datasets checked:**
  - Real-Time Fire Incidents (`wpu4-x69d`, https://datahub.austintexas.gov/resource/wpu4-x69d.json). No licence field. Coverage 2025-07-18 to 2026-09-30, 45,103 rows. The timestamp `published_date` carries a `Z` suffix, so it is UTC. There are 49 distinct `issue_reported` values and none is elevator. The closest are `RESQC - Rescue Condition`, `RESQT - Rescue Task Force`, `HC - Hazardous Condition`, `WDOWN - Wires Down` and `WARC - Wires Arcing`. Medical calls are removed for HIPAA.
  - AFD Fire Incidents 2023-2025 (`v5hh-nyr8`). Coverage 2023-01-01 to 2025-12-31, 20,502 rows. `call_type` has a single value, `Fire`, and `incdate` is date-only with no time of day.
- **Reason:** No elevator call type; the real-time feed starts in 2025-07; the historical file is fire-only and date-only.
- **Reports into NFIRS:** Unknown (Texas is an NFIRS state via TEXFIRS).

## 6. Montgomery County, MD (Montgomery County Fire and Rescue Service, MCFRS)

- **Status:** USABLE, but only a rolling five-year window is online
- **Name:** FRS Incidents By Station Daily (Socrata id `v68m-9rt9`)
- **URL / API:** https://data.montgomerycountymd.gov/resource/v68m-9rt9.json
- **Licence / terms:** Public Domain (portal licence field)
- **Coverage (overall `date`):** 2021-09-30 to 2026-09-28; updated daily. The earliest date is exactly five years before the check date (2026-09-30), so the portal appears to keep a rolling five-year window. Older rows are not online. Any preregistered analysis must take a dated snapshot now.
- **Elevator labels (field `call_type_description`, 383 distinct), with first and last dates:**
  - `ELEVATOR MALFUNCTION` (2021-09-30 to 2026-08-10)
  - `ELEVATOR MALFUNCTION-FIRE ROUTINE RESPONSE` (2021-09-30 to 2026-09-28)
  - `ELEVATOR MALFUNCTION W/ SICK PERSON` (2021-10-06 to 2026-09-12)
  - `ALS1 - ELEVATOR MALFUNCTION - SICK PERSON` (2023-08-08 to 2026-07-18)
  - `ELEVATOR ALARM` (2021-10-24 to 2026-06-14)
  - `ELEVATOR ALARM - FIRE ROUTINE RESPONSE` (2021-10-04 to 2026-09-21)
  - `ESCALATOR ENTRAPMENT` (2021-12-12 to 2025-07-26)
  - Exclude `ELEVATED STRUCTURE FIRE`.
- **Timestamp fields:** `date` (calendar date) plus `time` (text `HH:MM:SS`), to the second.
- **Time zone:** Local wall-clock (America/New_York, with DST); date and time are separate fields with no offset. Not live-verified.
- **Geography:** Montgomery County, MD (FIPS 24031). Rows have `fire_station`, `fire_station_number` and a `location` point.
- **Volume:** 670,528 rows, which equals the distinct `incident_number` count, so there is one row per incident. That is about 134,000 incidents per year.
- **Reports into NFIRS:** Unknown. Maryland reports through MFIRS to NFIRS, but MCFRS participation and PDR Lite presence were not verified.
- **Caveats:**
  - The rolling five-year window means pre-2021-09 data are unavailable here and the online window moves daily.
  - "Routine response" and ALS1 variants suggest response-plan recoding (the `ALS1 -` label starts 2023-08).
  - Malfunction and alarm are not the same as occupied entrapment. A W/ SICK PERSON flag exists, but no explicit "occupied" flag.
  - `mf5d-mtzf` is a monthly summary and is not usable for timing.

## 7. Ramsey County, MN (Ramsey County Emergency Communications Center: St. Paul and suburban fire departments)

- **Status:** USABLE
- **Name:** Emergency Communications Center Incident Data (Socrata id `khr9-xwfu`)
- **URL / API:** https://data.ramseycountymn.gov/resource/khr9-xwfu.json
- **Licence / terms:** No licence field. Attribution: "Ramsey County Emergency Communications Center". Free public portal with no account.
- **Coverage (overall `response_date`):** 2017-01-01 00:00 to 2026-08-31 23:59; appears to be updated monthly
- **Elevator label (field `problem`, 162 distinct, police and fire combined):** `ELV - Elevator Rescue` (first 2017-01-03, last 2026-08-31). It is the only value matching ELEV, STUCK or ESCAL. The overall all-years distinct-incident count was retrieved by mistake: 2,474 (see the rules note at the top).
- **Timestamp field:** `response_date`, to the second.
- **Time zone:** Floating local wall-clock (America/Chicago, with DST). Not live-verified.
- **Geography:** Ramsey County, MN (FIPS 27123). `jurisdiction` covers St. Paul FD, Roseville, Maplewood, White Bear Lake, North St. Paul, New Brighton, Little Canada, Vadnais Heights, Falcon Heights, Lake Johanna, the SBM (Spring Lake Park/Blaine/Mounds View) FD, Fair Ground and "ECC FIRE". `city` and `postal_code` are given. The description says geolocation is city and ZIP only, not a precise location.
- **Volume:** 4,952,246 rows in total, including law enforcement. With `agency_type = 'Medical/Fire'` there are 820,380 rows and 818,024 distinct `master_incident_number`, about 85,000 fire/EMS incidents per year over 9.7 years.
- **Reports into NFIRS:** Unknown. Minnesota reports through MNFIRS to NFIRS; St. Paul FD participation was not verified.
- **Caveats:**
  - Police and fire share the file; filter `agency_type = 'Medical/Fire'`.
  - SBM FD serves parts of Anoka County (Blaine, Spring Lake Park), so not all rows are in Ramsey County. Filter by `jurisdiction` or `city`.
  - A single stable label across 2017 to 2026 is good for consistency, but there is no occupied/unoccupied split.
  - The ECC dispatches for St. Paul, so the problem code is the dispatch-time nature, which may differ from the final finding.

## 8. Everett, WA (Everett Fire Department, dispatched by Sno911)

- **Status:** USABLE, but small
- **Name:** Fire 911 Unit Dispatches (Socrata id `w35j-83t3`)
- **URL / API:** https://data.everettwa.gov/resource/w35j-83t3.json
- **Licence / terms:** No licence field. Attribution: Sno911. Free public portal with no account.
- **Coverage (overall `startdatetime`):** 2015-10-26 13:51 to 2026-08-31 22:23; appears to be updated monthly
- **Elevator label:** `finalcalltype = 'ELEV'`, `finaltypedescription = 'ELEVATOR RESPONSE'`, `callcategory = 'EMS'`. It is the only one of 55 final types that matches ELEV, STUCK or ESCAL. This is the final call type, not the initial one.
- **Timestamp fields:** `startdatetime` to the second, plus derived `startdateyear/month/day/hour`.
- **Time zone:** Floating local wall-clock (America/Los_Angeles, with DST). Not live-verified.
- **Geography:** City of Everett (Snohomish County, FIPS 53061), plus some outside-city responses by Everett units. Rows have `locationby100block`, `neighborhood`, `station`, `quadrant`, `geomcoordinate`, `calllocationfiredepartment` and `respondingfiredepartment`.
- **Volume:** 1,063,586 unit-dispatch rows; 266,583 distinct `incidentnumber` and 268,459 distinct `callid`. That is about 25,000 calls per year over 10.85 years.
- **Reports into NFIRS:** Unknown (Washington is an NFIRS state).
- **Caveats:**
  - The city is small (about 110,000 people), so expected elevator counts are low; best used as part of a pooled multi-city panel.
  - Rows are unit dispatches; dedupe by `callid` or `incidentnumber`.
  - Filter on `calllocationfiredepartment` to keep Everett-area calls.

## 9. Baton Rouge, LA (Baton Rouge Fire Department): cross-check only

- **Status:** NOT A FRESH SOURCE. The file uses NFIRS incident types, so it is part of the NFIRS pipeline.
- **Name:** Baton Rouge Fire Incidents (Socrata id `dakq-4sda`), https://data.brla.gov/resource/dakq-4sda.json, Public Domain
- **Coverage (`disp_date`):** 2012-01-01 to 2026-09-29. The timestamp is `disp_date` plus `disp_time` (text), local America/Chicago.
- **Elevator labels (field `inci_descript`, with NFIRS `inci_type`):** `Removal of victim(s) from stalled elevator` (NFIRS 353); `Defective elevator, no occupants` (NFIRS 555)
- **Geography:** East Baton Rouge Parish (FIPS 22033), with street address and `geolocation`.
- **Volume:** 18,869,214 rows. That is implausibly large for one department (about 1.3 million a year), which suggests duplicate or exposure rows; it would need deduping by `inci_no` + `exp_no`.
- **Reports into NFIRS:** Likely yes (the file is NFIRS 5.0 coded).
- **Use:** A within-city NFIRS comparison at most; not independent of the failed NFIRS test.

## 10. Other Socrata candidates checked and found unusable

- **Norfolk, VA, Fire-Rescue Calls for Service (`u9wr-q74w`, data.norfolk.gov):** Daily counts per station by category (a `technical_rescue` column, no elevator). Not incident-level.
- **Mesa, AZ, Fire 911 Calls Answered (`v34y-cgj5`):** Monthly 911 answer-time aggregates only.
- **Howard County, MD, Fire Dispatches 2012-2018 (`6uza-cd7z`):** Coverage 2012-01-01 to 2018-12-31, 170,079 rows, no longer updated. Of 17 `type_english` values none is elevator; the `Rescue` subtypes contain no elevator label.
- **Cambridge, MA, Computer Aided Dispatch Entries (`ppai-cur6`, PDDL):** 2015-01-01 to 2026-08-31, 105,434 rows, only 30 curated types (police priority calls and fire alarms). No elevator type.
- **Gainesville, FL, Fire/Rescue Responses (`s7de-wj39`):** 2011-10-01 to 2023-04-30 (stale), 200,338 rows. No `problem` value matches ELEV, STUCK or ESCAL.
- **Los Angeles, LAFD Response Metrics - Raw Data (`n44u-wxe4`, data.lacity.org, CC0):** `emergency_dispatch_code` takes only `Emergency` or `Non-Emergency`; there is no call-nature field; times are GMT text. No elevator identification is possible.
- **Portals with no fire/EMS CAD dataset in the Socrata catalog (search "fire", 2026-09-30):** Dallas (dallasopendata.com has only a fire-only "Building Fire" file, `skju-bfp8`, last updated 2021), Chicago (data.cityofchicago.org), Honolulu (data.honolulu.gov: HFD Stations only), New Orleans (data.nola.gov: NOFD zones and stations only). The Socrata catalog returned nothing for data.baltimorecity.gov, data.vbgov.com, data.detroitmi.gov or data.sandiego.gov; those cities are checked on their current platforms below.

## 11. Boston, MA (Boston Fire Department): unusable

- **Dataset:** Fire Incident Reporting (CKAN `fire-incident-reporting`, https://data.boston.gov/dataset/fire-incident-reporting; current datastore resource `91a38b1f-8439-46df-ba47-a30c48845e06`). Licence PDDL.
- **Coverage:** `alarm_date` 2014-01-01 to 2026-09-26, with `alarm_time` `HH:MM:SS` (local America/New_York). 597,743 rows, 597,464 distinct incident numbers, about 47,000 per year.
- **Reason:** It is NFIRS-derived ("to be shared with state and federal governments"). Rescue incidents are also coarsened: `incident_category = 'Rescue'` rows have no `incident_type` code and only four descriptions (`Structure`, `Outside`, `Transportation (Land)`, `Water`). NFIRS 353 cannot be recovered. The only elevator code present is `555 Defective elevator, no occupants`.
- **County FIPS:** 25025 (Suffolk). **Reports into NFIRS:** likely yes.

## 12. Pittsburgh / Allegheny County, PA (WPRDC): unusable

- **Allegheny County 911 Dispatches - EMS and Fire** (CKAN `allegheny-county-911-dispatches-ems-and-fire`, CC0; fire resource `b6340d98-69a0-4965-a9b4-3480cea1182b`, 1,040,818 rows). For privacy, call date and time are aggregated to `call_quarter` and `call_year`, and location to census block group. There is no hour or day timing, so it cannot support an onset test. (The elevator label query via datastore_search_sql was blocked by the portal's firewall and was not needed.)
- **Fire Incidents in City of Pittsburgh** (CKAN `fire-incidents-in-city-of-pittsburgh`, CC BY; resource `8d76ac6b-...`): 10,730 rows in total, fire incidents only, with no type description matching "elevator".
- **County FIPS:** 42003. **Reports into NFIRS:** unknown.

## 13. NFIRS/NERIS-coded records-system exports on ArcGIS (Minneapolis, Detroit, Virginia Beach, Philadelphia): cross-check only

These four publish incident-report (RMS) exports coded to NFIRS 5.0, and from 2026 to NERIS (the federal successor to NFIRS). They are not CAD nature codes. They share the federal reporting pipeline and should overlap with NFIRS PDR Lite, so they are not fresh sources for the new test. They could support a within-city check of the NFIRS signal with exact alarm times.

All four ArcGIS layers declare `dateFieldsTimeReference = UTC` (no DST). Whether the publisher stored true UTC or local time labelled as UTC was not verified, because that needs row-level inspection. Treat the time zone as unresolved until checked against a known event.

- **Minneapolis, MN (Minneapolis Fire Department):** layer `MFD_Calls_For_Service`, https://services.arcgis.com/afSMGVsC7QlRK1kZ/arcgis/rest/services/MFD_Calls_For_Service/FeatureServer/0 (hub item `063e3907cf9e49259b8292dd57f9cc20`). No licence text on the layer.
  - Fields: `incident_type_code`/`incident_type`, where the elevator codes are `353` "Removal of victim(s) from stalled elevator" and `555` "Defective elevator, no occupants". `alarm_date` (date), `alarm_time` (text), `cleared_date`/`cleared_time`.
  - Coverage: `alarm_date` 2015-10-11 to 2026-06-06. The count is 48,956 rows, only about 4,600 a year. That is far below MFD's total call volume, so this appears to be a subset; its selection is undocumented.
  - County FIPS 27053 (Hennepin). Reports into NFIRS: likely yes (NFIRS-coded).
- **Detroit, MI (Detroit Fire Department):** layer `Fire_Incidents`, https://services2.arcgis.com/qvkbeam7Wirps6zC/arcgis/rest/services/Fire_Incidents/FeatureServer/0 (hub item `d157b0f3decd4c8ea1b0e12c82657552`).
  - Covers "fire, false alarms, emergency rescues, and hazardous condition events" from September 2016, published after a 21-day delay.
  - Fields: `incident_type_description`, `called_at`, `dispatched_at`, `arrived_at`, `unit_cleared_at`; also engine area, neighbourhood, council district and coordinates.
  - Coverage: `called_at` 2016-09-20 to 2026-09-08. 278,007 rows (incident × exposure × unit), about 28,000 a year.
  - Elevator labels: `Removal of victim(s) from stalled elevator` (NFIRS 353; 2016-09-26 to 2026-03-02); `Defective elevator, no occupants` (NFIRS 555); `Rescue - Structure - Elevator / Escalator Rescue` (NERIS; from 2026-01-01 to 2026-09-07). The switch from NFIRS to NERIS in January 2026 is a coding break.
  - County FIPS 26163 (Wayne). Reports into NFIRS: likely yes to 2025, then NERIS.
- **Virginia Beach, VA (Virginia Beach Fire Department):** table `Fire_Calls_for_Service_view`, https://services2.arcgis.com/CyVvlIiUfRBmMQuu/arcgis/rest/services/Fire_Calls_for_Service_view/FeatureServer/0 (hub item `a0ef3843f0fa480584cf4358dc5cde45`, gis.data.vbgov.com).
  - Fields: `Incident_Type` (NFIRS descriptions), `Call_DateandTime`, `Dispatch_DateandTime`, `En_Route_and_Time`, `On_Scene_DateandTime`, `Close_DateandTime`, `Exposure_Number`, NFIRS ignition, loss and detector fields, `Battalion`, `Station_Area`, `Zip`.
  - Coverage: 2010-08-09 to 2026-07-01. 553,801 rows; the 6,463 rows dated 1899-12-30 are null placeholders. About 34,000 rows a year.
  - Elevator labels: `Removal of victim(s) from stalled elevator` and `Defective elevator, no occupants`.
  - County FIPS 51810 (an independent city). Reports into NFIRS: likely yes (NFIRS-coded).
- **Philadelphia, PA (Philadelphia Fire Department, stat360):**
  - `stat360_fire_incidents`: https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/stat360_fire_incidents/FeatureServer/0. Coverage 2024-01-01 to 2026-01-31, 128,491 rows. Elevator labels `353 - Removal of victim(s) from stalled elevator` and `555 - Defective elevator, no occupants`. The time field is `alarm_date_time`.
  - `stat360_neris_fire_incidents`: https://services.arcgis.com/fLeGjb7u4uXqeF9q/arcgis/rest/services/stat360_neris_fire_incidents/FeatureServer/0. Coverage 2026-01-01 to 2026-09-23, 43,751 rows. Elevator label `Rescue - Structure - Elevator / Escalator Rescue` (cat_1 `Rescue`, cat_2 `Structure`).
  - `stat360_total_ems_incidents` holds only annual aggregates by medic unit.
  - Metadata was migrated to the City-wide Metadata Catalog; the licence was not read. The opendataphilly.org CKAN API returned 404.
  - County FIPS 42101. Reports into NFIRS: likely yes to 2025, then NERIS.
  - Caveat: only about 2.7 years in total, with a coding break at 2026-01.

## 14. Baltimore, MD (Baltimore Police 911 Calls for Service): unusable

- **Datasets:** "911 Calls for Service" yearly layers on data.baltimorecity.gov (ArcGIS). 2013 to 2022 are https://services1.arcgis.com/UWYHeuuJISiGmgXx/ArcGIS/rest/services/911_2013_2022/FeatureServer/0-9 and 2023 is `911_CallsForService_2023/FeatureServer/0`. Fields: `callDateTime`, `priority`, `district`, `description` (free text, 16 characters), `callNumber`, location and area fields. There are about 0.55 to 1.6 million rows a year (police CAD). No 2024+ layer was found in the hub search.
- **Elevator-like `description` values by year (layer 0 = 2013):**
  - 2013: `*ELEV RESCUE`, `*ELEVATOR RESC`, `*ELEV DISTRESS`
  - 2014: `*INVEST ELEV #1`, `*ELEVATOR STUCK`, `*PERSN IN ELEVAT`
  - 2015: `ELEVATOR`
  - 2016: `TRAPPED ELEVATOR`, `ELEVATOR ENTRAPM`, `ELEVATOR`, `ELEVATOR RESCUE`, `TRAPPED  IN ELEV`
  - 2017: `STUCK IN ELEVATO`
  - 2018: `ELEVATOR STRUCK`
  - 2019, 2020, 2021: none
  - 2022: `STUCK IN ELEVA`
  - 2023: `STUCK IN ELEV`
- **Reason:** This is police CAD. Elevator entries are ad hoc free text, change every year and are absent 2019 to 2021. It is not a systematic record of fire-department elevator dispatches. Baltimore City Fire Department CAD is not published.
- **County FIPS:** 24510.

## 15. San Diego, CA (San Diego Fire-Rescue, Fire Communications Center): undetermined

- **Dataset:** Fire and Emergency Medical Services calls, https://data.sandiego.gov/datasets/fire-ems-incidents/. Static yearly CSVs, 2016 to 2026 (`https://seshat.datasd.org/fire_ems_incidents/fd_incidents_YYYY_datasd.csv`), updated daily. Licence ODC-PDDL.
- **Fields (data dictionary):** `agency_type`, `call_category`, `address_city`, `jurisdiction`, `problem`, `date_response` (the sample value `2026-01-01 00:01:57` is to the second with no offset, presumably local America/Los_Angeles), `address_zip`, `day_response`, `month_response`, `year_response`.
- **Why undetermined:** The page says `problem` is "a generalized problem description to protect patient information". The detailed problems exist only as monthly totals in a separate "Fire Incident Problem Counts" dataset, which is monthly and unusable for onset. The dictionary lists no possible values. Whether a generalised elevator category exists can only be learned by reading CSV rows, which this metadata-only pass does not allow. **Next step:** with separate permission, read the distinct `problem` and `call_category` values from one file without counting.
- **County FIPS:** 06073. Volume: about 20 to 25 MB of CSV a year (row count not read). Reports into NFIRS: unknown.

## 16. Named cities with no qualifying open dataset found

Searches used: the Socrata catalog, ArcGIS Online, each city's ArcGIS Hub search API with the terms fire, EMS, 911, incidents and calls for service, and the CKAN APIs.

- **Washington, DC** (opendata.dc.gov): only Fire Stations; no FEMS CAD or incident data.
- **Denver, CO** (Denver open data hub): only an EMS/ambulance agencies list.
- **Tucson, AZ** (gisdata.tucsonaz.gov): only Fire Emergency Service Zones.
- **Miami-Dade, FL** (gis-mdc.opendata.arcgis.com): no fire/EMS incident layer found.
- **Tampa, FL** (city-tampa.opendata.arcgis.com): only Fire Response Division boundaries.
- **Portland, OR** (gis-pdx.opendata.arcgis.com): no fire/EMS incident layer found.
- **Houston, TX** (cohgis-mycity.opendata.arcgis.com; no Socrata): no historical HFD incident dataset found.
- **Salt Lake City, UT** (opendata.slc.gov returned non-JSON; Socrata catalog search "salt lake fire" returned nothing): none found.
- **Chicago, Honolulu, New Orleans, Dallas:** see section 10.
- **Los Angeles (LAFD):** see section 10 (no call-nature field).

## 17. Other sources noted during the search (not in the requested list)

- **NERIS Public Incident Basics (national; USFA's NFIRS successor):** https://lPbcyJOcoLyZmvo6.svcs5.arcgis.com/lPbcyJOcoLyZmvo6/arcgis/rest/services/NERIS%20Public%20Incident%20Basics/FeatureServer/0 (owner `neris.analytics`).
  - Coverage: `call_create` 2025-05-02 to 2026-09-22, 19,696,858 incidents.
  - Fields: `type_1`/`type_1_primary`/`type_2`/`type_3` (NERIS incident types), `call_create` (date-time; the layer declares UTC), `duration`, `incident_state`, `incident_county` (text), `department_name`, `neris_id_dept`.
  - The distinct-type query timed out, so the elevator label is unverified. The Detroit and Philadelphia NERIS exports use `Rescue - Structure - Elevator / Escalator Rescue`.
  - This is the federal pipeline that replaces NFIRS, so it is not a city CAD source. It is separate from the NFIRS PDR Lite layers used in the failed test, but it covers only about 1.4 years and department uptake is still growing, which breaks denominators. A possible but secondary national replication source.
- **NFIRS-coded local exports (cross-check only):**
  - Berkeley, CA "BFD Incidents - Public" (`nfirstype`, `calldate`, `dispatchdate`, `arrivaltime`)
  - Louisville Metro, KY "Fire_Incident_test1" (`inci_type`, `alarm_time`)
  - Connecticut statewide "Connecticut Fire Department Incidents (2012-2022)" (`qem9-rt8k`, data.ct.gov)
  - "Oregon Fire Incident Reporting" (`bfdg-4ri9`, data.oregon.gov)
  - Bloomington, IN "NFIRS Fire Incident Responses" (`jr6a-uyr5`)
  - Not examined further.
- **NYC EMS Incident Dispatch Data (`76xm-jjuj`):** EMS call-type codes include an initial type `STUCK` (seen with final types ARREST, ASTHMB, DIFFBR, PEDSTR, SICK, STNDBY). Its meaning is undocumented in the metadata and it is not elevator-specific. At most an adjunct to the FDNY fire CAD (3a).
- **Canadian CAD feeds (out of scope for a US study):** Calgary "Fire Emergency Response Calls" (`bdez-pds9`), Edmonton "Fire Response_Current and Historical" (`7hsn-idqi`), Winnipeg "WFPS Call Logs" (`yg42-q284`).
- **Live-only feeds:** Montgomery County, PA "Active CAD Incidents" (gis.montcopa.org) has current incidents only and no history.

---

## Summary

### Usable fresh CAD sources (not NFIRS extracts)

| City / agency | County FIPS | Coverage with elevator label | Elevator label(s) | Time zone of timestamps |
|---|---|---|---|---|
| San Francisco FD (`nuek-vuh3`) | 06075 | 2000-04 to 2026-09 | `Elevator / Escalator Rescue` | Local, America/Los_Angeles (floating) |
| Seattle FD (`kzjm-xkqj`) | 53033 | 2003-11 to 2026-09 | `Rescue Elevator` | Local, America/Los_Angeles (verified against current time) |
| FDNY Starfire CAD (`8m42-w767`) | 36005, 36047, 36061, 36081, 36085 | 2019-08-16 to 2026-06 | `Elevator Emergency - Occupied` / `- Unoccupied` / `- Undefined` | Local, America/New_York (floating) |
| Cincinnati FD CAD (`vnsz-a3wp`) | 39061 | 2015-01 to 2026-09 (3 code eras) | `STUCK` (to 2023-09); `STUCK 56A1/56B1`, `TRAP 56D1` (2022-08 to 2023-09); `STUCK - 56A1/56A2/56B1`, `TRAP - 56D2` (from 2023-09) | Local, America/New_York (floating) |
| Montgomery County MD FRS (`v68m-9rt9`) | 24031 | 2021-09-30 to 2026-09 (rolling 5 years) | `ELEVATOR MALFUNCTION` (+ `-FIRE ROUTINE RESPONSE`, `W/ SICK PERSON`, `ALS1 -` variants), `ELEVATOR ALARM` (+ routine), `ESCALATOR ENTRAPMENT` | Local, America/New_York (separate date and time fields) |
| Ramsey County MN ECC (`khr9-xwfu`) | 27123 | 2017-01 to 2026-08 | `ELV - Elevator Rescue` | Local, America/Chicago (floating) |
| Everett WA FD / Sno911 (`w35j-83t3`) | 53061 | 2015-10 to 2026-08 | `ELEV` / `ELEVATOR RESPONSE` | Local, America/Los_Angeles (floating) |

The companion NFIRS/RMS exports for SF (`wr8u-xric`) and NYC (`tm6d-hbzd`) show that at least SFFD and FDNY feed NFIRS. Their CAD records are separate dispatch systems, but the same underlying incidents may already sit in the NFIRS PDR Lite layers. The preregistration should state whether these cities are treated as fresh populations or as out-of-sample within the NFIRS population.

### Not fresh (NFIRS or NERIS-coded exports; cross-check only)

NYC NYFIRS (`tm6d-hbzd`), Baton Rouge (`dakq-4sda`), Minneapolis, Detroit, Virginia Beach, Philadelphia stat360, Boston (also coarsened), the national NERIS layer, and the Berkeley, Louisville, Connecticut, Oregon and Bloomington exports.

### Unusable

- **Austin/Travis:** no elevator type; real-time feed from 2025-07 only.
- **Norfolk, Mesa:** aggregates only.
- **Howard County MD:** no elevator type; stale since 2018.
- **Cambridge MA:** curated 30-type subset.
- **Gainesville FL:** no elevator type; stale since 2023.
- **LAFD:** no call-nature field.
- **Boston:** NFIRS, and rescue types coarsened.
- **Allegheny/Pittsburgh:** time aggregated to quarter; city file is fire-only.
- **Baltimore:** police CAD with ad hoc free text.
- **No dataset found:** DC, Denver, Tucson, Miami-Dade, Tampa, Portland OR, Houston, Salt Lake City, Chicago, Honolulu, New Orleans, Dallas.
- **Undetermined:** San Diego (generalised `problem` field; needs a row-level distinct-value read).

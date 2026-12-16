# OLERS evidence supplement (local working copy)

What stands behind the confirmatory numbers of the OLERS manuscript, Test 2: the frozen preregistration, locked decision
contract, code, window and input tables, stored results, a standalone replay of the C1 (2019 NFIRS rescues) and C2 (city
dispatch calls) endpoint calculations, and the post hoc revision analyses with their provenance files. It is a local copy
for review: not a public release, no archive identifier, and nothing here is an independent replication.

## Run the replay (seconds, offline)

    python3 -I replay/olers_replay.py [--json replay-report.json]

Needs Python 3.9 or newer and NumPy only (run-tested with Python 3.12 and 3.14 and NumPy 2.5; syntax-checked on 3.9). It reads
no pickle and uses no network. Exit status 0 means every check passed. NumPy does not guarantee identical random streams
across major versions, so under a very different NumPy the resampled intervals could differ; the replay would then report a
mismatch.

Hash checks without Python, from the archive root: `shasum -a 256 -c SHA256SUMS` checks every other file in the archive, and
`shasum -a 256 -c experiments/derived/confirm-v2/freeze-manifest-v2.txt` re-hashes the shipped frozen files in place (the
entries that are not shipped are reported as unreadable). The replay does both.

Second analysis: `python3 -I -B paper-icccit/revision/inference-check/run.py` re-runs the post hoc calibration audit from the saved simulation arrays and summaries shipped at the study-relative paths listed in its inputs.json. It needs NumPy and SciPy, rewrites its own output files in place (run it on a copy) and prints its own verification line.

## What is and is not reproduced here

| Item | Level |
|:--|:--|
| C1 surge ratio SR, absolute excess A, percentile and BCa intervals, SR P value, rules R1' and R2', secondary measures 1-8, item-9 sensitivities | Recomputed from shipped tables and compared number by number with C1/results.json |
| C2 A_CAD, SR_CAD, whole-county and per-agency estimates, intervals, rule R3' | Recomputed and compared with C2/results.json |
| Post hoc per-event table, leave-one-event-out and leave-one-agency-out values | Recomputed and compared with experiments/derived/confirm-v2/post-unseal |
| Frozen code, preregistration, contract, window tables, raw dispatch snapshots, Census boundary, assigned NFIRS rows, model files | Shipped and hash-checked against the freeze manifest; not re-run |
| Test 1 three-day estimates, calibration simulations, forecasts, model benchmark, post hoc revision analyses | Stored outputs, scripts and provenance hashes only; their large inputs are not shipped, so they are not replayed (inference-check, when included, can be re-run: see above) |
| Raw outage, weather, warning and full NFIRS data; fitted-model training; the 2019 panels | Not included (see below) |

For each stored results file the replay prints how many numeric entries it recomputed and names those it does not: run
metadata, the calibration-based power figure, and for C2 the Montgomery sick-person counts and the NYC unoccupied-class
estimate (these need call labels or raw calls).

What the replay takes as given: the C1 expected counts (the fitted model files are shipped, but the replay does not load
them, and the 2019 county-hour feature and prediction panels needed to regenerate predictions are not shipped; the table in
replay/inputs agrees with the frozen four- and six-hour sums), the C1 observed counts (extracted by
replay/derive_c1_window_hours.py from the shipped table experiments/scratch/nfirs/rows_353.parquet; they agree with the
per-event table of post-unseal/checks.json), and the C2 observed counts (confirm-hourly.csv, the table the unseal step wrote;
its expected counts equal the frozen confirm-expected.csv). The raw dispatch snapshots, crosswalk and sealed intervals behind
those counts are shipped, but rebuilding them needs the frozen readers and GeoPandas and is not part of the replay.

## Not reproducible end to end from this archive

None of the following is needed by the replay; all of it is needed to go from public raw data to the stored results.

* Raw EAGLE-I county outage records 2014-2025 (annual CSV files of 0.08 to 1.2 GB each): needed for outage exposure, episodes, events, windows and comparison counties. Not in the freeze manifest and not shipped.
* Daily weather, the NWS watch and warning archive, ACS housing estimates and customer counts (MCC.csv): needed for the inputs of the frozen expectation model and of the window flags. Not in the freeze manifest and not shipped.
* Full NFIRS downloads and the daily all-incident count files: needed for the lag features of the expectation model and the eligibility rules. Not in the freeze manifest and not shipped.
* The 2019 county-hour exposure and prediction panels (about 75 MB): needed for the window-level expected counts and the shifted-window flags. Frozen manifest entries, hashes only; compact derived tables are shipped instead.
* The training panel and fitting run of the expectation model (2020-2023 non-outage county-hours): needed for regenerating predictions from the model file. Not in the manifest and not shipped; the fitted model file is shipped but the replay never loads it.
* Test 1 (2020-2021, 2025) window arrays, pooled parquet and npz files, forecast training tables: needed for recomputing the Test 1 three-day estimates, calibration simulations, forecasts and the post hoc revision analyses. Not in the v2 manifest and not shipped; stored outputs and provenance hashes only.
* The frozen dispatch readers run on the shipped raw dispatch rows (they need pandas, GeoPandas and the Census boundary file): needed for rebuilding the C2 observed counts instead of reading confirm-hourly.csv. Inputs are shipped; this rebuild is not part of the standalone replay and was not run for this package.

## The 66-entry freeze manifest

40 of 66 entries (4.7 MB) are shipped byte for byte and match the manifest. 26 are not (94.8 MB):

* `experiments/code/run_confirm_v2.sh` (2.3 KB): privacy: the file contains a local absolute path with an account name; a path-redacted reading copy is shipped instead. The manifest hash is kept.
* `experiments/raw/cad/cincinnati/elev_rows_20260930.csv.gz` (125.8 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/cincinnati/monthly_all_20260930.json.gz` (0.8 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/everett/elev_rows_20260930.csv.gz` (2.5 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/everett/monthly_all_20260930.json.gz` (0.8 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/montgomery/elev_rows_20260930.csv.gz` (118.5 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/montgomery/monthly_all_20260930.json.gz` (0.4 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/nyc/elev_rows_20260930.csv.gz` (2.9 MB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/nyc/monthly_all_20260930.json.gz` (7.4 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/ramsey/elev_rows_20260930.csv.gz` (34.6 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/ramsey/monthly_all_20260930.json.gz` (1.5 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/seattle/elev_rows_20260930.csv.gz` (331.6 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/seattle/monthly_all_20260930.json.gz` (1.6 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/sf/elev_rows_20260930.csv.gz` (297.7 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/cad/sf/monthly_all_20260930.json.gz` (1.9 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.cpg` (0.0 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.dbf` (237.5 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.prj` (0.2 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp` (640.1 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp.ea.iso.xml` (28.9 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp.iso.xml` (46.7 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shx` (5.2 KB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.
* `experiments/raw/nfirs/nfirs_353_2019.jsonl.gz` (3.3 MB): data minimisation: record-level 2019 NFIRS incidents with geocoded points. The replay needs only county-hour counts, which come from experiments/scratch/nfirs/rows_353.parquet (shipped).
* `experiments/scratch/confirm-v2/C1/panel_2019/exposure.parquet` (24.6 MB): Above the 20 MB per-file size cap. County-hour outage exposure and covariates for 2019. The replay does not need it: window flags are shipped frozen (windows-flags.csv) and the shifted-window 'no outage' flags are in replay/inputs.
* `experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet` (50.7 MB): Above the 20 MB per-file size cap. County-hour predictions of the frozen model for 2019 (5.6 million rows). The window-level expected counts the replay needs are shipped instead: windows-expected.csv (frozen) and the hourly table in replay/inputs (derived from this file).
* `experiments/scratch/nfirs/rows_353.parquet` (11.4 MB): raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it.

At build time the builder re-hashed all 66 entries in the full study tree and they matched (completeness-manifest.json,
author_side_checks). That needs the files that are not shipped, so it is an author-side check: from this archive a reader can
re-hash the shipped files and see in FROZEN-INVENTORY.md and completeness-manifest.json exactly which are missing.

## Timestamp proof, locks and logs

* `freeze-manifest-v2.txt.ots` is an OpenTimestamps proof file for the SHA-256 digest of the freeze manifest;
  `timestamp-record.json` is the author's own note on that stamp (calendar servers, Bitcoin block values read from a public
  explorer). The replay checks locally that the proof commits to the manifest digest and that its commitment path ends in the
  Merkle root written in the record. It fetches no block header; complete verification needs an OpenTimestamps client and
  Bitcoin data (`ots verify`).
* `C1/unseal.lock` and `C2/unseal.lock` are JSON files written by the study's own unseal code at the start and end of each
  block run, from the local clock. `experiments/logs/outcome-access.jsonl` is the study code's own append-only log of its
  data queries. Both are self-recorded: not independent access logs and not tamper-evident.
* A proof of this kind can bound when the manifest digest existed. It cannot show when outcome files were first read, and
  nothing here establishes an independently verified chronology. The Test 1 manifest, proof and locks are under
  experiments/derived/confirm.

## Dependencies and provenance

Replay: Python 3.9+ and NumPy. Re-running the shipped analysis scripts (not tested from this archive) needs the full study
tree and the environment recorded in their inputs.json files (Python 3.12.13, NumPy 2.5.2, pandas 3.0.5, pyarrow 21.0.0,
scikit-learn 1.9.0). Each post hoc analysis folder holds its plan, README, script, results and an inputs.json with the hashes
of its inputs, many of which are not shipped.

## Layout

    README.md, FROZEN-INVENTORY.md, completeness-manifest.json, SHA256SUMS
    replay/                  olers_replay.py, derive_c1_window_hours.py, inputs/ (compact derived tables and provenance)
    experiments/code/        study code
    experiments/derived/     stored results, freeze records, proof file, run locks
    experiments/raw, scratch/  frozen raw dispatch snapshots, Census boundary, assigned NFIRS rows
    experiments/logs/        self-recorded logs
    research/                preregistrations, locked contracts, plans, data notes
    paper-icccit/revision/   post hoc analyses (scripts, results, inputs.json); includes inference-check/ and, at their original study-relative paths, the saved inputs listed in its inputs.json
    documents/               manuscript source, build report and letters supplied at build time (text only)

## Third-party data

Dispatch snapshots come from seven city open-data portals, the boundary file from the U.S. Census Bureau, the incident rows
from the public NFIRS release; licence notes are in research/data-licences.json. They are shipped here for review only; check
each source's terms before any wider release.

## Privacy redactions

Local absolute paths and account or author names found in text files were replaced by placeholders (`<HOME>`, `<USER>`, `<EMAIL>`). 8 file(s) were changed this way; they are listed under `redacted` in completeness-manifest.json with the hash of the original. A frozen file that needed this is not shipped under its own name: a `.redacted` reading copy is shipped and the frozen entry is marked as not shipped byte for byte.

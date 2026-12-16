# Frozen-file inventory: all 66 entries of freeze-manifest-v2.txt

40 of 66 entries are in this archive byte for byte and match their manifest hash. 26 are not; their hashes stay in the timestamped manifest and the reason is given below. Machine-readable version: completeness-manifest.json.

| # | Path | Role | Bytes | In archive | Reason if not, or note |
|--:|:--|:--|--:|:--|:--|
| 1 | `experiments/code/common.py` | frozen code | 2,614 | yes, hash verified |  |
| 2 | `experiments/code/confirm.py` | frozen code | 209,597 | yes, hash verified |  |
| 3 | `experiments/code/confirm_v2.py` | frozen code | 37,064 | yes, hash verified |  |
| 4 | `experiments/code/ledger.py` | frozen code | 1,766 | yes, hash verified |  |
| 5 | `experiments/code/post_unseal_diag_common.py` | frozen code | 8,098 | yes, hash verified |  |
| 6 | `experiments/code/run_confirm_v2.sh` | frozen code | 2,278 | redacted copy only | privacy: the file contains a local absolute path with an account name; a path-redacted reading copy is shipped instead. The manifest hash is kept. |
| 7 | `experiments/code/strengthen.py` | frozen code | 123,950 | yes, hash verified |  |
| 8 | `experiments/code/v2_c2_analysis.py` | frozen code | 6,866 | yes, hash verified |  |
| 9 | `experiments/code/v2_c2_baseline.py` | frozen code | 9,550 | yes, hash verified |  |
| 10 | `experiments/code/v2_c2_calibrate.py` | frozen code | 11,952 | yes, hash verified |  |
| 11 | `experiments/code/v2_c2_calls.py` | frozen code | 8,207 | yes, hash verified |  |
| 12 | `experiments/code/v2_c2_common.py` | frozen code | 7,928 | yes, hash verified |  |
| 13 | `experiments/code/v2_cal_common.py` | frozen code | 4,148 | yes, hash verified |  |
| 14 | `experiments/code/v2_cal_sim.py` | frozen code | 19,009 | yes, hash verified |  |
| 15 | `experiments/code/v2_contract.py` | frozen code | 23,242 | yes, hash verified |  |
| 16 | `experiments/code/v2_measures.py` | frozen code | 15,114 | yes, hash verified |  |
| 17 | `experiments/derived/confirm-v2/C1/eligibility-E19.csv` | C1 input fixed before the outcome read | 36,433 | yes, hash verified |  |
| 18 | `experiments/derived/confirm-v2/C1/predictions-2019-index.json` | C1 input fixed before the outcome read | 6,041 | yes, hash verified |  |
| 19 | `experiments/derived/confirm-v2/C1/windows-expected.csv` | C1 input fixed before the outcome read | 56,699 | yes, hash verified |  |
| 20 | `experiments/derived/confirm-v2/C1/windows-flags.csv` | C1 input fixed before the outcome read | 66,197 | yes, hash verified |  |
| 21 | `experiments/derived/confirm-v2/C1/windows.csv` | C1 input fixed before the outcome read | 70,070 | yes, hash verified |  |
| 22 | `experiments/derived/confirm-v2/C2/c2-calibration.json` | C2 input fixed before the sealed calls were read | 14,163 | yes, hash verified |  |
| 23 | `experiments/derived/confirm-v2/C2/cad-sources.json` | C2 input fixed before the sealed calls were read | 17,649 | yes, hash verified |  |
| 24 | `experiments/derived/confirm-v2/C2/confirm-expected.csv` | C2 input fixed before the sealed calls were read | 1,922,279 | yes, hash verified |  |
| 25 | `experiments/derived/confirm-v2/C2/controls.csv` | C2 input fixed before the sealed calls were read | 246,349 | yes, hash verified |  |
| 26 | `experiments/derived/confirm-v2/C2/crosswalk.json` | C2 input fixed before the sealed calls were read | 10,207 | yes, hash verified |  |
| 27 | `experiments/derived/confirm-v2/C2/dose-shares.json` | C2 input fixed before the sealed calls were read | 8,918 | yes, hash verified |  |
| 28 | `experiments/derived/confirm-v2/C2/episodes_5k.csv` | C2 input fixed before the sealed calls were read | 18,121 | yes, hash verified |  |
| 29 | `experiments/derived/confirm-v2/C2/onsets-meta.json` | C2 input fixed before the sealed calls were read | 9,241 | yes, hash verified |  |
| 30 | `experiments/derived/confirm-v2/C2/onsets.csv` | C2 input fixed before the sealed calls were read | 52,131 | yes, hash verified |  |
| 31 | `experiments/derived/confirm-v2/C2/sealed-intervals.csv` | C2 input fixed before the sealed calls were read | 16,637 | yes, hash verified |  |
| 32 | `experiments/derived/confirm-v2/calibration/c1-calibration.json` | development-only calibration result | 585,583 | yes, hash verified |  |
| 33 | `experiments/derived/confirm-v2/calibration/d3-reproduction.json` | development-only calibration result | 5,254 | yes, hash verified |  |
| 34 | `experiments/derived/confirm-v2/calibration/dev-cutpoints.json` | development-only calibration result | 501 | yes, hash verified |  |
| 35 | `experiments/derived/confirm-v2/calibration/dev-secondaries.json` | development-only calibration result | 26,179 | yes, hash verified |  |
| 36 | `experiments/derived/confirm/instruments/instrument_G.npz` | frozen expectation model or instrument | 14,070 | yes, hash verified |  |
| 37 | `experiments/derived/confirm/instruments/instrument_L.pkl` | frozen expectation model or instrument | 889,917 | yes, hash verified | Python pickle of the frozen expectation model. Never loaded by the replay; do not unpickle a file that has not been checked against its manifest hash. |
| 38 | `experiments/derived/confirm/instruments/instrument_L_cmean.csv` | frozen expectation model or instrument | 10,891 | yes, hash verified |  |
| 39 | `experiments/raw/cad/cincinnati/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 125,809 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 40 | `experiments/raw/cad/cincinnati/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 842 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 41 | `experiments/raw/cad/everett/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 2,474 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 42 | `experiments/raw/cad/everett/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 824 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 43 | `experiments/raw/cad/montgomery/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 118,501 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 44 | `experiments/raw/cad/montgomery/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 428 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 45 | `experiments/raw/cad/nyc/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 2,929,696 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 46 | `experiments/raw/cad/nyc/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 7,432 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 47 | `experiments/raw/cad/ramsey/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 34,569 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 48 | `experiments/raw/cad/ramsey/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 1,506 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 49 | `experiments/raw/cad/seattle/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 331,645 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 50 | `experiments/raw/cad/seattle/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 1,581 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 51 | `experiments/raw/cad/sf/elev_rows_20260930.csv.gz` | raw dispatch snapshot (city open data) | 297,654 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 52 | `experiments/raw/cad/sf/monthly_all_20260930.json.gz` | raw dispatch snapshot (city open data) | 1,871 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 53 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.cpg` | Census place boundary file | 5 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 54 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.dbf` | Census place boundary file | 237,487 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 55 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.prj` | Census place boundary file | 165 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 56 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp` | Census place boundary file | 640,084 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 57 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp.ea.iso.xml` | Census place boundary file | 28,907 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 58 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shp.iso.xml` | Census place boundary file | 46,672 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 59 | `experiments/raw/census/cb_2023_53_place_500k/cb_2023_53_place_500k.shx` | Census place boundary file | 5,212 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 60 | `experiments/raw/nfirs/nfirs_353_2019.jsonl.gz` | raw 2019 NFIRS incident rows | 3,297,663 | no | data minimisation: record-level 2019 NFIRS incidents with geocoded points. The replay needs only county-hour counts, which come from experiments/scratch/nfirs/rows_353.parquet (shipped). |
| 61 | `experiments/scratch/confirm-v2/C1/panel_2019/exposure.parquet` | intermediate 2019 county-hour panel | 24,643,655 | no | Above the 20 MB per-file size cap. County-hour outage exposure and covariates for 2019. The replay does not need it: window flags are shipped frozen (windows-flags.csv) and the shifted-window 'no outage' flags are in replay/inputs. |
| 62 | `experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet` | intermediate 2019 county-hour panel | 50,658,600 | no | Above the 20 MB per-file size cap. County-hour predictions of the frozen model for 2019 (5.6 million rows). The window-level expected counts the replay needs are shipped instead: windows-expected.csv (frozen) and the hourly table in replay/inputs (derived from this file). |
| 63 | `experiments/scratch/nfirs/rows_353.parquet` | assigned NFIRS type-353 incident rows 2019-2024 | 11,374,720 | no | raw public data, not redistributed in the repository: download it from the cited public source (see README, Data sources). The replay does not read it. |
| 64 | `research/confirmatory-preregistration-v2.md` | preregistration text | 20,077 | yes, hash verified |  |
| 65 | `research/greatness-contract-v2-locked.json` | locked decision contract | 62,119 | yes, hash verified |  |
| 66 | `experiments/derived/confirm-v2/code-freeze.json` | freeze record (hashes of the other 65) | 8,156 | yes, hash verified |  |

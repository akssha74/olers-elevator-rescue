#!/bin/zsh
# CONFIRM-v2 block C2 prep steps, each a ledger record (run_id v2_c2_<step>). From experiments/, long steps detached:
#   tmux new-session -d -s v2c2-<step> "zsh code/run_v2_c2.sh <step>"
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 PYTHONUNBUFFERED=1
typeset -A PURPOSE CMD
PURPOSE=(snap_montgomery "task 1: Montgomery County MD (v68m-9rt9) elevator-label rows snapshot and monthly all-call totals (rolling 5-year window, first)"
         snap_others "task 1: Seattle, SF, NYC, Cincinnati, Ramsey, Everett elevator-label rows snapshots and monthly all-call totals"
         crosswalk "task 2: label crosswalk, dedupe and geography rules from overall label lists only (no counts)"
         warnings_dl "task 4: IEM VTEC warnings 2014-11..2018-11 for the C2 states (download)"
         warnings_build "task 4: county warnings table 2014-11..2018-11 for the C2 states (warnings_full.build method)"
         warnings_check "task 4: warnings extension checks (2018-12 overlap with the study table, zone mapping, monthly coverage)"
         doses "task 3 revision: attributed dose shares s, Census 2020 P1 (dispatch-area / county population)"
         nulls "task 3-4 revision: raw EAGLE-I 2014-2025 null customers_out records in the C2 counties (exposure only)"
         onsets "task 3: EAGLE-I outage onsets, used/fresh flags, filters (b)-(e), null-record rule, roles, dose D (exposure and all-call totals only)"
         controls "task 4: control onsets from same-family warnings, filters, null-record rule, seeded split (exposure and all-call totals only)"
         seal "task 5: sealed set S (C2-confirm outage and control windows) and its sha256"
         test_baseline "task 6: unit tests of the baseline builder on synthetic data"
         dev_hourly "task 6: per-onset O and E (level x shape; cell mean for comparison), hours -24..+72, C2-dev outage and C2-dev-control onsets only"
         confirm_expected "task 6: E only (level x shape, non-sealed hours), hours -24..+72, C2-confirm onsets and controls; no observed count"
         summary "task 7: prep summary (expected calls from non-sealed baseline hours only)"
         cal_dev "calibration: development A_CAD, SR_CAD and baseline bias (C2-dev onsets and controls only)"
         cal_positions "calibration: admissible week-shifted positions of C2-confirm units (non-sealed hours only)"
         cal_null "calibration: no-effect null of R3' (1,000 shifted replicates, 2,000 stratified resamples each)"
         cal_power "calibration: power of R3' with injected surges x = 0.47, 0.94, 1.43 (and 2.86, 4.7, 9.4)"
         cal_write "calibration: c2-calibration.json (interval type, decisive/supportive status)")
CMD=(snap_montgomery "code/v2_c2_snapshot.py montgomery"
     snap_others "code/v2_c2_snapshot.py seattle sf nyc cincinnati ramsey everett"
     crosswalk "code/v2_c2_crosswalk.py"
     warnings_dl "code/v2_c2_warnings.py download"
     warnings_build "code/v2_c2_warnings.py build"
     warnings_check "code/v2_c2_warnings.py check"
     doses "code/v2_c2_doses.py"
     nulls "code/v2_c2_nulls.py"
     onsets "code/v2_c2_onsets.py onsets"
     controls "code/v2_c2_onsets.py controls"
     seal "code/v2_c2_seal.py"
     test_baseline "code/v2_c2_test_baseline.py"
     dev_hourly "code/v2_c2_baseline.py dev"
     confirm_expected "code/v2_c2_baseline.py confirm_expected"
     summary "code/v2_c2_summary.py"
     cal_dev "code/v2_c2_calibrate.py dev"
     cal_positions "code/v2_c2_calibrate.py positions"
     cal_null "code/v2_c2_calibrate.py null"
     cal_power "code/v2_c2_calibrate.py power"
     cal_write "code/v2_c2_calibrate.py write")
for s in "$@"; do
  echo "$(date -u +%FT%TZ) $s start" >> logs/v2_c2_chain.status
  $PY code/ledger.py v2_c2_$s logs/v2_c2_$s.log "CONFIRM-v2 C2 prep: ${PURPOSE[$s]}" -- $PY -u ${=CMD[$s]}
  rc=$?
  echo "$(date -u +%FT%TZ) $s exit $rc" >> logs/v2_c2_chain.status
  if [[ $rc -ne 0 ]]; then exit $rc; fi
done

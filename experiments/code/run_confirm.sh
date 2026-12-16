#!/bin/zsh
# Confirmation runner steps (confirm.py), each a ledger record. Detached, from experiments/:
#   tmux new-session -d -s c28cf "zsh code/run_confirm.sh prep_elig prep_events ..."
# Sealed steps are separate on purpose and take the block explicitly (B1 and B2 in either order, then pooled):
#   zsh code/run_confirm.sh unseal_B1;  zsh code/run_confirm.sh unseal_B2;  zsh code/run_confirm.sh pooled
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 PYTHONUNBUFFERED=1
typeset -A PURPOSE
PURPOSE=(prep_a2 "Amendment A2: interval-config.json from the block-matched calibration arms (A2.1) and the frozen offset-shift table (A2.2), from a1_8-calibration.json (development only)"
         manifest "freeze manifest (sha256 and path of the frozen files) for external time-stamping; no unseal"
         prep_a12 "A1.2: 2024 L/G/T predictions rebuilt through the B2 code path with the saved L, compared with predictions.parquet"
         prep_completeness "A1.1 completeness reference (development years 2023-2024): daily incident counts excluding 321/353 for B2 window counties and national 2024"
         prep_comparators "A1.7: naive staging comparator thresholds set on development, frozen before any unseal"
         prep_layer_2025 "item 10: 2025 NFIRS layer existence, URL and field schema from metadata only (no records, counts or statistics)"
         prep_log_corrections "item 11: correction records for two mislabelled rehearsal entries in outcome-access.jsonl (appended)"
         a18 "A1.8 interval calibration on the development block (placebo-onset null and injected-excess arms; EXPLORATORY/dev); sets the per-block interval before unsealing"
         prep_refit_l "A1 item 1: refit L on its original training rows (2020-2023 non-outage hours, disclosed; not a B1 unseal), verify against predictions.parquet on every row, save model and G coefficients"
         prep_elig "exposure-only prep: 2025 eligibility from 2024 aggregates (missing 2024 all-incident pulls); B1 eligibility check"
         prep_events "exposure-only prep: B1 events (2019-2024 build) and B2 events (EAGLE-I 2024-2025 rebuild)"
         prep_weather "exposure-only prep: Open-Meteo 2025 daily covariates for the B2 counties"
         prep_g "prep: frozen G coefficients recovered from the frozen G predictions (no outcome)"
         prep_lcheck "prep: L refit determinism across thread counts on development rows only"
         prep_b2 "exposure-only prep: B2 exposure panel and frozen-G predictions"
         prep_windows "exposure-only prep: B1 and B2 item-3 windows, DQ rule, item-6 pull intervals"
         prep_shadow "prep: B2 panel builders checked against the development panel (2024 hours)"
         prep_warnings "exposure-only prep: no-active-warning classification of B1 and B2 events"
         dryrun "DRY RUN: confirmation runner on the 2022-2024 development block (safeguard 1)"
         rehearsal "REHEARSAL: sealed code paths on synthetic outcomes"
         freeze "CODE FREEZE (safeguard 2)"
         unseal_B1 "SEALED: B1 (2020-2021) unseal, pulls and estimates"
         unseal_B2 "SEALED: B2 (2025) unseal, pulls (incl. A1.1 completeness counts), panel with the saved L, estimates without and with the completeness rule, staging-rule and comparator scoring"
         pooled "pooled B1 + B2 estimands and decision rules")
for s in "$@"; do
  case $s in
    unseal_B1) args=(run --unseal B1) ;;
    unseal_B2) args=(run --unseal B2) ;;
    *) args=($s) ;;
  esac
  echo "$(date -u +%FT%TZ) $s start" >> logs/confirm_chain.status
  $PY code/ledger.py confirm_$s logs/confirm_$s.log "CONFIRM: ${PURPOSE[$s]}" -- $PY -u code/confirm.py $args
  rc=$?
  echo "$(date -u +%FT%TZ) $s exit $rc" >> logs/confirm_chain.status
  if [[ $rc -ne 0 ]]; then exit $rc; fi
done

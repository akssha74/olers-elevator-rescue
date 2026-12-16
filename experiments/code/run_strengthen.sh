#!/bin/zsh
# EXPLORATORY strengthening items 3-8 compute steps, each a ledger record. Detached, from experiments/:
#   tmux new-session -d -s c28s "zsh code/run_strengthen.sh did dense ..."
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 PYTHONUNBUFFERED=1
typeset -A PURPOSE
PURPOSE=(did "item 3 event-study DiD total excess (T, G, L), pre-trend, leverage-robust variants, strata, sensitivities"
         dense "item 4 dense-metro estimand, relaxed outage definition, share20 tiers"
         ruh "item 5 rescue-unit-hours and frozen staging rule"
         med "item 6 medical co-outcome 321/311 DiD and reporting drift"
         robust "item 7 robustness"
         power "item 8 power projections (exposure only for 2020-2021 and 2025)"
         summary "strengthen-summary.md")
for s in "$@"; do
  echo "$(date -u +%FT%TZ) $s start" >> logs/strengthen_chain.status
  $PY code/ledger.py strengthen_$s logs/strengthen_$s.log "EXPLORATORY: ${PURPOSE[$s]}" -- $PY -u code/strengthen.py $s
  echo "$(date -u +%FT%TZ) $s exit $?" >> logs/strengthen_chain.status
done

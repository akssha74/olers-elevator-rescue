#!/bin/zsh
# EXPLORATORY strengthening items 5-6: NFIRS pulls (2019, 2022-2024 layers only), each step a ledger record. Detached:
#   tmux new-session -d -s c28pull "zsh code/run_strengthen_pulls.sh"   (from experiments/)
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export PYTHONUNBUFFERED=1
step() {
  local id=$1 purpose=$2; shift 2
  $PY code/ledger.py strengthen_pull_$id logs/strengthen_pull_$id.log "EXPLORATORY: $purpose" -- $PY -u code/strengthen_pull.py "$@"
}
echo "$(date -u +%FT%TZ) start" > logs/strengthen_pulls.status
step t353 "item 5: NFIRS 353 time/apparatus fields 2022-2024 (rows, no geometry)" t353
echo "$(date -u +%FT%TZ) t353 $?" >> logs/strengthen_pulls.status
step med "item 6: 311/321 county x local-hour aggregated counts over item-6 intervals (2022-2024)" med
echo "$(date -u +%FT%TZ) med $?" >> logs/strengthen_pulls.status
step drift "item 6: 311/321 and all-incident annual aggregates, 2019 and 2022-2024" drift
echo "$(date -u +%FT%TZ) drift $?" >> logs/strengthen_pulls.status
echo "$(date -u +%FT%TZ) done" >> logs/strengthen_pulls.status

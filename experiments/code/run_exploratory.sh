#!/bin/zsh
# EXPLORATORY X1-X7 chain (research/exploratory-plan.md); each step is a ledger record. Run detached:
#   tmux new-session -d -s c28x "zsh code/run_exploratory.sh"   (from experiments/)
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 PYTHONUNBUFFERED=1
step() {
  local id=$1 purpose=$2; shift 2
  $PY code/ledger.py exploratory_$id logs/exploratory_$id.log "EXPLORATORY: $purpose" -- $PY -u code/exploratory.py "$@"
}
echo "$(date -u +%FT%TZ) start" > logs/exploratory_chain.status
step build25 "X7 input: EAGLE-I 2025 county x UTC-hour means (exposure only, build_eaglei.build)" build25 &
B=$!
step rows "pilot analysis rows (2022-2024 pilot windows) with onset decompositions and u_c" rows && {
  step x1 "X1 magnitude per newly-out customer and total pilot excess" x1
  step x2 "X2 elevator exposure u_c: onset3 vs onset3 x u_c, leave-events-out deviance" x2
  step x3 "X3 excess per 100k newly-out customers by u_c tertile and top decile" x3
  step x4 "X4 per-event first-24h excess, top-5 share, leave-one-event-out beta_on" x4
  step x5 "X5 excess by local onset-hour band" x5
  step x6 "X6 distributed-lag profile, onset lags 0-5 h" x6
}
wait $B
step x7 "X7 exposure-only enumeration of 2020-2021 and 2025 events; projected widths and power" x7
step summary "exploratory-summary.md from X1-X7 JSONs" summary
echo "$(date -u +%FT%TZ) done" >> logs/exploratory_chain.status

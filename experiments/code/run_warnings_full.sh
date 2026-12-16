#!/bin/zsh
# Strengthening plan v2 item 1: warnings build -> coverage -> S3 rerun; each step is a ledger record. Run detached:
#   tmux new-session -d -s c28wb "zsh code/run_warnings_full.sh"   (from experiments/)
cd ${0:A:h}/..
PY=<HOME>/Projects/paper-activities/.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 MKL_NUM_THREADS=4 VECLIB_MAXIMUM_THREADS=4 PYTHONUNBUFFERED=1
step() {
  local id=$1 purpose=$2; shift 2
  $PY code/ledger.py strengthen_warnings_$id logs/strengthen_warnings_$id.log "STRENGTHEN v2 item 1: $purpose" -- $PY -u code/warnings_full.py "$@"
}
echo "$(date -u +%FT%TZ) start" > logs/strengthen_warnings_chain.status
step build "significance-W county/zone rows -> county FIPS (bp in effect, union, overlays; FW by fire-zone overlay)" build &&
step coverage "coverage by year/month, Zenodo overlap agreement, known-event checks" coverage &&
step s3 "S3 non-weather list for 2022-2024 pilot events (prereg definition) and S3 E1 (G primary; T, L reported)" s3
echo "$(date -u +%FT%TZ) done $?" >> logs/strengthen_warnings_chain.status

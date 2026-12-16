#!/bin/zsh
# EXPLORATORY, post-unseal; cannot change the verdict. D4 runner: both A1.8 arms in parallel, then the D4 section.
cd ${0:A:h}/..
PY=../../../.venv/bin/python
ST=logs/post_unseal_diag_d4.status
REPS=${1:-1000}
echo "$(date -u +%FT%TZ) start reps=$REPS" > $ST
rm -f scratch/post-unseal/d4/*.json scratch/post-unseal/d4/*.npy
$PY code/post_unseal_diag_d4.py run main $REPS > logs/post_unseal_diag_d4_main.log 2>&1 &
P1=$!
$PY code/post_unseal_diag_d4.py run validation_hours $REPS > logs/post_unseal_diag_d4_validation_hours.log 2>&1
R2=$?
wait $P1
R1=$?
echo "$(date -u +%FT%TZ) main exit $R1; validation_hours exit $R2" >> $ST
$PY code/post_unseal_diag_d4.py write >> logs/post_unseal_diag_d4_main.log 2>&1
echo "$(date -u +%FT%TZ) write exit $?" >> $ST

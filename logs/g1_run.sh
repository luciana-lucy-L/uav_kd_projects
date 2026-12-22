#!/bin/bash
cd /home/l/uav_kd_project
S=configs/eval/g1_corridor_spec.txt
bash scripts/run_eval_batch.sh g1_straight $S straight 3
bash scripts/run_eval_batch.sh g1_teacher  $S teacher 5
bash scripts/run_eval_batch.sh g1_v99s0    $S runs/ds1_lc_full_9k/v99_s0 3
bash scripts/run_eval_batch.sh g1_v99s1    $S runs/ds1_lc_full_9k/v99_s1 3
echo "===== G1 ALL DONE $(date) ====="

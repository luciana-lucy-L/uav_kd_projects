#!/bin/bash
# E-a′ 同场地闭环（41_diagnostics §6.4，2026-12-07 冻结）；不得与训练并行
cd /home/l/uav_kd_project
S=configs/eval/ea_seen_site_spec.txt
bash scripts/run_eval_batch.sh ea_straight $S straight 3
bash scripts/run_eval_batch.sh ea_teacher  $S teacher 3
bash scripts/run_eval_batch.sh ea_v99s0    $S runs/ds1_lc_full_9k/v99_s0 3
bash scripts/run_eval_batch.sh ea_v99s1    $S runs/ds1_lc_full_9k/v99_s1 3
echo "===== EA ALL DONE $(date) ====="

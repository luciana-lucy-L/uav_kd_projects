#!/bin/bash
# E-a′ 动态部分（41_diagnostics §6.4，只报告不判定）：新行人路径 world；不得与训练并行
cd /home/l/uav_kd_project
export EVAL_RECORD_PERSONS=1
S=configs/eval/ea_seen_site_dyn_spec.txt
bash scripts/run_eval_batch.sh ea_dyn_straight $S straight 3
bash scripts/run_eval_batch.sh ea_dyn_teacher  $S teacher 3
bash scripts/run_eval_batch.sh ea_dyn_v99s0    $S runs/ds1_lc_full_9k/v99_s0 3
bash scripts/run_eval_batch.sh ea_dyn_v99s1    $S runs/ds1_lc_full_9k/v99_s1 3
echo "===== EA DYN ALL DONE $(date) ====="

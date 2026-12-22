#!/bin/bash
# R5-T0 P0（2026-12-20）：关键段探针有效性。教师每段 2 次，基线 c3 TrajKD s0 每段 5 次。判据见 30_plan R5-T0。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda deactivate 2>/dev/null
S=configs/eval/r5_probe_spec.txt
bash scripts/run_eval_batch.sh r5p0_teacher $S teacher 2
bash scripts/run_eval_batch.sh r5p0_traj_s0 $S runs/c3_ds1c/traj_s0 5
echo "===== R5P0 ALL DONE $(date) ====="

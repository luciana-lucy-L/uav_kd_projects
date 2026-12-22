#!/bin/bash
# R5-T0 P0b（2026-12-20，R5-D8）：改版探针有效性（ea_l34、c1_l12；ea2_leg1 已在 P0 有效）。教师 2 次、基线 c3 TrajKD s0 5 次。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda deactivate 2>/dev/null
grep -v ea2_leg1 configs/eval/r5_probe2_spec.txt > /tmp/claude-1000/s/728971387136/scratchpad/p0b_spec.txt
bash scripts/run_eval_batch.sh r5p0b_teacher /tmp/claude-1000/s/728971387136/scratchpad/p0b_spec.txt teacher 2
bash scripts/run_eval_batch.sh r5p0b_traj_s0 /tmp/claude-1000/s/728971387136/scratchpad/p0b_spec.txt runs/c3_ds1c/traj_s0 5
echo "===== R5P0B ALL DONE $(date) ====="

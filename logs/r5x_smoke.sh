#!/bin/bash
cd /home/l/uav_kd_project
B=scripts/run_eval_batch.sh
for v in r5_arms/ctrl_A_s0 r5_arms/bc_A_s0 r5_arms/joint_A_s0 r5_abl/backonly_s0 r5_abl/turnonly_s0; do
  bash $B smoke_r5x_$(basename $v) configs/eval/r5_probe_ea2_spec.txt runs/$v 1
done
echo "===== SMOKE DONE $(date) ====="

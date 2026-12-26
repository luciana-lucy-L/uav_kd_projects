#!/bin/bash
# R6 计划一（2026-12-25，用户：按默认执行、代为决策、结束写报告；计划页 https://claude.ai/artifact/UE1imFEoDVgX7B1srGYVXH）
#  A：只后退 vs 完整恢复 A，c3_ds1c TrajKD s0–s4，E-a′ 整趟 + C2，各 5 次，同一模型交错
#  B：R2 官方四臂 s0–s3 × 关 / 开恢复 A，C2，各 5 次
cd /home/l/uav_kd_project
B=scripts/run_eval_batch.sh
EA=configs/eval/ea_seen_site_spec.txt
C2=configs/eval/c2_corridor_short_spec.txt
for s in 0 1 2 3 4; do
  bash $B r6a_ea_back_s$s $EA runs/r5_abl/backonly_s$s 5
  bash $B r6a_ea_full_s$s $EA runs/r5_rec/base_rand_s$s 5
  bash $B r6a_c2_back_s$s $C2 runs/r5_abl/backonly_s$s 5
  bash $B r6a_c2_full_s$s $C2 runs/r5_rec/base_rand_s$s 5
  echo "===== R6A seed $s DONE $(date) ====="
done
echo "===== R6A DONE $(date) ====="
for s in 0 1 2 3; do
  for a in bc ctrl joint; do
    bash $B r6b_${a}_none_s$s $C2 runs/r2_arms_9k/${a}_s$s 5
    bash $B r6b_${a}_A_s$s    $C2 runs/r5_arms/${a}_A_s$s 5
  done
  bash $B r6b_traj_none_s$s $C2 runs/ds1_lc_full_9k/v99_s$s 5
  bash $B r6b_traj_A_s$s    $C2 runs/r5_arms/traj_A_s$s 5
  echo "===== R6B seed $s DONE $(date) ====="
done
echo "===== R6 P1 ALL DONE $(date) ====="

#!/bin/bash
# R5-D24/25/26（2026-12-22，无人值守，用户：按下一步继续、代为决策、结束写报告）
#  第 1 项：全臂加恢复 A（随机侧）——R2 官方四臂（ds1 9k 模型）BC / CtrlKD / JointKD(ctrl 头) / TrajKD(v99)，s0–s3，E-a′ 整趟，开 / 关各 5 次
#  第 2 项：C2 未见任务——c3_ds1c TrajKD s0–s4，无恢复 vs A，各 5 次
#  第 3 项：消融——ea2 第 1 段探针，c3_ds1c TrajKD s0–s4，只后退 / 只转向（随机侧），各 8 次
cd /home/l/uav_kd_project
B=scripts/run_eval_batch.sh
EA=configs/eval/ea_seen_site_spec.txt
for s in 0 1 2 3; do
  for a in bc ctrl joint; do
    bash $B r5arm_${a}_none_s$s $EA runs/r2_arms_9k/${a}_s$s 5
    bash $B r5arm_${a}_A_s$s    $EA runs/r5_arms/${a}_A_s$s 5
  done
  bash $B r5arm_traj_none_s$s $EA runs/ds1_lc_full_9k/v99_s$s 5
  bash $B r5arm_traj_A_s$s    $EA runs/r5_arms/traj_A_s$s 5
  echo "===== STEP1 seed $s DONE $(date) ====="
done
echo "===== STEP1 DONE $(date) ====="
C2=configs/eval/c2_corridor_short_spec.txt
for s in 0 1 2 3 4; do
  bash $B r5c2_base_none_s$s $C2 runs/c3_ds1c/traj_s$s 5
  bash $B r5c2_base_A_s$s    $C2 runs/r5_rec/base_rand_s$s 5
done
echo "===== STEP2 DONE $(date) ====="
for s in 0 1 2 3 4; do
  bash $B r5abl_backonly_s$s configs/eval/r5_probe_ea2_spec.txt runs/r5_abl/backonly_s$s 8
  bash $B r5abl_turnonly_s$s configs/eval/r5_probe_ea2_spec.txt runs/r5_abl/turnonly_s$s 8
done
echo "===== R5X ALL DONE $(date) ====="

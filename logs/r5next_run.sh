#!/bin/bash
# R5-D20/D21（2026-12-21 夜，无人值守）：
#  第 1 项：正确侧为右的关键段（C1 前两段、只计第 2 段；教师在该处从右侧绕过）——深度模型 + 随机侧 / + 深度头选侧，各 5 模型 × 8 次
#  第 2 项：整趟有害性检查——E-a′（ea_fp2_static）与 ea2（ea2_fp2_static）整趟，4 组 × 5 种子 × 5 次
cd /home/l/uav_kd_project
B=scripts/run_eval_batch.sh
for s in 0 1 2 3 4; do
  for v in dep_rand dep_depth; do bash $B r5c1_${v}_s$s configs/eval/r5_probe_c1_spec.txt runs/r5_rec/${v}_s$s 8; done
done
for v in dep_rand dep_depth; do
  /home/l/miniconda3/envs/dbc241/bin/python kd_uav/eval/r5_probe_score.py r5c1_${v}_s0 r5c1_${v}_s1 r5c1_${v}_s2 r5c1_${v}_s3 r5c1_${v}_s4
done
echo "===== STEP1 DONE $(date) ====="
for task in ea ea2; do
  spec=configs/eval/ea_seen_site_spec.txt; [ $task = ea2 ] && spec=configs/eval/ea2_seen_site_spec.txt
  for s in 0 1 2 3 4; do
    bash $B r5full_${task}_base_none_s$s $spec runs/c3_ds1c/traj_s$s 5
    bash $B r5full_${task}_base_A_s$s    $spec runs/r5_rec/base_rand_s$s 5
    bash $B r5full_${task}_dep_none_s$s  $spec runs/r5_depth/traj_dep050_s$s 5
    bash $B r5full_${task}_dep_B_s$s     $spec runs/r5_rec/dep_depth_s$s 5
  done
  echo "===== STEP2 $task DONE $(date) ====="
done
echo "===== R5NEXT ALL DONE $(date) ====="

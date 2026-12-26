#!/bin/bash
# R6 计划二 M1（R6-D11，2026-12-26）：几何安全损失 λ_s = 1、d_safe = 0.45 m，ds1c，TrajKD s0–s4（其余同 c3_ds1c）
# 等 M2 筛查飞完（评测时不并行训练）→ 训练 → 同一筛查（探针 spec 已剔除教师 0/2 的 c2 段），每模型每段 8 次，恢复关闭
cd /home/l/uav_kd_project
until grep -q "R6 M2 SCREEN DONE" logs/r6m2_run.log; do sleep 120; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
for s in 0 1 2 3 4; do
  python kd_uav/train/train_ds1_arms.py --arm traj --seed $s --processed data/processed/ds1c --exp r6_m1 --safe-aux 1.0 || exit 1
  tail -1 runs/r6_m1/traj_safe100_s$s/train_log.csv | grep -q nan && { echo "NaN in s$s"; exit 1; }
done
echo "===== M1 TRAIN DONE $(date) ====="
conda deactivate
P=configs/eval/r6_probe_spec.txt
for s in 0 1 2 3 4; do
  bash scripts/run_eval_batch.sh r6s_m1_s$s $P runs/r6_m1/traj_safe100_s$s 8
  echo "===== R6S-M1 seed $s DONE $(date) ====="
done
echo "===== R6 M1 SCREEN DONE $(date) ====="

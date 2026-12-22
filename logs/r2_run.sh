#!/bin/bash
# R2（2026-12-08，替代 r2_train.sh + r2_after_train.sh；首次训练因 ctrl 标签含 NaN 失败，见 runs/r2_arms_9k_nan_failed）
# 顺序：种子 s 的三臂训练 → 闭环（不与训练并行）→ 下一个种子；最后离线指标 + 判定
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
for s in 0 1; do
  conda activate dbc241
  for a in ctrl joint bc; do
    python kd_uav/train/train_ds1_arms.py --arm $a --seed $s || exit 1
    tail -1 runs/r2_arms_9k/${a}_s$s/train_log.csv | grep -q nan && { echo "NaN in ${a}_s$s"; exit 1; }
  done
  echo "===== R2 TRAIN s$s DONE $(date) ====="
  conda deactivate
  for a in ctrl joint bc; do
    bash scripts/run_eval_batch.sh r2_ea_${a}_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/${a}_s$s 3
  done
  echo "===== R2 CLOSED LOOP s$s DONE $(date) ====="
done
conda activate dbc241
mkdir -p results/tables/r2_ea_verdict
for r in exclude contact_fail; do for s in 0 1; do for a in ctrl joint bc; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_${a}_s$s --episodes results/deployment/r2_ea_${a}_s$s/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done; done
for a in ctrl joint bc; do for r in exclude contact_fail; do
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student r2_ea_${a}_s0 r2_ea_${a}_s1 \
    > results/tables/r2_ea_verdict/${a}_${r}.txt
done; done
RUNS="traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1"
for s in 0 1; do for a in bc ctrl joint; do RUNS="$RUNS $a:runs/r2_arms_9k/${a}_s$s"; done; done
python kd_uav/eval/r2_arms_offline.py --exp r2_arms_offline --runs $RUNS
echo "===== R2 ALL DONE $(date) ====="

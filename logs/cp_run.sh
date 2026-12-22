#!/bin/bash
# 压缩探针（2026-12-17，R2 交付物；R2-D19/D20）：TrajKD + CtrlKD × {α=1.0 从头, α=0.35 从头} × s0/s1
# α=1.0 ImageNet 预训练的参照 = 已有 ds1_lc_full_9k / r2_arms_9k/ctrl_s*（同训练设置）。只有宽度一个变量（两组都从头）。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
E=cp_9k
for s in 0 1; do for a in traj ctrl; do for w in 0.35 1.0; do
  python kd_uav/train/train_ds1_arms.py --exp $E --arm $a --seed $s --width $w --scratch || exit 1
done; done; done
echo "===== CP TRAIN DONE $(date) ====="
RUNS="traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1 ctrl:runs/r2_arms_9k/ctrl_s0 ctrl:runs/r2_arms_9k/ctrl_s1"
for d in runs/$E/*_s?; do a=$(basename $d | cut -d_ -f1); RUNS="$RUNS $a:$d"; done
python kd_uav/eval/r2_arms_offline.py --exp cp_offline --runs $RUNS
echo "===== CP OFFLINE DONE $(date) ====="
conda deactivate
for c in w035_scratch w100_scratch; do for a in traj ctrl; do for s in 0 1; do
  bash scripts/run_eval_batch.sh cp_ea_${a}_${c}_s$s configs/eval/ea_seen_site_spec.txt runs/$E/${a}_${c}_s$s 5
done; done; done
echo "===== CP CLOSED LOOP DONE $(date) ====="
conda activate dbc241
mkdir -p results/tables/cp_ea_verdict
for c in w035_scratch w100_scratch; do for a in traj ctrl; do
  for r in exclude contact_fail; do
    for s in 0 1; do python kd_uav/eval/closed_loop_metrics.py --exp cp_ea_${a}_${c}_s$s --episodes results/deployment/cp_ea_${a}_${c}_s$s/* \
      --reference results/deployment/ea_teacher/* --glitch-rule $r; done
    python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student cp_ea_${a}_${c}_s0 cp_ea_${a}_${c}_s1 \
      > results/tables/cp_ea_verdict/${a}_${c}_${r}.txt
  done
done; done
echo "===== CP ALL DONE $(date) ====="

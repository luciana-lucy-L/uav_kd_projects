#!/bin/bash
# 对照（2026-12-18，R2-D29）：全尺寸 TrajKD 用 train_ds1_arms.py 重训（MNv2-1.0 预训练，s0/s1），
# 排除「压缩 TrajKD 与全尺寸参照 v99 出自不同训练脚本」对交互效应的混淆。排在 R3 之后。
cd /home/l/uav_kd_project
until grep -q "R3 ALL DONE\|Traceback" logs/r3_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
for s in 0 1; do python kd_uav/train/train_ds1_arms.py --exp cp_9k --arm traj --seed $s || exit 1; done
conda deactivate
for s in 0 1; do bash scripts/run_eval_batch.sh cp_ea_traj_armscript_s$s configs/eval/ea_seen_site_spec.txt runs/cp_9k/traj_s$s 5; done
conda activate dbc241
for s in 0 1; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp cp_ea_traj_armscript_s$s --episodes results/deployment/cp_ea_traj_armscript_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
echo "===== CP4 ALL DONE $(date) ====="

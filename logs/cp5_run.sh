#!/bin/bash
# 第二个压缩点（2026-12-18，R2-D31）：MobileNetV3-small ImageNet 预训练（1.10M / 55 MMAC / 6.1 ms），TrajKD + CtrlKD × s0–s3 × 5 次。检验 G3 暂定交互是否在另一架构/容量点上复现。排在 r3b 后。
cd /home/l/uav_kd_project
until grep -q "R3B ALL DONE\|Traceback" logs/r3b_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
E=cp_9k
for s in 0 1 2 3; do for a in traj ctrl; do
  python kd_uav/train/train_ds1_arms.py --exp $E --arm $a --seed $s --backbone mnv3s || exit 1
done; done
echo "===== CP5 TRAIN DONE $(date) ====="
RUNS="traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1 ctrl:runs/r2_arms_9k/ctrl_s0 ctrl:runs/r2_arms_9k/ctrl_s1"
for d in runs/$E/*_mnv3s_s?; do a=$(basename $d | cut -d_ -f1); RUNS="$RUNS $a:$d"; done
python kd_uav/eval/r2_arms_offline.py --exp cp5_offline --runs $RUNS
echo "===== CP5 OFFLINE DONE $(date) ====="
conda deactivate
for a in traj ctrl; do for s in 0 1 2 3; do
  bash scripts/run_eval_batch.sh cp_ea_${a}_mnv3s_s$s configs/eval/ea_seen_site_spec.txt runs/$E/${a}_mnv3s_s$s 5
done; done
echo "===== CP5 CLOSED LOOP DONE $(date) ====="
conda activate dbc241
for a in traj ctrl; do for r in exclude contact_fail; do
  for s in 0 1 2 3; do python kd_uav/eval/closed_loop_metrics.py --exp cp_ea_${a}_mnv3s_s$s --episodes results/deployment/cp_ea_${a}_mnv3s_s$s/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r; done
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student cp_ea_${a}_mnv3s_s0 cp_ea_${a}_mnv3s_s1 cp_ea_${a}_mnv3s_s2 cp_ea_${a}_mnv3s_s3 \
    > results/tables/cp_ea_verdict/${a}_mnv3s_4seed_${r}.txt
done; done
echo "===== CP5 ALL DONE $(date) ====="

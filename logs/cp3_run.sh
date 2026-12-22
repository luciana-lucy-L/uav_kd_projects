#!/bin/bash
# 第三轮（2026-12-18，R2-D27）：ShuffleNetV2-0.5 补种子 s2、s3（第二轮交互效应方向一致但不显著，靠单个种子撑）。
# 压缩探针第二轮（2026-12-17，R2-D27）：第一轮「从头训练」连 α=1.0 对照都失败（预训练与宽度混淆）⇒
# 改用 torchvision 自带 ImageNet 权重的 ShuffleNetV2-0.5（骨干 0.34M / 40 MMAC，≈ MNv2-0.35 的预算）。
# TrajKD + CtrlKD × s0/s1，训练设置与 ds1_lc_full_9k / r2_arms_9k 相同（只换骨干）。等支线仿真结束再训练（不与仿真并行）。
cd /home/l/uav_kd_project
until grep -q "G2T ALL DONE\|Traceback" logs/g2t_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
E=cp_9k
for s in 2 3; do for a in traj ctrl; do
  python kd_uav/train/train_ds1_arms.py --exp $E --arm $a --seed $s --backbone shuf05 || exit 1
done; done
echo "===== CP3 TRAIN DONE $(date) ====="
RUNS="traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1 ctrl:runs/r2_arms_9k/ctrl_s0 ctrl:runs/r2_arms_9k/ctrl_s1"
for d in runs/$E/*_shuf05_s?; do a=$(basename $d | cut -d_ -f1); RUNS="$RUNS $a:$d"; done
python kd_uav/eval/r2_arms_offline.py --exp cp3_offline --runs $RUNS
echo "===== CP3 OFFLINE DONE $(date) ====="
conda deactivate
for a in traj ctrl; do for s in 2 3; do
  bash scripts/run_eval_batch.sh cp_ea_${a}_shuf05_s$s configs/eval/ea_seen_site_spec.txt runs/$E/${a}_shuf05_s$s 5
done; done
echo "===== CP3 CLOSED LOOP DONE $(date) ====="
conda activate dbc241
for a in traj ctrl; do for r in exclude contact_fail; do
  for s in 2 3; do python kd_uav/eval/closed_loop_metrics.py --exp cp_ea_${a}_shuf05_s$s --episodes results/deployment/cp_ea_${a}_shuf05_s$s/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r; done
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student cp_ea_${a}_shuf05_s0 cp_ea_${a}_shuf05_s1 cp_ea_${a}_shuf05_s2 cp_ea_${a}_shuf05_s3 \
    > results/tables/cp_ea_verdict/${a}_shuf05_4seed_${r}.txt
done; done
echo "===== CP3 ALL DONE $(date) ====="

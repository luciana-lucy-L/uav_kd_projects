#!/bin/bash
# R2c（2026-12-16 下午）：新三臂第 3 个种子 s2。训练（不与仿真并行）→ ctrl / joint（速度头）/ jointT（路径头）/ bc 各 5 次 → 3 种子判定
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
for a in ctrl joint bc; do
  python kd_uav/train/train_ds1_arms.py --arm $a --seed 2 || exit 1
  tail -1 runs/r2_arms_9k/${a}_s2/train_log.csv | grep -q nan && { echo "NaN in ${a}_s2"; exit 1; }
done
(echo "# 2026-12-16：与 joint_s2 同一模型（model.pt 为软链接），只改部署头为路径头（R2-D14）"; echo "deploy_head: traj"; cat runs/r2_arms_9k/joint_s2/config.yaml) > runs/r2_arms_9k/joint_s2_trajhead/config.yaml
echo "===== R2c TRAIN s2 DONE $(date) ====="
conda deactivate
bash scripts/run_eval_batch.sh r2_ea_ctrl_s2 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/ctrl_s2 5
bash scripts/run_eval_batch.sh r2_ea_jointT_s2 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/joint_s2_trajhead 5
bash scripts/run_eval_batch.sh r2_ea_joint_s2 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/joint_s2 5
bash scripts/run_eval_batch.sh r2_ea_bc_s2 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/bc_s2 5
echo "===== R2c CLOSED LOOP s2 DONE $(date) ====="
conda activate dbc241
mkdir -p results/tables/r2c_ea_verdict
for r in exclude contact_fail; do for a in ctrl joint bc jointT; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_${a}_s2 --episodes results/deployment/r2_ea_${a}_s2/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
for a in ctrl joint bc jointT; do for r in exclude contact_fail; do
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student r2_ea_${a}_s0 r2_ea_${a}_s1 r2_ea_${a}_s2 \
    > results/tables/r2c_ea_verdict/${a}_${r}.txt
done; done
echo "===== R2c ALL DONE $(date) ====="

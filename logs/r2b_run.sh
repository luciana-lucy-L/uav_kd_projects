#!/bin/bash
# R2b（2026-12-16，用户「继续」= 12-08 建议的下一步）：
#   1) JointKD 改部署路径头（同一模型，runs/r2_arms_9k/joint_s*_trajhead，R2-D3 对照）各种子 5 次
#   2) ctrl / joint / bc 各种子从 3 次补到 5 次 ⇒ 每臂 10 次（R2-D9）；bc_s1 r02 之前 3 次 Q0 无有效飞行，一并重试
#   3) 全部重算 closed_loop_metrics（两条规则）+ g1_verdict（教师参照仍是 ea_teacher 3 次，G1 冻结口径不变）
# 只有仿真，不训练。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for s in 0 1; do
  bash scripts/run_eval_batch.sh r2_ea_jointT_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/joint_s${s}_trajhead 5
done
echo "===== R2b JOINT-TRAJHEAD DONE $(date) ====="
for s in 0 1; do for a in ctrl joint bc; do
  bash scripts/run_eval_batch.sh r2_ea_${a}_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/${a}_s$s 5
done; done
echo "===== R2b TOPUP DONE $(date) ====="
conda activate dbc241
mkdir -p results/tables/r2b_ea_verdict
for r in exclude contact_fail; do for s in 0 1; do for a in ctrl joint bc jointT; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_${a}_s$s --episodes results/deployment/r2_ea_${a}_s$s/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done; done
for a in ctrl joint bc jointT; do for r in exclude contact_fail; do
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student r2_ea_${a}_s0 r2_ea_${a}_s1 \
    > results/tables/r2b_ea_verdict/${a}_${r}.txt
done; done
echo "===== R2b ALL DONE $(date) ====="

#!/bin/bash
# R2（2026-12-08）：等 r2_train.sh 结束 → 离线可比指标 → E-a′ 静态闭环（bc/ctrl/joint × s0,s1 × 3 次）
# traj 臂闭环 = 已有 ea_v99s0..s4（同任务、同部署链路），不重飞
cd /home/l/uav_kd_project
while pgrep -f "logs/r2_train.sh" >/dev/null; do sleep 30; done
grep -q "R2 TRAIN DONE" logs/r2_train.log || { echo "training failed"; exit 1; }
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
RUNS="traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1"
for s in 0 1; do for a in bc ctrl joint; do RUNS="$RUNS $a:runs/r2_arms_9k/${a}_s$s"; done; done
python kd_uav/eval/r2_arms_offline.py --exp r2_arms_offline --runs $RUNS || exit 1
echo "===== R2 OFFLINE DONE $(date) ====="
conda deactivate
for s in 0 1; do for a in ctrl joint bc; do
  bash scripts/run_eval_batch.sh r2_ea_${a}_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/${a}_s$s 3
done; done
conda activate dbc241
for r in exclude contact_fail; do for s in 0 1; do for a in ctrl joint bc; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_${a}_s$s --episodes results/deployment/r2_ea_${a}_s$s/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done; done
mkdir -p results/tables/r2_ea_verdict
for a in ctrl joint bc; do for r in exclude contact_fail; do
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight --student r2_ea_${a}_s0 r2_ea_${a}_s1 \
    > results/tables/r2_ea_verdict/${a}_${r}.txt
done; done
echo "===== R2 CLOSED LOOP DONE $(date) ====="

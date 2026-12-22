#!/bin/bash
# R3-D16（2026-12-19）：第二个任务复现。同世界 floorplan2_static，E-a′ 同一生成规则换 seed=1（configs/eval/ea2_seen_site_tasks.yaml）。
# 直飞 3 + 教师 3 + CtrlKD / TrajKD × s0–s3 × {干净, 模糊 4 px} × 5 = 86 次。事先登记的判据见 30_plan 鲁棒性块 R3-D16。
cd /home/l/uav_kd_project
S=configs/eval/ea2_seen_site_spec.txt
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
bash scripts/run_eval_batch.sh ea2_straight $S straight 3
bash scripts/run_eval_batch.sh ea2_teacher  $S teacher 3
for s in 0 1 2 3; do
  bash scripts/run_eval_batch.sh ea2_ctrl_s$s       $S runs/r2_arms_9k/ctrl_s$s 5
  bash scripts/run_eval_batch.sh ea2_traj_s$s       $S runs/ds1_lc_full_9k/v99_s$s 5
  bash scripts/run_eval_batch.sh ea2_ctrl_blur3_s$s $S runs/r3_perturb/ctrl_blur3_s$s 5
  bash scripts/run_eval_batch.sh ea2_traj_blur3_s$s $S runs/r3_perturb/traj_blur3_s$s 5
done
conda activate dbc241
for e in ea2_straight ea2_teacher ea2_{ctrl,traj}_s{0,1,2,3} ea2_{ctrl,traj}_blur3_s{0,1,2,3}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/ea2_teacher/* --glitch-rule $r
done; done
echo "===== EA2 ALL DONE $(date) ====="

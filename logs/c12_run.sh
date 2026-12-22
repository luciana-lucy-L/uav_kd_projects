#!/bin/bash
# R4-C1/C2（2026-12-19）：走廊零样本。等 ea2_run.sh 完成后串行执行（不与其他仿真并行）。
#   C1：冻结 G1 走廊静态任务（c1_corridor_static_spec.txt，参照 g1_teacher / g1_straight 已有）× TrajKD（cp_9k 新脚本，与 C3 同一训练脚本）/ CtrlKD / JointKD·路径头 × s0,s1 × 3
#   C2：走廊短腿任务（c2_corridor_short_spec.txt，E-a′ 规则，seed 0）：教师 3 + 直飞 3 + 三臂 × s0,s1 × 3
cd /home/l/uav_kd_project
until grep -q "EA2 ALL DONE" logs/ea2_run.log; do sleep 120; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
S1=configs/eval/c1_corridor_static_spec.txt; S2=configs/eval/c2_corridor_short_spec.txt
for s in 0 1; do
  bash scripts/run_eval_batch.sh c1_traj_s$s   $S1 runs/cp_9k/traj_s$s 3
  bash scripts/run_eval_batch.sh c1_ctrl_s$s   $S1 runs/r2_arms_9k/ctrl_s$s 3
  bash scripts/run_eval_batch.sh c1_jointT_s$s $S1 runs/r2_arms_9k/joint_s${s}_trajhead 3
done
bash scripts/run_eval_batch.sh c2_teacher  $S2 teacher 3
bash scripts/run_eval_batch.sh c2_straight $S2 straight 3
for s in 0 1; do
  bash scripts/run_eval_batch.sh c2_traj_s$s   $S2 runs/cp_9k/traj_s$s 3
  bash scripts/run_eval_batch.sh c2_ctrl_s$s   $S2 runs/r2_arms_9k/ctrl_s$s 3
  bash scripts/run_eval_batch.sh c2_jointT_s$s $S2 runs/r2_arms_9k/joint_s${s}_trajhead 3
done
conda activate dbc241
for e in c1_{traj,ctrl,jointT}_s{0,1}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/g1_teacher/g1_corridor_static* --glitch-rule $r
done; done
for e in c2_teacher c2_straight c2_{traj,ctrl,jointT}_s{0,1}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/c2_teacher/* --glitch-rule $r
done; done
echo "===== C12 ALL DONE $(date) ====="

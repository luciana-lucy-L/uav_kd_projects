#!/bin/bash
# R3-D4（2026-12-18）：blur:3 让 BC / JointT 闭环 SR 显著上升、CtrlKD 显著下降 —— 判别实验：
# (1) BC 干净重飞（同日），排除仿真器随日期漂移；(2) blur:2 剂量反应（BC / CtrlKD / JointT × s0,s1 × 5）。排在 cp4 后。
cd /home/l/uav_kd_project
until grep -q "CP4 ALL DONE\|Traceback" logs/cp4_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for s in 0 1; do bash scripts/run_eval_batch.sh r3_ea_bc_cleanchk_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/bc_s$s 5; done
for s in 0 1; do for a in bc ctrl jointT; do
  bash scripts/run_eval_batch.sh r3_ea_${a}_blur2_s$s configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_blur2_s$s 5
done; done
conda activate dbc241
for e in r3_ea_bc_cleanchk_s0 r3_ea_bc_cleanchk_s1 r3_ea_{bc,ctrl,jointT}_blur2_s{0,1}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
echo "===== R3B ALL DONE $(date) ====="

#!/bin/bash
# R3 闭环鲁棒性（2026-12-17，R3-D2）：BC / CtrlKD / TrajKD / JointKD·路径头 × s0,s1 × 5 次 × {noise:2, blur:3}。
# 扰动在部署节点缩放后施加（kd_uav/eval/perturb.py）。干净参照 = 已有 R2 闭环（r2_ea_* / ea_v99s*）。排在 G2 判别实验之后。
cd /home/l/uav_kd_project
until grep -q "CP3 ALL DONE\|Traceback" logs/cp3_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for t in noise2 blur3; do
  for s in 0 1; do for a in bc ctrl traj jointT; do
    bash scripts/run_eval_batch.sh r3_ea_${a}_${t}_s$s configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_${t}_s$s 5
  done; done
  conda activate dbc241
  for s in 0 1; do for a in bc ctrl traj jointT; do for r in exclude contact_fail; do
    python kd_uav/eval/closed_loop_metrics.py --exp r3_ea_${a}_${t}_s$s --episodes results/deployment/r3_ea_${a}_${t}_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
  done; done; done
  conda deactivate
  echo "===== R3 $t DONE $(date) ====="
done
echo "===== R3 ALL DONE $(date) ====="

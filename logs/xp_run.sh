#!/bin/bash
# 压缩 × 扰动交叉点（2026-12-18，R3-D6）：MobileNetV3-small TrajKD / CtrlKD × s0,s1 × 5 次 × {noise:2, blur:3}。
# 干净参照 = cp_ea_{traj,ctrl}_mnv3s_s{0,1}；全尺寸对应 = r3_ea_{traj,ctrl}_{noise2,blur3}_s{0,1}。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for t in noise2 blur3; do
  for s in 0 1; do for a in traj ctrl; do
    bash scripts/run_eval_batch.sh r3_ea_${a}_mnv3s_${t}_s$s configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_mnv3s_${t}_s$s 5
  done; done
  conda activate dbc241
  for s in 0 1; do for a in traj ctrl; do for r in exclude contact_fail; do
    python kd_uav/eval/closed_loop_metrics.py --exp r3_ea_${a}_mnv3s_${t}_s$s --episodes results/deployment/r3_ea_${a}_mnv3s_${t}_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
  done; done; done
  conda deactivate
  echo "===== XP $t DONE $(date) ====="
done
echo "===== XP ALL DONE $(date) ====="

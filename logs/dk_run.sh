#!/bin/bash
# 第三种扰动（2026-12-18，R3-D8）：BC / CtrlKD / TrajKD / JointT × s0,s1 × 5 次 × dark:2（亮度 ×0.4），检验 R3-D7 的 update condition。
# 干净参照 = r2_ea_* / ea_v99s*（与 r3_run.sh 相同）。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for t in dark2; do
  for s in 0 1; do for a in bc ctrl traj jointT; do
    bash scripts/run_eval_batch.sh r3_ea_${a}_${t}_s$s configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_${t}_s$s 5
  done; done
  conda activate dbc241
  for s in 0 1; do for a in bc ctrl traj jointT; do for r in exclude contact_fail; do
    python kd_uav/eval/closed_loop_metrics.py --exp r3_ea_${a}_${t}_s$s --episodes results/deployment/r3_ea_${a}_${t}_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
  done; done; done
  conda deactivate
  echo "===== DK $t DONE $(date) ====="
done
echo "===== DK ALL DONE $(date) ====="

#!/bin/bash
# R3-D12（2026-12-19）：鲁棒性主结论补第 3 个种子：BC / CtrlKD / TrajKD / JointT × s2 × {noise:2, blur:3, dark:2} × 5 次。干净参照 r2_ea_*_s2 / ea_v99s2 已有。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for t in noise2 blur3 dark2; do for a in ctrl traj jointT bc; do
  bash scripts/run_eval_batch.sh r3_ea_${a}_${t}_s2 configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_${t}_s2 5
done; done
conda activate dbc241
for t in noise2 blur3 dark2; do for a in ctrl traj jointT bc; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp r3_ea_${a}_${t}_s2 --episodes results/deployment/r3_ea_${a}_${t}_s2/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done; done
echo "===== S2P ALL DONE $(date) ====="

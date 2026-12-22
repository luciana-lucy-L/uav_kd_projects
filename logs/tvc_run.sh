#!/bin/bash
# R3-D11：trajv 干净结果复查（首轮 22:00 干净飞行几乎每次 2.7 m 内 Q0，扰动组正常）——同日重飞干净 2 种子 × 5。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for s in 0 1; do bash scripts/run_eval_batch.sh r2_ea_trajv_rechk_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/trajv_s$s 5; done
conda activate dbc241
for s in 0 1; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_trajv_rechk_s$s --episodes results/deployment/r2_ea_trajv_rechk_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
echo "===== TVC ALL DONE $(date) ====="

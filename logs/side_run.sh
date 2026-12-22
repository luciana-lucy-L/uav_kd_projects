#!/bin/bash
# 支线（2026-12-17）：部署时横向 ×2（lat_gain），检验「绕障幅度不足 ⇒ 计划擦墙」。等压缩探针全部完成再跑（同一时间一个仿真）。
cd /home/l/uav_kd_project
until grep -q "CP ALL DONE\|Traceback" logs/cp_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for r in traj_s0_g2 jointT_s0_g2 bc_s0_g2; do
  bash scripts/run_eval_batch.sh side_ea_$r configs/eval/ea_seen_site_spec.txt runs/side_latgain/$r 5
done
echo "===== SIDE CLOSED LOOP DONE $(date) ====="
conda activate dbc241
for r in traj_s0_g2 jointT_s0_g2 bc_s0_g2; do for rule in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp side_ea_$r --episodes results/deployment/side_ea_$r/* \
    --reference results/deployment/ea_teacher/* --glitch-rule $rule
done; done
echo "===== SIDE ALL DONE $(date) ====="

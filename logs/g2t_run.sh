#!/bin/bash
# G2 判别实验（2026-12-17，R2-D25）：CtrlKD 原模型，部署只取速度序列第 1 步并保持（= BC 的部署接口）。
# 若降到 BC 水平 ⇒ BC 的劣势来自部署接口而非知识层级。排在压缩探针第二轮之后。
cd /home/l/uav_kd_project
until grep -q "CP2 ALL DONE\|Traceback" logs/cp2_run.log; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for s in 0 1; do bash scripts/run_eval_batch.sh r2_ea_ctrl1_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/ctrl1_s$s 5; done
conda activate dbc241
for s in 0 1; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp r2_ea_ctrl1_s$s --episodes results/deployment/r2_ea_ctrl1_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
python kd_uav/eval/g1_verdict.py --rule exclude --teacher ea_teacher --null ea_straight --student r2_ea_ctrl1_s0 r2_ea_ctrl1_s1 > results/tables/r2c_ea_verdict/ctrl1_exclude.txt
echo "===== G2T ALL DONE $(date) ====="

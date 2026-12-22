#!/bin/bash
# R5-T4 / R5-D18（2026-12-21）：卡住恢复规则小测试。ea2 第 1 段，每模型 8 次。
#   base_rand = 基线 TrajKD + 随机侧恢复；dep_rand = 深度辅助模型 + 随机侧恢复；dep_depth = 深度辅助模型 + 深度头选侧恢复
# 对照（无恢复）用 R5-D17 已有成绩：基线 0/5 个模型越过陷阱，深度辅助 1/5。
cd /home/l/uav_kd_project
for s in 0 1 2 3 4; do
  for v in base_rand dep_rand dep_depth; do
    bash scripts/run_eval_batch.sh r5rec_${v}_s$s configs/eval/r5_probe_ea2_spec.txt runs/r5_rec/${v}_s$s 8
  done
done
for v in base_rand dep_rand dep_depth; do
  /home/l/miniconda3/envs/dbc241/bin/python kd_uav/eval/r5_probe_score.py r5rec_${v}_s0 r5rec_${v}_s1 r5rec_${v}_s2 r5rec_${v}_s3 r5rec_${v}_s4
done
echo "===== R5REC ALL DONE $(date) ====="

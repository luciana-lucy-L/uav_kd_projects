#!/bin/bash
# LC1 学习曲线：每变体 1/2/4/6 条 episode × 3 个种子，固定 3000 步（conda dbc241，不涉及 ROS）
#   bash scripts/run_ds1_lc1.sh [exp]
# 已有 metrics.json 的跳过；全部跑完后汇总 kd_uav/eval/ds1_learning_curve.py
EXP=${1:-ds1_lc1}
cd /home/l/uav_kd_project
for pv in 1 2 4 6; do
  for s in 0 1 2; do
    [ -f runs/$EXP/v${pv}_s$s/metrics.json ] && { echo "skip v${pv}_s$s"; continue; }
    echo "##### v${pv}_s$s $(date +%H:%M:%S)"
    conda run --no-capture-output -n dbc241 python kd_uav/train/train_ds1_traj.py --exp $EXP \
      --per-variant $pv --seed $s --steps 3000 2>&1 | grep -E "train .* eps|step': 3000|ADE\"" | head -4
  done
done
conda run --no-capture-output -n dbc241 python kd_uav/eval/ds1_learning_curve.py --exp $EXP

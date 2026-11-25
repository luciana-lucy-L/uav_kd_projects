#!/bin/bash
# Omni-View 学生结构（IL + LSTM，B 路线）在 ds1 第一批上：{action, traj} × T{5,1} × 2 种子（conda dbc241，不涉及 ROS）
#   bash scripts/run_ds1_seq.sh [exp] [batches 1|all]
# 已有 metrics.json 的跳过；最后汇总 kd_uav/eval/ds1_seq_summary.py
EXP=${1:-ds1_seq_il}
BATCHES=${2:-1}          # all = 第二批起全量
if [ "$BATCHES" = all ]; then ND=results/tables/ds1_all_c3/nn_val.csv; else ND=results/tables/ds1_batch1_c3/nn_val.csv; fi
cd /home/l/uav_kd_project
for tg in action traj; do
  for T in 5 1; do
    for s in 0 1; do
      [ -f runs/$EXP/${tg}_T${T}_s$s/metrics.json ] && { echo "skip ${tg}_T${T}_s$s"; continue; }
      echo "##### ${tg}_T${T}_s$s $(date +%H:%M:%S)"
      conda run --no-capture-output -n dbc241 python kd_uav/train/train_ds1_seq.py --exp $EXP \
        --target $tg --T $T --seed $s --batches $BATCHES --near-dup $ND 2>&1 | grep -E "params|step': 3000|Traceback|Error"
    done
  done
done
conda run --no-capture-output -n dbc241 python kd_uav/eval/ds1_seq_summary.py --exp $EXP
echo "===== done $(date +%H:%M:%S)"

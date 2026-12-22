#!/bin/bash
# E-b′ 开环评测：等全部仿真结束后再跑（加载 1.4 万帧会占 CPU，避免诱发 Q0）
cd /home/l/uav_kd_project
while pgrep -f "logs/eb_ea_all.sh" >/dev/null; do sleep 60; done
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
python kd_uav/eval/g1_split_detour.py --exp eb_holdout_detour --runs runs/eb_holdout_9k/v99_s0 runs/eb_holdout_9k/v99_s1 \
  --train-exclude results/tables/eb_holdout/holdout_all.txt \
  --holdout holdout_hi=results/tables/eb_holdout/holdout_hi_eff.txt holdout_lo=results/tables/eb_holdout/holdout_lo_eff.txt
echo "EB EVAL DONE $(date)"

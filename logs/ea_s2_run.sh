#!/bin/bash
# 种子差 > 0.3 ⇒ 补第 3 个种子（沿用 G1 update condition）；先训练，训练结束后才跑仿真
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
python kd_uav/train/train_ds1_traj.py --exp ds1_lc_full_9k --per-variant 99 --batches all --steps 9000 --seed 2 \
  --near-dup results/tables/ds1_all_c3/nn_val.csv || exit 1
conda deactivate
bash scripts/run_eval_batch.sh ea_v99s2 configs/eval/ea_seen_site_spec.txt runs/ds1_lc_full_9k/v99_s2 3
EVAL_RECORD_PERSONS=1 bash scripts/run_eval_batch.sh ea_dyn_v99s2 configs/eval/ea_seen_site_dyn_spec.txt runs/ds1_lc_full_9k/v99_s2 3
echo "===== S2 ALL DONE $(date) ====="

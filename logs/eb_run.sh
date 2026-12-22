#!/bin/bash
# E-b′ 同族留出（41_diagnostics §6.4，2026-12-07 冻结）
set -e
cd /home/l/uav_kd_project
source ~/miniconda3/etc/profile.d/conda.sh 2>/dev/null || source ~/anaconda3/etc/profile.d/conda.sh
conda activate dbc241
for s in 0 1; do
  python kd_uav/train/train_ds1_traj.py --exp eb_holdout_9k --per-variant 99 --batches all --steps 9000 --seed $s \
    --near-dup results/tables/ds1_all_c3/nn_val.csv --exclude-file results/tables/eb_holdout/holdout_all.txt
done
python kd_uav/eval/g1_split_detour.py --exp eb_holdout_detour --runs runs/eb_holdout_9k/v99_s0 runs/eb_holdout_9k/v99_s1 \
  --train-exclude results/tables/eb_holdout/holdout_all.txt \
  --holdout holdout_hi=results/tables/eb_holdout/holdout_hi.txt holdout_lo=results/tables/eb_holdout/holdout_lo.txt
echo "EB ALL DONE $(date)"

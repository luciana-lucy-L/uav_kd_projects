#!/bin/bash
# R5-T0 PA 第二种子（2026-12-20，R5-D11）：深度辅助 s1 vs 基线 c3 traj_s1，探针两段各 8 次。训练与评测串行。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
python kd_uav/train/train_ds1_arms.py --arm traj --seed 1 --processed data/processed/ds1c --exp r5_depth --depth-aux 0.5 || exit 1
tail -1 runs/c3_ds1c/traj_s1/train_log.csv; tail -1 runs/r5_depth/traj_dep050_s1/train_log.csv
conda deactivate
S=configs/eval/r5_probe3_spec.txt
bash scripts/run_eval_batch.sh r5pa_base_s1 $S runs/c3_ds1c/traj_s1 8
bash scripts/run_eval_batch.sh r5pa_dep_s1 $S runs/r5_depth/traj_dep050_s1 8
echo "===== R5PA2 ALL DONE $(date) ====="

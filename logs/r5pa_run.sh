#!/bin/bash
# R5-T0 PA（2026-12-20，R5-D6/D9）：深度辅助小测试 + 基线补次数。训练与评测串行（CLAUDE.md：评测时不要并行训练）。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
python kd_uav/datasets/build_ds1_depth_targets.py --processed data/processed/ds1c || exit 1
python kd_uav/train/train_ds1_arms.py --arm traj --seed 0 --processed data/processed/ds1c --exp r5_depth --depth-aux 0.5 || exit 1
R=runs/r5_depth/traj_dep050_s0
tail -1 $R/train_log.csv | grep -q nan && { echo "NaN"; exit 1; }
echo "== L_traj 末段对照（同 seed 同取样顺序）：基线 c3 vs 深度辅助"; tail -1 runs/c3_ds1c/traj_s0/train_log.csv; tail -1 $R/train_log.csv
conda deactivate
S=configs/eval/r5_probe3_spec.txt
grep ea2_leg1 $S > /tmp/claude-1000/s/728971387136/scratchpad/p_ea2.txt; grep c1_l12 $S > /tmp/claude-1000/s/728971387136/scratchpad/p_c1.txt
bash scripts/run_eval_batch.sh r5p0_traj_s0 /tmp/claude-1000/s/728971387136/scratchpad/p_ea2.txt runs/c3_ds1c/traj_s0 8
bash scripts/run_eval_batch.sh r5p0b_traj_s0 /tmp/claude-1000/s/728971387136/scratchpad/p_c1.txt runs/c3_ds1c/traj_s0 8
bash scripts/run_eval_batch.sh r5pa_dep_s0 $S $R 8
echo "===== R5PA ALL DONE $(date) ====="

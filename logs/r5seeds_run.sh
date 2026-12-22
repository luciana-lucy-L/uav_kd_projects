#!/bin/bash
# R5-D16（2026-12-20 夜）：ea2-1 关键段的多种子筛查。基线 / 深度辅助 λ0.5 / DAgger（复用 s0 学生收的影子数据）各训 s2–s4，
# 全部训练完再评测（CLAUDE.md：评测时不要并行训练）；只飞 ea2-1 每模型 8 次（C1-2 同权重两次 3/8 vs 7/8，太噪，不用于筛查）。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
for s in 2 3 4; do
  python kd_uav/train/train_ds1_arms.py --arm traj --seed $s --processed data/processed/ds1c --exp c3_ds1c || exit 1
  python kd_uav/train/train_ds1_arms.py --arm traj --seed $s --processed data/processed/ds1c --exp r5_depth --depth-aux 0.5 || exit 1
  python kd_uav/train/train_ds1_arms.py --arm traj --seed $s --processed data/processed/ds1c_dag1 --exp r5_dag1 || exit 1
done
conda deactivate
grep ea2_leg1 configs/eval/r5_probe3_spec.txt > configs/eval/r5_probe_ea2_spec.txt
for s in 2 3 4; do
  bash scripts/run_eval_batch.sh r5sd_base_s$s configs/eval/r5_probe_ea2_spec.txt runs/c3_ds1c/traj_s$s 8
  bash scripts/run_eval_batch.sh r5sd_dep_s$s configs/eval/r5_probe_ea2_spec.txt runs/r5_depth/traj_dep050_s$s 8
  bash scripts/run_eval_batch.sh r5sd_dag_s$s configs/eval/r5_probe_ea2_spec.txt runs/r5_dag1/traj_s$s 8
done
echo "===== R5SEEDS ALL DONE $(date) ====="

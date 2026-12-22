#!/bin/bash
# R5-D17：补齐 DAgger 第 5 个模型（s1），完成 R5-D16 预先写定的 5 模型判读
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
python kd_uav/train/train_ds1_arms.py --arm traj --seed 1 --processed data/processed/ds1c_dag1 --exp r5_dag1 || exit 1
conda deactivate
bash scripts/run_eval_batch.sh r5sd_dag_s1 configs/eval/r5_probe_ea2_spec.txt runs/r5_dag1/traj_s1 8
/home/l/miniconda3/envs/dbc241/bin/python kd_uav/eval/r5_probe_score.py r5sd_dag_s1
echo "===== R5DAG1S1 DONE $(date) ====="

#!/bin/bash
# R5-D15（2026-12-20）：重训对照。同配方、同种子 s0、同数据 ds1c 重训 traj（GPU 非确定性 ⇒ 得到另一个模型），探针两段各 8 次。
# 检验「任何重训都能打破基线 s0 在 ea2-1 的固定陷阱」这一替代解释。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
python kd_uav/train/train_ds1_arms.py --arm traj --seed 0 --processed data/processed/ds1c --exp r5_rerun || exit 1
tail -1 runs/r5_rerun/traj_s0/train_log.csv; tail -1 runs/c3_ds1c/traj_s0/train_log.csv
conda deactivate
bash scripts/run_eval_batch.sh r5ctl_rerun_s0 configs/eval/r5_probe3_spec.txt runs/r5_rerun/traj_s0 8
echo "===== R5CTL ALL DONE $(date) ====="

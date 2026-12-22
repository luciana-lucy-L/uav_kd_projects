#!/bin/bash
# R2 四臂离线训练（2026-12-08）：bc / ctrl / joint × s0,s1；traj 臂复用 runs/ds1_lc_full_9k/v99_s{0..4}
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
for s in 0 1; do for a in ctrl joint bc; do
  python kd_uav/train/train_ds1_arms.py --arm $a --seed $s || exit 1
done; done
echo "===== R2 TRAIN DONE $(date) ====="

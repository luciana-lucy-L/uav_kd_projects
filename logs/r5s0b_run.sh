#!/bin/bash
# R5-T3 S0b（2026-12-20，R5-D13：目标重发 2 Hz）：影子教师可行性，3 次飞行（学生 c3 traj_s0；floorplan2 训练目标 2 条、走廊训练目标 1 条）。输出 data/raw/dagger_s0/（R1 原数据目录不动）
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda deactivate 2>/dev/null
W=/home/l/catkin_ws/src/uav_simulator/worlds
O=/home/l/uav_kd_project/data/raw/dagger_s0b
bash scripts/run_shadow_episode.sh floorplan2_static $W/floorplan2/floorplan2_static.world s0__fp2__a "5.7,-6.9 8.1,-8.6 8.1,-6.0 5.5,-4.4" runs/c3_ds1c/traj_s0 $O
bash scripts/run_shadow_episode.sh floorplan2_static $W/floorplan2/floorplan2_static.world s0__fp2__b "-6.4,-8.5 -6.9,-6.3 -1.6,-6.7" runs/c3_ds1c/traj_s0 $O
bash scripts/run_shadow_episode.sh corridor_static $W/corridor/corridor_static.world s0__cor__a "1.2,-0.6 5.5,-0.7 7.5,0.6 12.2,0.7" runs/c3_ds1c/traj_s0 $O
for e in $O/s0__*; do /usr/bin/python3 kd_uav/eval/shadow_check.py --dump $e; done
conda activate dbc241
python kd_uav/eval/shadow_check.py $O/s0__*
echo "===== R5S0B ALL DONE $(date) ====="

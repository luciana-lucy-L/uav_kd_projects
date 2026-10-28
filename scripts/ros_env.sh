#!/bin/bash
# 共享 ROS 环境片段 —— 任何同时用到 cerlab_ws 和 ros_ws 的终端都 source 这个，
# 不要临时拼（见 docs/50_records/51_issues.md「source 顺序」条）。
#
#   source /home/l/uav_kd_project/scripts/ros_env.sh

if [ -f "/home/l/miniconda3/etc/profile.d/conda.sh" ]; then
    source /home/l/miniconda3/etc/profile.d/conda.sh
    conda deactivate 2>/dev/null || true
fi

source /home/l/catkin_ws/devel/setup.bash
source /home/l/cerlab_ws/devel/setup.bash
source /home/l/uav_kd_project/ros_ws/devel/setup.bash
# ros_ws 放最后会把 cerlab_ws 挤出 Python/lib 路径，手动补回
export CMAKE_PREFIX_PATH=/home/l/cerlab_ws/devel:$CMAKE_PREFIX_PATH
export ROS_PACKAGE_PATH=/home/l/cerlab_ws/src/CERLAB-UAV-Autonomy:$ROS_PACKAGE_PATH
export LD_LIBRARY_PATH=/home/l/cerlab_ws/devel/lib:$LD_LIBRARY_PATH
export PKG_CONFIG_PATH=/home/l/cerlab_ws/devel/lib/pkgconfig:$PKG_CONFIG_PATH
export PYTHONPATH=/home/l/cerlab_ws/devel/lib/python3/dist-packages:$PYTHONPATH

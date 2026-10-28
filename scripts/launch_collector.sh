#!/bin/bash
# Launch the UAV KD teacher data collector.
#
# Usage:
#   bash launch_collector.sh [episode_id]
#
# If episode_id is omitted, one is generated from the current timestamp.
#
# Prerequisites (must all be running before launching this script):
#   Terminal 1: bash launch_sim.sh
#   Terminal 2: bash launch_rviz.sh
#   Terminal 3: bash launch_teacher.sh
#   Then send a 2D Nav Goal from RViz to start the teacher trajectory.
#
# Stop collection: Ctrl+C in this terminal.
# The collector writes metadata.yaml on shutdown.

set -e

# ── Episode ID ───────────────────────────────────────────────────────────────
EPISODE_ID="${1:-ep_$(date +%Y%m%d_%H%M%S)}"
OUTPUT_DIR="/home/l/uav_kd_project/data/raw"
# ⚠️ 必须与实际启动的 world 一致，否则 metadata.yaml 的场景标注是错的。
# ep_v2_fp1_001 就因为硬编码而记成了 corridor，实际跑的是 floorplan1。
WORLD="${WORLD:-corridor_dynamic_9_nohuman}"

# ── v2 quality filters ───────────────────────────────────────────────────────
# With use_yaw_control:=true the teacher's target yaw is atan2(vel_y, vel_x),
# which jitters badly below ~0.3 m/s. Frames under SPEED_MIN are flagged
# low_speed and never counted as turning.
# See docs/50_records/51_issues.md (2026-09-11 / 09-22).
SPEED_MIN="${SPEED_MIN:-0.30}"
YAW_RATE_MAX="${YAW_RATE_MAX:-3.0}"
TURN_THRESHOLD="${TURN_THRESHOLD:-0.15}"
# rosbag 默认关闭：训练用不到，但体积是有用数据的 4-5 倍（实测 4 条 pilot
# 共 27 G，其中 24 G 是 bag）。要重放复现时设 RECORD_BAG=true。
RECORD_BAG="${RECORD_BAG:-false}"

echo "============================================================"
echo "  UAV KD Data Collector"
echo "  episode_id : $EPISODE_ID"
echo "  output_dir : $OUTPUT_DIR"
echo "  world      : $WORLD"
echo "  speed_min  : $SPEED_MIN  (atan2 low-speed jitter guard)"
echo "  turn_thresh: $TURN_THRESHOLD"
echo "  record_bag : $RECORD_BAG"
echo "============================================================"

# ── Pre-create directories so rosbag record never races ─────────────────────
mkdir -p "$OUTPUT_DIR/$EPISODE_ID/images"
mkdir -p "$OUTPUT_DIR/$EPISODE_ID/rosbag"

# ── Deactivate conda, restore system Python 3.8 for ROS ─────────────────────
if [ -f "/home/l/miniconda3/etc/profile.d/conda.sh" ]; then
    source /home/l/miniconda3/etc/profile.d/conda.sh
    conda deactivate
    echo "[launch_collector] conda deactivated — python3: $(which python3)"
fi

# ── Source all workspaces ────────────────────────────────────────────────────
source /home/l/catkin_ws/devel/setup.bash
source /home/l/cerlab_ws/devel/setup.bash
source /home/l/uav_kd_project/ros_ws/devel/setup.bash
# Sourcing ros_ws last drops cerlab_ws from Python/lib paths; restore manually.
export CMAKE_PREFIX_PATH=/home/l/cerlab_ws/devel:$CMAKE_PREFIX_PATH
export ROS_PACKAGE_PATH=/home/l/cerlab_ws/src/CERLAB-UAV-Autonomy:$ROS_PACKAGE_PATH
export LD_LIBRARY_PATH=/home/l/cerlab_ws/devel/lib:$LD_LIBRARY_PATH
export PKG_CONFIG_PATH=/home/l/cerlab_ws/devel/lib/pkgconfig:$PKG_CONFIG_PATH
export PYTHONPATH=/home/l/cerlab_ws/devel/lib/python3/dist-packages:$PYTHONPATH

echo "[launch_collector] ROS_DISTRO=$ROS_DISTRO"

# ── Verify the teacher runs with continuous yaw control ─────────────────────
# Must come AFTER sourcing ROS, otherwise rosparam is not on PATH and this
# check reports a false "unset".
# Without use_yaw_control the teacher only rotates in place and never turns
# while flying, so the episode teaches no turning at all (v002's fatal flaw).
YAW_CTRL=$(rosparam get /autonomous_flight/use_yaw_control 2>/dev/null || echo "unset")
if [ "$YAW_CTRL" != "true" ]; then
    echo ""
    echo "  !! use_yaw_control = $YAW_CTRL  (expected: true)"
    echo "  !! The teacher will only rotate in place; this episode would contain"
    echo "  !! ZERO turn-while-flying frames. Restart the teacher with:"
    echo "  !!   roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true"
    echo ""
    read -p "  Continue anyway? [y/N] " -n 1 -r; echo
    [[ $REPLY =~ ^[Yy]$ ]] || exit 1
fi

# ── Verify the UAV is airborne and healthy ──────────────────────────────────
# Must come AFTER sourcing ROS (rostopic must be on PATH).
# ep_v2_fp1_001 collected 0 frames because the UAV had sunk to (0,0,0) on the
# ground after an earlier crash; the teacher could not plan, every goal went
# STUCK, and target_state went stale so nothing was ever saved. Catch it here.
ODOM=$(timeout 10 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null \
       | grep -A3 "position:" | grep -E "^[[:space:]]+(x|y|z):" | awk '{print $2}' | tr '\n' ' ')
if [ -z "$ODOM" ]; then
    echo ""
    echo "  !! no /CERLAB/quadcopter/odom — simulator or teacher is not running"
    exit 1
fi
read -r UAV_X UAV_Y UAV_Z <<< "$ODOM"
echo "  UAV odom   : x=$UAV_X y=$UAV_Y z=$UAV_Z"
# awk instead of bc: bc is not guaranteed to be installed
UAV_BAD=$(awk -v x="$UAV_X" -v y="$UAV_Y" -v z="$UAV_Z" \
          'BEGIN{print ((x==0 && y==0 && z==0) || z < 0.5) ? "yes" : "no"}')
if [ "$UAV_BAD" = "yes" ]; then
    echo ""
    echo "  !! UAV is NOT airborne (z=$UAV_Z). It is grounded or its state was reset."
    echo "  !! The teacher cannot plan and this episode would record ZERO frames."
    echo "  !! Fix: reset the model, then restart the teacher so it takes off again:"
    echo "  !!   rosservice call /gazebo/set_model_state \\"
    echo "  !!     \"model_state: {model_name: 'quadcopter', pose: {position: {x: 0, y: 0, z: 0.3},\""
    echo "  !!   \" orientation: {w: 1.0}}, reference_frame: 'world'}\""
    echo ""
    read -p "  Continue anyway? [y/N] " -n 1 -r; echo
    [[ $REPLY =~ ^[Yy]$ ]] || exit 1
fi
echo "[launch_collector] Launching collector..."

# ── Launch ───────────────────────────────────────────────────────────────────
roslaunch uav_kd_data_collector record_teacher.launch \
    episode_id:="$EPISODE_ID"    \
    output_dir:="$OUTPUT_DIR"    \
    world:="$WORLD"              \
    K:=10                        \
    sync_tolerance:=1.0          \
    downsample:=false            \
    speed_min:="$SPEED_MIN"      \
    yaw_rate_max:="$YAW_RATE_MAX" \
    turn_threshold:="$TURN_THRESHOLD" \
    record_bag:="$RECORD_BAG"

#!/bin/bash
# 分层采集一条 episode（T19 起用）：仿真 → 教师 → ESDF 旁路 → 分层采集节点 → 飞行 → SIGINT 收尾
#   bash scripts/collect_layers_episode.sh <world_short> <world_path> <episode_id> "<goals>" \
#        [use_global_planner=false] [rrt_timeout=0.1] [laps=1]
# ⚠️ 采集节点靠 SIGINT 写 meta.yaml / routes.npz（SIGKILL 会丢）
source /home/l/uav_kd_project/scripts/ros_env.sh
set -u
WORLD_NAME=$1; WORLD_PATH=$2; EP=$3; GOALS=$4; GP=${5:-false}; TO=${6:-0.1}; LAPS=${7:-1}
ROOT=/home/l/uav_kd_project
LOG=$ROOT/data/raw/$EP/_logs
mkdir -p $LOG

cleanup () {
  for p in $(pgrep -f record_teacher_layers); do kill -INT $p 2>/dev/null; done
  sleep 3
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null
  sleep 4
}
echo "========== 分层采集 $EP @ $WORLD_NAME (gp=$GP timeout=$TO) =========="
cleanup
roslaunch uav_kd_data_collector sim_world.launch world_name:=$WORLD_PATH > $LOG/sim.log 2>&1 &
timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
  || { echo "⛔ 仿真起不来"; cleanup; exit 1; }
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true \
    use_global_planner:=$GP rrt_timeout:=$TO > $LOG/teacher.log 2>&1 &
ok=no
for i in $(seq 1 30); do
  Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
  if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
  sleep 4
done
[ "$ok" = "no" ] && { echo "⛔ 起飞失败"; cleanup; exit 1; }
roslaunch uav_kd_data_collector esdf_map_side.launch > $LOG/esdf.log 2>&1 &
python3 $ROOT/ros_ws/src/uav_kd_data_collector/scripts/record_teacher_layers.py \
    _episode_id:=$EP _world:=$WORLD_NAME > $LOG/collector.log 2>&1 &
sleep 8
# 相机实际帧数（用于算采集端丢帧率）
timeout 600 rostopic hz /camera/color/image_raw -w 100 > $LOG/rgb_hz.log 2>&1 &
HZPID=$!
T0=$(date +%s)
timeout 600 python3 $ROOT/scripts/fly_goal_sequence.py \
    --goals "$GOALS" --laps $LAPS --goal-timeout 45 --stuck-timeout 15 > $LOG/fly.log 2>&1
T1=$(date +%s)
kill $HZPID 2>/dev/null
echo "flight_wall_s=$((T1-T0))" > $LOG/timing.txt
cleanup
grep -oP "sequence done — reached=\K[0-9]+" $LOG/fly.log | tail -1 | sed 's/^/reached=/'
tail -1 $LOG/collector.log
du -sh $ROOT/data/raw/$EP/*/ 2>/dev/null

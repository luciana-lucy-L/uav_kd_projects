#!/bin/bash
# 端到端采集一条 episode（跨 world）。
#   bash scripts/collect_one_episode.sh <world_shortname> <world_path> <episode_id> "<goals>" [laps]
# ⚠️ 结束时必须给采集节点发 SIGINT，它靠 SIGINT 写 metadata.yaml（SIGKILL 会丢）。
source /home/l/uav_kd_project/scripts/ros_env.sh
set -u
WORLD_NAME=$1; WORLD_PATH=$2; EP=$3; GOALS=$4; LAPS=${5:-2}
LOG=/tmp/uavkd
mkdir -p $LOG

cleanup () {
  for p in $(pgrep -x rosbag);    do kill $p 2>/dev/null; done
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null
  sleep 4
}
echo "========== 采集 $EP @ $WORLD_NAME =========="
cleanup

roslaunch uav_kd_data_collector sim_world.launch world_name:=$WORLD_PATH > $LOG/${EP}_sim.log 2>&1 &
timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
  || { echo "⛔ 仿真起不来"; exit 1; }
echo "  ✅ 仿真就绪"

roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true > $LOG/${EP}_teacher.log 2>&1 &
ok=no
for i in $(seq 1 30); do
  Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
  if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
  sleep 4
done
[ "$ok" = "no" ] && { echo "⛔ 起飞失败"; exit 1; }
echo "  ✅ 已起飞"

# 采集节点（两个预检有交互式确认，喂 y 跳过；正常情况下不会触发）
# ⚠️ 必须写成 `yes y | WORLD=... bash ...`：
#    `WORLD=... yes y | bash ...` 的 env 前缀只作用于 yes，不会传给管道后面的 bash
#    —— ep_v2_fp1_001 的 world 标注错误就是同一类 bug（见 51_issues.md）
yes y | WORLD="$WORLD_NAME" bash /home/l/uav_kd_project/scripts/launch_collector.sh "$EP" > $LOG/${EP}_collector.log 2>&1 &
sleep 12
grep -q "Launching collector" $LOG/${EP}_collector.log || { echo "⚠️ 采集节点未启动，见 $LOG/${EP}_collector.log"; }
echo "  ✅ 采集节点已起"

timeout 400 python3 /home/l/uav_kd_project/scripts/fly_goal_sequence.py \
    --goals "$GOALS" --laps $LAPS --goal-timeout 30 --stuck-timeout 12 > $LOG/${EP}_fly.log 2>&1
echo "  ✅ 飞行结束"

# ⚠️ SIGINT 给采集节点，让它写 metadata.yaml
for p in $(pgrep -x roslaunch); do
  c=$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)
  case "$c" in *record_teacher*) echo "  SIGINT -> collector roslaunch $p"; kill -INT $p;; esac
done
sleep 15
cleanup
echo "========== 完成 =========="
ls -la /home/l/uav_kd_project/data/raw/$EP 2>/dev/null

#!/bin/bash
# T17：L3（全局路线）的可用性与代价
#   use_global_planner 关 vs 开 × rrt/timeout {0.1, 0.5, 1.0, 2.0, 5.0}
#   × {floorplan2_static, floorplan2_dyn12} × 2 轮，每轮全新 ROS master + Gazebo
# 全程订阅计数 rrt_path（scripts/t17_l3_recorder.py），不再用 rostopic hz 窗口采样（T16 §6.3）
#
#   bash scripts/run_t17_l3.sh [--exp T17_l3_global_plan] [--rounds 2]
source /home/l/uav_kd_project/scripts/ros_env.sh
EXP=T17_l3_global_plan; ROUNDS=2
while [ $# -gt 0 ]; do
  case $1 in --exp) EXP=$2; shift 2;; --rounds) ROUNDS=$2; shift 2;; *) shift;; esac
done
ROOT=/home/l/uav_kd_project
OUT=$ROOT/results/tables/$EXP/runs.csv
LOG=$ROOT/results/tables/$EXP/logs
mkdir -p "$LOG"
W=/home/l/catkin_ws/src/uav_simulator/worlds
GOALS="-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0"   # T13 v2 验收目标（关闭时 6/6）
NGOAL=6
[ -f $OUT ] || echo "map,cfg,timeout,run,episode,reached,n_goals,stuck,timeout_goals,traj_ok,collision_replan,global_start,minsnap_notfound,duration_s" > $OUT

cleanup () {
  for p in $(pgrep -f t17_l3_recorder); do kill -INT $p 2>/dev/null; done
  sleep 2
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null
  sleep 4
}

one_run () {
  local map=$1 wpath=$2 gp=$3 to=$4 run=$5
  local cfg=$([ "$gp" = true ] && echo "gp${to}" || echo "gpoff")
  local ep="ds0_probe__${map//_/-}__t17-${cfg}-r$(printf %02d $run)"
  local EPD=$ROOT/data/raw/$ep
  if [ -f $EPD/t17_l3.npz ]; then echo "skip $ep"; return; fi
  echo "########## $ep ##########"
  cleanup
  roslaunch uav_kd_data_collector sim_world.launch world_name:=$wpath > $LOG/${ep}_sim.log 2>&1 &
  timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
    || { echo "$map,$cfg,$to,$run,$ep,,,,,,,,,sim_fail" >> $OUT; return; }
  roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true \
      use_global_planner:=$gp rrt_timeout:=$to > $LOG/${ep}_teacher.log 2>&1 &
  local ok=no
  for i in $(seq 1 30); do
    Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
    if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
    sleep 4
  done
  [ "$ok" = "no" ] && { echo "$map,$cfg,$to,$run,$ep,,,,,,,,,takeoff_fail" >> $OUT; return; }
  python3 $ROOT/scripts/t17_l3_recorder.py --out $EPD > $LOG/${ep}_rec.log 2>&1 &
  sleep 3
  local t0=$(date +%s)
  timeout 420 python3 $ROOT/scripts/fly_goal_sequence.py \
      --goals "$GOALS" --laps 1 --goal-timeout 45 --stuck-timeout 15 > $LOG/${ep}_fly.log 2>&1
  local t1=$(date +%s)
  for p in $(pgrep -f t17_l3_recorder); do kill -INT $p 2>/dev/null; done
  sleep 4
  local TL=$LOG/${ep}_teacher.log FL=$LOG/${ep}_fly.log
  local reached=$(grep -oP "sequence done — reached=\K[0-9]+" $FL | tail -1); [ -z "$reached" ] && reached=0
  local stuck=$(grep -c "STUCK" $FL) tmo=$(grep -c "TIMEOUT" $FL)
  local tok=$(grep -c "Trajectory generated successfully" $TL)
  local col=$(grep -c "Replan for collision" $TL)
  local gs=$(grep -c "Start global planning" $TL)
  local ms=$(grep -c "Not found. Return the best" $TL)
  echo "$map,$cfg,$to,$run,$ep,$reached,$NGOAL,$stuck,$tmo,$tok,$col,$gs,$ms,$((t1-t0))" >> $OUT
  echo "  reached=$reached/$NGOAL traj_ok=$tok collision=$col global=$gs minsnap_nf=$ms $(tail -1 $LOG/${ep}_rec.log)"
}

for run in $(seq 1 $ROUNDS); do
  for m in "floorplan2_static $W/floorplan2/floorplan2_static.world" \
           "floorplan2_dyn12 $W/floorplan2/floorplan2_dynamic_12.world"; do
    set -- $m
    one_run $1 $2 false 0.1 $run
    for to in 0.1 0.5 1.0 2.0 5.0; do one_run $1 $2 true $to $run; done
  done
done
cleanup
echo "===== T17 完成 ====="
cat $OUT

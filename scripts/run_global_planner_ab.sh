#!/bin/bash
# T15a：use_global_planner 开/关的受控 A/B
# 同一地图、同一目标序列、各跑 N 轮，比到达率/路径长度/失败计数
source /home/l/uav_kd_project/scripts/ros_env.sh
AB=/tmp/claude-1000/-home-l-Desktop/81776b29-d4bb-4942-8db7-6adc3aca07dd/scratchpad/ab
OUT=/home/l/uav_kd_project/results/tables/T15_global_planner_ab/runs.csv
mkdir -p "$(dirname $OUT)" "$AB"
WORLD=floorplan2_static
GOALS="4,0 6,2 4,-2 2,2 5,0 1,0"
NGOAL=6
echo "cfg,run,reached,n_goals,stuck,timeout,collision_replan,traj_gen_fail,global_plan_fail,goal_unknown,minsnap_notfound,path_len_m,duration_s" > $OUT

cleanup () {
  for p in $(pgrep -x rosbag);    do kill $p 2>/dev/null; done
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null; pkill -9 -x rosbag 2>/dev/null
  sleep 4
}

one_run () {
  local cfg=$1 run=$2
  local tag="gp${cfg}_r${run}"
  echo "########## $tag ##########"
  cleanup
  roslaunch uav_kd_data_collector sim_world.launch world:=$WORLD > $AB/${tag}_sim.log 2>&1 &
  timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
    || { echo "$cfg,$run,,,,,,,,,,,sim_fail" >> $OUT; return; }
  roslaunch uav_kd_data_collector teacher_yaw_control.launch \
      use_yaw_control:=true use_global_planner:=$cfg > $AB/${tag}_teacher.log 2>&1 &
  local ok=no
  for i in $(seq 1 30); do
    Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
    if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
    sleep 4
  done
  [ "$ok" = "no" ] && { echo "$cfg,$run,,,,,,,,,,,takeoff_fail" >> $OUT; echo "  ❌ 起飞失败"; return; }
  rosbag record -O $AB/${tag}.bag /CERLAB/quadcopter/odom > /dev/null 2>&1 &
  sleep 3
  local t0=$(date +%s)
  timeout 300 python3 /home/l/uav_kd_project/scripts/fly_goal_sequence.py \
      --goals "$GOALS" --laps 1 --goal-timeout 30 --stuck-timeout 12 > $AB/${tag}_fly.log 2>&1
  local t1=$(date +%s)
  for p in $(pgrep -x rosbag); do kill $p 2>/dev/null; done
  sleep 3
  local TL=$AB/${tag}_teacher.log FL=$AB/${tag}_fly.log
  local reached=$(grep -oP "sequence done — reached=\K[0-9]+" $FL | tail -1); [ -z "$reached" ] && reached=0
  local stuck=$(grep -c "STUCK" $FL);   local tmo=$(grep -c "TIMEOUT" $FL)
  local col=$(grep -c "Replan for collision" $TL)
  local tgf=$(grep -ciE "Unable to generate a feasible trajectory|Trajectory generation fails" $TL)
  local gpf=$(grep -c "Global planner fails" $TL)
  local gu=$(grep -c "Goal is unknown" $TL)
  local ms=$(grep -c "Not found. Return the best" $TL)
  local plen=$(python3 - "$AB/${tag}.bag" <<'PY'
import sys, math
try:
    import rosbag
    b = rosbag.Bag(sys.argv[1]); L=0.0; prev=None
    for _,m,_ in b.read_messages(topics=['/CERLAB/quadcopter/odom']):
        p=m.pose.pose.position
        if prev is not None: L+=math.dist((p.x,p.y,p.z),prev)
        prev=(p.x,p.y,p.z)
    b.close(); print(f"{L:.1f}")
except Exception as e:
    print("")
PY
)
  echo "$cfg,$run,$reached,$NGOAL,$stuck,$tmo,$col,$tgf,$gpf,$gu,$ms,$plen,$((t1-t0))" >> $OUT
  printf "  reached=%s/%s stuck=%s tmo=%s collision=%s trajfail=%s gpfail=%s goalunk=%s len=%sm\n" \
     "$reached" "$NGOAL" "$stuck" "$tmo" "$col" "$tgf" "$gpf" "$gu" "$plen"
}

for r in 1 2 3; do one_run false $r; done
for r in 1 2 3; do one_run true  $r; done
cleanup
echo "===== A/B 完成 ====="
cat $OUT

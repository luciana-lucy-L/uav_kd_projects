#!/bin/bash
# 地图可飞性验收：每张候选地图测 起飞 / 到达率 / 路径长度 / 转向密度 / 失败计数
# 用法: bash scripts/map_acceptance.sh
source /home/l/uav_kd_project/scripts/ros_env.sh
AB=/tmp/claude-1000/-home-l-Desktop/81776b29-d4bb-4942-8db7-6adc3aca07dd/scratchpad/maps
OUT=/home/l/uav_kd_project/results/tables/T13_map_acceptance/maps_v2_sampled_goals.csv
mkdir -p "$(dirname $OUT)" "$AB"
W=/home/l/catkin_ws/src/uav_simulator/worlds
# ⚠️ v2（2026-10-22）：原来用绕原点的环形目标 "4,0 0,4 -4,0 0,-4 6,2 -6,-2"，
# 对细长地图（tunnel）大半落在结构外、对有内墙的地图落在墙里 —— 结果无效。
# 现改为**每张图按真实几何采样的合法目标**（kd_uav/eval/t13_map_geometry.py 生成，clearance=1.2 m）。
NG=6
echo "world,takeoff,reached,n_goals,stuck,timeout,collision_replan,traj_gen_fail,path_len_m,mean_speed,turn_ratio,verdict" > $OUT

cleanup () {
  for p in $(pgrep -x rosbag);    do kill $p 2>/dev/null; done
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null; pkill -9 -x rosbag 2>/dev/null
  sleep 4
}

one_map () {
  local name=$1 path=$2 GOALS=$3
  echo "########## $name ##########"
  cleanup
  roslaunch uav_kd_data_collector sim_world.launch world_name:=$path > $AB/${name}_sim.log 2>&1 &
  timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
    || { echo "$name,sim_fail,,,,,,,,,,⛔不可用" >> $OUT; echo "  ⛔ 仿真起不来"; return; }
  roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true > $AB/${name}_teacher.log 2>&1 &
  local ok=no
  for i in $(seq 1 25); do
    Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
    if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
    sleep 4
  done
  [ "$ok" = "no" ] && { echo "$name,no,,,,,,,,,,⛔起飞失败" >> $OUT; echo "  ⛔ 起飞失败"; return; }
  rosbag record -O $AB/${name}.bag /CERLAB/quadcopter/odom > /dev/null 2>&1 &
  sleep 3
  timeout 320 python3 /home/l/uav_kd_project/scripts/fly_goal_sequence.py \
      --goals "$GOALS" --laps 1 --goal-timeout 30 --stuck-timeout 12 > $AB/${name}_fly.log 2>&1
  for p in $(pgrep -x rosbag); do kill $p 2>/dev/null; done
  sleep 3
  local TL=$AB/${name}_teacher.log FL=$AB/${name}_fly.log
  local reached=$(grep -oP "sequence done — reached=\K[0-9]+" $FL | tail -1); [ -z "$reached" ] && reached=0
  local stuck=$(grep -c STUCK $FL); local tmo=$(grep -c TIMEOUT $FL)
  local col=$(grep -c "Replan for collision" $TL)
  local tgf=$(grep -ciE "Unable to generate a feasible trajectory|Trajectory generation fails" $TL)
  read plen spd tr <<< $(python3 - "$AB/${name}.bag" <<'PY'
import sys, math
try:
    import rosbag
    b=rosbag.Bag(sys.argv[1]); P=[]
    for _,m,_ in b.read_messages(topics=['/CERLAB/quadcopter/odom']):
        q=m.pose.pose.orientation; p=m.pose.pose.position; v=m.twist.twist.linear
        yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y**2+q.z**2))
        P.append((m.header.stamp.to_sec(),p.x,p.y,p.z,yaw,math.hypot(v.x,v.y)))
    b.close()
    L=0.0; fly=0; turn=0; spds=[]
    for i in range(1,len(P)):
        dt=P[i][0]-P[i-1][0]
        if dt<=0: continue
        L+=math.dist(P[i][1:4],P[i-1][1:4])
        sp=P[i][5]
        if sp>0.3:                      # 飞行段口径（21_data_spec §5.8.2）
            fly+=1; spds.append(sp)
            dy=(P[i][4]-P[i-1][4]+math.pi)%(2*math.pi)-math.pi
            yr=dy/dt
            if abs(yr)<=3.0 and abs(yr)>0.15: turn+=1
    print(f"{L:.1f} {sum(spds)/len(spds):.2f} {turn/fly:.3f}" if fly else f"{L:.1f} 0 0")
except Exception:
    print("0 0 0")
PY
)
  local verdict="✅可用"
  awk -v r="$reached" 'BEGIN{exit !(r<3)}' && verdict="⚠️到达率低"
  awk -v l="$plen" 'BEGIN{exit !(l<10)}'   && verdict="⛔飞不动"
  echo "$name,yes,$reached,$NG,$stuck,$tmo,$col,$tgf,$plen,$spd,$tr,$verdict" >> $OUT
  printf "  到达=%s/%s 路径=%sm 速度=%s 转向率=%s %s\n" "$reached" "$NG" "$plen" "$spd" "$tr" "$verdict"
}

one_map floorplan2_static   $W/floorplan2/floorplan2_static.world        "-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0"
one_map floorplan2_dyn12    $W/floorplan2/floorplan2_dynamic_12.world    "-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0"
one_map floorplan3_static   $W/floorplan3/floorplan3_static.world        "23.0,4.9 10.7,-4.6 13.3,-1.8 21.2,-3.7 12.3,1.6 24.8,0.1"
one_map floorplan3_dyn8     $W/floorplan3/floorplan3_dynamic_8.world     "23.0,4.9 10.7,-4.6 13.3,-1.8 21.2,-3.7 12.3,1.6 24.8,0.1"
one_map floorplan4_static   $W/floorplan4/floorplan4_static.world        "7.3,8.8 -1.3,2.1 -4.8,8.5 -8.3,1.4 3.1,-8.4 2.3,2.0"
one_map floorplan1_static   $W/floorplan1/floorplan1_static.world        "-0.9,1.5 15.6,8.7 11.8,7.2 -1.1,-7.2 14.0,-4.6 -11.7,1.2"
one_map square_dyn7         $W/square/square_dynamic_7.world             "6.2,4.6 -1.4,-4.3 0.2,-1.7 5.1,-3.5 7.3,0.1 -3.9,4.6"
one_map building_2f_static  $W/building/building_2f_static.world         "0.6,-2.0 4.1,-3.3 5.7,-0.7 -2.4,2.5 4.4,4.4 0.5,4.8"
one_map room_static         $W/room/room_static.world                    "4.1,2.5 0.1,-2.6 4.9,-1.2 -0.8,0.4 5.0,5.5 -0.3,4.1"
# ⚠️ tunnel 是 mesh 地图，几何解析不出来。这组目标是**按模型位姿范围人工猜的**
#    （隧道沿 x 延伸 [-71,66]，y 仅 [-8,0]），结果仅供参考。
one_map tunnel_s_shape      $W/tunnel/tunnel_s_shape_basic_static.world  "-8,-4 -18,-4 -28,-4 -14,-4 -4,-4 4,-4"
cleanup
echo "===== 验收完成 ====="
cat $OUT

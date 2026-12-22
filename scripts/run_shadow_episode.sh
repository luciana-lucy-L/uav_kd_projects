#!/bin/bash
# 影子教师 episode（2026-12-20，R5-T3）：学生控制飞行，CERLAB 教师同时规划但不控制；用 ds1 采集器按 ds1 格式落盘
# （RGB、深度、L4 = 教师从当前状态出发的 bspline，index.csv 的 age_bspline 给出计划年龄，离线只取新鲜计划的帧）。
#   bash scripts/run_shadow_episode.sh <world_short> <world_path> <episode_id> "<goals>" <policy_run_dir> [<out_root>]
# 与 run_closed_loop_episode.sh 相同的仿真、学生、Q0 处理；可选环境变量 SPAWN="x,y,yaw"。
source /home/l/uav_kd_project/scripts/ros_env.sh
set -u
WORLD_NAME=$1; WORLD_PATH=$2; EP=$3; GOALS=$4; POLICY=$5; OUTROOT=${6:-/home/l/uav_kd_project/data/raw/dagger}
ROOT=/home/l/uav_kd_project
case "$POLICY" in /*) ;; *) POLICY=$ROOT/$POLICY ;; esac
OUT=$OUTROOT/$EP; LOG=$OUT/_logs; mkdir -p $LOG $OUT/_eval   # 学生日志与评测位姿放 _eval/，避免与采集器的 S_state/ 冲突
cleanup () {
  rosnode kill /shadow_bag > /dev/null 2>&1
  for p in $(pgrep -f "record_teacher_layers|student_goal_traj_node|pose_recorder"); do kill -INT $p 2>/dev/null; done
  sleep 4
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null; pkill -9 -x rosmaster 2>/dev/null
  sleep 4
}
echo "========== 影子教师 $EP @ $WORLD_NAME policy=$POLICY =========="
cleanup
IFS=',' read -r SPX SPY SPYAW <<< "${SPAWN:-0.0,0.0,0.0}"
roslaunch uav_kd_data_collector sim_world.launch world_name:=$WORLD_PATH spawn_x:=$SPX spawn_y:=$SPY spawn_yaw:=$SPYAW > $LOG/sim.log 2>&1 &
timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' || { echo "⛔ 仿真起不来"; cleanup; exit 1; }
python3 $ROOT/ros_ws/src/uav_kd_eval_tools/scripts/pose_recorder.py _out_dir:=$OUT/_eval > $LOG/pose.log 2>&1 &
roslaunch uav_kd_eval_tools student_eval.launch run_dir:=$POLICY out_dir:=$OUT/_eval > $LOG/policy.log 2>&1 &
ok=no
for i in $(seq 1 30); do
  Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
  if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
  sleep 4
done
[ "$ok" = "no" ] && { echo "⛔ 起飞失败"; cleanup; exit 1; }
# 学生起飞后再起影子教师：教师 takeoff() 等到 odom 高度达标即返回，不会去控制
roslaunch uav_kd_eval_tools shadow_teacher.launch resend:=${RESEND:-true} > $LOG/shadow.log 2>&1 &
roslaunch uav_kd_data_collector esdf_map_side.launch > $LOG/esdf.log 2>&1 &
python3 $ROOT/ros_ws/src/uav_kd_data_collector/scripts/record_teacher_layers.py \
    _episode_id:=$EP _world:=$WORLD_NAME _output_dir:=$OUTROOT > $LOG/collector.log 2>&1 &
# 教师原始计划（世界系）另录 rosbag：采集器的 L4 按「机体前方 ≥0.15 m」取点，学生朝向与教师计划不一致时会取错，
# 标签离线按「离当前位置最近的计划点」重建（R5-D10）
rosbag record -O $OUT/shadow_plan.bag /dynamicNavigation/bspline_trajectory /CERLAB/quadcopter/odom __name:=shadow_bag > $LOG/bag.log 2>&1 &
sleep 8
cat > $OUT/meta_shadow.yaml <<EOM
world: $WORLD_NAME
world_path: $WORLD_PATH
policy: $POLICY
goals: "$GOALS"
spawn: "${SPAWN:-0.0,0.0,0.0}"
mode: shadow_teacher
resend: ${RESEND:-true}
started: $(date -Iseconds)
EOM
T0=$(date +%s)
timeout 900 python3 $ROOT/scripts/fly_goal_sequence.py --goals "$GOALS" --laps 1 --goal-timeout 45 --stuck-timeout 15 > $LOG/fly.log 2>&1
echo "flight_wall_s: $(( $(date +%s) - T0 ))" >> $OUT/meta_shadow.yaml
cleanup
grep -oP "sequence done — reached=\K[0-9]+" $LOG/fly.log | tail -1 | sed 's/^/reached=/'

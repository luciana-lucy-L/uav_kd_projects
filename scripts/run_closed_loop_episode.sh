#!/bin/bash
# 闭环评测一条 episode（33_ds1_plan §8）：仿真 → 飞手（教师或学生）→ 位姿记录 → fly_goal_sequence 下发任务 → SIGINT 收尾
#   bash scripts/run_closed_loop_episode.sh <world_short> <world_path> <out_dir> "<goals>" <policy>
#     policy = teacher            → 教师（与 ds1 采集同配置：use_yaw_control=true、gp=off、rrt_timeout=0.1）
#     policy = straight           → 直飞空模型（朝目标直线、不看图像；G1 对照，30_plan §G1）
#     policy = <runs/... 目录>     → 学生 GoalTrajPolicy（读 <dir>/model.pt），经 uav_kd_eval_tools/student_eval.launch
# 输出 <out_dir>/{S_state/pose.csv, _logs/fly.log, meta.yaml[, student_log.npz, student_meta.yaml]}
# 到达 / 卡死 / 超时判据与采集完全相同（fly_goal_sequence.py：0.8 m、45 s、15 s 无进展）。
# ⚠️ 不要在 conda 激活状态下直接跑 ROS（ros_env.sh 内部会 deactivate；学生节点自己用 dbc241 的 python）。
source /home/l/uav_kd_project/scripts/ros_env.sh
set -u
WORLD_NAME=$1; WORLD_PATH=$2; OUT=$3; GOALS=$4; POLICY=$5
ROOT=/home/l/uav_kd_project
case "$OUT" in /*) ;; *) OUT=$ROOT/$OUT ;; esac
LOG=$OUT/_logs
mkdir -p $LOG

cleanup () {
  for p in $(pgrep -f "student_goal_traj_node|pose_recorder"); do kill -INT $p 2>/dev/null; done
  sleep 3
  for p in $(pgrep -x roslaunch); do kill $p 2>/dev/null; done
  sleep 6
  pkill -9 -x gzserver 2>/dev/null; pkill -9 -x gzclient 2>/dev/null
  pkill -9 -x rosmaster 2>/dev/null
  sleep 4
}
echo "========== 闭环 $(basename $OUT) @ $WORLD_NAME policy=$POLICY =========="
cleanup
# 可选出生位姿（2026-12-20，R5-T0 关键段探针）：环境变量 SPAWN="x,y,yaw"，缺省为原点朝 +x
IFS=',' read -r SPX SPY SPYAW <<< "${SPAWN:-0.0,0.0,0.0}"
roslaunch uav_kd_data_collector sim_world.launch world_name:=$WORLD_PATH spawn_x:=$SPX spawn_y:=$SPY spawn_yaw:=$SPYAW > $LOG/sim.log 2>&1 &
timeout 150 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 3; done' \
  || { echo "⛔ 仿真起不来"; cleanup; exit 1; }
PERSON_ARG=""
if [ "${EVAL_RECORD_PERSONS:-0}" = "1" ]; then   # E-a′ 动态部分才开（41_diagnostics §6.4）
  PERSON_ARG="_persons:=$(grep -o 'model name="person[^"]*"' "$WORLD_PATH" | sed 's/model name="//;s/"//' | paste -sd,)"
fi
python3 $ROOT/ros_ws/src/uav_kd_eval_tools/scripts/pose_recorder.py _out_dir:=$OUT $PERSON_ARG > $LOG/pose.log 2>&1 &
if [ "$POLICY" = "teacher" ]; then
  roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true \
      use_global_planner:=false rrt_timeout:=0.1 > $LOG/policy.log 2>&1 &
elif [ "$POLICY" = "straight" ]; then
  roslaunch uav_kd_eval_tools student_eval.launch mode:=straight run_dir:=none out_dir:=$OUT > $LOG/policy.log 2>&1 &
else
  case "$POLICY" in /*) ;; *) POLICY=$ROOT/$POLICY ;; esac
  [ -f $POLICY/model.pt ] || { echo "⛔ 没有 $POLICY/model.pt"; cleanup; exit 1; }
  roslaunch uav_kd_eval_tools student_eval.launch run_dir:=$POLICY out_dir:=$OUT > $LOG/policy.log 2>&1 &
fi
ok=no
for i in $(seq 1 30); do
  Z=$(timeout 5 rostopic echo -n 1 /CERLAB/quadcopter/odom 2>/dev/null | grep -A3 "position:" | grep -oP "z: \K[-0-9.e]+")
  if [ -n "$Z" ] && awk -v z="$Z" 'BEGIN{exit !(z>0.5)}'; then ok=yes; break; fi
  sleep 4
done
[ "$ok" = "no" ] && { echo "⛔ 起飞失败"; cleanup; exit 1; }
cat > $OUT/meta.yaml <<EOF
world: $WORLD_NAME
world_path: $WORLD_PATH
policy: $POLICY
goals: "$GOALS"
started: $(date -Iseconds)
spawn: "${SPAWN:-0.0,0.0,0.0}"
EOF
sleep 3
T0=$(date +%s)
timeout 900 python3 $ROOT/scripts/fly_goal_sequence.py \
    --goals "$GOALS" --laps 1 --goal-timeout 45 --stuck-timeout 15 > $LOG/fly.log 2>&1
T1=$(date +%s)
echo "flight_wall_s: $((T1-T0))" >> $OUT/meta.yaml
cleanup
grep -oP "sequence done — reached=\K[0-9]+" $LOG/fly.log | tail -1 | sed 's/^/reached=/'

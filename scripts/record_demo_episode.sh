#!/bin/bash
# 演示录像：跑一条闭环 episode，同时录第三人称跟随相机 + 机载前视相机（⛔ 只作演示，不进任何判定：
#   录像会增加渲染负载，Q0 率可能偏高，见 51_issues.md 2026-12-02）。
#   bash scripts/record_demo_episode.sh <world_short> <world_path> <out_dir> "<goals>" <policy>
# 参数与 run_closed_loop_episode.sh 相同；额外输出 <out_dir>/demo.bag
#   （/chase_cam/image_raw/compressed、/camera/color/image_raw/compressed、/CERLAB/quadcopter/odom）。
# 视频由 kd_uav/eval/render_demo_video.py 离线从 demo.bag 渲染。只录仿真画面，不录桌面。
source /home/l/uav_kd_project/scripts/ros_env.sh
set -u
ROOT=/home/l/uav_kd_project
OUT=$3
case "$OUT" in /*) ;; *) OUT=$ROOT/$OUT ;; esac
mkdir -p $OUT/_logs

bash $ROOT/scripts/run_closed_loop_episode.sh "$1" "$2" "$OUT" "$4" "$5" &
RUNNER=$!

# 仿真起来后生成跟随相机
timeout 200 bash -c 'until rostopic list 2>/dev/null | grep -q "/CERLAB/quadcopter/odom"; do sleep 2; done' \
  || { echo "⛔ 仿真没起来"; wait $RUNNER; exit 1; }
python3 $ROOT/ros_ws/src/uav_kd_eval_tools/scripts/chase_cam.py _back:=2.5 _up:=4.0 _pitch:=1.0 \
  > $OUT/_logs/chase_cam.log 2>&1 &
CHASE=$!

# 任务下发开始时开录，结束时停录
until pgrep -f fly_goal_sequence.py > /dev/null; do
  kill -0 $RUNNER 2>/dev/null || { echo "⛔ episode 在开飞前结束"; kill $CHASE 2>/dev/null; exit 1; }
  sleep 1
done
rosbag record -O $OUT/demo.bag /chase_cam/image_raw/compressed /camera/color/image_raw/compressed \
  /CERLAB/quadcopter/odom __name:=demo_rec > $OUT/_logs/rosbag.log 2>&1 &
while pgrep -f fly_goal_sequence.py > /dev/null; do sleep 1; done
rosnode kill /demo_rec > /dev/null 2>&1
sleep 3
kill -INT $CHASE 2>/dev/null
wait $RUNNER
ls -la $OUT/demo.bag

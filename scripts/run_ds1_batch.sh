#!/bin/bash
# ds1 批量采集：spec 每行 "episode|world 名|world 路径|目标序列"（由 kd_uav/eval/make_ds1_goal_sequences.py 生成）
#   bash scripts/run_ds1_batch.sh configs/data/ds1_batch1_spec.txt
# 写到 data/raw/ds1/<episode>/；已有 meta.yaml 的跳过（续跑安全）。
# 仿真 / 起飞失败（没存任何帧）原地重试最多 2 次；飞完但验收不过的由人工按 ds1 标准顺延编号重采，不在这里覆盖。
# 教师配置固定 gp=off、rrt_timeout=0.1、单圈（T17）。⚠️ 不要在 conda 激活状态下直接跑 ROS（collect 脚本内部会 deactivate）。
ROOT=/home/l/uav_kd_project
SPEC=$1
N=$(grep -c . "$SPEC"); i=0
while IFS='|' read -r ep world wpath goals; do
  [ -z "$ep" ] && continue
  i=$((i+1))
  if [ -f $ROOT/data/raw/ds1/$ep/meta.yaml ]; then echo "[$i/$N] skip $ep"; continue; fi
  for try in 1 2 3; do
    echo "[$i/$N] ########## $ep (try $try) $(date +%H:%M:%S)"
    timeout 1200 bash $ROOT/scripts/collect_layers_episode.sh "$world" "$wpath" "ds1/$ep" "$goals" false 0.1 1 2>&1 \
      < /dev/null | grep -E "reached=|shutdown|⛔" | sed 's/^/  /'
    [ -f $ROOT/data/raw/ds1/$ep/meta.yaml ] && break
  done
done < "$SPEC"
echo "===== ds1 batch 完成 $(date +%H:%M:%S) ====="

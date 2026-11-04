#!/bin/bash
# T18 / T22 / T23 批量：每条一行 "标签|world 名|world 路径|目标序列|轮数"，全部用分层采集节点、gp=off（T17 定）
#   bash scripts/run_pre_ds1_batch.sh <spec.txt>
# episode 命名沿用 ds0_probe__<地图族>-<变体>__<标签>-r<NN>；已存在 meta.yaml 的跳过
ROOT=/home/l/uav_kd_project
SPEC=$1
while IFS='|' read -r tag world wpath goals rounds; do
  [ -z "$tag" ] && continue
  for r in $(seq 1 $rounds); do
    ep="ds0_probe__${world//_/-}__${tag}-r$(printf %02d $r)"
    if [ -f $ROOT/data/raw/$ep/meta.yaml ]; then echo "skip $ep"; continue; fi
    echo "########## $ep"
    timeout 1200 bash $ROOT/scripts/collect_layers_episode.sh "$world" "$wpath" "$ep" "$goals" false 0.1 1 2>&1 \
      | grep -E "reached=|shutdown|⛔" | sed 's/^/  /'
  done
done < "$SPEC"
echo "===== batch 完成 ====="

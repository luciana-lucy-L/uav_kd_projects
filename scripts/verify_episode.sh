#!/bin/bash
# 验收一条 episode：落盘是否完整、非零、各文件行数是否对齐
EP=${1:?用法: bash scripts/verify_episode.sh <episode_id>}
D=/home/l/uav_kd_project/data/raw/$EP
[ -d "$D" ] || { echo "⛔ 目录不存在: $D"; exit 1; }
echo "========== $EP =========="
NIMG=$(ls $D/images 2>/dev/null | wc -l)
echo "图像帧数        : $NIMG"
for f in ctrl_body ctrl_world traj_body traj_world odom pose goal; do
  n=$([ -f "$D/$f.csv" ] && echo $(( $(wc -l < $D/$f.csv) - 1 )) || echo "缺失")
  printf "%-16s: %s\n" "$f.csv" "$n"
done
echo "--- metadata ---"
grep -E "^world|^total_frames|^n_goals" $D/metadata.yaml 2>/dev/null
grep -A9 "^qc:" $D/metadata.yaml 2>/dev/null
echo "--- 判定 ---"
if [ "$NIMG" -eq 0 ]; then
  echo "⛔ 失败：零帧（与 ep_v2_fp1_001 同症）"
elif [ "$NIMG" -lt 200 ]; then
  echo "⚠️ 帧数偏少（$NIMG）"
else
  NC=$(( $(wc -l < $D/ctrl_body.csv) - 1 ))
  if [ "$NIMG" -eq "$NC" ]; then echo "✅ 通过：$NIMG 帧，图像与 CSV 行数一致"
  else echo "⚠️ 图像 $NIMG 与 ctrl_body $NC 不一致"; fi
  GZ=$(awk -F, 'NR>1 && $7!=0 {c++} END{print c+0}' $D/goal.csv 2>/dev/null)
  echo "goal_dx_b 非零帧: ${GZ:-?}  （为 0 说明目标没记上）"
fi
du -sh $D 2>/dev/null

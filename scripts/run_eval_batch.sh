#!/bin/bash
# 闭环评测批量：任务 spec × policy × N 次重复 → results/deployment/<exp>/<task>__r<NN>/（续跑安全：有 meta.yaml 里 flight_wall_s 的跳过）
#   bash scripts/run_eval_batch.sh <exp> <spec> <policy> <n_repeat>
#   spec 每行 "task|world_short|world_path|goals[|spawn]"（与 ds1 采集 spec 同格式，第一列当任务名；
#   可选第 5 列 spawn="x,y,yaw" 指定出生位姿，2026-12-20 R5-T0 加）
#   policy = teacher | straight | runs/<exp>/<run>
# 仿真器 Q0 故障（位姿突变 (0,0,0)，51_issues）的 episode 移到 <out>.glitchN 留档后重跑，每条最多 3 次。
# 例（冒烟）：bash scripts/run_eval_batch.sh smoke_teacher configs/eval/smoke_spec.txt teacher 1
ROOT=/home/l/uav_kd_project
EXP=$1; SPEC=$2; POLICY=$3; N=${4:-1}
while IFS='|' read -r task world wpath goals spawn; do
  [ -z "$task" ] && continue
  for r in $(seq -f "%02g" 1 $N); do
    OUT=$ROOT/results/deployment/$EXP/${task}__r$r
    if grep -q flight_wall_s $OUT/meta.yaml 2>/dev/null; then echo "skip $OUT"; continue; fi
    for try in 1 2 3; do
      echo "##### $task r$r (try $try) $(date +%H:%M:%S)"
      SPAWN="$spawn" timeout 1500 bash $ROOT/scripts/run_closed_loop_episode.sh "$world" "$wpath" "$OUT" "$goals" "$POLICY" < /dev/null
      grep -q flight_wall_s $OUT/meta.yaml 2>/dev/null || { rm -rf $OUT; continue; }   # 起不来 / 起飞失败：没飞，不留
      if /home/l/miniconda3/envs/dbc241/bin/python -c "
import csv, sys; sys.path.insert(0, '$ROOT/kd_uav/eval')
from closed_loop_metrics import sim_glitch
sys.exit(0 if sim_glitch(list(csv.DictReader(open('$OUT/S_state/pose.csv')))) is not None else 1)"; then
        g=1; while [ -e $OUT.glitch$g ]; do g=$((g+1)); done   # 续跑时不覆盖已有的 glitch 留档（2026-12-16）
        echo "  ⚠️ 仿真器 Q0 故障 → $OUT.glitch$g，重跑"; mv $OUT $OUT.glitch$g; continue
      fi
      break
    done
  done
done < "$SPEC"
echo "===== eval batch $EXP 完成 $(date +%H:%M:%S) ====="

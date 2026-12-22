#!/bin/bash
# 视频 C（2026-12-20，用户「全部做完」）：学生相机演示录像，⛔ 只作演示，不进任何判定。
# 两个关键场景 × {干净, 模糊 4 px}，种子 0，每个 1 次：
#   E17 原任务第一个障碍：CtrlKD 干净 vs 模糊；E21 短腿走廊 C2：TrajKD（走廊训练）干净 vs 模糊。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda deactivate 2>/dev/null
D=results/deployment/demo_c
EA=$(cat configs/eval/ea_seen_site_spec.txt); C2=$(cat configs/eval/c2_corridor_short_spec.txt)
run(){ IFS='|' read -r _ ws wp g <<< "$2"; echo "##### $1 $(date +%H:%M:%S)"; bash scripts/record_demo_episode.sh $ws $wp $D/$1 "$g" $3; }
run ea_ctrl_clean "$EA" runs/r2_arms_9k/ctrl_s0
run ea_ctrl_blur3 "$EA" runs/r3_perturb/ctrl_blur3_s0
run c2_traj_clean "$C2" runs/c3_ds1c/traj_s0
run c2_traj_blur3 "$C2" runs/c4_perturb/traj_blur3_s0
echo "===== DEMO C FLIGHTS DONE $(date) ====="
V=results/figures/report_site/media
for n in ea_ctrl_clean:clean ea_ctrl_blur3:blur:3 c2_traj_clean:clean c2_traj_blur3:blur:3; do
  e=${n%%:*}; p=${n#*:}
  case $e in ea_*) t="CtrlKD s0 | floorplan2, E-a' 6-leg task";; *) t="TrajKD (corridor-trained) s0 | corridor C2 short-leg task";; esac
  [ -f $D/$e/demo.bag ] && /usr/bin/python3 kd_uav/eval/render_demo_video.py --ep $D/$e --perturb $p \
    --title "$t | input: $p" --out $V/$e.mp4
done
echo "===== DEMO C ALL DONE $(date) ====="

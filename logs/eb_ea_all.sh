#!/bin/bash
# 串行总控：等 E-b′ 训练结束 → E-a′ 静态 → E-a′ 动态（评测不与训练并行）
cd /home/l/uav_kd_project
while pgrep -f "logs/eb_run.sh" >/dev/null; do sleep 30; done
echo "E-b′ 结束 $(date)"; tail -3 logs/eb_run.log
bash logs/ea_run.sh > logs/ea_run.log 2>&1
bash logs/ea_dyn_run.sh > logs/ea_dyn_run.log 2>&1
echo "===== ALL DONE $(date) ====="

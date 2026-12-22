#!/bin/bash
# R5-T0 PB（2026-12-20，R5-D14）：迷你 DAgger 一轮。学生 c3 traj_s0 + 影子教师（目标重发 2 Hz）飞 16 条训练目标序列
# → 重打标签（×4）并入 ds1c → 训 traj s0 → 探针两段各 8 次。训练与评测串行。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda deactivate 2>/dev/null
O=/home/l/uav_kd_project/data/raw/dagger_r1
while IFS='|' read -r ep world wpath goals note; do
  [ -z "$ep" ] && continue
  for try in 1 2; do
    echo "##### $ep (try $try) $(date +%T)"
    timeout 1200 bash scripts/run_shadow_episode.sh $world $wpath $ep "$goals" runs/c3_ds1c/traj_s0 $O
    W=$(grep -oP "flight_wall_s: \K[0-9]+" $O/$ep/meta_shadow.yaml 2>/dev/null || echo 9999)
    # 仿真钟冻结（S0b 见过一次：位姿停在 13 s，飞行挂满 900 s）⇒ 记 glitch 重飞
    if [ "$W" -ge 890 ] || [ ! -s $O/$ep/shadow_plan.bag ]; then echo "⚠️ glitch $ep wall=$W"; mv $O/$ep $O/$ep.glitch$try; else break; fi
  done
done < configs/data/r5_dag1_spec.txt
for e in $O/dag1__*; do case $e in *.glitch*) ;; *) /usr/bin/python3 kd_uav/eval/shadow_check.py --dump $e ;; esac; done
conda activate dbc241
python kd_uav/eval/shadow_check.py $(ls -d $O/dag1__* | grep -v glitch)
python kd_uav/datasets/build_dagger_processed.py --base data/processed/ds1c --dagger $O --out data/processed/ds1c_dag1 --repeat 4 || exit 1
python kd_uav/train/train_ds1_arms.py --arm traj --seed 0 --processed data/processed/ds1c_dag1 --exp r5_dag1 || exit 1
tail -1 runs/r5_dag1/traj_s0/train_log.csv
conda deactivate
bash scripts/run_eval_batch.sh r5pb_dag_s0 configs/eval/r5_probe3_spec.txt runs/r5_dag1/traj_s0 8
echo "===== R5PB ALL DONE $(date) ====="

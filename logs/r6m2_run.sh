#!/bin/bash
# R6 计划二 M2（R6-D7/D8，2026-12-25；R6-D4 诊断选中 M2：训练集离边缘 < 0.6 m 的帧只有 0.35% < 2%）
# 等计划一（logs/r6p1_run.sh）全部飞完 → 采集 16 条近边缘教师示范（configs/data/r6_edge_spec.txt）→ 清洗 + 验收（exp ds1_r6e）
# → 建 data/processed/ds1e（ds1c 全部 + 近边缘）→ L5 标签 → 训 TrajKD s0–s4（exp r6_m2，与 c3_ds1c 同一脚本同一超参）
# → 筛查（恢复关闭）：教师 2 次 / 段先验探针有效性；基线 c3_ds1c 与 M2 每模型 3 段 × 8 次，同一种子内交错
cd /home/l/uav_kd_project
until grep -q "R6 P1 ALL DONE" logs/r6p1_run.log; do sleep 120; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
bash scripts/run_ds1_batch.sh configs/data/r6_edge_spec.txt
echo "===== M2 COLLECT DONE $(date) ====="
conda activate dbc241
EPS=$(cut -d'|' -f1 configs/data/r6_edge_spec.txt | while read e; do [ -f data/raw/ds1/$e/meta.yaml ] && echo $e; done)
python kd_uav/eval/t21_cleaning.py --exp ds1_r6e --raw-root data/raw/ds1 --episodes $EPS || exit 1
python kd_uav/eval/ds1_acceptance.py --exp ds1_r6e --episodes $EPS || exit 1
python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1 ds1_batch2 ds1_batch2b ds1_c3 ds1_r6e --out-root data/processed/ds1e --results-root results || exit 1
NE=$(grep -c "__r6[0-9]," data/processed/ds1e/manifest.csv); echo "edge episodes in ds1e: $NE"
[ "$NE" -ge 8 ] || { echo "too few edge episodes passed"; exit 1; }
python kd_uav/datasets/build_ds1_ctrl_labels.py --processed data/processed/ds1e || exit 1
for s in 0 1 2 3 4; do
  python kd_uav/train/train_ds1_arms.py --arm traj --seed $s --processed data/processed/ds1e --exp r6_m2 || exit 1
  tail -1 runs/r6_m2/traj_s$s/train_log.csv | grep -q nan && { echo "NaN in traj_s$s"; exit 1; }
done
echo "===== M2 TRAIN DONE $(date) ====="
python kd_uav/eval/r6_edge_diag.py --exp r6_m2_diag --processed data/processed/ds1e --only h2 --train-cfg runs/r6_m2/traj_s0/config.yaml > logs/r6m2_h2.log 2>&1
conda deactivate
P=configs/eval/r6_probe_spec.txt
bash scripts/run_eval_batch.sh r6s_teacher $P teacher 2
for s in 0 1 2 3 4; do
  bash scripts/run_eval_batch.sh r6s_base_s$s $P runs/c3_ds1c/traj_s$s 8
  bash scripts/run_eval_batch.sh r6s_m2_s$s   $P runs/r6_m2/traj_s$s 8
  echo "===== R6S seed $s DONE $(date) ====="
done
echo "===== R6 M2 SCREEN DONE $(date) ====="

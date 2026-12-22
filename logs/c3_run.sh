#!/bin/bash
# R4-C3（2026-12-19，用户：增加走廊地图）：等 c12_run.sh 完成后串行。
# 采集走廊 24 条 train（configs/data/ds1_c3_spec.txt）→ 清洗 + 验收（exp ds1_c3）→ 建 data/processed/ds1c（ds1 全部 + 走廊；ds1 本身不动）
# → L5 标签 → 训 TrajKD / CtrlKD × s0,s1（exp c3_ds1c，与 cp_9k / r2_arms_9k 同一脚本同一超参）→ 飞 C1 / C2（各 3）+ E-a′（5，查遗忘）。
cd /home/l/uav_kd_project
until grep -q "C12 ALL DONE" logs/c12_run.log; do sleep 120; done
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
bash scripts/run_ds1_batch.sh configs/data/ds1_c3_spec.txt
echo "===== C3 COLLECT DONE $(date) ====="
conda activate dbc241
EPS=$(cut -d'|' -f1 configs/data/ds1_c3_spec.txt | while read e; do [ -f data/raw/ds1/$e/meta.yaml ] && echo $e; done)
python kd_uav/eval/t21_cleaning.py --exp ds1_c3 --raw-root data/raw/ds1 --episodes $EPS || exit 1
python kd_uav/eval/ds1_acceptance.py --exp ds1_c3 --episodes $EPS || exit 1
NP=$(awk -F, 'NR>1 && $12==1' results/tables/ds1_c3/acceptance.csv | wc -l)
echo "acceptance lines with pass: $NP"
python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1 ds1_batch2 ds1_batch2b ds1_c3 --out-root data/processed/ds1c --results-root results || exit 1
NC=$(grep -c "train,corridor" data/processed/ds1c/manifest.csv); echo "corridor train episodes in ds1c: $NC"
[ "$NC" -ge 6 ] || { echo "too few corridor episodes passed"; exit 1; }
python kd_uav/datasets/build_ds1_ctrl_labels.py --processed data/processed/ds1c || exit 1
for a in traj ctrl; do for s in 0 1; do
  python kd_uav/train/train_ds1_arms.py --arm $a --seed $s --processed data/processed/ds1c --exp c3_ds1c || exit 1
  tail -1 runs/c3_ds1c/${a}_s$s/train_log.csv | grep -q nan && { echo "NaN in ${a}_s$s"; exit 1; }
done; done
echo "===== C3 TRAIN DONE $(date) ====="
conda deactivate
for s in 0 1; do for a in traj ctrl; do
  bash scripts/run_eval_batch.sh c3_c1_${a}_s$s configs/eval/c1_corridor_static_spec.txt runs/c3_ds1c/${a}_s$s 3
  bash scripts/run_eval_batch.sh c3_c2_${a}_s$s configs/eval/c2_corridor_short_spec.txt runs/c3_ds1c/${a}_s$s 3
  bash scripts/run_eval_batch.sh c3_ea_${a}_s$s configs/eval/ea_seen_site_spec.txt runs/c3_ds1c/${a}_s$s 5
done; done
conda activate dbc241
for s in 0 1; do for a in traj ctrl; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp c3_c1_${a}_s$s --episodes results/deployment/c3_c1_${a}_s$s/* --reference results/deployment/g1_teacher/g1_corridor_static* --glitch-rule $r
  python kd_uav/eval/closed_loop_metrics.py --exp c3_c2_${a}_s$s --episodes results/deployment/c3_c2_${a}_s$s/* --reference results/deployment/c2_teacher/* --glitch-rule $r
  python kd_uav/eval/closed_loop_metrics.py --exp c3_ea_${a}_s$s --episodes results/deployment/c3_ea_${a}_s$s/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done; done
echo "===== C3 ALL DONE $(date) ====="

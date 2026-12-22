#!/bin/bash
# 2026-12-08：E-b″（manifest 过滤、每组 4 条留出，§6.4 判据不变）→ E-a′ 补种子 s3/s4（仅静态，判定用）→ 5 种子判定
# 串行：训练全部结束后才启动仿真；E-b″ 开环评测在仿真之前跑完
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh; conda activate dbc241
H=results/tables/eb2_holdout
for s in 0 1; do
  python kd_uav/train/train_ds1_traj.py --exp eb2_holdout_9k --per-variant 99 --batches all --steps 9000 --seed $s \
    --near-dup results/tables/ds1_all_c3/nn_val.csv --exclude-file $H/holdout_all.txt || exit 1
done
python kd_uav/eval/g1_split_detour.py --exp eb2_holdout_detour --runs runs/eb2_holdout_9k/v99_s0 runs/eb2_holdout_9k/v99_s1 \
  --train-exclude $H/holdout_all.txt --holdout holdout_hi=$H/holdout_hi.txt holdout_lo=$H/holdout_lo.txt || exit 1
echo "===== EB2 DONE $(date) ====="
for s in 3 4; do
  python kd_uav/train/train_ds1_traj.py --exp ds1_lc_full_9k --per-variant 99 --batches all --steps 9000 --seed $s \
    --near-dup results/tables/ds1_all_c3/nn_val.csv || exit 1
done
echo "===== TRAIN S3 S4 DONE $(date) ====="
conda deactivate
for s in 3 4; do
  bash scripts/run_eval_batch.sh ea_v99s$s configs/eval/ea_seen_site_spec.txt runs/ds1_lc_full_9k/v99_s$s 3
done
conda activate dbc241
for r in exclude contact_fail; do
  for s in 3 4; do python kd_uav/eval/closed_loop_metrics.py --exp ea_v99s$s --episodes results/deployment/ea_v99s$s/* \
      --reference results/deployment/ea_teacher/* --glitch-rule $r; done
  python kd_uav/eval/g1_verdict.py --rule $r --teacher ea_teacher --null ea_straight \
    --student ea_v99s0 ea_v99s1 ea_v99s2 ea_v99s3 ea_v99s4 > results/tables/ea_verdict/verdict_${r}_5seed.txt
done
echo "===== ALL DONE $(date) ====="

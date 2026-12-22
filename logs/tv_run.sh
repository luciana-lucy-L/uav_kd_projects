#!/bin/bash
# R3-D10 判别实验（2026-12-18）：trajv = L4 路径标签差分成增量序列（L4 知识 + 速度式输出，积分部署）。
# 训练 s0,s1（MNv2-1.0 预训练，9000 步）→ 干净 + noise:2 / blur:3 / dark:2 × 5 次。它也在扰动下显著退化 ⇒ CtrlKD 的脆弱来自输出形式；不退化 ⇒ 来自 L5 知识。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
for s in 0 1; do python kd_uav/train/train_ds1_arms.py --arm trajv --seed $s || exit 1; done
for s in 0 1; do for t in noise2 blur3 dark2; do
  d=runs/r3_perturb/trajv_${t}_s$s; mkdir -p $d; src=runs/r2_arms_9k/trajv_s$s
  lv=$(echo $t | sed 's/\([a-z]*\)\([0-9]\)/\1:\2/')
  grep -v "^perturb:\|^note:" $src/config.yaml > $d/config.yaml; printf "perturb: %s\nnote: 'R3-D10: %s 原模型，部署时输入扰动 %s'\n" $lv $src $lv >> $d/config.yaml
  ln -sf /home/l/uav_kd_project/$src/model.pt $d/model.pt
done; done
echo "===== TV TRAIN DONE $(date) ====="
conda deactivate
for s in 0 1; do bash scripts/run_eval_batch.sh r2_ea_trajv_s$s configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/trajv_s$s 5; done
for t in noise2 blur3 dark2; do for s in 0 1; do
  bash scripts/run_eval_batch.sh r3_ea_trajv_${t}_s$s configs/eval/ea_seen_site_spec.txt runs/r3_perturb/trajv_${t}_s$s 5
done; done
conda activate dbc241
for e in r2_ea_trajv_s0 r2_ea_trajv_s1 r3_ea_trajv_{noise2,blur3,dark2}_s{0,1}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
echo "===== TV ALL DONE $(date) ====="

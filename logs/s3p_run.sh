#!/bin/bash
# R3-D13（2026-12-19）：鲁棒性主结论补第 4 个种子 s3。训练 ctrl / joint / bc s3（不与仿真并行）→ 干净（ctrl / jointT / bc；TrajKD s3 干净 = ea_v99s3 已有）→ 四臂 × {noise:2, blur:3, dark:2} × 5 次。
cd /home/l/uav_kd_project
source /home/l/miniconda3/etc/profile.d/conda.sh
conda activate dbc241
for a in ctrl joint bc; do
  python kd_uav/train/train_ds1_arms.py --arm $a --seed 3 || exit 1
  tail -1 runs/r2_arms_9k/${a}_s3/train_log.csv | grep -q nan && { echo "NaN in ${a}_s3"; exit 1; }
done
mkdir -p runs/r2_arms_9k/joint_s3_trajhead
(echo "# 2026-12-19：与 joint_s3 同一模型（model.pt 为软链接），只改部署头为路径头（R2-D14）"; echo "deploy_head: traj"; cat runs/r2_arms_9k/joint_s3/config.yaml) > runs/r2_arms_9k/joint_s3_trajhead/config.yaml
ln -sf ../joint_s3/model.pt runs/r2_arms_9k/joint_s3_trajhead/model.pt
for t in noise2 blur3 dark2; do for a in ctrl traj jointT bc; do
  case $a in traj) src=runs/ds1_lc_full_9k/v99_s3;; jointT) src=runs/r2_arms_9k/joint_s3;; *) src=runs/r2_arms_9k/${a}_s3;; esac
  d=runs/r3_perturb/${a}_${t}_s3; mkdir -p $d
  lv=$(echo $t | sed 's/\([a-z]*\)\([0-9]\)/\1:\2/')
  grep -v "^perturb:\|^note:\|^deploy_head:" $src/config.yaml > $d/config.yaml
  printf "perturb: %s\nnote: 'R3-D13: %s 原模型，部署时输入扰动 %s'\n" $lv $src $lv >> $d/config.yaml
  [ $a = jointT ] && echo "deploy_head: traj" >> $d/config.yaml
  ln -sf /home/l/uav_kd_project/$src/model.pt $d/model.pt
done; done
echo "===== S3P TRAIN DONE $(date) ====="
conda deactivate
bash scripts/run_eval_batch.sh r2_ea_ctrl_s3 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/ctrl_s3 5
bash scripts/run_eval_batch.sh r2_ea_jointT_s3 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/joint_s3_trajhead 5
bash scripts/run_eval_batch.sh r2_ea_bc_s3 configs/eval/ea_seen_site_spec.txt runs/r2_arms_9k/bc_s3 5
for t in noise2 blur3 dark2; do for a in ctrl traj jointT bc; do
  bash scripts/run_eval_batch.sh r3_ea_${a}_${t}_s3 configs/eval/ea_seen_site_spec.txt runs/r3_perturb/${a}_${t}_s3 5
done; done
conda activate dbc241
for e in r2_ea_{ctrl,jointT,bc}_s3 r3_ea_{ctrl,traj,jointT,bc}_{noise2,blur3,dark2}_s3; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference results/deployment/ea_teacher/* --glitch-rule $r
done; done
echo "===== S3P ALL DONE $(date) ====="

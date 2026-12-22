#!/bin/bash
# R4-C4（2026-12-20）：走廊鲁棒性复现。用法 bash logs/c4_run.sh c1|c2。C3 走廊训练模型 × s0,s1 × {干净补 2 次, 模糊 4 px 5 次} = 28 次。
cd /home/l/uav_kd_project
T=$1; S=configs/eval/${T}_corridor_$([ $T = c1 ] && echo static || echo short)_spec.txt
R=$([ $T = c1 ] && echo "results/deployment/g1_teacher/g1_corridor_static*" || echo "results/deployment/c2_teacher/*")
source /home/l/miniconda3/etc/profile.d/conda.sh
conda deactivate 2>/dev/null
for s in 0 1; do for a in ctrl traj; do
  bash scripts/run_eval_batch.sh c4_${T}_${a}_clean_s$s $S runs/c3_ds1c/${a}_s$s 2
  bash scripts/run_eval_batch.sh c4_${T}_${a}_blur3_s$s $S runs/c4_perturb/${a}_blur3_s$s 5
done; done
conda activate dbc241
for e in c4_${T}_{ctrl,traj}_{clean,blur3}_s{0,1}; do for r in exclude contact_fail; do
  python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --reference $R --glitch-rule $r
done; done
python kd_uav/eval/c4_verdict.py $T
echo "===== C4 ALL DONE $(date) ====="

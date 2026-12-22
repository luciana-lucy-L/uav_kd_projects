#!/usr/bin/env python3
"""g1_split_detour.py — G1 不通过后的原因诊断（41_diagnostics §6，2026-12-07）
同一路点学生在 train / val / test(走廊) 上的开环表现，只看 detour 帧（教师标签偏离目标射线 > DETOUR_M）：
  latR       = 预测最大横向偏离 / 标签最大横向偏离（学生「绕得够不够」），帧中位数 + episode 级 bootstrap 95% CI
  side_agree = 最大横向偏离的符号与标签一致的比例（绕障侧别）
  另报全部帧 ADE、detour_ADE 及直飞基线。
用法（conda dbc241）：
  python kd_uav/eval/g1_split_detour.py --exp g1_split_detour --runs runs/ds1_lc_full_9k/v99_s0 runs/ds1_lc_full_9k/v99_s1
输出：results/tables/<exp>/split_detour.csv
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from kd_uav.datasets.ds1_dataset import Ds1Dataset, read_manifest  # noqa: E402
from kd_uav.eval.ds1_learning_curve import DETOUR_M, lateral_dev  # noqa: E402
from kd_uav.models.goal_traj_policy import GoalTrajPolicy  # noqa: E402
from kd_uav.train.train_ds1_traj import predict, train_subset  # noqa: E402


def signed_lat(traj, goal):
    g = goal[:, :2] / np.linalg.norm(goal[:, :2], axis=1, keepdims=True)
    c = traj[..., 0] * g[:, None, 1] - traj[..., 1] * g[:, None, 0]
    return c[np.arange(len(c)), np.abs(c).argmax(1)]


def ade(p, t, m):
    return float(np.linalg.norm(p[m][..., :2] - t[m][..., :2], axis=-1).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='g1_split_detour')
    ap.add_argument('--runs', nargs='+', required=True)
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--n-boot', type=int, default=2000)
    ap.add_argument('--train-exclude', default=None, help='从 train split 剔除的 episode 列表文件（E-b′）')
    ap.add_argument('--holdout', nargs='*', default=[], help='NAME=FILE，额外报告的留出组（E-b′）')
    args = ap.parse_args()

    man = read_manifest(args.processed)
    tr_eps = train_subset(args.processed, 99, 'all')
    if args.train_exclude:
        excl = set(Path(args.train_exclude).read_text().split())
        tr_eps = [e for e in tr_eps if e not in excl]
    splits = dict(train=tr_eps,
                  val=[m['episode'] for m in man if m['split'] == 'val'],
                  test_static=[m['episode'] for m in man if m['split'] == 'test' and 'static' in m['variant']],
                  test_dyn9=[m['episode'] for m in man if m['split'] == 'test' and 'dyn9' in m['variant']])
    for h in args.holdout:
        name, f = h.split('=', 1)
        splits[name] = Path(f).read_text().split()
    tr = Ds1Dataset(args.processed, tr_eps)
    arc = np.linalg.norm(tr.traj[..., :2], axis=-1).mean(0)
    dev = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    models = {}
    for rd in args.runs:
        m = GoalTrajPolicy().to(dev)
        m.load_state_dict(torch.load(Path(rd) / 'model.pt', map_location=dev, weights_only=True))
        models[Path(rd).name] = m

    rng = np.random.default_rng(0)
    rows = []
    for s, eps in splits.items():
        ds = tr if s == 'train' else Ds1Dataset(args.processed, eps)
        g = ds.goal[:, :2] / np.linalg.norm(ds.goal[:, :2], axis=1, keepdims=True)
        st = np.zeros_like(ds.traj)
        st[..., :2] = g[:, None, :] * np.minimum(arc[None, :], ds.goal_dist[:, None])[..., None]
        lat_t = lateral_dev(ds.traj, ds.goal)
        det = lat_t > DETOUR_M
        epi = np.array([k[0] for k in ds.keys])
        ue = list(np.unique(epi[det]))
        allm = np.ones(len(ds), bool)
        for name, model in models.items():
            p = predict(model, ds, dev)
            r = lateral_dev(p, ds.goal) / np.maximum(lat_t, 1e-6)
            per = {e: r[det & (epi == e)] for e in ue}
            bs = [np.median(np.concatenate([per[e] for e in rng.choice(ue, len(ue))])) for _ in range(args.n_boot)]
            side = np.sign(signed_lat(p, ds.goal)) == np.sign(signed_lat(ds.traj, ds.goal))
            a, b = ade(p, ds.traj, det), ade(st, ds.traj, det)
            rows.append(dict(split=s, run=name, n=len(ds), n_detour=int(det.sum()), n_ep_detour=len(ue),
                             ADE=round(ade(p, ds.traj, allm), 3), ADE_straight=round(ade(st, ds.traj, allm), 3),
                             detour_ADE=round(a, 3), detour_ADE_straight=round(b, 3), detour_skill=round(1 - a / b, 2),
                             latR=round(float(np.median(r[det])), 2),
                             latR_lo=round(float(np.percentile(bs, 2.5)), 2),
                             latR_hi=round(float(np.percentile(bs, 97.5)), 2),
                             side_agree=round(float(side[det].mean()), 2)))
            print(rows[-1])
    out = Path(args.results_root) / 'tables' / args.exp
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'split_detour.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print('→', out / 'split_detour.csv')


if __name__ == '__main__':
    main()

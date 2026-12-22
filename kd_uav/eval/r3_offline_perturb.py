#!/usr/bin/env python3
"""
r3_offline_perturb.py — R3 离线鲁棒性矩阵（2026-12-17，R3-D1）：臂 × 扰动种类 × 严重度。

指标沿用 r2_arms_offline.py（同一路点换算、同一 F）：E1、latR；另加
  dP1：同一帧扰动前后 τ=1 s 计划位置的位移中位数（m）——不依赖标签，只看扰动让策略「改主意」多少。
注意（R2-D23）：离线留出指标不预测闭环（从头训练模型离线更好、闭环崩溃）⇒ 本矩阵只用于挑选闭环扰动的严重度，不作结论。
用法（conda dbc241）：python kd_uav/eval/r3_offline_perturb.py --exp r3_offline_perturb --split test_static --runs arm:run_dir[:head] ...
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_dataset import Ds1Dataset, read_manifest  # noqa: E402
from kd_uav.eval.perturb import KINDS, apply  # noqa: E402
from kd_uav.eval.r2_arms_offline import SPP_TRAJ, TAUS, plan_pos, predict, score  # noqa: E402
from kd_uav.models.goal_traj_policy import GoalTrajPolicy  # noqa: E402
from kd_uav.models.goal_arm_policy import CTRL_DT, DEPLOY_HEAD, arm_waypoints, make_arm_model  # noqa: E402
from kd_uav.train.train_ds1_arms import load_ctrl  # noqa: E402


def plans(model, ds, dev, arm, head):
    o = predict(model, ds, dev)
    wp = np.stack([arm_waypoints(arm, {k: v[i] for k, v in o.items()}, head) for i in range(len(ds))])
    return plan_pos(wp, CTRL_DT if head in ('ctrl', 'ctrl1') else SPP_TRAJ, TAUS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='r3_offline_perturb')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--split', default='test_static')
    ap.add_argument('--runs', nargs='+', required=True)
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    a = ap.parse_args()
    dev = torch.device(a.device)
    man = read_manifest(a.processed)
    eps = [m['episode'] for m in man if m['split'] == 'test' and 'static' in m['variant']] if a.split == 'test_static' \
        else [m['episode'] for m in man if m['split'] == a.split]
    ds = Ds1Dataset(a.processed, eps)
    F = load_ctrl(a.processed, eps)[2]
    clean_imgs = ds.imgs.copy()
    specs = ['clean'] + [f'{k}:{l}' for k in KINDS for l in (1, 2, 3)]
    rows = []
    for spec_run in a.runs:
        parts = spec_run.split(':')
        arm, run = parts[0], parts[1]
        cfg = yaml.safe_load(open(Path(run) / 'config.yaml')) or {}
        head = parts[2] if len(parts) > 2 else (cfg.get('deploy_head') or DEPLOY_HEAD[arm])
        model = make_arm_model(arm, width=float(cfg.get('width', 1.0)), arch=cfg.get('backbone', 'mnv2')) if cfg.get('arm') \
            else GoalTrajPolicy(pretrained=False)
        model.load_state_dict(torch.load(Path(run) / 'model.pt', map_location=dev))
        model.to(dev)
        P0 = None
        for sp in specs:
            ds.imgs = apply(clean_imgs, sp, np.random.default_rng(0))
            P = plans(model, ds, dev, arm, head)
            P0 = P if sp == 'clean' else P0
            dP1 = float(np.median(np.linalg.norm(P[:, 4] - P0[:, 4], axis=1)))
            rows.append(dict(run=Path(run).name, arm=arm, head=head, perturb=sp, dP1=round(dP1, 3), **score(P, F, ds.goal)))
            print(rows[-1], flush=True)
        ds.imgs = clean_imgs
    out = Path('results/tables') / a.exp
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f'{a.split}.csv', index=False)
    print('→', out / f'{a.split}.csv')


if __name__ == '__main__':
    main()

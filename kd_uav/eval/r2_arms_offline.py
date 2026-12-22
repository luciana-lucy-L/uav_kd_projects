#!/usr/bin/env python3
"""
r2_arms_offline.py — R2 四臂离线评测，各臂共用的可比指标（2026-12-08；红线：跨臂只比可比指标，不比 loss）

各臂输出先按**部署节点同一换算**变成机体系路点（kd_uav.models.goal_arm_policy.arm_waypoints），再按节点的速度规则
（v = 路点弧长 / (9·spp)，≤ 1.5 m/s；traj 头 spp = 0.178 s，ctrl 头 spp = 0.2 s）得到 τ 秒后的计划位置；
与**实际飞过的未来位移** F（ctrl_H10_dt200ms.npz，教师真实航迹，与任何一臂的标签都不同）比较。
  E1 / E2     ：τ = 1 s / 2 s 计划位置与实际位置的欧氏误差中位数（m）
  横向 = 相对「当前位置 → 目标」直线的有符号垂距（与 g1_split_detour.py 同口径），取 0.2–2 s 共 10 个点里绝对值最大者
  latR        ：绕障帧（实际最大横向 > 0.3 m）上 mean|计划最大横向| / mean|实际最大横向|；1 = 绕得和教师一样多，直飞 = 0
  side        ：绕障帧上最大横向符号一致的比例
  （2026-12-08 冒烟：按机头系横向算时直飞对照 latR 0.66、优于学生——机头不朝目标时直飞也有「横向」，指标无判别力，已改。）
另报直飞对照（朝目标、点距 0.133 m、spp 0.178，与部署节点的 straight 模式相同）。
用法（conda dbc241）：
  python kd_uav/eval/r2_arms_offline.py --exp r2_arms_offline \
     --runs traj:runs/ds1_lc_full_9k/v99_s0 traj:runs/ds1_lc_full_9k/v99_s1 ctrl:runs/r2_arms_9k/ctrl_s0 ...
输出：results/tables/<exp>/offline.csv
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
from kd_uav.models.goal_arm_policy import CTRL_DT, ctrl_to_waypoints, make_arm_model  # noqa: E402
from kd_uav.models.goal_traj_policy import GoalTrajPolicy  # noqa: E402
from kd_uav.train.train_ds1_arms import load_ctrl  # noqa: E402
from kd_uav.train.train_ds1_traj import train_subset  # noqa: E402

SPP_TRAJ, VMAX, STEP, DETOUR = 0.178, 1.5, 0.133, 0.3


def plan_pos(wp, spp, taus):
    """wp (N,10,≥2) → (N,len(taus),2)：节点 _publish 的弧长插值（起点 = 当前位置 = 原点）。"""
    N = len(wp)
    pts = np.concatenate([np.zeros((N, 1, 2)), wp[:, :, :2]], 1)
    seg = np.linalg.norm(np.diff(pts, axis=1), axis=-1)
    cum = np.concatenate([np.zeros((N, 1)), np.cumsum(seg, 1)], 1)
    v = np.minimum(seg[:, 1:].sum(1) / (spp * 9), VMAX)
    out = np.zeros((N, len(taus), 2))
    for j, tau in enumerate(taus):
        s = np.minimum(v * tau, cum[:, -1])
        for n in range(N):
            out[n, j, 0] = np.interp(s[n], cum[n], pts[n, :, 0])
            out[n, j, 1] = np.interp(s[n], cum[n], pts[n, :, 1])
    return out


@torch.no_grad()
def predict(model, ds, device, bs=128):
    model.eval()
    outs = []
    for s in range(0, len(ds), bs):
        img = torch.from_numpy(ds.imgs[s:s + bs]).to(device).permute(0, 3, 1, 2).float() / 255.0
        with torch.autocast('cuda', enabled=device.type == 'cuda'):
            o = model(img, torch.from_numpy(ds.goal[s:s + bs]).to(device))
        outs.append({'traj': o.float().cpu().numpy()} if torch.is_tensor(o) else {k: v.float().cpu().numpy() for k, v in o.items()})
    return {k: np.concatenate([o[k] for o in outs]) for k in outs[0]}


TAUS = CTRL_DT * np.arange(1, 11)   # 0.2 … 2.0 s，与 F 对齐


def max_lat(X, g):
    lat = X[..., 0] * g[:, None, 1] - X[..., 1] * g[:, None, 0]
    return lat[np.arange(len(lat)), np.abs(lat).argmax(1)]


def score(P, F, goal):
    g = goal[:, :2] / np.maximum(np.linalg.norm(goal[:, :2], axis=1, keepdims=True), 1e-6)
    e1, e2 = np.linalg.norm(P[:, 4] - F[:, 4], axis=1), np.linalg.norm(P[:, 9] - F[:, 9], axis=1)
    lp, lt = max_lat(P, g), max_lat(F, g)
    det = np.abs(lt) > DETOUR
    return dict(n=len(F), n_detour=int(det.sum()), E1=round(float(np.median(e1)), 3), E2=round(float(np.median(e2)), 3),
                latR=round(float(np.abs(lp[det]).mean() / np.abs(lt[det]).mean()), 3),
                side=round(float(np.mean(np.sign(lp[det]) == np.sign(lt[det]))), 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='r2_arms_offline')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--runs', nargs='+', required=True, help='arm:run_dir；arm=traj 且无 arm 配置时按 GoalTrajPolicy 加载')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()
    dev = torch.device(args.device)
    man = read_manifest(args.processed)
    splits = dict(train=train_subset(args.processed, 99, 'all'),
                  val=[m['episode'] for m in man if m['split'] == 'val'],
                  test_static=[m['episode'] for m in man if m['split'] == 'test' and 'static' in m['variant']],
                  test_dyn9=[m['episode'] for m in man if m['split'] == 'test' and 'dyn' in m['variant']])
    data = {k: (Ds1Dataset(args.processed, e), load_ctrl(args.processed, e)[2]) for k, e in splits.items()}
    rows = []
    for k, (ds, F) in data.items():
        d = np.maximum(ds.goal_dist, 1e-3)[:, None]
        s_ = np.minimum(STEP * np.arange(1, 11)[None], d)
        st = np.stack([ds.goal[:, :1] * s_, ds.goal[:, 1:2] * s_], -1)
        rows.append(dict(split=k, arm='straight', run='-', head='-', **score(plan_pos(st, SPP_TRAJ, TAUS), F, ds.goal)))
    for spec in args.runs:
        arm, run = spec.split(':', 1)
        cfgp = Path(run) / 'config.yaml'
        cfg = (yaml.safe_load(open(cfgp)) or {}) if cfgp.exists() else {}
        model = make_arm_model(arm, width=float(cfg.get('width', 1.0)), arch=cfg.get('backbone', 'mnv2')) if cfg.get('arm') else GoalTrajPolicy(pretrained=False)
        model.load_state_dict(torch.load(Path(run) / 'model.pt', map_location=dev))
        model.to(dev)
        for k, (ds, F) in data.items():
            o = predict(model, ds, dev)
            for head in o:
                wp = o['traj'] if head == 'traj' else np.stack([ctrl_to_waypoints(u) for u in o['ctrl']])
                P = plan_pos(wp, SPP_TRAJ if head == 'traj' else CTRL_DT, TAUS)
                rows.append(dict(split=k, arm=arm, run=Path(run).name, head=head, **score(P, F, ds.goal)))
                print(rows[-1])
    out = Path('results/tables') / args.exp
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / 'offline.csv', index=False)
    print('→', out / 'offline.csv')


if __name__ == '__main__':
    main()

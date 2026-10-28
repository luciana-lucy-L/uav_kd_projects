#!/usr/bin/env python3
"""
t10_conflict_geometry.py — T10：T9 的"矛盾配对"到底是什么矛盾？

T9 测出：训练集里视觉相似度 ≥0.95 的跨 episode 配对中，100% 的近邻是"直飞"。
T9 的解读是"**同一个位置**，教师这次转弯下次直行 → 决定权在目标点"。

⚠️ 这个解读有一个没验证的隐含前提：**那些配对真的在同一个物理位置。**
若配对实际相距很远（走廊不同段看起来一样），则矛盾来自**视觉混淆
（perceptual aliasing）**，不是目标歧义 —— 两者的修复手段完全不同：

| 矛盾的性质 | 判据 | 修复手段 |
|---|---|---|
| **目标歧义** | 同位姿（Δxy 小、Δyaw 小）却动作相反 | 必须加**目标向量**；任何只看环境的模态都救不了 |
| **视觉混淆** | 配对相距远 / 朝向不同 | 加**几何/位置信息**（地图、ESDF、位姿、时序）即可区分 |

本脚本对 T9 的每一个配对，用 `data/raw/<ep>/pose.csv` 算真实位姿差，给出两者的比例。

用法：
  conda activate dbc241
  python kd_uav/eval/t10_conflict_geometry.py --exp T10_conflict_geometry
"""

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.eval.t7_redundancy import extract_features, l2norm
from kd_uav.eval.t9_action_ambiguity import cross_episode_nn


def load_poses(dataset: Path):
    """sample_id -> (episode, frame, x, y, yaw)，位姿取自 data/raw 的 pose.csv"""
    man = {}
    with open(dataset / 'manifest.csv') as f:
        for r in csv.DictReader(f):
            man[int(r['sample_id'])] = (r['episode_id'], int(r['frame_id']))
    pose = defaultdict(dict)
    for ep in {e for e, _ in man.values()}:
        p = Path('data/raw') / ep / 'pose.csv'
        if not p.exists():
            print(f'[WARN] 缺 pose.csv: {p}')
            continue
        with open(p) as f:
            for r in csv.DictReader(f):
                pose[ep][int(r['frame_id'])] = (float(r['x']), float(r['y']), float(r['yaw']))
    out = {}
    for sid, (ep, fr) in man.items():
        if fr in pose.get(ep, {}):
            x, y, yaw = pose[ep][fr]
            out[sid] = (ep, fr, x, y, yaw)
    return out


def ang_diff_deg(a, b):
    return abs((a - b + math.pi) % (2 * math.pi) - math.pi) * 180.0 / math.pi


def main():
    ap = argparse.ArgumentParser(description='T10 矛盾配对的几何性质')
    ap.add_argument('--run', default='runs/bc_v002/20260701_142506')
    ap.add_argument('--dataset', default='data/processed/uav_kd_v002')
    ap.add_argument('--split', default='train')
    ap.add_argument('--backbone', default='imagenet', choices=['imagenet', 'trained'])
    ap.add_argument('--turn-threshold', type=float, default=0.15)
    ap.add_argument('--same-place-xy', type=float, default=1.0, help='同位姿判据：位置差 (m)')
    ap.add_argument('--same-place-yaw', type=float, default=30.0, help='同位姿判据：航向差 (deg)')
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--num-workers', type=int, default=4)
    ap.add_argument('--exp', default='T10_conflict_geometry')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    table_dir = Path(args.results_root) / 'tables' / args.exp
    fig_dir = Path(args.results_root) / 'figures' / args.exp
    table_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    cfg = yaml.safe_load(open(Path(args.run) / 'config.yaml'))
    h, w = cfg['dataset']['image_size']
    F, Y, E, S = extract_features(args.run, args.dataset, args.split, (h, w),
                                  cfg['dataset']['filter_static'], torch.device(args.device),
                                  args.batch_size, args.num_workers, 0, args.backbone)
    F = l2norm(F).astype(np.float32)
    yr = Y[:, 3]
    poses = load_poses(Path(args.dataset))

    turn = np.where(np.abs(yr) > args.turn_threshold)[0]
    sims, nbrs = cross_episode_nn(F, E, turn)
    print(f'{args.split} {len(F)} 帧 | 转向帧 {len(turn)} | backbone={args.backbone}')

    rows = []
    for i, qi in enumerate(turn):
        nj = int(nbrs[i])
        a, b = poses.get(int(S[qi])), poses.get(int(S[nj]))
        if a is None or b is None:
            continue
        dxy = math.hypot(a[2] - b[2], a[3] - b[3])
        dyaw = ang_diff_deg(a[4], b[4])
        rows.append(dict(cos_sim=float(sims[i]),
                         q_sample=int(S[qi]), q_ep=a[0], q_yaw_rate=float(yr[qi]),
                         n_sample=int(S[nj]), n_ep=b[0], n_yaw_rate=float(yr[nj]),
                         dxy=dxy, dyaw=dyaw,
                         same_place=bool(dxy < args.same_place_xy and dyaw < args.same_place_yaw)))
    print(f'可算位姿的配对 {len(rows)}/{len(turn)}\n')

    bins = []
    print(f"{'阈值':>6} {'配对':>6} {'Δxy中位':>9} {'Δyaw中位':>9} {'同位姿':>8} {'>5m':>8} {'符号相同':>8}")
    for thr in (0.85, 0.90, 0.95, 0.98):
        sub = [r for r in rows if r['cos_sim'] >= thr]
        if not sub:
            continue
        dxy = np.array([r['dxy'] for r in sub]); dyaw = np.array([r['dyaw'] for r in sub])
        same = float(np.mean([r['same_place'] for r in sub]))
        far = float(np.mean(dxy > 5.0))
        sign = float(np.mean([np.sign(r['q_yaw_rate']) == np.sign(r['n_yaw_rate']) for r in sub]))
        b = dict(sim_threshold=thr, n=len(sub),
                 median_dxy=float(np.median(dxy)), median_dyaw=float(np.median(dyaw)),
                 frac_same_place=same, frac_dxy_gt_5m=far, frac_same_sign=sign,
                 n_same_place=int(sum(r['same_place'] for r in sub)))
        bins.append(b)
        print(f"{thr:6.2f} {len(sub):6d} {np.median(dxy):8.2f}m {np.median(dyaw):8.1f}° "
              f"{same:7.1%} {far:7.1%} {sign:7.1%}")

    # 同位姿子集里，动作是否仍然矛盾？ —— 这才是"目标歧义"的直接证据
    sp = [r for r in rows if r['same_place']]
    sp_conflict = None
    if sp:
        sp_conflict = float(np.mean([abs(r['q_yaw_rate'] - r['n_yaw_rate']) > 0.15 for r in sp]))
        print(f"\n同位姿配对 {len(sp)} 个（Δxy<{args.same_place_xy}m 且 Δyaw<{args.same_place_yaw}°）："
              f"其中动作仍矛盾(|Δyaw_rate|>0.15) 占 {sp_conflict:.1%}")
    else:
        print(f"\n⚠️ 没有任何同位姿配对（Δxy<{args.same_place_xy}m 且 Δyaw<{args.same_place_yaw}°）"
              f" —— T9 的矛盾配对全部来自**不同位置**，即视觉混淆，不是目标歧义")

    out = dict(dataset=args.dataset, split=args.split, backbone=args.backbone,
               turn_threshold=args.turn_threshold,
               same_place_xy=args.same_place_xy, same_place_yaw=args.same_place_yaw,
               n_frames=int(len(F)), n_turn=int(len(turn)), n_pairs_with_pose=len(rows),
               bins=bins, n_same_place=len(sp), same_place_still_conflicting=sp_conflict)
    json.dump(out, open(table_dir / 'conflict_geometry.json', 'w'), indent=2, ensure_ascii=False)
    with open(table_dir / 'pairs.csv', 'w', newline='') as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader(); wr.writerows(sorted(rows, key=lambda r: -r['cos_sim']))

    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(11, 4.2))
        cs = np.array([r['cos_sim'] for r in rows]); dxy = np.array([r['dxy'] for r in rows])
        ax[0].scatter(cs, dxy, s=6, alpha=.35)
        ax[0].axhline(args.same_place_xy, color='tab:green', ls='--',
                      label=f'same place ({args.same_place_xy} m)')
        ax[0].axhline(5.0, color='tab:red', ls=':', label='5 m')
        ax[0].set_xlabel('cosine similarity to NN in another episode')
        ax[0].set_ylabel('true distance between the two frames (m)')
        ax[0].set_title('(a) visually similar — but how far apart really?')
        ax[0].legend(fontsize=8)
        ax[1].hist(dxy, bins=40)
        ax[1].axvline(args.same_place_xy, color='tab:green', ls='--')
        ax[1].set_xlabel('true distance (m)'); ax[1].set_ylabel('pairs')
        ax[1].set_title('(b) distribution of pair distances')
        fig.tight_layout()
        fig.savefig(fig_dir / 'conflict_geometry.png', dpi=150)
        print(f'  图: {fig_dir}/conflict_geometry.png')
    except Exception as e:
        print(f'[WARN] 跳过作图: {e}')
    print(f'  表: {table_dir}/conflict_geometry.json | pairs.csv')


if __name__ == '__main__':
    main()

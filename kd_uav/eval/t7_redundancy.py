#!/usr/bin/env python3
"""
t7_redundancy.py — T7 数据集冗余度分析

问题：v002 的 6722 个训练帧里，有多少是真正互不相同的？

背景：T1 证明模型把训练集背下来了（train yaw MSE 0.0009），
所以"加数据"和"精简数据"都不会改善泛化。但 T1 同时发现
87.7% 的转向监督来自 ep_test_007 一条 episode。如果再叠加
30 Hz 相邻帧的视觉冗余，**有效样本数可能比帧数小一个量级**——
这是"数据量不是瓶颈、数据多样性才是"的直接量化证据。

三个层面的冗余：
  1. 时间冗余：30 Hz 下相邻帧几乎相同
  2. 视觉冗余：同一走廊反复经过，跨时间/跨 episode 的近重复
  3. 标签冗余：yaw_rate 只有 40 个取值，且 82% 为 0

用法：
  conda activate dbc241
  python kd_uav/eval/t7_redundancy.py --exp T7
  python kd_uav/eval/t7_redundancy.py --exp T7 --sim-threshold 0.99
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import yaml
from torch.utils.data import DataLoader

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.uav_kd_dataset import UavKdDataset


@torch.no_grad()
def extract_features(run_dir, processed_dir, split, image_size,
                     filter_static, device, batch_size, num_workers, limit=0,
                     backbone='trained'):
    """用训练好的 backbone 提特征 —— 这是模型实际"看到"的表征空间，
    比像素距离更能反映"模型眼中两帧是否相同"。"""
    from kd_uav.models.control_head import BCPolicy

    cfg = yaml.safe_load(open(Path(run_dir) / 'config.yaml'))
    mcfg = cfg['model']
    # backbone='trained'  : 用训练好的权重 —— 模型实际"看到"的表征空间
    # backbone='imagenet' : 未在本数据集上微调 —— 避免"背下训练集的模型
    #                       人为拉开样本间距离、从而低估冗余"这一混淆
    model = BCPolicy.build(pretrained=(backbone == 'imagenet'),
                           freeze_backbone=False,
                           hidden_dim=mcfg.get('hidden_dim', 256),
                           dropout=mcfg.get('dropout', 0.3)).to(device)
    if backbone == 'trained':
        state = torch.load(Path(run_dir) / 'best_model.pt',
                           map_location=device, weights_only=True)
        model.load_state_dict(state, strict=True)
    model.eval()

    ds = UavKdDataset(processed_dir=processed_dir, split=split,
                      image_size=image_size, label='ctrl_body',
                      filter_static=filter_static, filter_valid_traj=False)
    if limit and limit < len(ds):
        from torch.utils.data import Subset
        ds = Subset(ds, np.linspace(0, len(ds) - 1, limit).astype(int).tolist())

    loader = DataLoader(ds, batch_size=batch_size, shuffle=False,
                        num_workers=num_workers, drop_last=False)

    feats, labels, eids, sids = [], [], [], []
    for batch in loader:
        f = model.backbone(batch['image'].to(device))
        feats.append(f.cpu().numpy())
        labels.append(batch['ctrl_body'].numpy())
        eids.extend(batch['episode_id'])
        sids.extend(batch['sample_id'])
    return (np.concatenate(feats), np.concatenate(labels),
            np.array(eids), np.array(sids))


def l2norm(x):
    return x / np.clip(np.linalg.norm(x, axis=1, keepdims=True), 1e-8, None)


def greedy_dedup(F, threshold, block=2048):
    """贪心去重：按顺序扫描，与已保留集合的最大余弦相似度 < threshold 才保留。

    返回保留样本的索引。这是 coreset 的下界估计 —— 真正的 coreset 方法
    会更聪明，但这个数字足以回答"有多少帧是近重复"。
    """
    keep = []
    kept_F = np.zeros((0, F.shape[1]), dtype=np.float32)
    for i in range(len(F)):
        if len(kept_F) == 0:
            keep.append(i); kept_F = F[i:i + 1]; continue
        # 分块算相似度，避免一次性开大矩阵
        m = -1.0
        for s in range(0, len(kept_F), block):
            m = max(m, float((F[i] @ kept_F[s:s + block].T).max()))
            if m >= threshold:
                break
        if m < threshold:
            keep.append(i)
            kept_F = np.concatenate([kept_F, F[i:i + 1]], axis=0)
    return np.array(keep)


def main():
    ap = argparse.ArgumentParser(description='T7 数据集冗余度分析')
    ap.add_argument('--run', default='runs/bc_v002/20260701_142506',
                    help='提特征用的 backbone（模型眼中的表征空间）')
    ap.add_argument('--dataset', default='data/processed/uav_kd_v002')
    ap.add_argument('--splits', default='train,val')
    ap.add_argument('--sim-threshold', type=float, default=0.98,
                    help='余弦相似度超过此值视为近重复')
    ap.add_argument('--sweep', default='',
                    help='逗号分隔的多个阈值，做敏感性扫描，如 0.95,0.98,0.99')
    ap.add_argument('--backbone', default='trained', choices=['trained', 'imagenet'],
                    help='提特征用哪个 backbone。imagenet=未微调，用于排除'
                         '"背下训练集的模型低估冗余"的混淆')
    ap.add_argument('--turn-threshold', type=float, default=0.15)
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--num-workers', type=int, default=4)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--exp', default='T7')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    table_dir = Path(args.results_root) / 'tables' / args.exp
    fig_dir = Path(args.results_root) / 'figures' / args.exp
    table_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device(args.device)
    cfg = yaml.safe_load(open(Path(args.run) / 'config.yaml'))
    h, w = cfg['dataset']['image_size']

    report = {'run': args.run, 'dataset': args.dataset,
              'sim_threshold': args.sim_threshold, 'splits': {}}

    for split in args.splits.split(','):
        print(f"\n{'='*74}\n提特征：split={split}\n{'='*74}")
        F, Y, E, S = extract_features(
            args.run, args.dataset, split, (h, w),
            cfg['dataset']['filter_static'], device,
            args.batch_size, args.num_workers, args.limit, args.backbone)
        Fn = l2norm(F)
        n = len(Fn)
        yr = Y[:, 3]
        turn = np.abs(yr) > args.turn_threshold
        print(f"  帧数 {n}   转向帧 {int(turn.sum())} ({turn.mean()*100:.1f}%)")

        # ── 1. 时间冗余：相邻帧相似度 ────────────────────────────────
        same_ep = E[1:] == E[:-1]
        adj = np.sum(Fn[1:] * Fn[:-1], axis=1)
        adj_same = adj[same_ep]
        print(f"\n  [1] 时间冗余（同 episode 相邻帧，n={len(adj_same)}）")
        print(f"      余弦相似度  中位={np.median(adj_same):.4f}  "
              f"p5={np.percentile(adj_same,5):.4f}  min={adj_same.min():.4f}")
        for t in (0.95, 0.98, 0.99, 0.995):
            print(f"      相似度 > {t}: {np.mean(adj_same>t)*100:5.1f}%")

        # ── 2. 视觉冗余：贪心去重 ────────────────────────────────────
        if args.sweep:
            print(f"\n  [2a] 阈值敏感性（backbone={args.backbone}）")
            for t in [float(x) for x in args.sweep.split(',')]:
                k = greedy_dedup(Fn.astype(np.float32), t)
                km = np.zeros(n, bool); km[k] = True
                tk = int((turn & km).sum())
                print(f"       阈值 {t:.3f} → 保留 {len(k):5d}/{n} "
                      f"({len(k)/n*100:5.1f}%)  压缩 {n/max(len(k),1):.2f}x   "
                      f"转向帧保留 {tk}/{int(turn.sum())}")
        print(f"\n  [2] 视觉冗余（贪心去重，阈值 {args.sim_threshold}，backbone={args.backbone}）")
        keep = greedy_dedup(Fn.astype(np.float32), args.sim_threshold)
        keep_mask = np.zeros(n, bool); keep_mask[keep] = True
        print(f"      保留 {len(keep)} / {n} = {len(keep)/n*100:.1f}%"
              f"   ⇒ 有效样本数约为帧数的 1/{n/max(len(keep),1):.1f}")
        kt = turn & keep_mask
        print(f"      其中转向帧 {int(kt.sum())} / {int(turn.sum())} "
              f"({kt.sum()/max(turn.sum(),1)*100:.1f}% 被保留)")

        # ── 3. 逐 episode 的有效贡献 ─────────────────────────────────
        print(f"\n  [3] 逐 episode 的有效贡献")
        ep_rows = []
        for e in sorted(set(E.tolist())):
            m = E == e
            r = {'episode_id': e, 'frames': int(m.sum()),
                 'kept': int((m & keep_mask).sum()),
                 'turn_frames': int((m & turn).sum()),
                 'turn_kept': int((m & turn & keep_mask).sum())}
            r['kept_ratio'] = round(r['kept'] / max(r['frames'], 1), 4)
            ep_rows.append(r)
            print(f"      {e:<14} 帧 {r['frames']:5d} → 保留 {r['kept']:4d} "
                  f"({r['kept_ratio']*100:4.1f}%)   "
                  f"转向 {r['turn_frames']:4d} → 保留 {r['turn_kept']:3d}")
        tot_tk = sum(r['turn_kept'] for r in ep_rows)
        if tot_tk:
            top = max(ep_rows, key=lambda r: r['turn_kept'])
            print(f"\n      ⚠️ 去重后，{top['turn_kept']}/{tot_tk} "
                  f"({top['turn_kept']/tot_tk*100:.1f}%) 的转向监督仍来自 {top['episode_id']}")

        # ── 4. 标签空间冗余 ──────────────────────────────────────────
        uniq = len(np.unique(np.round(yr, 3)))
        print(f"\n  [4] 标签冗余：yaw_rate 唯一值 {uniq}，"
              f"恰为 0 的比例 {np.mean(yr==0)*100:.1f}%")

        report['splits'][split] = {
            'n_frames': n,
            'n_turn': int(turn.sum()),
            'adjacent_cos_median': float(np.median(adj_same)),
            'adjacent_above_0.99': float(np.mean(adj_same > 0.99)),
            'n_kept': int(len(keep)),
            'kept_ratio': float(len(keep) / n),
            'compression_factor': float(n / max(len(keep), 1)),
            'turn_kept': int(kt.sum()),
            'yaw_unique_values': int(uniq),
            'episodes': ep_rows,
        }
        np.save(table_dir / f'{split}_keep_idx.npy', keep)

    with open(table_dir / 'redundancy.json', 'w') as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    print(f"\n结果: {table_dir}/redundancy.json")


if __name__ == '__main__':
    main()

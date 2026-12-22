#!/usr/bin/env python3
"""
train_ds1_traj.py — ds1 学生（RGB + 目标向量 → K=10 路点）训练 + val 离线评价；学习曲线 LC1 的单个点

LC1 设计（红队决策门 2026-11-18，docs/50_records/50_log.md 同日条目）：
  - 训练子集按 episode 抽、按变体分层：每个变体取前 n 条（n ∈ 1/2/4/6 ⇒ 4/8/16/24 条），
    变体内顺序用固定 rng(0) 打乱一次 ⇒ 各档嵌套、跨种子相同；种子只改初始化与取样顺序
  - 固定梯度步数（不按 epoch），取最后一步权重，不在 val 上挑 checkpoint
  - 评价只用 val（floorplan3）；走廊 test 不进任何判定（零风险约束）
  - 主口径 val-clean：去掉 C3 里与 train 近邻相似度 ≥0.98 的帧（results/tables/ds1_batch1_c3/nn_val.csv）；全 val 作副口径

指标（标签 = L4 bspline_body，单位 m）：
  ADE / FDE：K 个点平均 / 末点欧氏误差（xy）
  转向：末点方位角 atan2(dy9, dx9)，只在教师末点距离 >0.3 m 的帧上算；幅值比 = std(学生) / std(教师)，r = Pearson
  turn_ADE：教师末点方位 |角| >20° 的帧上的 ADE

用法（conda dbc241）：
  python kd_uav/train/train_ds1_traj.py --exp ds1_lc1 --per-variant 6 --seed 0
输出：runs/<exp>/v<n>_s<seed>/{config.yaml, model.pt, metrics.json, val_pred.npz, train_log.csv}
"""
import argparse
import csv
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as Fnn
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_dataset import Ds1Dataset, read_manifest  # noqa: E402
from kd_uav.models.goal_traj_policy import GoalTrajPolicy  # noqa: E402

MIN_LEN, TURN_DEG = 0.3, 20.0


def in_batches(m, batches):
    # '1' = 第一批 34 个名额（LC1 / Omni-View IL 11-18 的口径）；'all' = 所有过验收的 episode（第二批起）
    return m['in_batch1_slots'] == '1' if batches == '1' else True


def train_subset(processed, per_variant, batches='1'):
    by_var = defaultdict(list)
    for m in read_manifest(processed):
        if m['split'] == 'train' and in_batches(m, batches):
            by_var[m['variant']].append(m['episode'])
    rng = np.random.default_rng(0)
    eps = []
    for v in sorted(by_var):
        order = sorted(by_var[v])
        eps += [order[i] for i in rng.permutation(len(order))[:per_variant]]
    return eps


def val_episodes(processed, batches='1'):
    # 默认只取第一批：LC1 / Omni-View IL（11-18）都在第一批上跑，加了第二批后保持可复现
    return [m['episode'] for m in read_manifest(processed) if m['split'] == 'val' and in_batches(m, batches)]


def metrics(pred, true, mask):
    p, t = pred[mask][..., :2], true[mask][..., :2]
    err = np.linalg.norm(p - t, axis=-1)
    tl = np.linalg.norm(t[:, -1], axis=-1)
    ok = tl > MIN_LEN
    hp = np.degrees(np.arctan2(p[ok, -1, 1], p[ok, -1, 0]))
    ht = np.degrees(np.arctan2(t[ok, -1, 1], t[ok, -1, 0]))
    turn = np.zeros(len(t), bool)
    turn[ok] = np.abs(ht) > TURN_DEG
    return dict(n=int(mask.sum()), ADE=float(err.mean()), FDE=float(err[:, -1].mean()),
                turn_ADE=float(err[turn].mean()) if turn.any() else float('nan'), n_turn=int(turn.sum()),
                heading_amp_ratio=float(hp.std() / ht.std()), heading_r=float(np.corrcoef(hp, ht)[0, 1]),
                n_heading=int(ok.sum()))


def near_dup_keys(path, thr=0.98):
    with open(path) as f:
        return {(r['episode'], r['frame_id']) for r in csv.DictReader(f) if float(r['sim']) >= thr}


@torch.no_grad()
def predict(model, ds, device, bs=128):
    model.eval()
    out = []
    for s in range(0, len(ds), bs):
        img = torch.from_numpy(ds.imgs[s:s + bs]).to(device).permute(0, 3, 1, 2).float() / 255.0
        with torch.autocast('cuda', enabled=device.type == 'cuda'):
            out.append(model(img, torch.from_numpy(ds.goal[s:s + bs]).to(device)).float().cpu().numpy())
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_lc1')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--near-dup', default='results/tables/ds1_batch1_c3/nn_val.csv')
    ap.add_argument('--per-variant', type=int, required=True)
    ap.add_argument('--batches', choices=['1', 'all'], default='1')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--steps', type=int, default=2000)
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--lr', type=float, default=3e-4)
    ap.add_argument('--weight-decay', type=float, default=1e-4)
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    ap.add_argument('--exclude-file', default=None, help='每行一个 episode 名，从训练集中剔除（E-b′ 同族留出）')
    args = ap.parse_args()

    out = Path(args.runs_root) / args.exp / f'v{args.per_variant}_s{args.seed}'
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device(args.device)

    tr_eps = train_subset(args.processed, args.per_variant, args.batches)
    if args.exclude_file:
        excl = set(Path(args.exclude_file).read_text().split())
        tr_eps = [e for e in tr_eps if e not in excl]
    tr, va = Ds1Dataset(args.processed, tr_eps), Ds1Dataset(args.processed, val_episodes(args.processed, args.batches))
    cfg = dict(vars(args), train_episodes=tr_eps, n_train_frames=len(tr), n_val_frames=len(va),
               model='GoalTrajPolicy(MobileNetV2 ImageNet + goal MLP 64 → TrajectoryHead K=10)',
               loss='SmoothL1 on K×3 waypoints (m)', optimizer='AdamW + cosine', amp=True)
    yaml.safe_dump(cfg, open(out / 'config.yaml', 'w'), sort_keys=False, allow_unicode=True)
    print(f'{out}: train {len(tr_eps)} eps / {len(tr)} frames, val {len(va)} frames')

    model = GoalTrajPolicy().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.steps)
    scaler = torch.cuda.amp.GradScaler(enabled=device.type == 'cuda')
    imgs, goal, traj = torch.from_numpy(tr.imgs), torch.from_numpy(tr.goal), torch.from_numpy(tr.traj)
    g = torch.Generator().manual_seed(args.seed)
    perm, pos, log, t0 = torch.randperm(len(tr), generator=g), 0, [], time.time()
    model.train()
    for step in range(1, args.steps + 1):
        if pos + args.batch_size > len(perm):
            perm, pos = torch.randperm(len(tr), generator=g), 0
        b = perm[pos:pos + args.batch_size]
        pos += args.batch_size
        x = imgs[b].to(device, non_blocking=True).permute(0, 3, 1, 2).float() / 255.0
        with torch.autocast('cuda', enabled=device.type == 'cuda'):
            loss = Fnn.smooth_l1_loss(model(x, goal[b].to(device)).float(), traj[b].to(device))
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        sched.step()
        if step % 100 == 0:
            log.append(dict(step=step, loss=round(loss.item(), 5), sec=round(time.time() - t0, 1)))
            print(log[-1])
    torch.save(model.state_dict(), out / 'model.pt')
    with open(out / 'train_log.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader(); w.writerows(log)

    pred = predict(model, va, device)
    dup = near_dup_keys(args.near_dup)
    clean = np.array([k not in dup for k in va.keys])
    res = dict(per_variant=args.per_variant, seed=args.seed, n_train_eps=len(tr_eps), n_train_frames=len(tr),
               train_sec=round(time.time() - t0, 1),
               val_clean=metrics(pred, va.traj, clean), val_all=metrics(pred, va.traj, np.ones(len(va), bool)))
    json.dump(res, open(out / 'metrics.json', 'w'), indent=2)
    np.savez_compressed(out / 'val_pred.npz', pred=pred, keys=np.array(va.keys))
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()

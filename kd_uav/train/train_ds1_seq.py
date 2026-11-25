#!/usr/bin/env python3
"""
train_ds1_seq.py — Omni-View 学生结构（IL + LSTM 时序，B 路线）在 ds1 第一批上的训练 + val 离线评价

与论文一致：共享 ImageNet encoder、目标 MLP、逐步拼接 → LSTM → MLP、L2（MSE）回归、
  encoder lr 1e-5 / 其余 1e-4、batch 32、序列长 5。
与论文不同（无法照搬或论文未写）：
  - 无 InfoNCE（CERLAB 是经典规划器，没有教师 embedding z1，§13.2）；无 DAgger（闭环工具不存在）
  - 序列步长论文未写：取 0.2 s（5 帧 = 0.8 s）
  - 训练集 24 条 / 4370 帧（论文 50k），固定 3000 步、取最后一步；action 按训练集均值 / 标准差归一化
对照：--T 1 = 同结构单帧（量时序的贡献）；--target traj = §11.7 的路点输出（与 LC1 同标签同指标）。
评价同 LC1：只用 val（floorplan3），主口径 val-clean，走廊不碰。

用法（conda dbc241）：
  python kd_uav/train/train_ds1_seq.py --exp ds1_seq_il --target action --T 5 --seed 0
输出：runs/<exp>/<target>_T<T>_s<seed>/{config.yaml, model.pt, metrics.json, val_pred.npz, train_log.csv}
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as Fnn
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_seq_dataset import Ds1SeqDataset  # noqa: E402
from kd_uav.models.omni_il_policy import OmniILPolicy  # noqa: E402
from kd_uav.train.train_ds1_traj import metrics as traj_metrics, near_dup_keys, train_subset, val_episodes  # noqa: E402

TURN_YR = 0.15     # rad/s，沿用 T4/T-far 的转向帧门槛


def action_metrics(pred, true, mask):
    p, t = pred[mask], true[mask]
    out = dict(n=int(mask.sum()))
    for i, k in enumerate(('vx', 'vy', 'yaw_rate')):
        out[f'{k}_MAE'] = float(np.abs(p[:, i] - t[:, i]).mean())
        out[f'{k}_r'] = float(np.corrcoef(p[:, i], t[:, i])[0, 1])
    out['yaw_amp_ratio'] = float(p[:, 2].std() / t[:, 2].std())
    turn = np.abs(t[:, 2]) > TURN_YR
    out['n_turn'] = int(turn.sum())
    out['turn_yaw_MAE'] = float(np.abs(p[turn, 2] - t[turn, 2]).mean())
    out['turn_yaw_amp_ratio'] = float(np.abs(p[turn, 2]).mean() / np.abs(t[turn, 2]).mean())
    return out


def batch(ds, b, device):
    x = torch.from_numpy(ds.imgs[ds.seq[b]]).to(device, non_blocking=True)        # (B,T,H,W,3) uint8
    return x.permute(0, 1, 4, 2, 3).float() / 255.0, torch.from_numpy(ds.goal[b]).to(device)


@torch.no_grad()
def predict(model, ds, device, bs=64):
    model.eval()
    out = []
    for s in range(0, len(ds), bs):
        x, g = batch(ds, np.arange(s, min(s + bs, len(ds))), device)
        with torch.autocast('cuda', enabled=device.type == 'cuda'):
            out.append(model(x, g).float().cpu().numpy())
    return np.concatenate(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_seq_il')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--near-dup', default='results/tables/ds1_batch1_c3/nn_val.csv')
    ap.add_argument('--target', choices=['action', 'traj'], default='action')
    ap.add_argument('--encoder', choices=['resnet18', 'mobilenet_v2'], default='resnet18')
    ap.add_argument('--batches', choices=['1', 'all'], default='1')
    ap.add_argument('--T', type=int, default=5)
    ap.add_argument('--stride', type=float, default=0.2)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--steps', type=int, default=3000)
    ap.add_argument('--batch-size', type=int, default=32)
    ap.add_argument('--lr-enc', type=float, default=1e-5)
    ap.add_argument('--lr', type=float, default=1e-4)
    ap.add_argument('--hidden', type=int, default=512)
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    out = Path(args.runs_root) / args.exp / f'{args.target}_T{args.T}_s{args.seed}'
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device(args.device)

    tr_eps = train_subset(args.processed, 99, args.batches)
    tr = Ds1SeqDataset(args.processed, tr_eps, args.T, args.stride)
    va = Ds1SeqDataset(args.processed, val_episodes(args.processed, args.batches), args.T, args.stride)
    K = tr.traj.shape[1]
    Y = tr.action if args.target == 'action' else tr.traj.reshape(len(tr), -1)
    mu, sd = Y.mean(0), Y.std(0) + 1e-6
    if args.target == 'traj':
        mu, sd = np.zeros_like(mu), np.ones_like(sd)          # 路点保持米制，同 LC1
    model = OmniILPolicy(args.encoder, hidden=args.hidden, out_dim=Y.shape[1]).to(device)
    n_param = sum(p.numel() for p in model.parameters())
    cfg = dict(vars(args), train_episodes=tr_eps, n_train=len(tr), n_val=len(va), n_params=n_param,
               target_mean=mu.tolist(), target_std=sd.tolist(),
               model='OmniILPolicy: shared encoder ⊕ goal MLP per step → LSTM → MLP', loss='MSE (L2)',
               not_from_paper='no InfoNCE (no teacher z1), no DAgger, stride 0.2 s')
    yaml.safe_dump(cfg, open(out / 'config.yaml', 'w'), sort_keys=False, allow_unicode=True)
    print(f'{out}: train {len(tr)} / val {len(va)}, {n_param / 1e6:.2f} M params')

    opt = torch.optim.AdamW(model.param_groups(args.lr_enc, args.lr), weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.steps)
    scaler = torch.cuda.amp.GradScaler(enabled=device.type == 'cuda')
    Yn = torch.from_numpy((Y - mu) / sd).float()
    g = torch.Generator().manual_seed(args.seed)
    perm, pos, log, t0 = torch.randperm(len(tr), generator=g), 0, [], time.time()
    model.train()
    for step in range(1, args.steps + 1):
        if pos + args.batch_size > len(perm):
            perm, pos = torch.randperm(len(tr), generator=g), 0
        b = perm[pos:pos + args.batch_size]
        pos += args.batch_size
        x, gl = batch(tr, b.numpy(), device)
        with torch.autocast('cuda', enabled=device.type == 'cuda'):
            loss = Fnn.mse_loss(model(x, gl).float(), Yn[b].to(device))
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        sched.step()
        if step % 250 == 0:
            log.append(dict(step=step, loss=round(loss.item(), 5), sec=round(time.time() - t0, 1)))
            print(log[-1], flush=True)
    torch.save(model.state_dict(), out / 'model.pt')
    with open(out / 'train_log.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader(); w.writerows(log)

    pred = predict(model, va, device) * sd + mu
    dup = near_dup_keys(args.near_dup)
    masks = dict(val_clean=np.array([k not in dup for k in va.keys]), val_all=np.ones(len(va), bool))
    res = dict(target=args.target, T=args.T, seed=args.seed, encoder=args.encoder, n_params=n_param,
               train_sec=round(time.time() - t0, 1))
    for s, m in masks.items():
        if args.target == 'action':
            res[s] = action_metrics(pred, va.action, m)
            res[s + '_mean_baseline'] = action_metrics(np.broadcast_to(tr.action.mean(0), va.action.shape), va.action, m)
        else:
            res[s] = traj_metrics(pred.reshape(-1, K, 3), va.traj, m)
    json.dump(res, open(out / 'metrics.json', 'w'), indent=2)
    np.savez_compressed(out / 'val_pred.npz', pred=pred, keys=np.array(va.keys))
    print(json.dumps({k: v for k, v in res.items() if 'baseline' not in k}, indent=1))


if __name__ == '__main__':
    main()

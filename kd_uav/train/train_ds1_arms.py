#!/usr/bin/env python3
"""
train_ds1_arms.py — R2 知识层级四臂训练（2026-12-08；设计决定见 results/figures/r2_arms/decisions.md）

臂（统一底座 GoalArmPolicy，唯一变量 = 监督信号；数据、步数、优化器与 ds1_lc_full_9k 完全相同）：
  bc     L5 单步 u_t = [v_fwd, v_lat, yaw_rate]（H=1）
  ctrl   CtrlKD：L5 H=10 步序列（DT 0.2 s，2 s），各步等权
  traj   TrajKD：L4 K=10 路点 —— 等同 GoalTrajPolicy，用 --arm traj 复训只为核对底座等价；主表复用 runs/ds1_lc_full_9k
  joint  JointKD：L4 路点 + L5 序列，L = L_traj + λ·L_ctrl（λ=1）
损失一律 SmoothL1；ctrl 损失按 mask 去掉越过 episode 末尾的步。
标签文件：data/processed/ds1/<ep>/ctrl_H10_dt200ms.npz（kd_uav/datasets/build_ds1_ctrl_labels.py）。
用法（conda dbc241）：
  python kd_uav/train/train_ds1_arms.py --arm ctrl --seed 0
输出：runs/<exp>/<arm>_s<seed>/{config.yaml, model.pt, train_log.csv}
"""
import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as Fnn
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_dataset import Ds1Dataset  # noqa: E402
from kd_uav.models.goal_arm_policy import ARMS, CTRL_DT, make_arm_model  # noqa: E402
from kd_uav.train.train_ds1_traj import train_subset  # noqa: E402

CTRL_FILE = 'ctrl_H10_dt200ms.npz'


def load_ctrl(processed, episodes):
    z = [np.load(Path(processed) / e / CTRL_FILE) for e in episodes]
    return np.concatenate([a['U'] for a in z]), np.concatenate([a['mask'] for a in z]), np.concatenate([a['F'] for a in z])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', choices=list(ARMS), required=True)
    ap.add_argument('--exp', default='r2_arms_9k')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--per-variant', type=int, default=99)
    ap.add_argument('--batches', choices=['1', 'all'], default='all')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--steps', type=int, default=9000)
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--lr', type=float, default=3e-4)
    ap.add_argument('--weight-decay', type=float, default=1e-4)
    ap.add_argument('--lam', type=float, default=1.0, help='JointKD 的 λ（L_ctrl 权重）')
    ap.add_argument('--width', type=float, default=1.0, help='MobileNetV2 width_mult（压缩探针，2026-12-17）')
    ap.add_argument('--backbone', default='mnv2', choices=['mnv2', 'shuf05', 'mnv3s'], help='骨干（压缩探针第二轮，2026-12-17）')
    ap.add_argument('--scratch', action='store_true', help='不加载 ImageNet 权重（α≠1 时必须）')
    ap.add_argument('--depth-aux', type=float, default=0.0,
                    help='深度辅助损失权重 λ_d（2026-12-20，R5-T2）；>0 时读 <processed>/<ep>/depth7.npy（build_ds1_depth_targets.py）')
    ap.add_argument('--safe-aux', type=float, default=0.0,
                    help='R6-D11 M1 几何安全损失权重 λ_s（2026-12-26）；>0 时读 <processed>/<ep>/clear64.npy（build_ds1_clear_patch.py）')
    ap.add_argument('--safe-d', type=float, default=0.45, help='M1 安全距离（m），R6-D7：教师在卡住点附近离障中位 0.42 m')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    tag = '' if (args.width == 1.0 and not args.scratch) else f"_w{int(round(args.width * 100)):03d}{'_scratch' if args.scratch else ''}"
    if args.backbone != 'mnv2':
        tag = f"_{args.backbone}{'_scratch' if args.scratch else ''}"
    if args.depth_aux > 0:
        tag += f"_dep{int(round(args.depth_aux * 100)):03d}"
    if args.safe_aux > 0:
        tag += f"_safe{int(round(args.safe_aux * 100)):03d}"
    out = Path(args.runs_root) / args.exp / f'{args.arm}{tag}_s{args.seed}'
    out.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    device = torch.device(args.device)
    H = ARMS[args.arm]['H']

    tr_eps = train_subset(args.processed, args.per_variant, args.batches)
    tr = Ds1Dataset(args.processed, tr_eps)
    if args.arm == 'trajv':   # R3-D10：U_k = (p_k − p_{k−1}) / CTRL_DT，p_{−1} = 0；积分（ctrl_to_waypoints）后精确还原 L4 路点；yaw 维置 0
        P = np.concatenate([np.zeros((len(tr), 1, 2), np.float32), tr.traj[:, :, :2]], 1)
        U = np.concatenate([np.diff(P, axis=1) / CTRL_DT, np.zeros((len(tr), 10, 1), np.float32)], -1).astype(np.float32)
        M = np.ones(U.shape[:2], np.float32)
    else:
        U, M, _ = load_ctrl(args.processed, tr_eps)
    assert len(U) == len(tr) and np.isfinite(U).all(), 'ctrl 标签含非有限值（重跑 build_ds1_ctrl_labels.py）'
    cfg = dict(vars(args), train_episodes=tr_eps, n_train_frames=len(tr),
               model=f'GoalArmPolicy(traj={ARMS[args.arm]["traj"]}, ctrl_H={H})', loss='SmoothL1 (+λ·ctrl for joint)',
               optimizer='AdamW + cosine', amp=True)
    yaml.safe_dump(cfg, open(out / 'config.yaml', 'w'), sort_keys=False, allow_unicode=True)
    print(f'{out}: train {len(tr_eps)} eps / {len(tr)} frames')

    DEP = None
    if args.depth_aux > 0:
        DEP = torch.from_numpy(np.concatenate([np.load(Path(args.processed) / e / 'depth7.npy') for e in tr_eps]).astype(np.float32))
        assert len(DEP) == len(tr) and torch.isfinite(DEP).all(), 'depth7.npy 与保留帧不对齐'
    CLR = None
    if args.safe_aux > 0:   # R6-D11：机体系 64×64 @ 0.1 m 真值离障距离（训练期查表，部署不用）
        assert 'traj' in ARMS[args.arm] and ARMS[args.arm]['traj'], 'safe-aux 只用于有路点头的臂'
        CLR = torch.from_numpy(np.concatenate([np.load(Path(args.processed) / e / 'clear64.npy') for e in tr_eps]))
        assert len(CLR) == len(tr) and torch.isfinite(CLR.float()).all(), 'clear64.npy 与保留帧不对齐'
    model = make_arm_model(args.arm, pretrained=not args.scratch, width=args.width, arch=args.backbone,
                           depth_aux=args.depth_aux > 0).to(device)
    n_par = sum(p.numel() for p in model.parameters())
    yaml.safe_dump(dict(cfg, n_params=n_par, n_params_backbone=sum(p.numel() for p in model.backbone.parameters())),
                   open(out / 'config.yaml', 'w'), sort_keys=False, allow_unicode=True)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.steps)
    scaler = torch.cuda.amp.GradScaler(enabled=device.type == 'cuda')
    imgs, goal, traj = torch.from_numpy(tr.imgs), torch.from_numpy(tr.goal), torch.from_numpy(tr.traj)
    Ut, Mt = torch.from_numpy(U[:, :max(H, 1)]), torch.from_numpy(M[:, :max(H, 1)]).float()
    # 与 train_ds1_traj.py 相同的取样序列（同 seed 同 Generator），保证各臂看到同样的 batch 顺序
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
            o = model(x, goal[b].to(device))
        parts = {}
        if 'traj' in o:
            parts['traj'] = Fnn.smooth_l1_loss(o['traj'].float(), traj[b].to(device))
        if 'ctrl' in o:
            e = Fnn.smooth_l1_loss(o['ctrl'].float(), Ut[b].to(device), reduction='none').mean(-1)
            m = Mt[b].to(device)
            parts['ctrl'] = (e * m).sum() / m.sum().clamp(min=1)
        if 'depth' in o:   # R5-T2：深度辅助，SmoothL1，目标已归一化到 [0,1]（÷5 m）
            parts['depth'] = Fnn.smooth_l1_loss(o['depth'].float(), DEP[b].to(device))
        if CLR is not None:   # 路点 (x_b, y_b) → grid_sample 坐标：W 轴 = y_b/3.2，H 轴 = x_b/3.2
            p = o['traj'].float()[..., :2]
            gr = torch.stack([p[..., 1], p[..., 0]], -1)[:, :, None, :] / 3.2
            dd = Fnn.grid_sample(CLR[b].to(device).float()[:, None], gr, align_corners=False, padding_mode='border')[:, 0, :, 0]
            parts['safe'] = torch.relu(args.safe_d - dd).mean()
        loss = args.safe_aux * parts.get('safe', 0) + parts.get('traj', 0) + (args.lam if 'traj' in parts else 1.0) * parts.get('ctrl', 0) + args.depth_aux * parts.get('depth', 0)
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        sched.step()
        if step % 100 == 0:
            log.append(dict(step=step, loss=round(float(loss), 5), **{f'L_{k}': round(float(v), 5) for k, v in parts.items()},
                            sec=round(time.time() - t0, 1)))
            print(log[-1])
    sd = model.state_dict()
    if args.depth_aux > 0:   # 部署模型不含深度头：与普通臂同结构，部署节点无需改动；完整参数另存
        torch.save(sd, out / 'model_full.pt')
        sd = {k: v for k, v in sd.items() if not k.startswith('depth_head.')}
    torch.save(sd, out / 'model.pt')
    with open(out / 'train_log.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(log[0]))
        w.writeheader(); w.writerows(log)
    print('done', out, round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()

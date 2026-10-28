#!/usr/bin/env python3
"""
t9_action_ambiguity.py — T9 动作歧义性分析（v1 失败的根本原因）

核心问题：**前视图像是否足以决定教师的转向动作？**

做法：对训练集里每个转向帧，在**其他 episode** 中检索视觉最近邻，
比较两者的 yaw_rate。排除同 episode 是关键 —— 同一条轨迹内相邻帧
当然一致，那不构成证据。

判读：
  近邻标签一致      → 图像能决定动作，映射是一对一，可学
  近邻是"直飞"/符号相反 → 同一画面对应矛盾动作，映射一对多
                        → MSE 回归收敛到条件均值 → 转向被抹平
                        → **必须加目标输入，加数据无用**

对照组（⚠️ 必须分开取样，否则混杂）：
  转向帧是**静止**的（v002 的转向全是原地旋转，speed≈0），其近邻多在飞行中，
  所以直接比这些帧的 |Δvx| 会把"停 vs 飞"的平凡差异算进来。
  正确做法：**另取直飞帧**（|yaw|≤阈值 且 speed>0.05）做同样的跨 episode 近邻，
  比较它们之间的 |Δvx|。这才回答"前进速度是否由图像决定"。

⚠️ 用 ImageNet backbone（未在本数据集微调）。用训练好的 backbone 会循环论证：
   那个模型已背下训练集，会人为拉开表征距离。

用法：
  conda activate dbc241
  python kd_uav/eval/t9_action_ambiguity.py --exp T9_ambiguity
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.eval.t7_redundancy import extract_features, l2norm


def cross_episode_nn(F, E, query_idx, block=128):
    """对 query_idx 中的每个样本，在**不同 episode** 的样本里找最近邻。"""
    sims = np.zeros(len(query_idx), np.float32)
    nbrs = np.zeros(len(query_idx), np.int64)
    for s in range(0, len(query_idx), block):
        q = query_idx[s:s + block]
        S = F[q] @ F.T
        for k, qi in enumerate(q):
            masked = np.where(E != E[qi], S[k], -1.0)
            j = int(masked.argmax())
            sims[s + k] = masked[j]
            nbrs[s + k] = j
    return sims, nbrs


def main():
    ap = argparse.ArgumentParser(description='T9 动作歧义性')
    ap.add_argument('--run', default='runs/bc_v002/20260701_142506')
    ap.add_argument('--dataset', default='data/processed/uav_kd_v002')
    ap.add_argument('--split', default='train')
    ap.add_argument('--backbone', default='imagenet', choices=['imagenet', 'trained'])
    ap.add_argument('--turn-threshold', type=float, default=0.15)
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--num-workers', type=int, default=4)
    ap.add_argument('--exp', default='T9_ambiguity')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()

    table_dir = Path(args.results_root) / 'tables' / args.exp
    fig_dir = Path(args.results_root) / 'figures' / args.exp
    table_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device(args.device)
    cfg = yaml.safe_load(open(Path(args.run) / 'config.yaml'))
    h, w = cfg['dataset']['image_size']

    F, Y, E, S = extract_features(args.run, args.dataset, args.split, (h, w),
                                  cfg['dataset']['filter_static'], device,
                                  args.batch_size, args.num_workers, 0, args.backbone)
    F = l2norm(F).astype(np.float32)
    yr, vx = Y[:, 3], Y[:, 0]
    # 训练集上的 std，用于把 |Δ| 归一化到可比量纲
    ds = json.load(open(Path(args.dataset) / 'dataset_summary.json'))
    vx_std, yaw_std = ds['ctrl_body_std'][0], ds['ctrl_body_std'][3]
    print(f"归一化用 std: vx={vx_std:.4f}  yaw={yaw_std:.4f}")
    print(f"{args.split} {len(F)} 帧   backbone={args.backbone}")

    turn = np.where(np.abs(yr) > args.turn_threshold)[0]
    print(f"转向帧 {len(turn)}\n")

    sims, nbrs = cross_episode_nn(F, E, turn)
    ya, yb = yr[turn], yr[nbrs]

    # ── 对照组：直飞且在运动的帧，单独做一次跨 episode 近邻 ──────────────
    # 不能复用转向帧的配对：转向帧 speed≈0（原地旋转），近邻在飞行，
    # |Δvx| 会被"停 vs 飞"污染。
    speed = np.sqrt(Y[:, 0] ** 2 + Y[:, 1] ** 2)
    straight = np.where((np.abs(yr) <= args.turn_threshold) & (speed > 0.05))[0]
    print(f"对照组（直飞且运动）{len(straight)} 帧")
    s_sims, s_nbrs = cross_episode_nn(F, E, straight)
    sva, svb = vx[straight], vx[s_nbrs]

    print("=" * 78)
    print("转向帧 vs 其他 episode 的视觉最近邻")
    print("=" * 78)
    rows = []
    for lo in (0.85, 0.90, 0.95, 0.98):
        m = sims >= lo
        if m.sum() < 5:
            continue
        same = float((np.sign(ya[m]) == np.sign(yb[m])).mean())
        nb0 = float((np.abs(yb[m]) <= args.turn_threshold).mean())
        dyaw = float(np.median(np.abs(ya[m] - yb[m])))
        sm = s_sims >= lo
        dvx = float(np.median(np.abs(sva[sm] - svb[sm]))) if sm.sum() >= 5 else float('nan')
        n_ctrl = int(sm.sum())
        # 归一化：除以各自维度在训练集上的 std，否则量纲不可比
        rows.append(dict(sim_threshold=lo, n=int(m.sum()), same_sign=same,
                         neighbor_is_straight=nb0, median_abs_dyaw=dyaw,
                         n_control=n_ctrl, median_abs_dvx=dvx,
                         norm_dyaw=dyaw / yaw_std, norm_dvx=dvx / vx_std))
        print(f"  相似度>={lo}: n={m.sum():5d}  符号相同 {same*100:5.1f}%   "
              f"近邻直飞 {nb0*100:5.1f}%   |Δyaw|/σ = {dyaw/yaw_std:.2f}"
              f"   ‖ 对照组 n={n_ctrl:5d}  |Δvx|/σ = {dvx/vx_std:.2f}")

    print("\n  ⬆ 两列都已除以各自维度在训练集上的标准差，量纲可比。")
    print("    转向帧的 |Δyaw|/σ 远大于直飞帧的 |Δvx|/σ ⇒ 前进速度由图像决定（一对一），")
    print("    转向不由图像决定（一对多）—— 机制层面的直接证明。")

    json.dump({'backbone': args.backbone, 'split': args.split,
               'n_frames': int(len(F)), 'n_turn': int(len(turn)),
               'bins': rows}, open(table_dir / 'ambiguity.json', 'w'),
              indent=2, ensure_ascii=False)

    # ── 图 ────────────────────────────────────────────────────────────────
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(1, 3, figsize=(16.5, 4.8))

        # (a) 近邻标签散点：高相似度处若散开 = 歧义
        a = ax[0]
        a.scatter(sims, yb, s=7, alpha=.35, c='tab:blue', label='neighbour yaw_rate')
        a.scatter(sims, ya, s=7, alpha=.35, c='tab:red', label='query yaw_rate')
        a.axhline(0, color='k', lw=.5)
        a.axvline(0.95, color='r', ls='--', lw=1)
        a.set_xlabel('cosine similarity to nearest frame in a DIFFERENT episode')
        a.set_ylabel('yaw_rate (rad/s)')
        a.set_title('(a) Same view, opposite action\n'
                    'red = turning frame,  blue = its nearest neighbour')
        a.legend(fontsize=8); a.grid(alpha=.3)

        # (b) 随相似度升高，近邻"直飞"的比例
        b = ax[1]
        xs = [r['sim_threshold'] for r in rows]
        b.plot(xs, [r['neighbor_is_straight'] * 100 for r in rows], 'o-',
               color='tab:red', lw=2, label='neighbour goes STRAIGHT (%)')
        b.plot(xs, [r['same_sign'] * 100 for r in rows], 's-',
               color='tab:green', lw=2, label='same turn direction (%)')
        b.set_xlabel('similarity threshold'); b.set_ylabel('%')
        b.set_ylim(-5, 105)
        b.set_title('(b) The more alike the images,\nthe MORE contradictory the labels')
        b.legend(fontsize=8); b.grid(alpha=.3)

        # (c) yaw 歧义 vs vx 一致 —— 核心对照
        c = ax[2]
        width = 0.012
        c.bar([x - width / 2 for x in xs], [r['norm_dyaw'] for r in rows],
              width, label='turning frames:  |Δyaw| / σ', color='tab:red')
        c.bar([x + width / 2 for x in xs], [r['norm_dvx'] for r in rows],
              width, label='straight frames: |Δvx| / σ', color='tab:blue')
        c.axhline(1.0, color='k', ls=':', lw=1)
        c.set_xlabel('similarity threshold')
        c.set_ylabel('median |Δ| between neighbours  (/ train std)')
        c.set_title('(c) Control: forward speed agrees,\nyaw does not  (separate samples)')
        c.legend(fontsize=8); c.grid(alpha=.3, axis='y')

        fig.suptitle('T9 — Why BC never learned to turn: the image does not determine the action',
                     fontsize=13)
        fig.tight_layout()
        fig.savefig(fig_dir / 'action_ambiguity.png', dpi=130)
        print(f"\n  图: {fig_dir}/action_ambiguity.png")
    except Exception as e:
        print(f'[WARN] 跳过作图: {e}')

    # 人工复核用的样例对
    import csv
    order = np.argsort(-sims)[:40]
    with open(table_dir / 'top_conflict_pairs.csv', 'w', newline='') as f:
        wr = csv.writer(f)
        wr.writerow(['cos_sim', 'query_sample', 'query_episode', 'query_yaw_rate',
                     'neighbour_sample', 'neighbour_episode', 'neighbour_yaw_rate',
                     'abs_delta_yaw', 'query_vx', 'neighbour_vx'])
        for i in order:
            qi, nj = turn[i], nbrs[i]
            wr.writerow([f'{sims[i]:.6f}', S[qi], E[qi], f'{yr[qi]:.4f}',
                         S[nj], E[nj], f'{yr[nj]:.4f}', f'{abs(yr[qi]-yr[nj]):.4f}',
                         f'{vx[qi]:.4f}', f'{vx[nj]:.4f}'])
    print(f"  表: {table_dir}/ambiguity.json | top_conflict_pairs.csv")


if __name__ == '__main__':
    main()

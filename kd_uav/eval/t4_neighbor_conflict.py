#!/usr/bin/env python3
"""
t4_neighbor_conflict.py — T4 跨 episode 近邻标签冲突分析

原设计（41_diagnostics.md §T4）问的是"训练集内部近邻的标签是否矛盾"。
T1 之后必须改问法：训练集已被完美拟合（yaw MSE 0.0009），内部矛盾若存在
就拟合不了，所以训练集内部不可能有严重冲突。真正要问的是：

  **val 的帧在 train 里有没有视觉上几乎相同、但标签相反的邻居？**

三种结果对应三种完全不同的结论：

  A. 近邻相似度低（模型没见过类似场景）
     → 普通的分布外泛化问题，加数据/加多样性有用

  B. 近邻相似度高 + 标签一致
     → 模型"见过"且监督一致却仍做错 → 不是数据问题，是学习/表征问题

  C. 近邻相似度高 + 标签冲突（尤其符号相反）
     → **M2 成立**：同一视觉输入对应矛盾动作，前视图像信息不足，
       必须加目标输入。加多少数据都没用。

⚠️ 默认用 **ImageNet backbone**（未在本数据集微调）。用训练好的 backbone 会
   引入循环论证：那个模型已经背下训练集，会人为拉开表征距离（T7 实测冗余
   被低估一倍）。

用法：
  conda activate dbc241
  python kd_uav/eval/t4_neighbor_conflict.py --exp T4
  python kd_uav/eval/t4_neighbor_conflict.py --exp T4 --backbone trained   # 对照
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


def main():
    ap = argparse.ArgumentParser(description='T4 跨 split 近邻标签冲突')
    ap.add_argument('--run', default='runs/bc_v002/20260701_142506')
    ap.add_argument('--dataset', default='data/processed/uav_kd_v002',
                    help='参考集（通常是训练集）')
    ap.add_argument('--ref-split', default='train')
    ap.add_argument('--query-dataset', default=None,
                    help='查询集所在数据集。给了就做**跨数据集**比对（如新地图的测试集 '
                         'vs v002 训练集），用于验证测试集与训练集无视觉重叠。'
                         '不给则退回同数据集内的 ref-split vs query-split。')
    ap.add_argument('--query-split', default='val')
    ap.add_argument('--backbone', default='imagenet', choices=['imagenet', 'trained'])
    ap.add_argument('--topk', type=int, default=5)
    ap.add_argument('--turn-threshold', type=float, default=0.15)
    ap.add_argument('--high-sim', type=float, default=0.95,
                    help='高于此相似度视为"模型见过的场景"')
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--num-workers', type=int, default=4)
    ap.add_argument('--exp', default='T4')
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
    fs = cfg['dataset']['filter_static']

    print(f"backbone = {args.backbone}   (imagenet = 未在本数据集微调，避免循环论证)")
    qds = args.query_dataset or args.dataset
    print(f"参考集 : {args.dataset} [{args.ref_split}]")
    print(f"查询集 : {qds} [{args.query_split}]")
    Ftr, Ytr, Etr, Str = extract_features(args.run, args.dataset, args.ref_split, (h, w),
                                          fs, device, args.batch_size,
                                          args.num_workers, 0, args.backbone)
    Fva, Yva, Eva, Sva = extract_features(args.run, qds, args.query_split, (h, w),
                                          fs, device, args.batch_size,
                                          args.num_workers, 0, args.backbone)
    Ftr, Fva = l2norm(Ftr).astype(np.float32), l2norm(Fva).astype(np.float32)
    ytr, yva = Ytr[:, 3], Yva[:, 3]
    print(f"参考 {len(Ftr)} 帧   查询 {len(Fva)} 帧")

    # ── val -> train 的 top-k 近邻 ────────────────────────────────────────
    K = args.topk
    sims = np.zeros((len(Fva), K), np.float32)
    idxs = np.zeros((len(Fva), K), np.int64)
    B = 256
    for s in range(0, len(Fva), B):
        S = Fva[s:s + B] @ Ftr.T                    # (b, n_train)
        part = np.argpartition(-S, K - 1, axis=1)[:, :K]
        pv = np.take_along_axis(S, part, axis=1)
        order = np.argsort(-pv, axis=1)
        idxs[s:s + B] = np.take_along_axis(part, order, axis=1)
        sims[s:s + B] = np.take_along_axis(pv, order, axis=1)

    nn_sim = sims[:, 0]
    nn_lab = ytr[idxs[:, 0]]
    turn_va = np.abs(yva) > args.turn_threshold

    print(f"\n{'='*74}\n[1] val 帧在 train 里的最近邻相似度\n{'='*74}")
    for name, m in [('全部 val 帧', np.ones(len(yva), bool)),
                    ('val 转向帧', turn_va),
                    ('val 直飞帧', ~turn_va)]:
        if m.sum() == 0:
            continue
        v = nn_sim[m]
        print(f"  {name:<12} n={m.sum():4d}  中位={np.median(v):.4f}  "
              f"p25={np.percentile(v,25):.4f}  p75={np.percentile(v,75):.4f}  "
              f">{args.high_sim}: {np.mean(v>args.high_sim)*100:5.1f}%")

    # ── 高相似度近邻的标签是否冲突 ────────────────────────────────────────
    print(f"\n{'='*74}\n[2] 高相似度(>{args.high_sim})近邻的标签一致性 —— 判 M2 的关键\n{'='*74}")
    hi = nn_sim > args.high_sim
    hi_turn = hi & turn_va
    print(f"  val 转向帧中，有高相似 train 近邻的: {int(hi_turn.sum())}/{int(turn_va.sum())} "
          f"({hi_turn.sum()/max(turn_va.sum(),1)*100:.1f}%)")
    if hi_turn.sum():
        d = np.abs(yva[hi_turn] - nn_lab[hi_turn])
        same_sign = np.sign(yva[hi_turn]) == np.sign(nn_lab[hi_turn])
        nb_straight = np.abs(nn_lab[hi_turn]) <= args.turn_threshold
        print(f"    |Δyaw_rate| 中位 = {np.median(d):.4f}   p90 = {np.percentile(d,90):.4f}")
        print(f"    近邻符号相同    : {same_sign.mean()*100:5.1f}%")
        print(f"    ⭐近邻是『直飞』  : {nb_straight.mean()*100:5.1f}%  "
              f"(val 该转，train 的最像帧却不转 → 直接的标签冲突)")

    # top-k 内的标签方差：同一视觉邻域里标签有多散
    knn_lab = ytr[idxs]
    knn_std = knn_lab.std(axis=1)
    print(f"\n  top-{K} 近邻标签 std（视觉邻域内的标签发散度）:")
    for name, m in [('val 转向帧', turn_va), ('val 直飞帧', ~turn_va)]:
        if m.sum():
            print(f"    {name:<10} 中位 = {np.median(knn_std[m]):.4f}  "
                  f"p90 = {np.percentile(knn_std[m],90):.4f}")

    # ── 泄露核查（本项目的核心前置门）─────────────────────────────────────
    print(f"\n{'='*74}\n[3] 泄露核查：查询帧在参考集里的近重复比例\n{'='*74}")
    for th in (0.98, 0.99):
        r_all = float(np.mean(nn_sim >= th))
        r_turn = float(np.mean(nn_sim[turn_va] >= th)) if turn_va.any() else float('nan')
        print(f"  相似度 >= {th}:  全部 {r_all*100:5.2f}%   转向帧 {r_turn*100:5.2f}%")
    leak = float(np.mean(nn_sim >= 0.98))
    print(f"\n  判据: >=0.98 的占比 < 2%")
    print(f"  实测: {leak*100:.2f}%  ->  {'✅ 无泄露' if leak < 0.02 else '❌ 存在视觉重叠'}")
    print(f"  对照: v002 的 val 在 train 里 >=0.98 的占 13.6%（全部）/ 32.9%（转向帧）")
    out_leak = {'leak_ge_098_all': leak,
                'leak_ge_098_turn': float(np.mean(nn_sim[turn_va] >= 0.98)) if turn_va.any() else None,
                'leak_pass': bool(leak < 0.02)}

    # ── 判读 ─────────────────────────────────────────────────────────────
    print(f"\n{'='*74}\nT4 判读\n{'='*74}")
    frac_hi = float(hi_turn.sum() / max(turn_va.sum(), 1))
    if frac_hi < 0.3:
        print(f"  → 只有 {frac_hi*100:.0f}% 的 val 转向帧在 train 里有高相似邻居。")
        print("    【结论 A】模型基本没见过这些场景，属于普通的分布外泛化问题。")
        print("    加数据 / 加场景多样性有用。M2 不是主因。")
    else:
        nb_straight_r = float(np.mean(np.abs(nn_lab[hi_turn]) <= args.turn_threshold)) \
            if hi_turn.sum() else 0.0
        if nb_straight_r > 0.5:
            print(f"  → {frac_hi*100:.0f}% 的 val 转向帧有高相似邻居，"
                  f"但其中 {nb_straight_r*100:.0f}% 的邻居标签是『直飞』。")
            print("    【结论 C】**M2 成立**：视觉几乎相同却对应矛盾动作，")
            print("    前视图像信息不足以决定转向。必须加目标输入，加数据无用。")
        else:
            print(f"  → {frac_hi*100:.0f}% 有高相似邻居，且标签基本一致。")
            print("    【结论 B】模型见过且监督一致却仍做错 → 不是数据问题，")
            print("    是学习 / 表征 / 优化问题。")

    # ── 保存 ─────────────────────────────────────────────────────────────
    out = {
        'ref_dataset': args.dataset, 'ref_split': args.ref_split,
        'query_dataset': qds, 'query_split': args.query_split,
        'backbone': args.backbone, 'topk': K, 'high_sim': args.high_sim,
        'n_train': int(len(Ftr)), 'n_val': int(len(Fva)),
        'nn_sim_median_all': float(np.median(nn_sim)),
        'nn_sim_median_turn': float(np.median(nn_sim[turn_va])) if turn_va.any() else None,
        'val_turn_with_high_sim_neighbor': float(frac_hi),
        'high_sim_turn_neighbor_is_straight': float(
            np.mean(np.abs(nn_lab[hi_turn]) <= args.turn_threshold)) if hi_turn.sum() else None,
        'high_sim_turn_same_sign': float(
            np.mean(np.sign(yva[hi_turn]) == np.sign(nn_lab[hi_turn]))) if hi_turn.sum() else None,
        **out_leak,
    }
    with open(table_dir / 'neighbor_conflict.json', 'w') as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    import csv as _csv
    with open(table_dir / 'val_nn_pairs.csv', 'w', newline='') as f:
        wr = _csv.writer(f)
        wr.writerow(['val_sample', 'val_episode', 'val_yaw_rate', 'is_turning',
                     'nn_sim', 'nn_sample', 'nn_episode', 'nn_yaw_rate', 'abs_delta'])
        for i in range(len(Fva)):
            j = idxs[i, 0]
            wr.writerow([Sva[i], Eva[i], f'{yva[i]:.6f}', bool(turn_va[i]),
                         f'{nn_sim[i]:.6f}', Str[j], Etr[j], f'{ytr[j]:.6f}',
                         f'{abs(yva[i]-ytr[j]):.6f}'])

    try:
        import matplotlib; matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(13, 5))
        ax[0].hist(nn_sim[~turn_va], bins=50, alpha=.6, label='val straight', density=True)
        ax[0].hist(nn_sim[turn_va], bins=50, alpha=.6, label='val turning', density=True)
        ax[0].axvline(args.high_sim, color='r', ls='--', lw=1, label=f'high-sim {args.high_sim}')
        ax[0].set_xlabel('cosine sim to nearest TRAIN frame'); ax[0].set_ylabel('density')
        ax[0].set_title(f'val -> train nearest-neighbour similarity ({args.backbone})')
        ax[0].legend(fontsize=8); ax[0].grid(alpha=.3)

        ax[1].scatter(nn_sim[~turn_va], np.abs(yva - nn_lab)[~turn_va], s=6,
                      alpha=.3, label='val straight')
        ax[1].scatter(nn_sim[turn_va], np.abs(yva - nn_lab)[turn_va], s=10,
                      alpha=.5, color='tab:red', label='val turning')
        ax[1].axvline(args.high_sim, color='r', ls='--', lw=1)
        ax[1].set_xlabel('cosine sim to nearest TRAIN frame')
        ax[1].set_ylabel('|yaw_rate(val) - yaw_rate(nn)|')
        ax[1].set_title('high similarity + large label gap = label conflict (M2)')
        ax[1].legend(fontsize=8); ax[1].grid(alpha=.3)
        fig.tight_layout()
        fig.savefig(fig_dir / f'neighbor_conflict_{args.backbone}.png', dpi=130)
        print(f"\n  图: {fig_dir}/neighbor_conflict_{args.backbone}.png")
    except Exception as e:
        print(f'[WARN] 跳过作图: {e}')

    print(f"  表: {table_dir}/neighbor_conflict.json | val_nn_pairs.csv")


if __name__ == '__main__':
    main()

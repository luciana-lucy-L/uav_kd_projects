#!/usr/bin/env python3
"""
t1_train_reconstruction.py — R1 诊断实验 T1「训练集自身复现测试」

问题：模型在**它见过的训练数据**上能不能复现教师的转向？

做法：加载一个 run 的 config.yaml + checkpoint，在 train / val 上前向推理，
统计预测 yaw_rate 与标签 yaw_rate 的分布差异（整体 / 转向子集 / 直飞子集 /
逐 episode），输出对比表、逐样本 CSV 与散点图。

设计说明（见 docs/40_experiments/41_diagnostics.md §T1）：
  * v002 数据集没有 is_turning 字段（那是 v2 的规划字段），这里用
    |yaw_rate| > --turn-threshold 离线计算。实测 v002 的 |yaw_rate| 在
    (0.01, 0.30) 区间内没有任何样本，因此该阈值在 (0.01, 0.30] 内取值不影响结果。
  * BC 用 filter_valid_traj=False（train 6722 帧），TrajKD / SelfRedWP 用 True
    （train 6004 帧）。跨臂对比必须加 --common-subset 强制统一到公共子集，
    否则违反 CLAUDE.md §11「跨臂比较只用可比指标」。
  * SelfRedWP 是两遍前向（predict_traj → 画红点 → predict_ctrl），且部署期红点
    来自自己的预测，因此这里固定 force_self=True 复现部署路径。
  * 推理一律 model.eval()（关掉 dropout=0.3）；训练日志里的 train_loss 是开着
    dropout 算的，不可直接对比。

用法：
  conda activate dbc241
  cd /home/l/uav_kd_project

  # 冒烟测试
  python kd_uav/eval/t1_train_reconstruction.py --run runs/bc_v002/20260701_142506 --limit 200

  # 全量
  python kd_uav/eval/t1_train_reconstruction.py --run runs/bc_v002/20260701_142506
  python kd_uav/eval/t1_train_reconstruction.py --run runs/traj_kd/20260702_131051
  python kd_uav/eval/t1_train_reconstruction.py --run runs/self_red_wp/20260704_162940

  # 三臂公共子集 + 汇总
  python kd_uav/eval/t1_train_reconstruction.py --run <每个 run> --common-subset
  python kd_uav/eval/t1_train_reconstruction.py --compare
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import yaml
from torch.utils.data import DataLoader, Subset

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.uav_kd_dataset import UavKdDataset

DIM_LABELS = ['vx_b', 'vy_b', 'vz_b', 'yaw_rate']


# ── Run 识别与模型构建 ────────────────────────────────────────────────────────

def detect_arch(cfg, run_dir):
    """
    从 config.yaml 判断这个 run 属于哪个臂。

    SelfRedWP 与 TrajKD 的 state_dict 键完全相同（都是 backbone / traj_head /
    ctrl_head），无法靠权重区分；但只有 SelfRedWP 的 config 带 'curriculum' 段。
    """
    if 'curriculum' in cfg:
        return 'self_red_wp'
    if 'K' in cfg.get('model', {}) or 'lambda_traj' in cfg.get('loss', {}):
        return 'traj_kd'
    return 'bc'


def build_model(arch, cfg, device):
    mcfg = cfg['model']
    # pretrained=False：权重马上会被 checkpoint 覆盖，没必要下载 ImageNet 权重
    kw = dict(pretrained=False,
              freeze_backbone=mcfg.get('freeze_backbone', False),
              hidden_dim=mcfg.get('hidden_dim', 256),
              dropout=mcfg.get('dropout', 0.3))
    if arch == 'bc':
        from kd_uav.models.control_head import BCPolicy
        model = BCPolicy.build(**kw)
    elif arch == 'traj_kd':
        from kd_uav.models.trajectory_head import TrajKDPolicy
        model = TrajKDPolicy.build(K=mcfg.get('K', 10), **kw)
    elif arch == 'self_red_wp':
        from kd_uav.models.self_red_wp_policy import SelfRedWPPolicy
        model = SelfRedWPPolicy.build(K=mcfg.get('K', 10), **kw)
    else:
        raise ValueError(f'unknown arch: {arch}')
    return model.to(device)


# ── 前向 ──────────────────────────────────────────────────────────────────────

@torch.no_grad()
def forward_split(model, arch, loader, cfg, device):
    """返回 dict：pred (N,4) / label (N,4) / sample_id / episode_id"""
    model.eval()   # ⚠️ 必须关 dropout
    preds, labels, sids, eids = [], [], [], []

    if arch == 'self_red_wp':
        from kd_uav.train.train_self_red_wp import build_annotated_batch
        lookahead = cfg['curriculum']['lookahead']
        h, w = cfg['dataset']['image_size']

    for batch in loader:
        img  = batch['image'].to(device)
        ctrl = batch['ctrl_body']

        if arch == 'bc':
            pred = model(img)
        elif arch == 'traj_kd':
            pred = model.forward_ctrl_only(img)      # 部署路径：只走控制头
        else:  # self_red_wp：两遍前向，红点来自模型自己的预测（部署路径）
            traj_pred = model.predict_traj(img)
            traj_gt   = batch['traj_body'][:, :, :3].to(device)
            annotated = build_annotated_batch(
                traj_gt, traj_pred, batch['image_raw_bgr'],
                p_self=1.0, lookahead=lookahead, K=traj_gt.shape[1],
                image_size=(h, w), device=device, force_self=True,
            )
            pred = model.predict_ctrl(annotated)

        preds.append(pred.cpu().numpy())
        labels.append(ctrl.numpy())
        sids.extend(batch['sample_id'])
        eids.extend(batch['episode_id'])

    return dict(pred=np.concatenate(preds), label=np.concatenate(labels),
                sample_id=sids, episode_id=eids)


# ── 指标 ──────────────────────────────────────────────────────────────────────

def _slope_through_origin(label, pred):
    denom = float((label ** 2).sum())
    return float((label * pred).sum() / denom) if denom > 0 else float('nan')


def compute_metrics(res, turn_th):
    """T1 的全部统计量。yaw_rate 是主角，其余三维只报 MSE。"""
    pred, label = res['pred'], res['label']
    p, l = pred[:, 3], label[:, 3]
    turn = np.abs(l) > turn_th
    straight = ~turn
    mse = ((pred - label) ** 2).mean(axis=0)

    m = {
        'n': int(len(l)),
        # ⭐ 主指标 A：整体幅值复现比
        'label_yr_std': float(l.std()),
        'pred_yr_std':  float(p.std()),
        'yr_std_ratio': float(p.std() / l.std()) if l.std() > 0 else float('nan'),
        # 形状指标：比 std 比值更抗离群点
        'slope_origin': _slope_through_origin(l, p),
        'pearson_r':    float(np.corrcoef(l, p)[0, 1]) if l.std() > 0 and p.std() > 0 else float('nan'),
        # 转向子集
        'n_turn':          int(turn.sum()),
        'turn_frac':       float(turn.mean()),
        'turn_label_absmean': float(np.abs(l[turn]).mean()) if turn.any() else float('nan'),
        'turn_pred_absmean':  float(np.abs(p[turn]).mean()) if turn.any() else float('nan'),
        # ⭐ 主指标 B：转向帧幅值比 —— 整体 std 会被 82% 的零标签稀释
        'turn_amp_ratio':  float(np.abs(p[turn]).mean() / np.abs(l[turn]).mean()) if turn.any() and np.abs(l[turn]).mean() > 0 else float('nan'),
        # ⭐ 区分 M1 / M2：≈50% 说明方向都是随机的
        'turn_sign_acc':   float((np.sign(p[turn]) == np.sign(l[turn])).mean()) if turn.any() else float('nan'),
        'turn_yr_mse':     float(((p[turn] - l[turn]) ** 2).mean()) if turn.any() else float('nan'),
        # 直飞子集：模型是否学会了「默认不转」
        'straight_pred_yr_std':     float(p[straight].std()) if straight.any() else float('nan'),
        'straight_pred_yr_absmean': float(np.abs(p[straight]).mean()) if straight.any() else float('nan'),
        'straight_yr_mse':          float(((p[straight] - l[straight]) ** 2).mean()) if straight.any() else float('nan'),
        # 四维 MSE（⚠️ 不与 train.log 的 loss 对比：那个是开 dropout 算的）
        'ctrl_mse_mean': float(mse.mean()),
    }
    for i, name in enumerate(DIM_LABELS):
        m[f'mse_{name}'] = float(mse[i])
    m['turn_straight_mse_ratio'] = (m['turn_yr_mse'] / m['straight_yr_mse']
                                    if m['straight_yr_mse'] and m['straight_yr_mse'] > 0 else float('nan'))
    return m


def compute_episode_metrics(res, turn_th):
    p, l = res['pred'][:, 3], res['label'][:, 3]
    eids = np.array(res['episode_id'])
    rows = []
    for e in sorted(set(eids.tolist())):
        k = eids == e
        turn = k & (np.abs(l) > turn_th)
        rows.append({
            'episode_id': e,
            'n': int(k.sum()),
            'label_yr_std': float(l[k].std()),
            'pred_yr_std':  float(p[k].std()),
            'yr_std_ratio': float(p[k].std() / l[k].std()) if l[k].std() > 0 else float('nan'),
            'n_turn': int(turn.sum()),
            'turn_label_absmean': float(np.abs(l[turn]).mean()) if turn.any() else float('nan'),
            'turn_pred_absmean':  float(np.abs(p[turn]).mean()) if turn.any() else float('nan'),
            'turn_sign_acc': float((np.sign(p[turn]) == np.sign(l[turn])).mean()) if turn.any() else float('nan'),
        })
    return rows


# ── 输出 ──────────────────────────────────────────────────────────────────────

def print_metrics(tag, m):
    print(f"\n── {tag} ── n={m['n']}")
    print(f"  [整体]   label_yr_std={m['label_yr_std']:.4f}  pred_yr_std={m['pred_yr_std']:.4f}"
          f"  ⭐ratio={m['yr_std_ratio']:.3f}   slope={m['slope_origin']:.3f}  r={m['pearson_r']:.3f}")
    print(f"  [转向]   n={m['n_turn']} ({m['turn_frac']*100:.1f}%)  "
          f"|label|={m['turn_label_absmean']:.4f}  |pred|={m['turn_pred_absmean']:.4f}"
          f"  ⭐amp_ratio={m['turn_amp_ratio']:.3f}   ⭐sign_acc={m['turn_sign_acc']*100:.1f}%")
    print(f"  [直飞]   pred_yr_std={m['straight_pred_yr_std']:.4f}  "
          f"|pred|mean={m['straight_pred_yr_absmean']:.4f}")
    print(f"  [MSE]    yaw={m['mse_yaw_rate']:.4f}  vx={m['mse_vx_b']:.4f}  vy={m['mse_vy_b']:.4f}"
          f"  转向/直飞={m['turn_straight_mse_ratio']:.1f}x")


def verdict(m_train, m_val):
    """T1 判读（docs/40_experiments/41_diagnostics.md §T1）"""
    rt, rv = m_train['turn_amp_ratio'], m_val['turn_amp_ratio']
    print("\n" + "=" * 78)
    print("T1 判读（依据转向帧幅值比 turn_amp_ratio）")
    print(f"  train = {rt:.3f}   val = {rv:.3f}")
    if rt < 0.4:
        print("  → 训练集上就复现不了。【不是数据量问题】，指向 M1 / M2。加数据无用。")
        print("    下一步建议：优先跑 T3（加权 / 平衡采样），直接检验 M1。")
    elif rt >= 0.7 and rv < 0.4:
        print("  → 训练集能复现、验证集不能。【是泛化问题】，用户的『数据不足』假设在这个意义上成立。")
        print("    ⚠️ caveat：val 的转向帧 100% 来自 ep_test_006 一条 episode，证据强度有限。")
    else:
        print("  → 处于中间区间，需结合 sign_acc 与逐 episode 表判断，不要草率下结论。")
    if not np.isnan(m_train['turn_sign_acc']) and m_train['turn_sign_acc'] < 0.6:
        print("  ⚠️ 训练集转向帧的符号一致率接近随机 → M2（标签多峰）的强信号，优先做 T4。")
    print("=" * 78)


def save_outputs(out_dir, stem, res_by_split, metrics, episodes):
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / f'{stem}_metrics.json', 'w') as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)

    import csv
    with open(out_dir / f'{stem}_samples.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['split', 'sample_id', 'episode_id']
                   + [f'label_{d}' for d in DIM_LABELS] + [f'pred_{d}' for d in DIM_LABELS])
        for split, res in res_by_split.items():
            for i in range(len(res['sample_id'])):
                w.writerow([split, res['sample_id'][i], res['episode_id'][i]]
                           + [f'{v:.6f}' for v in res['label'][i]]
                           + [f'{v:.6f}' for v in res['pred'][i]])

    with open(out_dir / f'{stem}_episodes.csv', 'w', newline='') as f:
        rows = [dict(split=s, **r) for s, rs in episodes.items() for r in rs]
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


def save_figure(fig_path, stem, res_by_split, turn_th, exp):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
    except Exception as e:
        print(f'[WARN] 跳过作图：{e}')
        return

    splits = list(res_by_split.keys())
    fig, axes = plt.subplots(2, len(splits), figsize=(5.5 * len(splits), 9), squeeze=False)
    for j, s in enumerate(splits):
        l, p = res_by_split[s]['label'][:, 3], res_by_split[s]['pred'][:, 3]
        ax = axes[0][j]
        ax.scatter(l, p, s=4, alpha=0.25, edgecolors='none')
        lim = max(np.abs(l).max(), np.abs(p).max()) * 1.05
        ax.plot([-lim, lim], [-lim, lim], 'r--', lw=1, label='y=x (perfect)')
        k = _slope_through_origin(l, p)
        ax.plot([-lim, lim], [-lim * k, lim * k], 'g-', lw=1, label=f'slope={k:.3f}')
        ax.axvline(turn_th, color='gray', lw=0.5); ax.axvline(-turn_th, color='gray', lw=0.5)
        ax.set_xlabel('label yaw_rate'); ax.set_ylabel('pred yaw_rate')
        ax.set_title(f'{s}: pred vs label yaw_rate'); ax.legend(fontsize=7); ax.grid(alpha=0.3)

        ax = axes[1][j]
        bins = np.linspace(-lim, lim, 81)
        ax.hist(l, bins=bins, alpha=0.55, label='label', log=True)
        ax.hist(p, bins=bins, alpha=0.55, label='pred', log=True)
        ax.set_xlabel('yaw_rate'); ax.set_ylabel('count (log)')
        ax.set_title(f'{s}: distribution'); ax.legend(fontsize=8); ax.grid(alpha=0.3)

    fig.suptitle(f'{exp} — {stem}')
    fig.tight_layout()
    fig_path.mkdir(parents=True, exist_ok=True)
    fig.savefig(fig_path / f'{stem}.png', dpi=130)
    plt.close(fig)
    print(f'  图: {fig_path / f"{stem}.png"}')


# ── compare 模式 ──────────────────────────────────────────────────────────────

def run_compare(table_dir, exp):
    import csv
    files = sorted(table_dir.glob('*_metrics.json'))
    if not files:
        print(f'[ERR] {table_dir} 下没有 *_metrics.json，先跑各个 run'); return
    rows = []
    for fp in files:
        d = json.load(open(fp))
        for split, m in d['splits'].items():
            rows.append(dict(run=d['run_name'], arch=d['arch'], ckpt=d['ckpt'],
                             subset=d['subset'], split=split,
                             **{k: m[k] for k in
                                ('n', 'label_yr_std', 'pred_yr_std', 'yr_std_ratio',
                                 'slope_origin', 'n_turn', 'turn_label_absmean',
                                 'turn_pred_absmean', 'turn_amp_ratio', 'turn_sign_acc',
                                 'straight_pred_yr_std', 'mse_yaw_rate')}))
    out = table_dir / f'{exp}_summary.csv'
    with open(out, 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

    hdr = f"{'run':<14}{'ckpt':<6}{'subset':<8}{'split':<7}{'n':>6}{'lbl_std':>9}{'prd_std':>9}{'ratio':>8}{'amp_r':>8}{'sign%':>8}"
    print('\n' + hdr); print('-' * len(hdr))
    for r in rows:
        print(f"{r['run']:<14}{r['ckpt']:<6}{r['subset']:<8}{r['split']:<7}{r['n']:>6}"
              f"{r['label_yr_std']:>9.4f}{r['pred_yr_std']:>9.4f}{r['yr_std_ratio']:>8.3f}"
              f"{r['turn_amp_ratio']:>8.3f}{r['turn_sign_acc']*100:>8.1f}")
    print(f'\n汇总表: {out}')
    print('⚠️ 只比较 subset 相同的行；common 子集才满足 CLAUDE.md §11 的可比性。')


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description='T1 训练集自身复现测试')
    ap.add_argument('--run', help='run 目录，如 runs/bc_v002/20260701_142506')
    ap.add_argument('--ckpt', default='both', choices=['best', 'last', 'both'],
                    help='best_model.pt / last_model.pt / 两个都跑（默认）')
    ap.add_argument('--splits', default='train,val')
    ap.add_argument('--dataset', default=None,
                    help='覆盖 run config 里的 processed_dir。用于在**新地图**的测试集上'
                         '评估已有权重（跨地图泛化测量），而不是回到训练用的 v002。')
    ap.add_argument('--turn-threshold', type=float, default=0.15,
                    help='|yaw_rate| 超过此值算转向帧（v002 上 (0.01,0.30] 内取值等价）')
    ap.add_argument('--common-subset', action='store_true',
                    help='强制 filter_valid_traj=True，统一到三臂公共子集（跨臂对比必须加）')
    ap.add_argument('--limit', type=int, default=0, help='每个 split 只取 N 帧（等间隔抽样，冒烟测试用）')
    ap.add_argument('--batch-size', type=int, default=64)
    ap.add_argument('--num-workers', type=int, default=4)
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    ap.add_argument('--exp', default='T1',
                    help='实验名，产物目录按 results/<类型>/<实验名>/ 约定派生')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--compare', action='store_true', help='汇总已有结果，不做推理')
    args = ap.parse_args()

    # 产物布局约定（docs/40_experiments/40_experiments.md §6）：
    #   results/tables/<exp>/   results/figures/<exp>/
    root = Path(args.results_root)
    table_dir = root / 'tables'  / args.exp
    fig_dir   = root / 'figures' / args.exp
    if args.compare:
        run_compare(table_dir, args.exp); return
    if not args.run:
        ap.error('需要 --run（或 --compare）')

    run_dir = Path(args.run)
    cfg = yaml.safe_load(open(run_dir / 'config.yaml'))
    arch = detect_arch(cfg, run_dir)
    run_name = run_dir.parent.name
    device = torch.device(args.device)

    dcfg = cfg['dataset']
    if args.dataset:
        dcfg = dict(dcfg, processed_dir=args.dataset)
    h, w = dcfg['image_size']
    filter_valid_traj = True if args.common_subset else dcfg['filter_valid_traj']
    subset_tag = 'common' if args.common_subset else 'native'

    print(f"Run      : {run_dir}")
    print(f"Arch     : {arch}   (run_name={run_name})")
    print(f"Device   : {device}")
    print(f"Dataset  : {dcfg['processed_dir']}  filter_static={dcfg['filter_static']} "
          f"filter_valid_traj={filter_valid_traj}  [{subset_tag}]")
    print(f"转向阈值 : |yaw_rate| > {args.turn_threshold}")

    ckpts = {'best': 'best_model.pt', 'last': 'last_model.pt'}
    if args.ckpt != 'both':
        ckpts = {args.ckpt: ckpts[args.ckpt]}

    model = build_model(arch, cfg, device)

    for ck_tag, ck_file in ckpts.items():
        ck_path = run_dir / ck_file
        if not ck_path.exists():
            print(f"[WARN] 缺少 {ck_path}，跳过"); continue
        state = torch.load(ck_path, map_location=device, weights_only=True)
        model.load_state_dict(state, strict=True)
        print(f"\n>>> checkpoint: {ck_file}")

        res_by_split, metrics_by_split, eps_by_split = {}, {}, {}
        for split in args.splits.split(','):
            ds = UavKdDataset(processed_dir=dcfg['processed_dir'], split=split,
                              image_size=(h, w), label='ctrl_body',
                              filter_static=dcfg['filter_static'],
                              filter_valid_traj=filter_valid_traj,
                              return_raw_image=(arch == 'self_red_wp'))
            if args.limit and args.limit < len(ds):
                idx = np.linspace(0, len(ds) - 1, args.limit).astype(int)  # 等间隔，覆盖所有 episode
                ds = Subset(ds, idx.tolist())
            loader = DataLoader(ds, batch_size=args.batch_size, shuffle=False,
                                num_workers=args.num_workers, drop_last=False)
            res = forward_split(model, arch, loader, cfg, device)
            res_by_split[split] = res
            metrics_by_split[split] = compute_metrics(res, args.turn_threshold)
            eps_by_split[split] = compute_episode_metrics(res, args.turn_threshold)
            print_metrics(f'{run_name} / {ck_file} / {split} [{subset_tag}]', metrics_by_split[split])

            print(f"  [逐 episode]")
            for r in eps_by_split[split]:
                sa = '   n/a' if np.isnan(r['turn_sign_acc']) else f"{r['turn_sign_acc']*100:5.1f}%"
                tp = ' n/a  ' if np.isnan(r['turn_pred_absmean']) else f"{r['turn_pred_absmean']:.4f}"
                tl = ' n/a  ' if np.isnan(r['turn_label_absmean']) else f"{r['turn_label_absmean']:.4f}"
                print(f"    {r['episode_id']:<14} n={r['n']:>5}  n_turn={r['n_turn']:>4}  "
                      f"lbl_std={r['label_yr_std']:.3f} prd_std={r['pred_yr_std']:.3f}  "
                      f"|lbl|={tl} |prd|={tp}  sign={sa}")

        if 'train' in metrics_by_split and 'val' in metrics_by_split and not args.limit:
            verdict(metrics_by_split['train'], metrics_by_split['val'])

        ds_tag = Path(dcfg['processed_dir']).name
        stem = f'{run_name}_{ck_tag}_{subset_tag}'
        if args.dataset:
            stem += f'_on_{ds_tag}'
        stem += (f'_limit{args.limit}' if args.limit else '')
        payload = dict(run=str(run_dir), run_name=run_name, arch=arch, ckpt=ck_tag,
                       subset=subset_tag, turn_threshold=args.turn_threshold,
                       filter_static=dcfg['filter_static'], filter_valid_traj=filter_valid_traj,
                       limit=args.limit, splits=metrics_by_split)
        save_outputs(table_dir, stem, res_by_split, payload, eps_by_split)
        save_figure(fig_dir, stem, res_by_split, args.turn_threshold, args.exp)
        print(f"  表: {table_dir}/{stem}_metrics.json | _samples.csv | _episodes.csv")


if __name__ == '__main__':
    main()

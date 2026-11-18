#!/usr/bin/env python3
"""
ds1_seq_figures.py — Omni-View IL 学生（T=5 时序 vs T=1 单帧）的汇报用图，全部在 val（floorplan3）上

  fig1_metrics.png   : 主要指标 T5 vs T1（val-clean，种子均值 ± 标准差）
  fig2_yaw_series.png: 一条 val episode 的 yaw_rate 时间序列：教师（实际）vs T5 vs T1
  fig3_yaw_scatter.png: 预测 vs 教师 yaw_rate 散点（转向幅值压缩一眼可见）
  fig4_topdown.png   : floorplan3 俯视图：实际飞行轨迹 + 目标点 + 每隔若干帧的预测路点（traj 头）vs 教师 L4
⛔ 不画走廊 test：T5 / T1 等设计还在选，走廊零风险。

用法（conda dbc241）：
  python kd_uav/eval/ds1_seq_figures.py --exp ds1_seq_il
输出：results/figures/<exp>/fig*.png
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_seq_dataset import load_action  # noqa: E402
from kd_uav.datasets.ds1_dataset import load_episode, read_manifest  # noqa: E402
from kd_uav.eval.t13_map_geometry import WORLD_ROOT  # noqa: E402
from kd_uav.eval.t24_truth_route import TruthMap  # noqa: E402
from kd_uav.train.train_ds1_traj import near_dup_keys  # noqa: E402

TEACHER, T5, T1 = '#52514e', '#2a78d6', '#eb6834'
plt.rcParams.update({'font.size': 10, 'axes.spines.top': False, 'axes.spines.right': False,
                     'axes.grid': True, 'grid.color': '#e6e5e0', 'grid.linewidth': 0.6,
                     'axes.edgecolor': '#8a8984', 'axes.labelcolor': '#0b0b0b', 'figure.facecolor': '#fcfcfb',
                     'axes.facecolor': '#fcfcfb', 'savefig.facecolor': '#fcfcfb'})


def runs(exp_dir, target, T):
    return sorted(exp_dir.glob(f'{target}_T{T}_s*'))


def fig_metrics(exp_dir, out):
    spec = [('action', 'yaw_rate_MAE', 'yaw_rate MAE (rad/s) ↓'), ('action', 'yaw_rate_r', 'yaw_rate Pearson r ↑'),
            ('action', 'yaw_amp_ratio', 'yaw amplitude ratio (1 = teacher)'),
            ('action', 'vx_MAE', 'vx MAE (m/s) ↓'),
            ('traj', 'ADE', 'waypoint ADE (m) ↓'), ('traj', 'turn_ADE', 'turning-frame ADE (m) ↓')]
    fig, axes = plt.subplots(1, len(spec), figsize=(15, 3.2))
    for ax, (tg, k, lab) in zip(axes, spec):
        for x, T, c in ((0, 5, T5), (1, 1, T1)):
            v = [json.load(open(p / 'metrics.json'))['val_clean'][k] for p in runs(exp_dir, tg, T)]
            ax.bar(x, np.mean(v), width=0.6, color=c, yerr=np.std(v, ddof=1) if len(v) > 1 else 0,
                   capsize=4, error_kw=dict(ecolor='#0b0b0b', lw=1))
            ax.scatter([x] * len(v), v, s=14, color='#0b0b0b', zorder=3)
            top = np.mean(v) + (np.std(v, ddof=1) if len(v) > 1 else 0)
            ax.text(x, max(top, max(v)) * 1.02, f'{np.mean(v):.3f}', ha='center', va='bottom', fontsize=9, color='#0b0b0b')
        if k == 'yaw_amp_ratio':
            ax.axhline(1.0, color=TEACHER, ls=':', lw=1)
        ax.margins(y=0.15)
        ax.set_xticks([0, 1]); ax.set_xticklabels(['T=5\n(sequence)', 'T=1\n(single frame)'])
        ax.set_title(lab, fontsize=9.5); ax.grid(axis='x', visible=False)
    fig.suptitle('Omni-View IL student on ds1 val-clean (floorplan3): sequence vs single frame, 2 seeds each (dots)', fontsize=11)
    fig.tight_layout(); fig.savefig(out / 'fig1_metrics.png', dpi=150); plt.close(fig)


def val_data(processed, ep):
    man = {m['episode']: m for m in read_manifest(processed)}
    _, goal, traj, _, keys = load_episode(processed, man[ep])
    act = load_action(man[ep], [f for _, f in keys])
    return man[ep], goal, traj, keys, act


def preds(exp_dir, target, T, seed, keys):
    z = np.load(exp_dir / f'{target}_T{T}_s{seed}' / 'val_pred.npz')
    pos = {tuple(k): i for i, k in enumerate(z['keys'])}
    return z['pred'][[pos[k] for k in keys]]


def fig_series(exp_dir, processed, ep, out):
    m, _, _, keys, act = val_data(processed, ep)
    ts = {r['frame_id']: float(r['timestamp']) for r in csv.DictReader(open(Path(m['raw']) / 'index.csv'))}
    t = np.array([ts[f] for _, f in keys]); t -= t[0]
    p5, p1 = preds(exp_dir, 'action', 5, 0, keys), preds(exp_dir, 'action', 1, 0, keys)
    fig, ax = plt.subplots(figsize=(13, 3.6))
    ax.plot(t, act[:, 2], color=TEACHER, lw=2, label='teacher (UAV realized)')
    ax.plot(t, p5[:, 2], color=T5, lw=1.5, label='student T=5')
    ax.plot(t, p1[:, 2], color=T1, lw=1.5, label='student T=1')
    ax.set_xlabel('time in episode (s, kept frames only)'); ax.set_ylabel('yaw rate (rad/s)')
    ax.legend(loc='upper right', ncol=3, frameon=False)
    ax.set_title(f'{ep}: yaw rate over the flight (seed 0)', fontsize=10.5)
    fig.tight_layout(); fig.savefig(out / 'fig2_yaw_series.png', dpi=150); plt.close(fig)


def fig_scatter(exp_dir, processed, out, dup):
    eps = [m['episode'] for m in read_manifest(processed) if m['split'] == 'val']
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.4), sharex=True, sharey=True)
    for ax, T, c in zip(axes, (5, 1), (T5, T1)):
        X, Y = [], []
        for ep in eps:
            _, _, _, keys, act = val_data(processed, ep)
            p = preds(exp_dir, 'action', T, 0, keys)
            ok = np.array([k not in dup for k in keys])
            X.append(act[ok, 2]); Y.append(p[ok, 2])
        X, Y = np.concatenate(X), np.concatenate(Y)
        ax.scatter(X, Y, s=9, color=c, alpha=0.45, linewidths=0)
        ax.plot([-1.8, 1.8], [-1.8, 1.8], color=TEACHER, ls=':', lw=1)
        a, b = np.polyfit(X, Y, 1)
        ax.plot([-1.8, 1.8], [a * -1.8 + b, a * 1.8 + b], color='#0b0b0b', lw=1.2)
        ax.set_title(f'T={T}: r = {np.corrcoef(X, Y)[0, 1]:.2f}, fitted slope = {a:.2f}', fontsize=10)
        ax.set_xlabel('teacher yaw rate (rad/s)')
        ax.set_aspect('equal')
    axes[0].set_ylabel('student yaw rate (rad/s)')
    fig.suptitle('val-clean frames, seed 0 (dotted = perfect, solid = fit)', fontsize=10.5)
    fig.tight_layout(); fig.savefig(out / 'fig3_yaw_scatter.png', dpi=150); plt.close(fig)


def fig_topdown(exp_dir, processed, ep, out, every=6):
    m, goal, traj, keys, _ = val_data(processed, ep)
    pose = {r['frame_id']: r for r in csv.DictReader(open(Path(m['raw']) / 'S_state/pose.csv'))}
    allp = np.array([[float(r['x']), float(r['y'])] for r in pose.values()
                     if r['x'] not in ('nan', '') and math.isfinite(float(r['x']))])
    gl = list(csv.DictReader(open(Path(m['raw']) / 'M_mission/goal.csv')))
    goals = sorted({(round(float(r['goal_x_w']), 2), round(float(r['goal_y_w']), 2)) for r in gl})
    tm = TruthMap(WORLD_ROOT / 'floorplan3/floorplan3_static.world')
    P = {T: preds(exp_dir, 'traj', T, 0, keys).reshape(len(keys), -1, 3) for T in (5, 1)}
    lo, hi = allp.min(0) - 2, allp.max(0) + 2
    fig, axes = plt.subplots(2, 1, figsize=(13, 8.2))
    for ax, T, c in zip(axes, (5, 1), (T5, T1)):
        ax.imshow(tm.occ, origin='lower', cmap='Greys', vmin=0, vmax=1.6, alpha=0.9,
                  extent=[tm.x0, tm.x0 + tm.W * 0.1, tm.y0, tm.y0 + tm.H * 0.1])
        ax.plot(allp[:, 0], allp[:, 1], color='#b9b8b2', lw=1, label='flown path')
        for n, (_, fid) in enumerate(keys):
            if n % every:
                continue
            p = pose[fid]; x, y, yw = float(p['x']), float(p['y']), float(p['yaw'])
            R = np.array([[math.cos(yw), -math.sin(yw)], [math.sin(yw), math.cos(yw)]])
            tw = traj[n, :, :2] @ R.T + [x, y]; pw = P[T][n, :, :2] @ R.T + [x, y]
            ax.plot(*np.r_[[[x, y]], tw].T, color=TEACHER, lw=2, label='teacher L4' if n == 0 else None)
            ax.plot(*np.r_[[[x, y]], pw].T, color=c, lw=1.6, label=f'student T={T}' if n == 0 else None)
        g = np.array(goals)
        ax.scatter(g[:, 0], g[:, 1], marker='*', s=110, color='#0b0b0b', zorder=4, label='goals')
        ax.set_xlim(lo[0], hi[0]); ax.set_ylim(lo[1], hi[1]); ax.set_aspect('equal'); ax.grid(False)
        ax.set_title(f'T={T} (every {every}th kept frame, seed 0)', fontsize=10.5)
        ax.legend(loc='upper left', bbox_to_anchor=(1.0, 1.0), fontsize=8.5, frameon=False)
    fig.suptitle(f'{ep}: predicted 10-point local path vs teacher, top view (m)', fontsize=11)
    fig.tight_layout(); fig.savefig(out / 'fig4_topdown.png', dpi=150); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_seq_il')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--near-dup', default='results/tables/ds1_batch1_c3/nn_val.csv')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episode', default='val__floorplan3-dyn8__r01')
    args = ap.parse_args()
    exp_dir = Path(args.runs_root) / args.exp
    out = Path(args.results_root) / 'figures' / args.exp
    out.mkdir(parents=True, exist_ok=True)
    fig_metrics(exp_dir, out)
    fig_series(exp_dir, args.processed, args.episode, out)
    fig_scatter(exp_dir, args.processed, out, near_dup_keys(args.near_dup))
    fig_topdown(exp_dir, args.processed, args.episode, out)
    print(f'→ {out}')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
ds1_learning_curve.py — 汇总 LC1（train_ds1_traj.py 各档 × 各种子），加两条基线，按预先定好的判据给结论

基线（不训练，同一 val 帧、同一指标）：
  straight：沿目标方向的直线，第 j 点距离 = 100% 训练集标签第 j 点平均弧长（不超过目标距离）
  mean    ：100% 训练集标签的平均轨迹（机体系，与输入无关）
判据（2026-11-18 红队决策门，主口径 val-clean，主指标 ADE）：
  σ = 67% 与 100% 两档种子标准差的合并值 sqrt((σ67² + σ100²)/2)
  上升：ADE(67%) − ADE(100%) > 2σ                  ⇒ 采第二批
  持平：|ΔADE| ≤ σ_ADE 且 |Δr| ≤ σ_r                ⇒ 已饱和，不再采
  贴地：所有档 heading_r < 0.2                      ⇒ 停采，回 41_diagnostics 重审
  其余：不下结论
  ⚠️ 事后发现（汇总前，基线已算、4 个 run 已出）：L4 末点方位与目标方向 r=0.998（直线基线），heading_r 判据与「贴地」退化，
     只保留 ADE 判据；另报描述性指标 detour（不进判定）：教师标签偏离目标射线 >DETOUR_M 的帧上 ADE 与直线基线之比
  --criterion ade（11-25 全量曲线起，跑之前定）：持平只看 |ΔADE| ≤ σ_ADE，去掉已证实退化的 r 条件；其余判据不变
  无信息：σ_ADE ≥ ADE(17%) − ADE(100%)               ⇒ 曲线被种子噪声淹没，先补 val，不是补 train
  val-clean 与 val-all 判定不同 ⇒ 结论作废

用法（conda dbc241）：
  python kd_uav/eval/ds1_learning_curve.py --exp ds1_lc1
输出：results/tables/<exp>/{runs.csv, curve.csv, baselines.csv, verdict.txt}、results/figures/<exp>/curve.png
"""
import argparse
import csv
import json
import math
import sys
from pathlib import Path

import matplotlib
import matplotlib.ticker
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.datasets.ds1_dataset import GOAL_CLIP, Ds1Dataset  # noqa: E402
from kd_uav.train.train_ds1_traj import metrics, near_dup_keys, train_subset, val_episodes  # noqa: E402

KEYS = ['ADE', 'FDE', 'turn_ADE', 'heading_amp_ratio', 'heading_r']
DETOUR_M = 0.3


def lateral_dev(traj, goal):
    """标签各点到目标射线（机体系）的最大横向距离。"""
    g = goal[:, :2] / np.linalg.norm(goal[:, :2], axis=1, keepdims=True)
    return np.abs(traj[..., 0] * g[:, None, 1] - traj[..., 1] * g[:, None, 0]).max(1)


def detour(pred, straight, va, mask):
    m = mask & (lateral_dev(va.traj, va.goal) > DETOUR_M)
    ade = lambda p: float(np.linalg.norm(p[m][..., :2] - va.traj[m][..., :2], axis=-1).mean())
    a, b = ade(pred), ade(straight)
    return dict(n_detour=int(m.sum()), detour_ADE=a, detour_ADE_straight=b, detour_skill=1 - a / b)


def baselines(processed, near_dup, batches='1'):
    tr = Ds1Dataset(processed, train_subset(processed, 99, batches))
    va = Ds1Dataset(processed, val_episodes(processed, batches))
    arc = np.linalg.norm(tr.traj[..., :2], axis=-1).mean(0)                     # (K,)
    gdir = va.goal[:, :2] / np.linalg.norm(va.goal[:, :2], axis=1, keepdims=True)
    dist = np.minimum(arc[None, :], va.goal_dist[:, None])
    straight = np.zeros_like(va.traj)
    straight[..., :2] = gdir[:, None, :] * dist[..., None]
    mean = np.broadcast_to(tr.traj.mean(0), va.traj.shape)
    dup = near_dup_keys(near_dup)
    masks = dict(val_clean=np.array([k not in dup for k in va.keys]), val_all=np.ones(len(va), bool))
    out = []
    for name, pred in (('straight', straight), ('mean', mean)):
        for s, m in masks.items():
            r = metrics(pred, va.traj, m)
            out.append(dict(baseline=name, set=s, **{k: r[k] for k in KEYS}, **detour(pred, straight, va, m)))
    return out, straight, va, masks


def judge(rows, s, criterion='v1'):
    get = lambda pv, k: np.array([r[f'{s}.{k}'] for r in rows if r['per_variant'] == pv])
    pvs = sorted({r['per_variant'] for r in rows})
    lo, mid, top = pvs[0], pvs[-2], pvs[-1]
    sig = {k: math.sqrt((get(mid, k).std(ddof=1) ** 2 + get(top, k).std(ddof=1) ** 2) / 2) for k in ('ADE', 'heading_r')}
    dA = get(mid, 'ADE').mean() - get(top, 'ADE').mean()
    dr = get(top, 'heading_r').mean() - get(mid, 'heading_r').mean()
    total = get(lo, 'ADE').mean() - get(top, 'ADE').mean()
    floor = all(get(pv, 'heading_r').mean() < 0.2 for pv in pvs)
    if sig['ADE'] >= total:
        v = 'UNINFORMATIVE'
    elif floor:
        v = 'FLOOR'
    elif dA > 2 * sig['ADE']:
        v = 'RISING'
    elif abs(dA) <= sig['ADE'] and (criterion == 'ade' or abs(dr) <= sig['heading_r']):
        v = 'FLAT'
    else:
        v = 'NO_VERDICT'
    return v, (f'{s}: ΔADE(67→100%)={dA:+.4f} m, σ_ADE={sig["ADE"]:.4f}; Δr={dr:+.4f}, σ_r={sig["heading_r"]:.4f}; '
               f'ADE gain 17→100%={total:+.4f} m ⇒ {v}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_lc1')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--near-dup', default='results/tables/ds1_batch1_c3/nn_val.csv')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--batches', choices=['1', 'all'], default='1')
    ap.add_argument('--criterion', choices=['v1', 'ade'], default='v1')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    fdir = Path(args.results_root) / 'figures' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)

    base, straight, va, masks = baselines(args.processed, args.near_dup, args.batches)
    rows = []
    for p in sorted((Path(args.runs_root) / args.exp).glob('v*_s*/metrics.json')):
        m = json.load(open(p))
        z = np.load(p.parent / 'val_pred.npz')
        assert [tuple(k) for k in z['keys']] == va.keys, p
        r = {k: m[k] for k in ('per_variant', 'seed', 'n_train_eps', 'n_train_frames', 'train_sec')}
        for s in ('val_clean', 'val_all'):
            r.update({f'{s}.{k}': m[s][k] for k in KEYS})
            r.update({f'{s}.{k}': v for k, v in detour(z['pred'], straight, va, masks[s]).items()})
        rows.append(r)
    with open(tdir / 'runs.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)

    curve = []
    for pv in sorted({r['per_variant'] for r in rows}):
        g = [r for r in rows if r['per_variant'] == pv]
        c = dict(per_variant=pv, n_train_eps=g[0]['n_train_eps'], n_train_frames=g[0]['n_train_frames'], n_seeds=len(g))
        for s in ('val_clean', 'val_all'):
            for k in KEYS + ['detour_ADE', 'detour_skill']:
                v = np.array([r[f'{s}.{k}'] for r in g])
                c[f'{s}.{k}.mean'], c[f'{s}.{k}.std'] = round(float(v.mean()), 4), round(float(v.std(ddof=1)), 4)
        curve.append(c)
    with open(tdir / 'curve.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(curve[0]))
        w.writeheader(); w.writerows(curve)

    with open(tdir / 'baselines.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(base[0]))
        w.writeheader(); w.writerows([{k: (round(v, 4) if isinstance(v, float) else v) for k, v in b.items()} for b in base])

    (vc, tc), (va, ta) = judge(rows, 'val_clean', args.criterion), judge(rows, 'val_all', args.criterion)
    final = vc if vc == va else f'VOID（val-clean {vc} ≠ val-all {va}）'
    nd = rows[0]['val_clean.n_detour']
    text = (f'{tc}\n{ta}\n主判定（val-clean，需与 val-all 一致）: {final}\n'
            f'⚠️ heading_r 判据退化（直线基线 r≈1）；detour 帧（标签偏离目标射线 >{DETOUR_M} m）val-clean 仅 {nd} 帧，'
            f'该判定只覆盖「速度剖面 + 朝目标飞」，不覆盖避障决策\n')
    (tdir / 'verdict.txt').write_text(text)
    print(text)

    x = [c['n_train_frames'] for c in curve]
    fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
    for a, k, lab in zip(ax, ('ADE', 'turn_ADE', 'detour_ADE'),
                         ('ADE (m) ↓', 'turn ADE (m) ↓', f'detour ADE (m) ↓ (n={nd})')):
        for s, st in (('val_clean', '-o'), ('val_all', '--s')):
            a.errorbar(x, [c[f'{s}.{k}.mean'] for c in curve], yerr=[c[f'{s}.{k}.std'] for c in curve],
                       fmt=st, capsize=3, label=s.replace('_', '-'))
        for b, col in (('straight', 'C2'), ('mean', 'C3')):
            v = [r[k] for r in base if r['baseline'] == b and r['set'] == 'val_clean'][0]
            a.axhline(v, color=col, ls=':', label=f'{b} baseline')
        a.set_xscale('log'); a.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter()); a.set_xticks(x); a.set_xticklabels([f'{n}\n({c["n_train_eps"]} ep)' for n, c in zip(x, curve)])
        a.set_xlabel('train kept frames'); a.set_title(lab)
    ax[0].legend(fontsize=7)
    fig.suptitle(f'{args.exp}: RGB+goal → L4 trajectory, val floorplan3 (mean ± std over seeds)')
    fig.tight_layout()
    fig.savefig(fdir / 'curve.png', dpi=130)
    print(f'→ {tdir}, {fdir / "curve.png"}')


if __name__ == '__main__':
    main()

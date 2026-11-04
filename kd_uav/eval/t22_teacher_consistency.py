#!/usr/bin/env python3
"""
t22_teacher_consistency.py — 教师自身一致性基线（33_ds1_plan.md §8.2 / §14 T22）

学生 vs 教师的轨迹相似度只有放在「教师 vs 教师」的分布旁边才有意义（§8.2 分母问题）。
同一张图、同一组目标、教师飞 N 次：
  - 两两 Fréchet / DTW（m）：教师自身噪声
  - 成功率、路径效率（实际 / T24 真值最优）、真值最小离墙距离（碰撞判据）

输入：分层采集 episode（S_state/pose.csv + _logs/fly.log），按 world 分组。
用法（conda dbc241）：
  python kd_uav/eval/t22_teacher_consistency.py --exp T22_teacher_consistency --episodes <ep> ...
"""
import argparse
import csv
import itertools
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t21_cleaning import goal_outcomes  # noqa: E402
from t24_truth_route import MAPS, TruthMap  # noqa: E402
from t25_l3_offline import ALIAS  # noqa: E402
from traj_metrics import discrete_frechet, dtw_mean, path_length, resample_arclength  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T22_teacher_consistency')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episodes', nargs='+', required=True)
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    fdir = Path(args.results_root) / 'figures' / args.exp
    tdir.mkdir(parents=True, exist_ok=True); fdir.mkdir(parents=True, exist_ok=True)

    opt = defaultdict(float)
    for r in csv.DictReader(open(Path(args.results_root) / 'tables/T24_truth_route/routes.csv')):
        if r['optimal_m']:
            opt[r['map']] += float(r['optimal_m'])

    groups = defaultdict(list)
    runs = []
    for ep in args.episodes:
        E = Path(args.raw_root) / ep
        world = ALIAS.get(*(2 * [yaml.safe_load(open(E / 'meta.yaml'))['world']]))
        pose = list(csv.DictReader(open(E / 'S_state/pose.csv')))
        xy = np.array([[float(p['x']), float(p['y'])] for p in pose if float(p['z']) > 0.5])
        o = goal_outcomes(E / '_logs/fly.log')
        tm = TruthMap(WORLD_ROOT / MAPS[world][0]) if world in MAPS else None
        clear = min(tm.clearance(x, y) for x, y in xy[::3]) if tm is not None else float('nan')
        L = path_length(resample_arclength(xy, 0.05))
        run = dict(episode=ep, world=world, reached=sum(v == 'reached' for v in o.values()), n_goals=len(o),
                   path_m=round(L, 1), efficiency=round(L / opt[world], 3) if opt[world] else '',
                   min_clear_m=round(clear, 2), collision=int(clear < 0.25))
        runs.append(run)
        groups[world].append((ep, resample_arclength(xy)))

    pairs = []
    for world, items in groups.items():
        for (a, xa), (b, xb) in itertools.combinations(items, 2):
            pairs.append(dict(world=world, a=a, b=b, frechet_m=round(discrete_frechet(xa, xb), 3),
                              dtw_m=round(dtw_mean(xa, xb), 3)))

    for name, rows in (('runs.csv', runs), ('pairs.csv', pairs)):
        if rows:
            with open(tdir / name, 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)

    print(f"{'world':20s} {'n':>2s} {'reached':>12s} {'eff':>11s} {'minclear':>9s} {'Fréchet m':>16s} {'DTW m':>14s}")
    for world, items in groups.items():
        rs = [r for r in runs if r['world'] == world]
        ps = [p for p in pairs if p['world'] == world]
        fr = [p['frechet_m'] for p in ps]; dt = [p['dtw_m'] for p in ps]
        rng = lambda v: f'{min(v):.2f}–{max(v):.2f}' if v else '-'
        print(f"{world:20s} {len(rs):2d} {','.join(str(r['reached']) for r in rs):>12s} "
              f"{rng([r['efficiency'] for r in rs if r['efficiency'] != '']):>11s} "
              f"{min(r['min_clear_m'] for r in rs):9.2f} {rng(fr):>16s} {rng(dt):>14s}")

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for world, items in groups.items():
        fig, ax = plt.subplots(figsize=(6, 6))
        if world in MAPS:
            tm = TruthMap(WORLD_ROOT / MAPS[world][0])
            ax.imshow(tm.occ, origin='lower', cmap='Greys', alpha=0.6,
                      extent=[tm.x0, tm.x0 + tm.W * 0.1, tm.y0, tm.y0 + tm.H * 0.1])
        for ep, xy in items:
            ax.plot(xy[:, 0], xy[:, 1], lw=1.2, label=ep.split('__')[-1])
        ax.set_title(f'{world}: teacher repeats'); ax.legend(fontsize=7); ax.set_aspect('equal')
        fig.tight_layout(); fig.savefig(fdir / f'{world}.png', dpi=110); plt.close(fig)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""make_seen_site_tasks.py — E-a′ 同场地闭环任务集（41_diagnostics §6.4，2026-12-07 冻结）

规则（只用静态几何与训练目标位置，不看任何学生 / 教师 / 直飞表现）：
  - 地图 floorplan2_static，出生点 (0,0)，6 段
  - 目标离静态结构 ≥ CLEAR m，离任何 floorplan2 训练目标（static + dyn12）≥ NEW_SEP m（「新任务」）
  - 腿长 ∈ [MIN_LEG, MAX_LEG]，离已有目标 ≥ MIN_SEP m，真值路线可达，最优/直线 ≤ MAX_RATIO
  - 优先选直线穿障的腿（直线最小离墙 = 0）；冻结判据要求 6 段中 ≥ 4 段如此
用法（conda dbc241）：
  python kd_uav/eval/make_seen_site_tasks.py --exp ea_seen_site
输出：configs/eval/ea_seen_site_tasks.yaml、configs/eval/ea_seen_site_spec.txt、results/figures/<exp>/tasks.png
"""
import argparse
import glob
import hashlib
import math
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import MAPS, RES, TruthMap  # noqa: E402

VAR = 'floorplan2_static'
N, CLEAR, NEW_SEP, MIN_LEG, MAX_LEG, MIN_SEP, MAX_RATIO, SEED = 6, 1.0, 0.5, 3.0, 8.0, 2.0, 1.6, 0


def straight_clear(tm, a, b):
    return min(tm.clearance(x, y) for x, y in np.linspace(a, b, 200))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ea_seen_site')
    ap.add_argument('--raw', default='data/raw/ds1')
    ap.add_argument('--out', default='configs/eval/ea_seen_site_tasks.yaml')
    ap.add_argument('--spec', default='configs/eval/ea_seen_site_spec.txt')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--seed', type=int, default=SEED, help='R3-D16：第二套任务只换 seed，规则不变')
    ap.add_argument('--task', default='ea_fp2_static', help='spec 第一列的任务名')
    ap.add_argument('--var', default=VAR, help='R4-C2：其他地图（如 corridor_static）；该地图族没有训练目标时跳过「新任务」过滤')
    args = ap.parse_args()

    fam = args.var.split('_')[0]
    eps = glob.glob(f'{args.raw}/train__{fam}-*')
    tg = np.vstack([pd.read_csv(f'{e}/M_mission/goal.csv')[['goal_x_w', 'goal_y_w']].drop_duplicates().values
                    for e in eps]) if eps else np.full((1, 2), 1e9)
    tm = TruthMap(WORLD_ROOT / MAPS[args.var][0])
    lab, _ = ndimage.label(tm.free)
    inside = lab == lab[tm.ij(0.0, 0.0)]
    cand = []
    for i, j in zip(*np.nonzero(inside)):
        x, y = tm.xy(i, j)
        if tm.clearance(x, y) >= CLEAR and np.min(np.hypot(tg[:, 0] - x, tg[:, 1] - y)) >= NEW_SEP:
            cand.append((round(float(x), 1), round(float(y), 1)))
    print(f'{len(cand)} candidate cells (clear ≥{CLEAR} m, ≥{NEW_SEP} m from {len(tg)} training goals)')
    random.Random(args.seed).shuffle(cand)

    seq = [(0.0, 0.0)]
    for _ in range(N):
        last = seq[-1]
        ok = [c for c in cand if MIN_LEG <= math.dist(c, last) <= MAX_LEG and all(math.dist(c, g) >= MIN_SEP for g in seq)]
        pick = None
        for want_blocked in (True, False):          # 先找直线穿障的腿，找不到再退
            for c in ok:
                if want_blocked and straight_clear(tm, last, c) > 0.0:
                    continue
                L, _ = tm.route(last, c)
                if np.isfinite(L) and L / math.dist(last, c) <= MAX_RATIO:
                    pick = c
                    break
            if pick:
                break
        assert pick, f'no goal found after {last}'
        seq.append(pick)
        print(f'goal {len(seq) - 1}: {pick}')

    legs = []
    for k, (a, b) in enumerate(zip(seq[:-1], seq[1:]), 1):
        L, _ = tm.route(a, b)
        legs.append(dict(leg=k, start=list(a), goal=list(b), straight_m=round(math.dist(a, b), 2),
                         optimal_m=round(float(L), 2), straight_line_clearance_m=round(straight_clear(tm, a, b), 2),
                         nearest_training_goal_m=round(float(np.min(np.hypot(tg[:, 0] - b[0], tg[:, 1] - b[1]))), 2)))
    n_blocked = sum(l['straight_line_clearance_m'] == 0.0 for l in legs)
    goals_arg = ' '.join(f'{x},{y}' for x, y in seq[1:])
    doc = dict(frozen='2026-12-07' if args.seed == SEED else str(__import__('datetime').date.today()), experiment='E-a′ (41_diagnostics §6.4)',
               rule=f'seed={args.seed}; clearance>={CLEAR} m; >={NEW_SEP} m from all {len(tg)} floorplan2 training goals; '
                    f'{MIN_LEG}<=leg<={MAX_LEG} m; >={MIN_SEP} m from earlier goals; optimal/straight<={MAX_RATIO}; '
                    'prefer legs whose straight line hits an obstacle',
               world=MAPS[args.var][0], spawn=[0.0, 0.0], goals=[list(g) for g in seq[1:]], goals_arg=goals_arg,
               n_blocked_legs=n_blocked, criterion_blocked_legs='>= 4', legs=legs,
               policy='Generated before any E-a′ flight. Do not edit after flights start.')
    out = Path(args.out)
    out.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
    Path(args.spec).write_text(f'{args.task}|{args.var}|{WORLD_ROOT / MAPS[args.var][0]}|{goals_arg}\n')
    print(out.read_text())
    print('blocked legs', n_blocked, '/', N, '| sha256', hashlib.sha256(out.read_bytes()).hexdigest())

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fdir = Path(args.results_root) / 'figures' / args.exp
    fdir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.imshow(tm.occ, origin='lower', cmap='Greys', extent=[tm.x0, tm.x0 + tm.W * RES, tm.y0, tm.y0 + tm.H * RES])
    ax.plot(tg[:, 0], tg[:, 1], '.', ms=2, color='0.6', label='training goals')
    for a, b in zip(seq[:-1], seq[1:]):
        ax.plot(*tm.route(a, b)[1].T, lw=1.2)
        ax.plot([a[0], b[0]], [a[1], b[1]], 'k:', lw=0.8)
    for k, g in enumerate(seq[1:], 1):
        ax.plot(*g, 'r.'); ax.annotate(str(k), g)
    ax.set_title(f'E-a′ {args.var} tasks (dotted = straight line)'); ax.set_aspect('equal'); ax.legend(loc='lower right')
    fig.tight_layout(); fig.savefig(fdir / 'tasks.png', dpi=100); plt.close(fig)


if __name__ == '__main__':
    main()

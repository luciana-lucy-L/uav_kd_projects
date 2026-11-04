#!/usr/bin/env python3
"""
make_corridor_test_tasks.py — 生成并冻结走廊测试任务（40_experiments.md §4.4）

走廊 = 最终测试场景。任务必须在任何 ds1 学生训练之前按固定规则生成、提交 git 冻结，
之后不得因学生表现修改（防止“看了结果再挑题”）。

规则（只用静态几何，不看任何学生或教师表现）：
  - 前 3 个目标沿用 T23 序列（教师已飞过，修正后真值地图上可达）
  - 之后用 seed 在真值地图上采样：走廊内部、离静态结构 ≥ CLEAR m、
    与上一目标直线距离在 [MIN_LEG, MAX_LEG] m（MAX_LEG：fly 脚本单目标超时 45 s，T23 实测 ≈0.8 m/s）、
    离已有目标 ≥ MIN_SEP m、相邻目标间真值路线可达
  - 两个变体（corridor_static / corridor_dyn9）各自的真值地图上都必须满足

用法（conda dbc241）：
  python kd_uav/eval/make_corridor_test_tasks.py
输出：configs/eval/corridor_test_tasks.yaml、results/figures/corridor_test_tasks/tasks.png
"""
import argparse
import hashlib
import math
import random
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import MAPS, RES, TruthMap  # noqa: E402

VARIANTS = ['corridor_static', 'corridor_dyn9']
KEEP = [(12.7, -0.6), (25.2, -0.9), (2.2, 0.5)]      # T23 前 3 段
N_NEW, CLEAR, MIN_LEG, MAX_LEG, MIN_SEP, SEED = 3, 1.2, 8.0, 20.0, 3.0, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='configs/eval/corridor_test_tasks.yaml')
    ap.add_argument('--fig-dir', default='results/figures/corridor_test_tasks')
    args = ap.parse_args()

    tms = {v: TruthMap(WORLD_ROOT / MAPS[v][0]) for v in VARIANTS}
    ok_all = lambda x, y: all(tm.clearance(x, y) >= CLEAR for tm in tms.values())
    reach = lambda a, b: [tm.route(a, b)[0] for tm in tms.values()]

    seq = [(0.0, 0.0)] + KEEP
    for a, b in zip(seq[:-1], seq[1:]):
        assert all(np.isfinite(reach(a, b))), f'kept leg {a}->{b} unreachable'

    t0 = tms[VARIANTS[0]]
    # 只取与出生点连通的自由区（走廊内部）；地图外的空地离墙也 ≥1.2 m，但不可达
    lab, _ = ndimage.label(t0.free)
    inside = lab == lab[t0.ij(0.0, 0.0)]
    cand = [t0.xy(i, j) for i, j in zip(*np.nonzero(inside)) if ok_all(*t0.xy(i, j))]
    print(f'{len(cand)} candidate cells inside the corridor')
    rnd = random.Random(SEED)
    rnd.shuffle(cand)
    for _ in range(N_NEW):
        last = seq[-1]
        nxt = next(c for c in cand
                   if MIN_LEG <= math.dist(c, last) <= MAX_LEG
                   and all(math.dist(c, g) >= MIN_SEP for g in seq)
                   and all(np.isfinite(reach(last, c))))
        seq.append((round(float(nxt[0]), 1), round(float(nxt[1]), 1)))
        print(f'goal {len(seq) - 1}: {seq[-1]}')

    legs = []
    for k, (a, b) in enumerate(zip(seq[:-1], seq[1:]), 1):
        L = reach(a, b)
        legs.append(dict(leg=k, start=list(a), goal=list(b), straight_m=round(math.dist(a, b), 2),
                         optimal_m={v: round(l, 2) for v, l in zip(VARIANTS, L)},
                         goal_clearance_m={v: round(tm.clearance(*b), 2) for v, tm in tms.items()},
                         source='T23' if k <= len(KEEP) else f'sampled seed={SEED}'))

    doc = dict(
        frozen='2026-11-04',
        rule=f'legs 1-{len(KEEP)} from T23; then seed={SEED}, clearance>={CLEAR} m on both variants, '
             f'{MIN_LEG}<=leg<={MAX_LEG} m, >={MIN_SEP} m from earlier goals, ground-truth reachable (parse_world with <state> poses)',
        variants={v: MAPS[v][0] for v in VARIANTS},
        spawn=[0.0, 0.0],
        goals=[list(g) for g in seq[1:]],
        goals_arg=' '.join(f'{x},{y}' for x, y in seq[1:]),
        legs=legs,
        policy='Do not edit after any ds1 student has been trained. Model selection never uses corridor. '
               'Each final model is evaluated on these tasks once. See docs/40_experiments/40_experiments.md §4.4.')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True))
    print(out.read_text())
    print('sha256', hashlib.sha256(out.read_bytes()).hexdigest())

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fdir = Path(args.fig_dir); fdir.mkdir(parents=True, exist_ok=True)
    fig, axs = plt.subplots(len(VARIANTS), 1, figsize=(12, 3.2 * len(VARIANTS)))
    for ax, (v, tm) in zip(axs, tms.items()):
        ax.imshow(tm.occ, origin='lower', cmap='Greys',
                  extent=[tm.x0, tm.x0 + tm.W * RES, tm.y0, tm.y0 + tm.H * RES])
        for a, b in zip(seq[:-1], seq[1:]):
            pts = tm.route(a, b)[1]
            ax.plot(pts[:, 0], pts[:, 1], lw=1.2)
        for k, g in enumerate(seq[1:], 1):
            ax.plot(*g, 'r.'); ax.annotate(str(k), g, fontsize=8)
        ax.set_title(f'{v}: frozen test tasks'); ax.set_aspect('equal')
    fig.tight_layout(); fig.savefig(fdir / 'tasks.png', dpi=100); plt.close(fig)


if __name__ == '__main__':
    main()

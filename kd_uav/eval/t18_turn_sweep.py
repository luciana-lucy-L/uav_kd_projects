#!/usr/bin/env python3
"""
t18_turn_sweep.py — T18：转向帧占比的目标序列参数扫描（离线部分）

v3（grid=3, per_cell=3）实测转向帧 21.5–23.9%，要求 ≥30%（33_ds1_plan.md §14）。
本脚本为每组 (grid, per_cell, min_sep) 生成目标序列，并在 T24 真值地图上算
最优路线，给出「每米路线的目标数」与平均转角，作为上机前的筛选。
上机实测由 scripts/run_t18_turn.sh 完成。

用法（conda dbc241）：
  python kd_uav/eval/t18_turn_sweep.py --exp T18_turn_ratio --map floorplan2_static
"""
import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT, coverage_turn_sequence, parse_world  # noqa: E402
from t24_truth_route import MAPS, TruthMap  # noqa: E402

CONFIGS = [  # (grid, per_cell, min_sep)
    (3, 3, 2.0),   # v3 基线（已实测 21.5%）
    (4, 3, 2.0),
    (4, 4, 2.0),
    (4, 4, 1.5),
    (5, 3, 1.5),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T18_turn_ratio')
    ap.add_argument('--map', default='floorplan2_static')
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)

    rel = MAPS[args.map][0]
    boxes = parse_world(WORLD_ROOT / rel, skip_dynamic=True)
    tm = TruthMap(WORLD_ROOT / rel)
    rows = []
    for grid, per_cell, sep in CONFIGS:
        seq = coverage_turn_sequence(boxes, grid=grid, per_cell=per_cell, min_sep=sep)
        pts = [(0.0, 0.0)] + seq
        L, ok, turns = 0.0, 0, []
        for a, b in zip(pts[:-1], pts[1:]):
            l, _ = tm.route(a, b)
            if np.isfinite(l):
                L += l; ok += 1
        for p0, p1, p2 in zip(pts[:-2], pts[1:-1], pts[2:]):
            h1 = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
            h2 = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
            turns.append(math.degrees(abs((h2 - h1 + math.pi) % (2 * math.pi) - math.pi)))
        goals = ' '.join(f'{x:.1f},{y:.1f}' for x, y in seq)
        rows.append(dict(map=args.map, grid=grid, per_cell=per_cell, min_sep=sep,
                         n_goals=len(seq), reachable=ok, route_m=round(L, 1),
                         goals_per_10m=round(10 * len(seq) / L, 2) if L else '',
                         turn_med_deg=round(float(np.median(turns)), 0) if turns else '',
                         goals=goals))
        print(f'grid={grid} per_cell={per_cell} sep={sep}: {len(seq)} goals, '
              f'{ok}/{len(seq)} reachable, route {L:.0f} m, '
              f'{rows[-1]["goals_per_10m"]} goals/10m, turn med {rows[-1]["turn_med_deg"]}°')
    with open(tdir / f'sequences_{args.map}.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)


if __name__ == '__main__':
    main()

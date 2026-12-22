#!/usr/bin/env python3
"""g1_taskset_check.py — G1 任务集判别力检查（30_plan §G1 2026-12-03）
每段腿：起点→目标直线上的最小真值离墙（0 = 直飞必撞）与 最优路线/直线 长度比。
直线全程离墙充足的任务集无法区分「学会避障」与「朝目标直飞」。
用法（conda dbc241）：python kd_uav/eval/g1_taskset_check.py
"""
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import TruthMap  # noqa: E402

W = '/home/l/catkin_ws/src/uav_simulator/worlds/'


def check(world, start, goals):
    tm, cur, out = TruthMap(Path(world)), start, []
    for g in goals:
        clear = min(tm.clearance(x, y) for x, y in np.linspace(cur, g, 200))
        L, _ = tm.route(cur, g)
        out.append((round(clear, 2), round(L / np.hypot(g[0] - cur[0], g[1] - cur[1]), 3)))
        cur = g
    return out


if __name__ == '__main__':
    y = yaml.safe_load(open('configs/eval/corridor_test_tasks.yaml'))
    for v, p in y['variants'].items():
        print(v, check(W + p, tuple(y['spawn']), [tuple(g) for g in y['goals']]))
    print('floorplan3 smoke', check(W + 'floorplan3/floorplan3_static.world', (0, 0),
                                    [(-0.2, -5.6), (17.2, -5.4), (25.0, -5.5)]))

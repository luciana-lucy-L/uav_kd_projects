#!/usr/bin/env python3
"""
t24_truth_route.py — 真值地图 + 最优路线（33_ds1_plan.md §6 E7 / §14 T24）

用途：
  1. 路径效率的分母：实际路径长度 / 最优路线长度
  2. L3 的离线替代方案：在**完整真值地图**上算出的最短路线（「特权路线」，非教师知识）

做法：SDF 解析出的障碍盒（t13_map_geometry.parse_world）→ 0.1 m 占据栅格
（与教师 mapping_param.yaml 的 map_resolution 一致）→ 按机体半宽 0.25 m + 余量膨胀
→ 8 邻接最短路（skimage.graph.route_through_array, geometric=True）。

只算 2D（教师定高 1 m 飞行）。动态障碍不进真值地图：最优路线只对静态结构定义。

用法（conda dbc241）：
  python kd_uav/eval/t24_truth_route.py --exp T24_truth_route
输出：results/tables/<exp>/routes.csv、results/figures/<exp>/<map>.png
"""
import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage
from skimage.graph import route_through_array

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT, parse_world  # noqa: E402

RES = 0.1          # m/格，同 mapping_param.yaml map_resolution
INFLATE = 0.35     # m，robot_size 0.5 的一半 + 0.1 余量

# 地图 → (world 相对路径, T13 v2 验收目标序列)。起点固定为出生点 (0, 0)。
MAPS = {
    'floorplan2_static':  ('floorplan2/floorplan2_static.world',
                           '-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0'),
    'floorplan2_dyn12':   ('floorplan2/floorplan2_dynamic_12.world',
                           '-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0'),
    'floorplan3_static':  ('floorplan3/floorplan3_static.world',
                           '23.0,4.9 10.7,-4.6 13.3,-1.8 21.2,-3.7 12.3,1.6 24.8,0.1'),
    'floorplan1_static':  ('floorplan1/floorplan1_static.world',
                           '-0.9,1.5 15.6,8.7 11.8,7.2 -1.1,-7.2 14.0,-4.6 -11.7,1.2'),
    'square_dyn7':        ('square/square_dynamic_7.world',
                           '6.2,4.6 -1.4,-4.3 0.2,-1.7 5.1,-3.5 7.3,0.1 -3.9,4.6'),
    'building_2f_static': ('building/building_2f_static.world',
                           '0.6,-2.0 4.1,-3.3 5.7,-0.7 -2.4,2.5 4.4,4.4 0.5,4.8'),
    # 以下目标由 t13_map_geometry.sample_goals(n=6, clearance=1.2, seed=0) 生成（T23 复验用）
    'building_4f_static':    ('building/building_4f_static.world',
                              '-0.6,-11.7 1.6,0.6 18.0,-2.4 -5.8,7.2 6.9,-12.0 18.0,15.8'),
    'square_box_dyn8':       ('square/square_box_dynamic_8.world',
                              '0.2,-1.7 5.1,-3.5 -0.4,1.5 7.3,0.1 -3.9,4.6 -0.4,6.6'),
    'floorplan3_box_static': ('floorplan3/floorplan3_box_static.world',
                              '10.7,-4.6 13.3,-1.8 12.3,1.6 24.8,0.1 6.7,4.9 16.4,-4.7'),
    'corridor_static':       ('corridor/corridor_static.world',
                              '12.7,-0.6 25.2,-0.9 2.2,0.5 -2.0,-0.1 -7.1,-0.8 20.0,-0.5'),
    'corridor_dyn9':         ('corridor/corridor_dynamic_9.world',
                              '12.7,-0.6 25.2,-0.9 2.2,0.5 -2.0,-0.1 -7.1,-0.8 20.0,-0.5'),
    'room_static':           ('room/room_static.world',
                              '4.1,2.5 0.1,-2.6 4.9,-1.2 -0.8,0.4 5.0,5.5 -0.3,4.1'),
}


class TruthMap:
    """静态结构的 2D 占据栅格 + 膨胀，提供最短路线与离障距离查询。"""

    def __init__(self, world_path: Path, pad=3.0):
        self.boxes = parse_world(world_path, skip_dynamic=True)
        xs = [b[0] - b[3] / 2 for b in self.boxes] + [b[0] + b[3] / 2 for b in self.boxes] + [0.0]
        ys = [b[1] - b[4] / 2 for b in self.boxes] + [b[1] + b[4] / 2 for b in self.boxes] + [0.0]
        self.x0, self.y0 = min(xs) - pad, min(ys) - pad
        self.W = int(math.ceil((max(xs) + pad - self.x0) / RES))
        self.H = int(math.ceil((max(ys) + pad - self.y0) / RES))
        occ = np.zeros((self.H, self.W), dtype=bool)
        for cx, cy, cz, ax, ay, sz in self.boxes:
            if cz - sz / 2 > 1.5 or cz + sz / 2 < 0.5:    # 不挡 1 m 飞行高度的跳过
                continue
            i0, j0 = self.ij(cx - ax / 2, cy - ay / 2)
            i1, j1 = self.ij(cx + ax / 2, cy + ay / 2)
            occ[max(i0, 0):i1 + 1, max(j0, 0):j1 + 1] = True
        self.occ = occ
        self.dist = ndimage.distance_transform_edt(~occ) * RES     # 到最近障碍的距离（m）
        self.free = self.dist > INFLATE

    def ij(self, x, y):
        return int((y - self.y0) / RES), int((x - self.x0) / RES)

    def xy(self, i, j):
        return self.x0 + (j + 0.5) * RES, self.y0 + (i + 0.5) * RES

    def clearance(self, x, y):
        i, j = self.ij(x, y)
        if not (0 <= i < self.H and 0 <= j < self.W):
            return float('nan')
        return float(self.dist[i, j])

    def route(self, a, b):
        """a→b 的最短路线。返回 (长度 m, (N,2) 折线)；不可达返回 (nan, None)。"""
        cost = np.where(self.free, 1.0, np.inf)
        ia, ib = self.ij(*a), self.ij(*b)
        for i, j in (ia, ib):
            if not (0 <= i < self.H and 0 <= j < self.W) or not self.free[i, j]:
                return float('nan'), None
        try:
            path, _ = route_through_array(cost, ia, ib, fully_connected=True, geometric=True)
        except ValueError:
            return float('nan'), None
        pts = np.array([self.xy(i, j) for i, j in path])
        L = float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
        if not np.isfinite(L):
            return float('nan'), None
        return L, pts


def parse_goals(s):
    return [tuple(float(v) for v in tok.split(',')) for tok in s.split()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T24_truth_route')
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    fdir = Path(args.results_root) / 'figures' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)
    fdir.mkdir(parents=True, exist_ok=True)

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    rows = []
    for name, (rel, gs) in MAPS.items():
        tm = TruthMap(WORLD_ROOT / rel)
        seq = [(0.0, 0.0)] + parse_goals(gs)
        fig, ax = plt.subplots(figsize=(7, 7 * tm.H / tm.W))
        ax.imshow(tm.occ, origin='lower', cmap='Greys',
                  extent=[tm.x0, tm.x0 + tm.W * RES, tm.y0, tm.y0 + tm.H * RES])
        total, ok = 0.0, 0
        for k in range(len(seq) - 1):
            a, b = seq[k], seq[k + 1]
            L, pts = tm.route(a, b)
            straight = math.dist(a, b)
            rows.append(dict(map=name, leg=k + 1, ax=a[0], ay=a[1], bx=b[0], by=b[1],
                             straight_m=round(straight, 2),
                             optimal_m=round(L, 2) if np.isfinite(L) else '',
                             detour_ratio=round(L / straight, 3) if np.isfinite(L) and straight > 0 else '',
                             goal_clearance_m=round(tm.clearance(*b), 2)))
            if pts is not None:
                total += L; ok += 1
                ax.plot(pts[:, 0], pts[:, 1], lw=1.5)
            ax.annotate(str(k + 1), b, fontsize=8)
        ax.set_title(f'{name}: {ok}/{len(seq) - 1} legs reachable, optimal {total:.1f} m')
        ax.set_xlabel('x (m)'); ax.set_ylabel('y (m)')
        fig.tight_layout(); fig.savefig(fdir / f'{name}.png', dpi=110); plt.close(fig)
        print(f'{name:20s} boxes={len(tm.boxes):3d} legs ok={ok}/{len(seq) - 1} optimal total={total:6.1f} m')

    with open(tdir / 'routes.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f'→ {tdir / "routes.csv"}')


if __name__ == '__main__':
    main()

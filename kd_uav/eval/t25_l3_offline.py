#!/usr/bin/env python3
"""
t25_l3_offline.py — L3（全局路线）离线重算 + 与教师实际飞行的一致性（T25）

T17：gp=on 时 85% 的轮次因 min-snap 失败锁死 ⇒ L3 不在线采，改离线重算两种口径：
  (a) teacher：采集时 1 Hz 落盘的教师 2D 占据全图快照（L1_geometry/global/），
      按 RRT 同样的规则「未知区可通行」（日志实测 Ignore unknown: 1）规划 —— 教师当时掌握的信息
  (b) truth：T24 真值地图最短路线 —— 特权信息

每个保留帧（index.csv kept=1）：UAV 当前位置 → 当前目标，两种口径各规划一次，
取沿线前方 K 点（每 0.5 m，机体系）；再与**教师之后实际飞过的路径**比较：
  dev_teacher / dev_truth = 未来 5 m 实际轨迹到该路线的平均距离（m）
⇒ 回答：离线 L3 是否反映了教师的选路（偏差应接近 T17 中 gp=on 成功轮的 0.02–0.06 m 量级才算「同一知识」）

用法（conda dbc241）：
  python kd_uav/eval/t25_l3_offline.py --exp T25_l3_offline --episodes <ep> ...
输出：results/tables/<exp>/summary.csv、route_<episode>.csv（每帧两种路线的机体系 K 点）
"""
import argparse
import bisect
import csv
import math
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import ndimage
from skimage.graph import route_through_array

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import INFLATE, MAPS, TruthMap  # noqa: E402
from traj_metrics import dist_to_polyline  # noqa: E402

K, STEP, LOOK = 10, 0.5, 5.0
ALIAS = {'floorplan2_dynamic_12': 'floorplan2_dyn12', 'square_dynamic_7': 'square_dyn7',
         'square_box_dynamic_8': 'square_box_dyn8', 'corridor_dynamic_9': 'corridor_dyn9',
         'floorplan3_dynamic_8': 'floorplan3_static'}


def plan_on_grid(free, x0, y0, res, a, b):
    """free: bool 栅格（行=y, 列=x）。返回 (N,2) 世界系折线或 None。"""
    H, W = free.shape
    ia = (int((a[1] - y0) / res), int((a[0] - x0) / res))
    ib = (int((b[1] - y0) / res), int((b[0] - x0) / res))
    for i, j in (ia, ib):
        if not (0 <= i < H and 0 <= j < W):
            return None
    f = free.copy()
    f[ia] = f[ib] = True                     # 起终点本身不因膨胀被判占据
    try:
        path, cost = route_through_array(np.where(f, 1.0, np.inf), ia, ib,
                                         fully_connected=True, geometric=True)
    except ValueError:
        return None
    if not np.isfinite(cost):
        return None
    return np.array([(x0 + (j + 0.5) * res, y0 + (i + 0.5) * res) for i, j in path])


def ahead(route, ux, uy, uyaw):
    """路线上从离 UAV 最近点起，每 STEP 米取一点，共 K 点（机体系）。"""
    seg = np.linalg.norm(np.diff(route, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    k0 = int(np.argmin(np.linalg.norm(route - [ux, uy], axis=1)))
    t = np.minimum(s[k0] + STEP * np.arange(1, K + 1), s[-1])
    xs, ys = np.interp(t, s, route[:, 0]), np.interp(t, s, route[:, 1])
    c, sn = math.cos(uyaw), math.sin(uyaw)
    return [((x - ux) * c + (y - uy) * sn, -(x - ux) * sn + (y - uy) * c) for x, y in zip(xs, ys)], \
        np.stack([xs, ys], 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T25_l3_offline')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episodes', nargs='+', required=True)
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)

    summary = []
    for ep in args.episodes:
        E = Path(args.raw_root) / ep
        world = yaml.safe_load(open(E / 'meta.yaml')).get('world', '')
        world = ALIAS.get(world, world)
        tm = TruthMap(WORLD_ROOT / MAPS[world][0]) if world in MAPS else None
        snaps = sorted(E.glob('L1_geometry/global/*.npz'), key=lambda p: float(p.stem))
        snap_t = [float(p.stem) for p in snaps]
        idx = list(csv.DictReader(open(E / 'index.csv')))
        pose = {r['frame_id']: r for r in csv.DictReader(open(E / 'S_state/pose.csv'))}
        goal = {r['frame_id']: r for r in csv.DictReader(open(E / 'M_mission/goal.csv'))}
        traj = np.array([[float(pose[r['frame_id']]['x']), float(pose[r['frame_id']]['y'])] for r in idx])
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(traj, axis=0), axis=1))])

        cache = {}
        out, dev_te, dev_tr, n_te, n_tr, n = [], [], [], 0, 0, 0
        for k, r in enumerate(idx):
            if r['kept'] != '1':
                continue
            n += 1
            fid = r['frame_id']
            p, g = pose[fid], goal[fid]
            ux, uy, uyaw = float(p['x']), float(p['y']), float(p['yaw'])
            gx, gy = float(g['goal_x_w']), float(g['goal_y_w'])
            # 未来 LOOK 米的实际轨迹（同一目标内）
            j = np.searchsorted(cum, cum[k] + LOOK)
            fut = traj[k:j + 1]
            same_goal = [q for q in range(k, min(j + 1, len(idx))) if idx[q]['goal_id'] == r['goal_id']]
            fut = traj[same_goal[0]:same_goal[-1] + 1] if same_goal else fut
            row = dict(frame_id=fid)
            # (a) 教师地图
            si = bisect.bisect_right(snap_t, float(r['timestamp'])) - 1
            if si >= 0:
                if si not in cache:
                    z = np.load(snaps[si])
                    occ = z['occ']
                    dist = ndimage.distance_transform_edt(occ != 1) * float(z['res'])
                    cache = {si: (dist > INFLATE, float(z['origin'][0]), float(z['origin'][1]), float(z['res']))}
                free, x0, y0, res = cache[si]
                route = plan_on_grid(free, x0, y0, res, (ux, uy), (gx, gy))
                if route is not None and len(route) > 1:
                    pts, wpts = ahead(route, ux, uy, uyaw)
                    row.update({f'te_dx{i}': round(a, 3) for i, (a, _) in enumerate(pts)})
                    row.update({f'te_dy{i}': round(b, 3) for i, (_, b) in enumerate(pts)})
                    n_te += 1
                    if len(fut) > 3:
                        dev_te.append(float(np.mean(dist_to_polyline(fut, route))))
            # (b) 真值地图
            if tm is not None:
                L, route = tm.route((ux, uy), (gx, gy))
                if route is not None and len(route) > 1:
                    pts, _ = ahead(route, ux, uy, uyaw)
                    row.update({f'tr_dx{i}': round(a, 3) for i, (a, _) in enumerate(pts)})
                    row.update({f'tr_dy{i}': round(b, 3) for i, (_, b) in enumerate(pts)})
                    n_tr += 1
                    if len(fut) > 3:
                        dev_tr.append(float(np.mean(dist_to_polyline(fut, route))))
            out.append(row)

        keys = ['frame_id'] + [f'{p}{a}{i}' for p in ('te_', 'tr_') for i in range(K) for a in ('dx', 'dy')]
        with open(tdir / f'route_{ep}.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader(); w.writerows(out)
        q = lambda v, p: round(float(np.percentile(v, p)), 3) if v else ''
        summary.append(dict(episode=ep, world=world, kept=n, n_snapshots=len(snaps),
                            teacher_ok=n_te, truth_ok=n_tr,
                            dev_teacher_med=q(dev_te, 50), dev_teacher_p90=q(dev_te, 90),
                            dev_truth_med=q(dev_tr, 50), dev_truth_p90=q(dev_tr, 90)))
        print(summary[-1])
    with open(tdir / 'summary.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader(); w.writerows(summary)


if __name__ == '__main__':
    main()

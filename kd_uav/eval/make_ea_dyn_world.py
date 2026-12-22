#!/usr/bin/env python3
"""make_ea_dyn_world.py — E-a′ 动态部分：改了行人路径的 floorplan2 world（41_diagnostics §6.4，只报告不判定）

由 floorplan2_dynamic_12.world 派生，写到项目目录（不改 catkin_ws）：
  - 每段 E-a′ 任务腿配 1 个行人：在腿的真值最优路线中点附近、垂直于路线往返（半长 HALF m，允许偏离法向 ±45°）
  - 新路径全程离静态结构 ≥ CLEAR m，离原 12 条行人路径 ≥ OLD_SEP m（「没见过的路径」）
  - 其余行人模型删除
用法（conda dbc241）：
  python kd_uav/eval/make_ea_dyn_world.py
输出：configs/eval/worlds/floorplan2_ea_dyn6.world、configs/eval/ea_seen_site_dyn_spec.txt、
      configs/eval/ea_dyn_paths.yaml、results/figures/ea_seen_site/dyn_paths.png
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import MAPS, RES, TruthMap  # noqa: E402

SRC = WORLD_ROOT / MAPS['floorplan2_dyn12'][0]
OUT = Path('configs/eval/worlds/floorplan2_ea_dyn6.world')
HALF, CLEAR, OLD_SEP = 1.0, 0.5, 1.0
ANGLES = (0, 30, -30, 45, -45)   # 相对路线法向的偏转（度），按此顺序尝试


def seg_dist(p, a, b):
    a, b, p = map(np.asarray, (a, b, p))
    t = np.clip(np.dot(p - a, b - a) / max(np.dot(b - a, b - a), 1e-9), 0, 1)
    return float(np.linalg.norm(p - (a + t * (b - a))))


def main():
    task = yaml.safe_load(open('configs/eval/ea_seen_site_tasks.yaml'))
    tm = TruthMap(SRC)
    tree = ET.parse(SRC)
    world = tree.getroot().find('world') if tree.getroot().tag == 'sdf' else tree.getroot()
    persons = [m for m in world.iter('model') if m.get('name', '').startswith('person')]
    old = []
    for m in persons:
        wps = [tuple(map(float, w.text.split()[:2])) for w in m.iter('waypoint')]
        old += list(zip(wps[:-1], wps[1:]))
    far_old = lambda p: min(seg_dist(p, a, b) for a, b in old) >= OLD_SEP

    paths = []
    for leg in task['legs']:
        a, b = leg['start'], leg['goal']
        route = tm.route(tuple(a), tuple(b))[1]
        found = None
        n = len(route)
        for k in sorted(range(n // 5, n - n // 5), key=lambda k: abs(k - n // 2)):   # 中点向外找
            c = route[k]
            d = route[min(k + 3, n - 1)] - route[max(k - 3, 0)]
            nrm = np.array([-d[1], d[0]]) / max(np.linalg.norm(d), 1e-9)
            for ang in np.deg2rad(ANGLES):
                r = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]]) @ nrm
                p1, p2 = c + HALF * r, c - HALF * r
                pts = np.linspace(p1, p2, 30)
                if min(tm.clearance(*p) for p in pts) >= CLEAR and all(far_old(p) for p in pts[::5]):
                    found = (np.round(p1, 2).tolist(), np.round(p2, 2).tolist())
                    break
            if found:
                break
        paths.append(dict(leg=leg['leg'], path=found))
        print(leg['leg'], found)

    keep = [p for p in paths if p['path']]
    for m, p in zip(persons, keep):
        path_el = m.find('.//path')
        for w in list(path_el):
            path_el.remove(w)
        for xy in p['path']:
            ET.SubElement(path_el, 'waypoint').text = f'{xy[0]} {xy[1]} 0.0'
    for m in persons[len(keep):]:
        world.remove(m)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tree.write(OUT, xml_declaration=True, encoding='utf-8')
    Path('configs/eval/ea_seen_site_dyn_spec.txt').write_text(
        f"ea_fp2_dyn6|floorplan2_ea_dyn6|{OUT.resolve()}|{task['goals_arg']}\n")
    yaml.safe_dump(dict(source=str(SRC), velocity_mps=0.5, rule=f'one pedestrian per leg, perpendicular to optimal route, '
                        f'half-length {HALF} m, clearance >= {CLEAR} m, >= {OLD_SEP} m from all 12 original paths',
                        paths=paths), open('configs/eval/ea_dyn_paths.yaml', 'w'), sort_keys=False)
    print(f'{len(keep)}/{len(paths)} legs got a pedestrian → {OUT}')

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.imshow(tm.occ, origin='lower', cmap='Greys', extent=[tm.x0, tm.x0 + tm.W * RES, tm.y0, tm.y0 + tm.H * RES])
    for a, b in old:
        ax.plot([a[0], b[0]], [a[1], b[1]], color='tab:orange', lw=1, alpha=.6)
    for leg in task['legs']:
        ax.plot(*tm.route(tuple(leg['start']), tuple(leg['goal']))[1].T, color='tab:blue', lw=1)
    for p in keep:
        (x1, y1), (x2, y2) = p['path']
        ax.plot([x1, x2], [y1, y2], color='tab:red', lw=2.5)
    ax.set_title('orange = original 12 paths, red = new E-a′ paths, blue = task routes')
    ax.set_aspect('equal')
    fdir = Path('results/figures/ea_seen_site'); fdir.mkdir(parents=True, exist_ok=True)
    fig.tight_layout(); fig.savefig(fdir / 'dyn_paths.png', dpi=100); plt.close(fig)


if __name__ == '__main__':
    main()

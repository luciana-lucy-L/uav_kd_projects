"""R6-D7（2026-12-25）：计划二 M2「近边缘示范」的目标序列生成。
思路：教师从不撞墙，但现有训练集里离边缘 < 0.6 m 的帧只有 0.35%（R6-D4 / H2）。让教师多从墙角旁边绕过：
  对每个挡住 1 m 飞行高度的盒子的每个外角 v（外法向 o = 盒心 → v 的单位向量），取一条直线，
  它在角的「障碍一侧」0.15 m 处切过（即直线会擦到这个角），两端 A、B 各离角 2.5–4 m；
  A、B 离墙 ≥ 0.6 m、教师可达（TruthMap.route），且离所有测试 / 探针目标 ≥ 0.5 m（R4-C1 已见场地规则）。
  目标序列 = 若干对 (A, B) 贪心串起来（下一对挑离当前位置路线最短的），每条 10–12 个目标；第 1 个目标与原点通视 ≥ 0.3 m。
只用静态训练世界：floorplan2_static、building_4f_static、corridor_static。
用法：python kd_uav/eval/r6_edge_goals.py --per-world 8 --spec configs/data/r6_edge_spec.txt --detail configs/data/r6_edge.yaml
"""
import argparse, glob, math, sys
from pathlib import Path
import numpy as np, yaml
sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import TruthMap, parse_goals  # noqa: E402

W = '/home/l/catkin_ws/src/uav_simulator/worlds'
WORLDS = [('floorplan2-static', 'floorplan2_static', f'{W}/floorplan2/floorplan2_static.world'),
          ('building-4f', 'building_4f_static', f'{W}/building/building_4f_static.world'),
          ('corridor-static', 'corridor_static', f'{W}/corridor/corridor_static.world')]
MAX_ROUTE = 36.0


def test_goals(world):
    pts = []
    for f in glob.glob('configs/eval/*spec*.txt'):
        for line in open(f):
            p = line.strip().split('|')
            if len(p) >= 4 and p[1] == world:
                pts += parse_goals(p[3])
    return np.array(pts) if pts else np.zeros((0, 2))


def corner_pairs(tm, rng, avoid):
    pairs = []
    for cx, cy, cz, ax, ay, sz in tm.boxes:
        if cz - sz / 2 > 1.5 or cz + sz / 2 < 0.5 or ax < 0.05 or ay < 0.05:
            continue
        for sx in (-1, 1):
            for sy in (-1, 1):
                v = np.array([cx + sx * ax / 2, cy + sy * ay / 2])
                o = np.array([sx, sy]) / math.sqrt(2)
                if tm.clearance(*(v + o * 0.6)) != tm.clearance(*(v + o * 0.6)) or tm.clearance(*(v + o * 0.6)) < 0.45:
                    continue                                  # 不是外角（贴着别的障碍）
                u = np.array([-o[1], o[0]])
                p0 = v - o * 0.15
                for _ in range(6):
                    L1, L2 = rng.uniform(2.5, 4.0, 2)
                    A, B = p0 + u * L1, p0 - u * L2
                    if min(tm.clearance(*A), tm.clearance(*B)) < 0.6:
                        continue
                    if len(avoid) and (np.hypot(*(avoid - A).T).min() < 0.5 or np.hypot(*(avoid - B).T).min() < 0.5):
                        continue
                    L, _ = tm.route(tuple(A), tuple(B))
                    if not np.isfinite(L) or L > MAX_ROUTE:
                        continue
                    pairs.append((tuple(np.round(A, 1)), tuple(np.round(B, 1)), tuple(np.round(v, 2))))
                    break
    return pairs


def los(tm, a, b, clear=0.3):
    a, b = np.array(a), np.array(b); n = int(np.hypot(*(b - a)) / 0.05) + 1
    return all(tm.clearance(*(a + (b - a) * t)) >= clear for t in np.linspace(0, 1, n))


def sequence(tm, pairs, rng, n_goals):
    pool = list(range(len(pairs))); rng.shuffle(pool)
    cur, seq, corners = (0.0, 0.0), [], []
    # 第 1 个目标：与原点通视的 A 或 B
    first = [(k, e) for k in pool for e in (0, 1) if los(tm, cur, pairs[k][e])]
    if not first:
        return None, None
    k, e = first[0]
    while len(seq) < n_goals and pool:
        if k is None:
            best = None
            for kk in pool[:25]:
                for ee in (0, 1):
                    L, _ = tm.route(cur, pairs[kk][ee])
                    if np.isfinite(L) and L <= MAX_ROUTE and (best is None or L < best[0]):
                        best = (L, kk, ee)
            if best is None:
                break
            _, k, e = best
        a, b = pairs[k][e], pairs[k][1 - e]
        seq += [a, b]; corners.append(pairs[k][2]); cur = b; pool.remove(k); k = None
    return seq[:n_goals], corners


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-world', type=int, default=8); ap.add_argument('--first-run', type=int, default=61)
    ap.add_argument('--spec', default='configs/data/r6_edge_spec.txt'); ap.add_argument('--detail', default='configs/data/r6_edge.yaml')
    a = ap.parse_args()
    lines, detail = [], {}
    for var, world, path in WORLDS:
        tm = TruthMap(Path(path)); avoid = test_goals(world)
        for r in range(a.per_world):
            rng = np.random.default_rng(1000 + r + 100 * len(lines))
            pairs = corner_pairs(tm, rng, avoid)
            seq, corners = sequence(tm, pairs, rng, int(rng.integers(10, 13)))
            if not seq:
                print('skip', world, r); continue
            ep = f'train__{var}__r{a.first_run + r:02d}'
            lines.append(f'{ep}|{world}|{path}|' + ' '.join(f'{x},{y}' for x, y in seq))
            detail[ep] = dict(world=world, n_goals=len(seq), n_corner_pairs_available=len(pairs), corners=[[float(x) for x in c] for c in corners])
            print(ep, len(seq), 'goals,', len(pairs), 'corner pairs available')
    Path(a.spec).write_text('\n'.join(lines) + '\n'); yaml.safe_dump(detail, open(a.detail, 'w'), allow_unicode=True)


if __name__ == '__main__':
    main()

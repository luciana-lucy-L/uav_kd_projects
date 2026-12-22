#!/usr/bin/env python3
"""
make_ds1_goal_sequences.py — 生成 ds1 第一批 34 条 episode 的目标序列（ds1 标准 / 33_ds1_plan §14.2 ②）

train / val：coverage_turn_sequence(grid=4, per_cell=3, min_sep=2.0) 生成 48 点蛇形序列，
  第 r 条取窗口 [8(r-1), 8(r-1)+N_GOALS)（循环），并用 seed=r（floorplan2-dyn12 用 r+6）换点 ⇒ 6 条合起来覆盖全图，
  不会每条都从左下角那一行格子开始。
  逐段用 TruthMap.route 验证（真值地图按 <state> 位姿解析，T26）：不可达、离墙 < CLEAR、
  或最优路线 > MAX_ROUTE（45 s 单目标超时 × 教师 ≈0.8 m/s）的目标删掉，下一段从上一个保留目标算起。
test：走廊两变体 × 3 条，全部用冻结任务 configs/eval/corridor_test_tasks.yaml（不重新采样，§4.4）。

用法（conda dbc241）：
  python kd_uav/eval/make_ds1_goal_sequences.py
  python kd_uav/eval/make_ds1_goal_sequences.py --batch 2 --first-los 0.5 \
    --spec configs/data/ds1_batch2_spec.txt --detail configs/data/ds1_batch2.yaml
输出：configs/data/ds1_batch1_spec.txt（run_ds1_batch.sh 读）、configs/data/ds1_batch1.yaml（逐段明细）
"""
import argparse
import hashlib
import math
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT, coverage_turn_sequence, parse_world  # noqa: E402
from t24_truth_route import TruthMap  # noqa: E402

# (split, 族-变体, world 文件, 条数, seed 起点, 起始编号 r)
# floorplan2 两变体同一族：dyn12 换 seed 增加训练覆盖；val 两变体用同一组序列，便于静态 / 动态对照
PLAN = [
    ('train', 'floorplan2-static', 'floorplan2/floorplan2_static.world', 6, 0, 1),
    ('train', 'floorplan2-dyn12', 'floorplan2/floorplan2_dynamic_12.world', 6, 6, 1),
    ('train', 'square-dyn7', 'square/square_dynamic_7.world', 6, 0, 1),
    ('train', 'building-4f', 'building/building_4f_static.world', 6, 0, 1),
    ('val', 'floorplan3-static', 'floorplan3/floorplan3_static.world', 2, 0, 1),
    ('val', 'floorplan3-dyn8', 'floorplan3/floorplan3_dynamic_8.world', 2, 0, 1),
    ('test', 'corridor-static', 'corridor/corridor_static.world', 3, 0, 1),
    ('test', 'corridor-dyn9', 'corridor/corridor_dynamic_9.world', 3, 0, 1),
]
# 第二批（11-18 用户：采到 ② 的原定量 train ≈14 400 / val ≈2 400 / test ≈3 600 保留帧）。
# 条数 = 缺口 ÷ 第一批每条过验收 episode 的保留帧 ÷ 0.85 过验收率；编号接第一批（含重采）之后。
# floorplan2 两变体 seed 起点改 200 / 100：沿用 0 / 6 会撞上第一批或彼此（实测 static 0 起点的 r12 = 第一批 dyn12 r07）。
PLAN_BATCH2 = [
    ('train', 'floorplan2-static', 'floorplan2/floorplan2_static.world', 18, 200, 9),
    ('train', 'floorplan2-dyn12', 'floorplan2/floorplan2_dynamic_12.world', 20, 100, 9),
    ('train', 'square-dyn7', 'square/square_dynamic_7.world', 15, 0, 9),
    ('train', 'building-4f', 'building/building_4f_static.world', 14, 0, 9),
    ('val', 'floorplan3-static', 'floorplan3/floorplan3_static.world', 3, 0, 4),
    ('val', 'floorplan3-dyn8', 'floorplan3/floorplan3_dynamic_8.world', 3, 0, 4),
    ('test', 'corridor-static', 'corridor/corridor_static.world', 3, 0, 4),
    ('test', 'corridor-dyn9', 'corridor/corridor_dynamic_9.world', 5, 0, 6),
]
# 第三批（R4-C3，2026-12-19 用户：增加走廊地图）：走廊两变体各 12 条 train。目标离两套走廊测试任务（G1 冻结 + C2 短腿）的目标 ≥ EXCL_SEP（E-a′ 同一「新任务」规则）。
PLAN_BATCH3 = [
    ('train', 'corridor-static', 'corridor/corridor_static.world', 12, 300, 1),
    ('train', 'corridor-dyn9', 'corridor/corridor_dynamic_9.world', 12, 400, 1),
]
EXCL_TASKS, EXCL_SEP = ('configs/eval/corridor_test_tasks.yaml', 'configs/eval/c2_corridor_short_tasks.yaml'), 0.5
EXCL = []
CORRIDOR_TASKS = Path('configs/eval/corridor_test_tasks.yaml')
CORRIDOR_SHA = '9331e31e4bbca0e3cda06370e463189dee2f4fd4e383b13e36824f3443a16c69'
GRID, PER_CELL, MIN_SEP = 4, 3, 2.0
N_GOALS, WIN_STEP, CLEAR, MAX_ROUTE = 12, 8, 1.0, 30.0
# 11-11 batch1 实测（154 条腿）：直线被墙挡（直线最小离墙 <0.35 m）的腿 9/16 STUCK，不挡的 1/138；
# 失败集中在出生点出发的第一条腿（7/20）——教师起飞时地图是空的。之后的被挡腿 3/6 成功，是数据里仅有的绕墙示范，不过滤。
# ⇒ batch1b 起第一个目标必须与出生点直线通视（直线最小离墙 ≥ FIRST_LOS），否则窗口顺延（batch1 生成时为 None）
FIRST_LOS = None


def line_clearance(tm, a, b):
    n = max(int(math.dist(a, b) / 0.05), 2)
    return min(tm.clearance(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n + 1))


def checked_window(tm, full, offset):
    """从 offset 起循环取点，逐段验证，凑够 N_GOALS 个可达目标。"""
    cur, goals, legs, dropped = (0.0, 0.0), [], [], 0
    for k in range(len(full)):
        g = tuple(round(v, 1) for v in full[(offset + k) % len(full)])
        L, _ = tm.route(cur, g)
        if not (tm.clearance(*g) >= CLEAR and L == L and L <= MAX_ROUTE
                and all(math.dist(g, e) >= EXCL_SEP for e in EXCL)
                and (FIRST_LOS is None or goals or line_clearance(tm, cur, g) >= FIRST_LOS)):
            dropped += 1
            continue
        goals.append(g); legs.append(round(L, 2)); cur = g
        if len(goals) == N_GOALS:
            break
    return goals, legs, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--spec', default='configs/data/ds1_batch1_spec.txt')
    ap.add_argument('--detail', default='configs/data/ds1_batch1.yaml')
    ap.add_argument('--first-los', type=float, default=None, help='batch1b 起用 0.5')
    ap.add_argument('--batch', type=int, default=1, choices=[1, 2, 3])
    args = ap.parse_args()
    global FIRST_LOS
    FIRST_LOS = args.first_los

    sha = hashlib.sha256(CORRIDOR_TASKS.read_bytes()).hexdigest()
    assert sha == CORRIDOR_SHA, f'corridor_test_tasks.yaml changed: {sha}'
    frozen = yaml.safe_load(CORRIDOR_TASKS.read_text())['goals_arg']

    lines, detail = [], []
    if args.batch == 3:
        EXCL.extend(tuple(g) for f in EXCL_TASKS for g in yaml.safe_load(Path(f).read_text())['goals'])
    for split, fam, rel, n, s0, r0 in {1: PLAN, 2: PLAN_BATCH2, 3: PLAN_BATCH3}[args.batch]:
        wpath = WORLD_ROOT / rel
        tm = TruthMap(wpath)
        for r in range(r0, r0 + n):
            ep = f'{split}__{fam}__r{r:02d}'
            if split == 'test':
                gs = frozen
                d = dict(episode=ep, source='corridor_test_tasks.yaml (frozen)', goals_arg=gs)
            else:
                full = coverage_turn_sequence(parse_world(wpath, skip_dynamic=True), grid=GRID,
                                              per_cell=PER_CELL, min_sep=MIN_SEP, seed=s0 + r)
                offset = (WIN_STEP * (r - 1)) % len(full)
                goals, legs, dropped = checked_window(tm, full, offset)
                assert len(goals) >= (6 if args.batch == 3 else 10), f'{ep}: only {len(goals)} reachable goals'  # 走廊窄，候选点只有 ~16 个
                gs = ' '.join(f'{x},{y}' for x, y in goals)
                d = dict(episode=ep, seed=s0 + r, offset=offset, n_goals=len(goals), dropped=dropped,
                         route_m=legs, total_route_m=round(sum(legs), 1), goals_arg=gs)
            lines.append(f'{ep}|{wpath.stem}|{wpath}|{gs}')
            detail.append(d)
            print(ep, d.get('n_goals', 6), d.get('total_route_m', ''), 'dropped', d.get('dropped', 0))

    Path(args.spec).parent.mkdir(parents=True, exist_ok=True)
    Path(args.spec).write_text('\n'.join(lines) + '\n')
    rule = (f'coverage_turn_sequence(grid={GRID}, per_cell={PER_CELL}, min_sep={MIN_SEP}, seed=base+r); '
            f'window offset {WIN_STEP}(r-1); keep goal if clearance>={CLEAR} m and truth route <= {MAX_ROUTE} m; '
            f'first-leg line-of-sight clearance >= {FIRST_LOS}; {N_GOALS} goals; test = frozen corridor tasks')
    Path(args.detail).write_text(yaml.safe_dump(dict(rule=rule, episodes=detail),
                                                sort_keys=False, allow_unicode=True))
    print(f'wrote {args.spec} ({len(lines)} episodes)')


if __name__ == '__main__':
    main()

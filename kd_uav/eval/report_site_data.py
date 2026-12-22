#!/usr/bin/env python3
"""report_site_data.py — 实验报告网页的数据（2026-12-20）。
每个实验页一个 JSON：障碍物矩形、任务目标、逐次飞行轨迹（降采样）、逐种子成功率、批次时间。
用法（conda dbc241）：python kd_uav/eval/report_site_data.py --exp report_site
输出：results/figures/<exp>/data/<页面>.json
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import TruthMap  # noqa: E402

DEP, TAB = Path('results/deployment'), Path('results/tables')


def boxes(world):
    tm = TruthMap(Path(world))
    out = []
    for cx, cy, cz, ax, ay, sz in tm.boxes:
        if cz - sz / 2 > 1.5 or cz + sz / 2 < 0.5:
            continue
        out.append([round(cx - ax / 2, 2), round(cy - ay / 2, 2), round(ax, 2), round(ay, 2)])
    return out


def flights(exp, role='eval', step=0.5):
    """一个实验目录的计分飞行：轨迹每 step 秒一点。"""
    f = TAB / exp / 'exclude/runs.csv'
    rows = [r for r in csv.DictReader(open(f)) if r['role'] == role]
    out, unscored = [], 0
    for r in rows:
        if r['scored'] != '1':
            unscored += 1
            continue
        d = DEP / exp / r['episode']
        meta = yaml.safe_load(open(d / 'meta.yaml'))
        g = d / 'student_log.npz'
        if g.exists():
            L = np.load(g, allow_pickle=True)['log']
            t, xy = L[:, 0] - L[0, 0], L[:, 1:3]
        else:  # 教师 / 直飞：用位姿
            p = np.genfromtxt(d / 'S_state/pose.csv', delimiter=',', names=True)
            p = p[p['z'] > 0.5]
            t, xy = p['timestamp'] - p['timestamp'][0], np.c_[p['x'], p['y']]
        keep = np.searchsorted(t, np.arange(0, t[-1], step))
        out.append(dict(ep=r['episode'], reached=int(r['reached']), n=int(r['n_goals']),
                        collision=int(r['collision']), started=str(meta.get('started', '')),
                        wall_s=float(r['flight_wall_s'] or 'nan'),
                        track=np.round(xy[keep], 2).tolist()))
    return out, unscored


def flights_f(exp, key=None, role='eval'):
    fl, un = flights(exp, role)
    if key:
        fl = [f for f in fl if key in f['ep']]
    return fl


W = '/home/l/catkin_ws/src/uav_simulator/worlds/'
SETS = {
    # 名称: (world, {任务: goals 来源}, {组: (任务, [实验], 回合名过滤, 角色)})
    'ea': ('floorplan2/floorplan2_static.world', {'ea': 'configs/eval/ea_seen_site_tasks.yaml'}, {
        'teacher': ('ea', ['ea_teacher'], None, 'eval'), 'straight': ('ea', ['ea_straight'], None, 'eval'),
        **{f'traj_s{s}': ('ea', [f'ea_v99s{s}'], None, 'eval') for s in range(5)},
        **{f'{a}_{c}': ('ea', [f'{pre}_s{s}' for s in range(4)], None, 'eval') for a, c, pre in [
            ('ctrl', 'clean', 'r2_ea_ctrl'), ('bc', 'clean', 'r2_ea_bc'), ('jointT', 'clean', 'r2_ea_jointT'),
            ('ctrl', 'blur3', 'r3_ea_ctrl_blur3'), ('traj', 'blur3', 'r3_ea_traj_blur3'),
            ('ctrl', 'noise2', 'r3_ea_ctrl_noise2'), ('jointT', 'noise2', 'r3_ea_jointT_noise2')]},
        'traj_clean': ('ea', [f'ea_v99s{s}' for s in range(4)], None, 'eval')}),
    'corr': ('corridor/corridor_static.world', {'c1': 'configs/eval/c1_corridor_static_spec.txt', 'c2': 'configs/eval/c2_corridor_short_tasks.yaml'}, {
        'g1_teacher': ('c1', ['g1_teacher'], 'corridor_static', 'eval'), 'g1_straight': ('c1', ['g1_straight'], 'corridor_static', 'eval'),
        'g1_student': ('c1', ['g1_v99s0', 'g1_v99s1'], 'corridor_static', 'eval'),
        **{f'c1_{a}': ('c1', [f'c1_{a}_s0', f'c1_{a}_s1'], None, 'eval') for a in ('traj', 'ctrl', 'jointT')},
        **{f'c3c1_{a}': ('c1', [f'c3_c1_{a}_s0', f'c3_c1_{a}_s1'], None, 'eval') for a in ('traj', 'ctrl')},
        'c2_teacher': ('c2', ['c2_teacher'], None, 'ref'), 'c2_straight': ('c2', ['c2_straight'], None, 'eval'),
        **{f'c2_{a}': ('c2', [f'c2_{a}_s0', f'c2_{a}_s1'], None, 'eval') for a in ('traj', 'ctrl', 'jointT')},
        **{f'c3c2_{a}': ('c2', [f'c3_c2_{a}_s0', f'c3_c2_{a}_s1', f'c4_c2_{a}_clean_s0', f'c4_c2_{a}_clean_s1'], None, 'eval') for a in ('traj', 'ctrl')},
        **{f'c4_{a}': ('c2', [f'c4_c2_{a}_blur3_s0', f'c4_c2_{a}_blur3_s1'], None, 'eval') for a in ('traj', 'ctrl')}}),
}


def goals_of(src):
    if src.endswith('.yaml'):
        return [list(map(float, g)) for g in yaml.safe_load(open(src))['goals']]
    return [list(map(float, g.split(','))) for g in open(src).read().strip().split('|')[3].split()]


def build_set(name):
    world, tasks, groups = SETS[name]
    d = dict(page=name, boxes=boxes(W + world), tasks={k: dict(goals=goals_of(v), spawn=[0, 0]) for k, v in tasks.items()}, groups={})
    for g, (task, exps, key, role) in groups.items():
        cells = []
        for e in exps:
            if not (TAB / e / 'exclude/runs.csv').exists():
                print('  missing', e); continue
            fl = flights_f(e, key, role)
            cells.append(dict(exp=e, flights=fl))
        d['groups'][g] = dict(task=task, cells=cells)
    return d


def ea2():
    task = yaml.safe_load(open('configs/eval/ea2_seen_site_tasks.yaml'))
    data = dict(page='ea2', world='floorplan2_static',
                boxes=boxes('/home/l/catkin_ws/src/uav_simulator/worlds/' + task['world']),
                spawn=task['spawn'], goals=task['goals'], cells=[])
    for name, exp in [('teacher', 'ea2_teacher'), ('straight', 'ea2_straight')]:
        fl, un = flights(exp)
        data['cells'].append(dict(arm=name, cond='clean', seed=None, exp=exp, flights=fl, unscored=un))
    for a in ('ctrl', 'traj'):
        for c in ('clean', 'blur3'):
            for s in range(4):
                exp = f'ea2_{a}_s{s}' if c == 'clean' else f'ea2_{a}_blur3_s{s}'
                fl, un = flights(exp)
                data['cells'].append(dict(arm=a, cond=c, seed=s, exp=exp, flights=fl, unscored=un))
    # 判定脚本的输出原样保存，页面引用
    data['verdict_cmd'] = 'python kd_uav/eval/ea2_verdict.py'
    data['verdict_out'] = os.popen(f'{sys.executable} kd_uav/eval/ea2_verdict.py').read()
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='report_site')
    out = Path('results/figures') / ap.parse_args().exp / 'data'
    out.mkdir(parents=True, exist_ok=True)
    d = ea2()
    json.dump(d, open(out / 'ea2.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print(out / 'ea2.json', os.path.getsize(out / 'ea2.json'), 'bytes;',
          sum(len(c['flights']) for c in d['cells']), 'flights')
    for name in SETS:
        d = build_set(name)
        json.dump(d, open(out / f'{name}.json', 'w'), ensure_ascii=False, separators=(',', ':'))
        print(out / f'{name}.json', os.path.getsize(out / f'{name}.json'), 'bytes;',
              {g: sum(len(c['flights']) for c in v['cells']) for g, v in d['groups'].items()})


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
closed_loop_metrics.py — 闭环评测指标（33_ds1_plan §8；T22 教师一致性的推广）

输入：scripts/run_eval_batch.sh 产出的 episode 目录（S_state/pose.csv + _logs/fly.log + meta.yaml）。
  --episodes  被评对象（学生或教师）
  --reference 教师参考 episode（同任务，用作 §8.2「分母」：教师 vs 教师分布）
每条 episode：
  仿真器 Q0 故障（位姿突变 (0,0,0)）的 episode 记 sim_glitch=1，留在 runs.csv，不进 SR / Fréchet；
  到达数 / 目标数、腿成功率；碰撞 = 真值静态地图最小离墙 <0.25 m（与 ds1_acceptance 同判据；⚠️ 不含动态障碍）；
  路径效率 = 实际飞行长度 / 真值最短路线（起点 → 各目标依次，T24 TruthMap）。
按任务配对（任务 = 目录名去掉 __rNN）：
  被评 vs 参考、参考 vs 参考 的离散 Fréchet / DTW（弧长 0.25 m 重采样，同 T22）。
  ⛔ 只在两条都到达全部目标时计算——没飞完的轨迹和飞完的比形状没有意义（失败由 SR 反映）。
用法（conda dbc241）：
  python kd_uav/eval/closed_loop_metrics.py --exp <name> --episodes results/deployment/<student_exp>/* \
         --reference results/deployment/<teacher_exp>/*
  --glitch-rule contact_fail：G1 敏感性规则（30_plan §G1 2026-12-03 补充）。同一 <task>__rNN 的各次尝试
  （.glitch1/2/3 与最终目录）按时间顺序取第一条「干净」或「碰撞导致 Q0」的计分；碰撞导致的 Q0 = 故障前 1 s 内
  静态离墙 <0.25 m 或水平速度 <0.05 m/s，到达数只算故障前的，其余腿全记失败。非碰撞 Q0 照旧跳过。
输出：results/tables/<exp>/{runs.csv, pairs.csv, summary.csv}
"""
import re
import argparse
import csv
import itertools
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t21_cleaning import goal_outcomes  # noqa: E402
from t24_truth_route import TruthMap, parse_goals  # noqa: E402
from traj_metrics import discrete_frechet, dtw_mean, path_length, resample_arclength  # noqa: E402

CLEAR_COLLISION = 0.25   # m，同 ds1_acceptance
FLY_Z = 0.5              # 只取起飞后的位姿

_maps = {}


def sim_glitch(pose_rows):
    """仿真器 Q0 故障（51_issues 2026-10-28 / 11-11）：起飞后位姿突然恰为 (0,0,0)。返回故障起始行号或 None。
    ⚠️ 与碰撞无关，是无人机插件故障；这种 episode 不计入 SR（run_eval_batch.sh 会自动重跑）。"""
    flown = False
    for i, p in enumerate(pose_rows):
        x, y, z = float(p['x']), float(p['y']), float(p['z'])
        if z > FLY_Z:
            flown = True
        elif flown and x == 0.0 and y == 0.0 and z == 0.0:
            return i
    return None


def reached_before(fly_log, t_sim):
    """fly.log 中仿真时刻 < t_sim 的到达次数（Q0 之后的「到达」不算）。"""
    n = 0
    for line in open(fly_log, errors='ignore'):
        m = re.search(r'\[\d+\.\d+, ([0-9.]+)\]', line)
        if m and 'reached in' in line and float(m.group(1)) < t_sim:
            n += 1
    return n


def contact_glitch(pose_rows, gl, tm, window=1.0):
    """Q0 前 window 秒内是否贴墙（静态离墙 <0.25 m）或停住（水平速度 <0.05 m/s）。"""
    t1 = float(pose_rows[gl - 1]['timestamp'])
    seg = [p for p in pose_rows[:gl] if float(p['timestamp']) >= t1 - window]
    xy = np.array([[float(p['x']), float(p['y'])] for p in seg])
    dt = float(seg[-1]['timestamp']) - float(seg[0]['timestamp'])
    speed = np.linalg.norm(xy[-1] - xy[0]) / dt if dt > 0 else 0.0
    clear = min(tm.clearance(x, y) for x, y in xy)
    return bool(clear < CLEAR_COLLISION or speed < 0.05)


def truth_map(world_path):
    if world_path not in _maps:
        _maps[world_path] = TruthMap(Path(world_path))
    return _maps[world_path]


def task_of(ep_dir):
    return Path(ep_dir).name.rsplit('__r', 1)[0]


def attempt_key(ep_dir):
    """<task>__rNN[.glitchK] → ((task, NN), 尝试序号)；最终目录排在所有 .glitch 之后。"""
    name = Path(ep_dir).name
    base, _, g = name.partition('.glitch')
    return base, (int(g) if g else 99)


def episode(ep_dir, role, contact_fail=False):
    E = Path(ep_dir)
    meta = yaml.safe_load(open(E / 'meta.yaml'))
    goals = parse_goals(meta['goals'])
    pose = list(csv.DictReader(open(E / 'S_state/pose.csv')))
    gl = sim_glitch(pose)
    tm = truth_map(meta['world_path'])
    contact = None
    if gl is not None:
        contact = contact_glitch(pose, gl, tm)
        t_gl = float(pose[gl - 1]['timestamp'])
        pose = pose[:gl]
    xy = np.array([[float(p['x']), float(p['y'])] for p in pose if float(p['z']) > FLY_Z]).reshape(-1, 2)
    out = goal_outcomes(E / '_logs/fly.log')
    reached = sum(v == 'reached' for v in out.values())
    if gl is not None and contact_fail and contact:
        reached = reached_before(E / '_logs/fly.log', t_gl)
    clear = min((tm.clearance(x, y) for x, y in xy[::3]), default=float('nan'))
    opt, cur = 0.0, (tuple(xy[0]) if len(xy) else None)
    for g in goals:
        L, _ = tm.route(cur, g) if cur is not None else (float('nan'), None)
        opt += L
        cur = g
    flown = path_length(resample_arclength(xy, 0.05)) if len(xy) > 1 else 0.0
    return dict(episode=E.name, role=role, sim_glitch=int(gl is not None),
                contact_glitch='' if contact is None else int(contact), task=task_of(E), world=meta['world'], policy=meta['policy'],
                reached=reached, n_goals=len(goals), all_reached=int(reached == len(goals)),
                path_m=round(flown, 1), optimal_m=round(opt, 1) if np.isfinite(opt) else '',
                efficiency=round(flown / opt, 3) if np.isfinite(opt) and opt > 0 and reached == len(goals) else '',
                min_clear_m=round(clear, 2), collision=int(clear < CLEAR_COLLISION),
                flight_wall_s=meta.get('flight_wall_s', '')), resample_arclength(xy)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', required=True)
    ap.add_argument('--episodes', nargs='+', required=True)
    ap.add_argument('--reference', nargs='*', default=[])
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--glitch-rule', choices=['exclude', 'contact_fail'], default='exclude')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp / args.glitch_rule
    tdir.mkdir(parents=True, exist_ok=True)

    cf = args.glitch_rule == 'contact_fail'
    runs, traj = [], {}
    for role, eps in (('eval', args.episodes), ('ref', args.reference)):
        eps = sorted((e for e in eps if (Path(e) / 'meta.yaml').exists()), key=attempt_key)
        counted = set()
        for e in eps:
            base = attempt_key(e)[0]
            r, xy = episode(e, role, contact_fail=cf)
            runs.append(r)
            if base in counted:
                r['scored'] = 0
                continue
            if r['sim_glitch'] and not (cf and r['contact_glitch']):
                r['scored'] = 0
                print(f"⚠️ {r['episode']}: 仿真器 Q0 故障（contact={r['contact_glitch']}），不计入 SR / Fréchet")
                continue
            r['scored'] = 1
            counted.add(base)
            traj[(role, r['episode'])] = (r, xy)

    pairs = []
    by_task = defaultdict(lambda: defaultdict(list))
    for (role, _), (r, xy) in traj.items():
        by_task[r['task']][role].append((r, xy))
    for task, d in by_task.items():
        combos = [('eval_vs_ref', a, b) for a in d['eval'] for b in d['ref']] + \
                 [('ref_vs_ref', a, b) for a, b in itertools.combinations(d['ref'], 2)]
        for kind, (ra, xa), (rb, xb) in combos:
            ok = ra['all_reached'] and rb['all_reached']
            pairs.append(dict(task=task, kind=kind, a=ra['episode'], b=rb['episode'], both_complete=int(ok),
                              frechet_m=round(discrete_frechet(xa, xb), 3) if ok else '',
                              dtw_m=round(dtw_mean(xa, xb), 3) if ok else ''))

    summary = []
    for task, d in by_task.items():
        for role in ('eval', 'ref'):
            rs = [r for r, _ in d[role]]
            if not rs:
                continue
            kind = 'eval_vs_ref' if role == 'eval' else 'ref_vs_ref'
            fr = [p['frechet_m'] for p in pairs if p['task'] == task and p['kind'] == kind and p['frechet_m'] != '']
            eff = [r['efficiency'] for r in rs if r['efficiency'] != '']
            summary.append(dict(task=task, role=role, n=len(rs),
                                leg_SR=round(sum(r['reached'] for r in rs) / sum(r['n_goals'] for r in rs), 3),
                                episode_SR=round(np.mean([r['all_reached'] for r in rs]), 3),
                                collision_rate=round(np.mean([r['collision'] for r in rs]), 3),
                                efficiency_median=round(float(np.median(eff)), 3) if eff else '',
                                frechet_vs_ref_median=round(float(np.median(fr)), 3) if fr else '',
                                frechet_n=len(fr)))

    for name, rows in (('runs.csv', runs), ('pairs.csv', pairs), ('summary.csv', summary)):
        if rows:
            with open(tdir / name, 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
    for s in summary:
        print(' '.join(f'{k}={v}' for k, v in s.items()))
    print(f'→ {tdir}')


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""ea_dyn_metrics.py — E-a′ 动态部分指标（41_diagnostics §6.4，只报告不判定）
每条 episode：读 S_state/pose.csv（无人机）与 S_state/persons.csv（行人真值，10 Hz），
  把行人位置按时间线性插值到无人机位姿时刻（只取起飞后 z > 0.5 m 且在仿真 Q0 故障之前），
  min_person_m   = 无人机与最近行人的最小水平距离（中心到中心）
  person_contact = 最小水平距离 < CONTACT_M 的「接触事件」次数（相邻帧合并；行人 0.5×0.5 m 盒 + 机身半径约 0.25 m）
  另报腿 SR（fly.log 到达数 / 目标数）。
用法（conda dbc241）：
  python kd_uav/eval/ea_dyn_metrics.py --exp ea_dyn_metrics --groups ea_dyn_teacher ea_dyn_straight ea_dyn_v99s0 ea_dyn_v99s1
输出：results/tables/<exp>/{episodes.csv, summary.csv}
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from closed_loop_metrics import sim_glitch  # noqa: E402
from t21_cleaning import goal_outcomes  # noqa: E402

CONTACT_M = 0.5


def one(E):
    pose = list(csv.DictReader(open(E / 'S_state/pose.csv')))
    gl = sim_glitch(pose)
    if gl is not None:
        return None
    p = pd.DataFrame(pose).astype(float)
    p = p[p.z > 0.5]
    out = goal_outcomes(E / '_logs/fly.log')
    reached, n = sum(v == 'reached' for v in out.values()), len(out)
    res = dict(episode=E.name, group=E.parent.name, reached=reached, n_goals=n,
               min_person_m=float('nan'), person_contact=0, persons_logged=0)
    pf = E / 'S_state/persons.csv'
    if not pf.exists() or len(p) == 0:
        return res
    ps = pd.read_csv(pf)
    if ps.empty:
        return res
    res['persons_logged'] = 1
    t = p.timestamp.values
    d = np.full(len(t), np.inf)
    for name, g in ps.groupby('name'):
        g = g.sort_values('timestamp')
        gx = np.interp(t, g.timestamp.values, g.x.values)
        gy = np.interp(t, g.timestamp.values, g.y.values)
        d = np.minimum(d, np.hypot(p.x.values - gx, p.y.values - gy))
    res['min_person_m'] = round(float(d.min()), 2)
    close = d < CONTACT_M
    res['person_contact'] = int(np.sum(close[1:] & ~close[:-1]) + int(close[0]))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ea_dyn_metrics')
    ap.add_argument('--groups', nargs='+', required=True)
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()
    rows = []
    for gname in args.groups:
        for E in sorted((Path(args.results_root) / 'deployment' / gname).glob('*__r??')):
            r = one(E)
            if r:
                rows.append(r)
    df = pd.DataFrame(rows)
    out = Path(args.results_root) / 'tables' / args.exp
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / 'episodes.csv', index=False)
    s = df.groupby('group').agg(n_ep=('episode', 'size'), reached=('reached', 'sum'), n_goals=('n_goals', 'sum'),
                                min_person_m_median=('min_person_m', 'median'),
                                eps_with_contact=('person_contact', lambda x: int((x > 0).sum())),
                                contacts=('person_contact', 'sum')).reset_index()
    s['leg_SR'] = (s.reached / s.n_goals).round(3)
    s.to_csv(out / 'summary.csv', index=False)
    print(df.to_string(index=False)); print(s.to_string(index=False)); print('→', out)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""report_site_appx.py — 实验报告网页的附录数据（2026-12-20）。
(1) flights.json：results/tables/*/exclude/runs.csv 中每一次闭环飞行（计分与不计分都列），
    加开始时间（meta.yaml）、终点坐标、离起点最远距离（用于 E17 卡点判定）。
(2) appx.json：离线实验与采集验收的逐 run / 逐 episode 表（原 CSV 取指定列，浮点保留 4 位有效数字）。
用法（conda dbc241）：python kd_uav/eval/report_site_appx.py --exp report_site
输出：results/figures/<exp>/data/{flights,appx}.json
"""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
import yaml

DEP, TAB = Path('results/deployment'), Path('results/tables')


def endpoint(d):
    """终点 (x, y) 与离起点最远距离；学生用 student_log，教师 / 直飞用位姿。"""
    g = d / 'student_log.npz'
    try:
        if g.exists():
            xy = np.load(g, allow_pickle=True)['log'][:, 1:3].astype(float)
        else:
            p = np.genfromtxt(d / 'S_state/pose.csv', delimiter=',', names=True)
            p = p[p['z'] > 0.5]
            xy = np.c_[p['x'], p['y']]
        if not len(xy):
            return None
        r = np.hypot(*(xy - xy[0]).T)
        return [round(float(xy[-1, 0]), 2), round(float(xy[-1, 1]), 2), round(float(r.max()), 2)]
    except Exception:  # 损坏的日志（起飞即 Q0）
        return None


def flights():
    out = {}
    for f in sorted(TAB.glob('*/exclude/runs.csv')):
        exp = f.parent.parent.name
        rows = []
        for r in csv.DictReader(open(f)):
            d = DEP / exp / r['episode']
            meta = yaml.safe_load(open(d / 'meta.yaml')) if (d / 'meta.yaml').exists() else {}
            e = endpoint(d) if r['scored'] == '1' else None
            rows.append([r['episode'], r['role'], int(r['scored']), int(r['reached'] or 0), int(r['n_goals'] or 0),
                         int(r['collision'] or 0), r['min_clear_m'], r['flight_wall_s'],
                         str(meta.get('started', ''))[5:16].replace('T', ' '), *(e or [None] * 3)])
        out[exp] = rows
    return dict(head=['episode', 'role', 'scored', 'reached', 'n_goals', 'collision', 'min_clear_m', 'wall_s',
                      'started', 'end_x', 'end_y', 'max_r'], exps=out)


def fmt(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return v
    if x != x:
        return ''
    return v if '.' not in str(v) and 'e' not in str(v).lower() else f'{x:.4g}'


def tab(path, cols=None):
    R = list(csv.DictReader(open(TAB / path)))
    cols = cols or list(R[0].keys())
    return dict(src=f'results/tables/{path}', head=cols, rows=[[fmt(r.get(c, '')) for c in cols] for r in R])


def eqimg():
    cols = ['val_clean.yaw_rate_MAE', 'val_clean.yaw_rate_r', 'val_clean.yaw_amp_ratio', 'val_clean.vx_MAE']
    rows = []
    for s in (0, 1):
        m = json.load(open(f'runs/ds1_seq_il_full_eqimg/action_T1_s{s}/metrics.json'))
        flat = {f'{k}.{kk}': vv for k, v in m.items() if isinstance(v, dict) for kk, vv in v.items()}
        rows.append([f'action_T1_s{s}（15 000 步）'] + [fmt(flat.get(c, '')) for c in cols])
    return dict(src='runs/ds1_seq_il_full_eqimg/action_T1_s*/metrics.json', head=['run'] + cols, rows=rows)


ACC = ['episode', 'frames', 'kept', 'reached', 'flown_min_clear_m', 'max_tilt_run', 'q0_glitch_frames', 'pass', 'fail']
LC = ['per_variant', 'seed', 'n_train_eps', 'n_train_frames', 'train_sec', 'val_clean.ADE', 'val_clean.FDE',
      'val_clean.turn_ADE', 'val_clean.heading_r', 'val_clean.n_detour', 'val_clean.detour_ADE', 'val_all.ADE']
SEQ = ['run', 'T', 'seed', 'n_params', 'train_sec', 'val_clean.vx_MAE', 'val_clean.yaw_rate_MAE', 'val_clean.yaw_rate_r',
       'val_clean.yaw_amp_ratio', 'val_clean.turn_yaw_MAE']


def appx():
    A = {}
    for k in ('ds1_batch1', 'ds1_batch2', 'ds1_batch2b', 'ds1_c3'):
        A[k + '_acc'] = tab(f'{k}/acceptance.csv', ACC)
    for k in ('ds1_lc1', 'ds1_lc_full', 'ds1_lc_full_9k'):
        A[k] = tab(f'{k}/runs.csv', LC)
    for k in ('ds1_seq_il', 'ds1_seq_il_full'):
        A[k + '_action'] = tab(f'{k}/runs_action.csv', SEQ)
        A[k + '_traj'] = tab(f'{k}/runs_traj.csv')
    A['eqimg'] = eqimg()
    for k in ('ds1_batch1_c3', 'ds1_all_c3', 'ds1_batch1_l3', 'ds1_batch2_l3'):
        A[k] = tab(f'{k}/summary.csv')
    for k, p in [('split_detour', 'g1_split_detour/split_detour.csv'), ('r2_offline', 'r2_arms_offline/offline.csv'),
                 ('cp_offline', 'cp_offline/offline.csv'), ('r3_offline', 'r3_offline_perturb/test_static.csv'),
                 ('eb_cov', 'eb_holdout/coverage.csv'), ('eb2_cov', 'eb2_holdout/coverage.csv'),
                 ('ea_dyn_ep', 'ea_dyn_metrics/episodes.csv'), ('ea_dyn_sum', 'ea_dyn_metrics/summary.csv'), ('ea_legs', 'ea_route_coverage/legs.csv')]:
        if (TAB / p).exists():
            A[k] = tab(p)
    for k in ('cp2_offline', 'cp3_offline', 'cp5_offline'):
        A[k] = tab(f'{k}/offline.csv')
    A.update(r5())
    return A


def r5():
    """R5 (E22, E23), added 2026-12-22: key-segment probe scores per run directory, whole-task runs, offline side check."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from r5_probe_score import score
    rows = []
    for d in sorted(DEP.glob('r5*')):
        if d.name.startswith('r5full_') or 'smoke' in d.name:
            continue
        for task, v in score(d.name).items():
            rows.append([d.name, task, str(sum(v)), str(len(v))])
    A = dict(r5_probe=dict(src='python kd_uav/eval/r5_probe_score.py <exp>（results/deployment/r5*/probe_*）',
                           head=['exp', 'probe', 'passed', 'runs'], rows=rows))
    if (TAB / 'r5full/all_runs.csv').exists():
        A['r5full_runs'] = tab('r5full/all_runs.csv')
    p = TAB / 'r5_depth_side/side_check.json'
    if p.exists():
        m = json.load(open(p))['models']
        cols = ['sign_agree_big', 'n_big', 'agree_when_true_right_big', 'n_true_right_big', 'agree_when_true_left_big',
                'pred_left_frac', 'bias', 'r', 'cell_mae']
        A['r5_depth_side'] = dict(src=str(p), head=['model'] + cols,
                                  rows=[[k] + [fmt(str(v[c])) for c in cols] for k, v in m.items()])
    return A


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='report_site')
    out = Path('results/figures') / ap.parse_args().exp / 'data'
    out.mkdir(parents=True, exist_ok=True)
    F = flights()
    json.dump(F, open(out / 'flights.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('flights.json', len(F['exps']), 'exps', sum(map(len, F['exps'].values())), 'rows',
          (out / 'flights.json').stat().st_size, 'bytes')
    A = appx()
    json.dump(A, open(out / 'appx.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    print('appx.json', {k: len(v['rows']) for k, v in A.items()}, (out / 'appx.json').stat().st_size, 'bytes')


if __name__ == '__main__':
    main()

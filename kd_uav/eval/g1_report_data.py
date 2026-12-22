#!/usr/bin/env python3
"""g1_report_data.py — 为 G1 诊断报告页（41_diagnostics §6）汇总数据。
输出 results/figures/<exp>/report_data.json 与走廊俯视底图 corridor_occ.png。
数据来源：results/tables/g1_*/exclude/runs.csv（闭环）、results/tables/g1_split_detour/split_detour.csv（开环）、
results/deployment/g1_*/…/S_state/pose.csv（轨迹）、corridor_static.world（墙体真值）。
用法（conda dbc241）：python kd_uav/eval/g1_report_data.py --exp g1_diagnosis
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import RES, TruthMap  # noqa: E402

COR = Path('/home/l/catkin_ws/src/uav_simulator/worlds/corridor/corridor_static.world')
GOALS = [(12.7, -0.6), (25.2, -0.9), (2.2, 0.5), (18.9, -0.8), (38.1, -1.0), (28.6, 0.3)]
POL = dict(teacher='g1_teacher', straight='g1_straight', s0='g1_v99s0', s1='g1_v99s1')


def runs(exp):
    rs = csv.DictReader(open(f'results/tables/{exp}/exclude/runs.csv'))
    return [r for r in rs if r['role'] == 'eval' and r['scored'] == '1']


def track(ep, step=8):
    P = np.loadtxt(ep / 'S_state/pose.csv', delimiter=',', skiprows=1, usecols=(2, 3, 4))
    P = P[(P[:, 2] > 0.3) & np.isfinite(P).all(1)]
    return np.round(P[::step, :2], 2).tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='g1_diagnosis')
    a = ap.parse_args()
    out = Path('results/figures') / a.exp
    out.mkdir(parents=True, exist_ok=True)

    episodes = {k: [dict(variant=r['task'].replace('g1_corridor_', ''), reached=int(r['reached']),
                         collision=int(r['collision']), path_m=float(r['path_m'])) for r in runs(e)]
                for k, e in POL.items()}
    split = list(csv.DictReader(open('results/tables/g1_split_detour/split_detour.csv')))

    tm = TruthMap(COR, pad=1.0)
    img = np.where(tm.occ, 60, 255).astype(np.uint8)[::-1]   # 行 = y 从大到小
    cv2.imwrite(str(out / 'corridor_occ.png'), img)
    tracks = {}
    for k, e in POL.items():
        d = Path('results/deployment') / e
        tracks[k] = [dict(ep=p.name, xy=track(p)) for p in sorted(d.glob('g1_corridor_static__r0[1-3]'))]
    data = dict(episodes=episodes, split=split, goals=GOALS,
                occ=dict(x0=tm.x0, y0=tm.y0, w=tm.W * RES, h=tm.H * RES, png='corridor_occ.png'),
                tracks=tracks)
    json.dump(data, open(out / 'report_data.json', 'w'))
    print('→', out / 'report_data.json', {k: len(v) for k, v in tracks.items()}, 'map', tm.W, tm.H)


if __name__ == '__main__':
    main()

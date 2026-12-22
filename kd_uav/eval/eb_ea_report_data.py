#!/usr/bin/env python3
"""eb_ea_report_data.py — E-b′ / E-a′ 报告页数据（41_diagnostics §6.4，2026-12-07）
汇总：E-a′ 判定（两种计分规则）、按种子与按腿的成败、俯视轨迹、行人路径与人距指标、E-b′ 开环 latR、航迹覆盖率。
用法（conda dbc241）：python kd_uav/eval/eb_ea_report_data.py --exp eb_ea_report
输出：results/figures/<exp>/{report_data.json, fp2_occ.png}
"""
import argparse
import csv
import glob
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t21_cleaning import goal_outcomes  # noqa: E402
from t24_truth_route import MAPS, RES, TruthMap  # noqa: E402

GROUPS = dict(teacher='teacher', straight='straight', s0='v99s0', s1='v99s1', s2='v99s2', s3='v99s3', s4='v99s4')


def episodes(prefix, key):
    out = []
    for E in sorted(glob.glob(f'results/deployment/{prefix}{GROUPS[key]}/*__r??')):
        o = goal_outcomes(Path(E) / '_logs/fly.log')
        p = pd.read_csv(Path(E) / 'S_state/pose.csv')
        glitch = bool(((p.x == 0) & (p.y == 0) & (p.z == 0) & (p.index > p.z.gt(0.5).idxmax())).any())
        p = p[p.z > 0.5]
        out.append(dict(ep=Path(E).name, legs=[int(o[k] == 'reached') for k in sorted(o)], glitch=glitch,
                        track=np.round(p[['x', 'y']].values[::8], 2).tolist()))
    return out


def verdict(rule, tag=''):
    t = open(f'results/tables/ea_verdict/verdict_{rule}{tag}.txt').read()
    num = lambda pat: float(re.search(pat, t).group(1))
    return dict(rule=rule, teacher=num(r'teacher\s+leg_SR=([0-9.]+)'), null=num(r'null\s+leg_SR=([0-9.]+)'),
                student=num(r'student\s+leg_SR=([0-9.]+)'), diff=num(r'student−null = ([+-][0-9.]+)'),
                lo=num(r'95% CI ([+-][0-9]+\.[0-9]+)'), hi=num(r'\.\.([+-][0-9]+\.[0-9]+)'), p=num(r'one-sided p=([0-9.]+)'),
                verdict=re.search(r'VERDICT: (\w+)', t).group(1),
                students=re.search(r'--student ([^\n]*)', t).group(1) if '--student' in t else '')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='eb_ea_report')
    args = ap.parse_args()
    out = Path('results/figures') / args.exp
    out.mkdir(parents=True, exist_ok=True)

    tm = TruthMap(WORLD_ROOT / MAPS['floorplan2_static'][0])
    cv2.imwrite(str(out / 'fp2_occ.png'), np.where(tm.occ, 60, 255).astype(np.uint8)[::-1])
    task = yaml.safe_load(open('configs/eval/ea_seen_site_tasks.yaml'))
    dyn = yaml.safe_load(open('configs/eval/ea_dyn_paths.yaml'))

    old = []
    src = open(WORLD_ROOT / MAPS['floorplan2_dyn12'][0]).read()
    for block in re.findall(r'<path>(.*?)</path>', src, re.S):
        wps = [tuple(map(float, w.split()[:2])) for w in re.findall(r'<waypoint>([^<]+)</waypoint>', block)]
        old.append(wps)

    data = dict(
        generated='2026-12-08',
        occ=dict(x0=tm.x0, y0=tm.y0, w=tm.W * RES, h=tm.H * RES, png='fp2_occ.png'),
        tasks=task['legs'], spawn=task['spawn'],
        static={k: episodes('ea_', k) for k in GROUPS},
        dynamic={k: episodes('ea_dyn_', k) for k in GROUPS},
        persons_new=[p['path'] for p in dyn['paths'] if p['path']], persons_old=old,
        verdict=[verdict(r, '_5seed') for r in ('exclude', 'contact_fail')],  # 12-08 起主判定 = 5 种子
        verdict3=[verdict(r) for r in ('exclude', 'contact_fail')],
        dyn_metrics=list(csv.DictReader(open('results/tables/ea_dyn_metrics/summary.csv'))),
        dyn_eps=list(csv.DictReader(open('results/tables/ea_dyn_metrics/episodes.csv'))),
        eb=list(csv.DictReader(open('results/tables/eb_holdout_detour/split_detour.csv'))),
        eb2=list(csv.DictReader(open('results/tables/eb2_holdout_detour/split_detour.csv'))),
        coverage=list(csv.DictReader(open('results/tables/eb_holdout/coverage.csv'))),
    )
    json.dump(data, open(out / 'report_data.json', 'w'))
    print('→', out / 'report_data.json', {k: len(v) for k, v in data['static'].items()})


if __name__ == '__main__':
    main()

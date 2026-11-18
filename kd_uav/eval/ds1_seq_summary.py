#!/usr/bin/env python3
"""
ds1_seq_summary.py — 汇总 train_ds1_seq.py 的各 run（target × T × seed），均值 ± 标准差（CLAUDE.md 规则 12）

用法（conda dbc241）：
  python kd_uav/eval/ds1_seq_summary.py --exp ds1_seq_il
输出：results/tables/<exp>/{runs.csv, summary.csv}
"""
import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

KEYS = dict(action=['vx_MAE', 'vy_MAE', 'yaw_rate_MAE', 'vx_r', 'vy_r', 'yaw_rate_r', 'yaw_amp_ratio',
                    'turn_yaw_MAE', 'turn_yaw_amp_ratio'],
            traj=['ADE', 'FDE', 'turn_ADE', 'heading_r'])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_seq_il')
    ap.add_argument('--runs-root', default='runs')
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)

    runs, groups = [], defaultdict(list)
    for p in sorted((Path(args.runs_root) / args.exp).glob('*_T*_s*/metrics.json')):
        m = json.load(open(p))
        r = dict(run=p.parent.name, target=m['target'], T=m['T'], seed=m['seed'], n_params=m['n_params'],
                 train_sec=m['train_sec'])
        for s in ('val_clean', 'val_all'):
            r.update({f'{s}.{k}': round(m[s][k], 4) for k in KEYS[m['target']]})
            if f'{s}_mean_baseline' in m:
                r.update({f'{s}.baseline_{k}': round(m[f'{s}_mean_baseline'][k], 4)
                          for k in ('vx_MAE', 'vy_MAE', 'yaw_rate_MAE')})
        runs.append(r)
        groups[(m['target'], m['T'])].append(r)
    for tg in KEYS:
        rs = [r for r in runs if r['target'] == tg]
        if rs:
            with open(tdir / f'runs_{tg}.csv', 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rs[0]))
                w.writeheader(); w.writerows(rs)

    rows = []
    for (tg, T), rs in sorted(groups.items()):
        row = dict(target=tg, T=T, n_seeds=len(rs))
        for k in KEYS[tg]:
            v = np.array([r[f'val_clean.{k}'] for r in rs])
            row[k] = f'{v.mean():.3f} ± {v.std(ddof=1) if len(v) > 1 else float("nan"):.3f}'
        rows.append(row)
        print(row)
    for tg in KEYS:
        rs = [r for r in rows if r['target'] == tg]
        if rs:
            with open(tdir / f'summary_{tg}.csv', 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(rs[0]))
                w.writeheader(); w.writerows(rs)
    b = [r for r in runs if r['target'] == 'action']
    if b:
        print('mean baseline (val-clean):', {k: b[0][f'val_clean.baseline_{k}'] for k in ('vx_MAE', 'vy_MAE', 'yaw_rate_MAE')})
    print(f'→ {tdir}')


if __name__ == '__main__':
    main()

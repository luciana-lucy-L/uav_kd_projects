#!/usr/bin/env python3
"""r5_probe_score.py — R5-T0 关键段探针计分（2026-12-20）。只计每个探针的关键段（probe2 spec：ea_l34 与 c1_l12 计第 2 段，ea2_leg1 计第 1 段）。
计分飞行 = run_eval_batch.sh 留下的非 .glitch 目录（Q0 已移走重飞）。
用法：python kd_uav/eval/r5_probe_score.py <exp> [<exp> ...]
"""
import re
import sys
from pathlib import Path

KEY = dict(probe_ea_l34=2, probe_ea2_leg1=1, probe_c1_l12=2)


def leg_reached(log, k):
    cur, ok = None, {}
    for l in open(log, errors='ignore'):
        m = re.search(r'goal (\d+)/\d+', l)
        if m:
            cur = int(m.group(1))
        elif 'reached in' in l and cur is not None:
            ok[cur] = 1
    return ok.get(k, 0)


def score(exp):
    out = {}
    for d in sorted(Path('results/deployment', exp).glob('probe_*__r??')):
        task = d.name.split('__')[0]
        if task not in KEY or not (d / '_logs/fly.log').exists():
            continue
        out.setdefault(task, []).append(leg_reached(d / '_logs/fly.log', KEY[task]))
    return out


if __name__ == '__main__':
    for e in sys.argv[1:]:
        s = score(e)
        print(e, {k: f'{sum(v)}/{len(v)}' for k, v in s.items()}, 'total', f'{sum(map(sum, s.values()))}/{sum(map(len, s.values()))}')

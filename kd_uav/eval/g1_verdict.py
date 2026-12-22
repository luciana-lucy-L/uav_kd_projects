#!/usr/bin/env python3
"""g1_verdict.py — G1 判定（30_plan §G1，2026-12-03 冻结判据，阈值不得改）
读 closed_loop_metrics.py 各策略的 runs.csv（只取 scored=1 的 episode），两变体合并腿 SR：
  (a) null ≤ teacher − 0.30   (b) student − null ≥ 0.20 且单侧 bootstrap p < 0.05   (c) student ≥ 0.5 × teacher
bootstrap：按变体分层、以 episode 为单位重采样（同一 episode 内的腿不独立），B=20000。
用法：python kd_uav/eval/g1_verdict.py --rule exclude --teacher g1_teacher --null g1_straight --student g1_v99s0 g1_v99s1
"""
import argparse
import csv

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('--rule', required=True)
ap.add_argument('--teacher', required=True)
ap.add_argument('--null', required=True)
ap.add_argument('--student', nargs='+', required=True)
ap.add_argument('--B', type=int, default=20000)
a = ap.parse_args()


def load(exps):
    rows = []
    for e in exps:
        rows += [r for r in csv.DictReader(open(f'results/tables/{e}/{a.rule}/runs.csv')) if r['scored'] == '1' and r['role'] == 'eval']
    by = {}
    for r in rows:
        by.setdefault(r['task'], []).append((int(r['reached']), int(r['n_goals'])))
    return by


def sr(by):
    k = sum(x for v in by.values() for x, _ in v); n = sum(y for v in by.values() for _, y in v)
    return k / n


def boot(by, rng):
    out = {}
    for t, v in by.items():
        idx = rng.integers(0, len(v), len(v)); out[t] = [v[i] for i in idx]
    return out


T, N, S = load([a.teacher]), load([a.null]), load(a.student)
rng = np.random.default_rng(0)
d = np.array([sr(boot(S, rng)) - sr(boot(N, rng)) for _ in range(a.B)])
t, n, s = sr(T), sr(N), sr(S)
p = float(np.mean(d <= 0))
lo, hi = np.percentile(d, [2.5, 97.5])
A = n <= t - 0.30
Bp = (s - n >= 0.20) and p < 0.05
C = s >= 0.5 * t
print(f'rule={a.rule}')
for name, by in (('teacher', T), ('null', N), ('student', S)):
    print(f'  {name:8s} leg_SR={sr(by):.3f}  ' + '  '.join(f'{k}: n_ep={len(v)} SR={sum(x for x,_ in v)}/{sum(y for _,y in v)}' for k, v in sorted(by.items())))
print(f'  (a) null {n:.3f} ≤ teacher−0.30 = {t-0.30:.3f}: {A}')
print(f'  (b) student−null = {s-n:+.3f} (95% CI {lo:+.3f}..{hi:+.3f}, one-sided p={p:.4f}) ≥0.20 & p<0.05: {Bp}')
print(f'  (c) student {s:.3f} ≥ 0.5×teacher = {0.5*t:.3f}: {C}')
print('  VERDICT:', 'VOID' if not A else ('PASS' if (Bp and C) else 'FAIL'))

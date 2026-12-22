# R3-D16（2026-12-19）：第二个任务（ea2，floorplan2_static seed=1）上的复现判定。判据在看结果前登记于 30_plan 鲁棒性块。
# 运行：python kd_uav/eval/ea2_verdict.py
import csv, os, random
import numpy as np
SEEDS, B = (0, 1, 2, 3), 10000

def load(e):
    f = f'results/tables/{e}/exclude/runs.csv'
    if not os.path.exists(f): return None
    r = [x for x in csv.DictReader(open(f)) if x['role'] == 'eval' and x['scored'] == '1']
    return [(int(x['reached']), int(x['n_goals'])) for x in r]

def ref_sr(e, role):
    f = f'results/tables/{e}/exclude/runs.csv'
    r = [x for x in csv.DictReader(open(f)) if x['role'] == role and x['scored'] == '1']
    return sum(int(x['reached']) for x in r) / max(1, sum(int(x['n_goals']) for x in r)), len(r)

sr = lambda ss: sum(r for s in ss for r, n in s) / max(1, sum(n for s in ss for r, n in s))
boot = lambda D: [sr([[random.choice(s) for _ in s] for s in [random.choice(D) for _ in D]]) for _ in range(B)]
ci = lambda v: (sorted(v)[int(.025 * B)], sorted(v)[int(.975 * B)])

random.seed(0)
t_sr, t_n = ref_sr('ea2_teacher', 'ref')
print(f'teacher leg SR {t_sr:.3f} (n={t_n})  validity: teacher ≥ 0.40 → {t_sr >= 0.40}')
D, BS = {}, {}
for a in ('ctrl', 'traj'):
    Dc = [load(f'ea2_{a}_s{s}') for s in SEEDS]; Dp = [load(f'ea2_{a}_blur3_s{s}') for s in SEEDS]
    if None in Dc or None in Dp: print(a, 'missing'); continue
    bc, bp = boot(Dc), boot(Dp)
    BS[a] = [p - q for p, q in zip(bp, bc)]
    D[a] = (sr(Dc), sr(Dp))
    lo, hi = ci(BS[a])
    print(f'{a:5s} clean {sr(Dc):.3f} {[round(sr([x]), 2) for x in Dc]}  blur {sr(Dp):.3f} {[round(sr([x]), 2) for x in Dp]}  '
          f'Δ {sr(Dp) - sr(Dc):+.3f} [{lo:+.3f},{hi:+.3f}]  validity clean ≥ 0.20 → {sr(Dc) >= 0.20}')
if len(BS) == 2:
    did = [t - c for t, c in zip(BS['traj'], BS['ctrl'])]
    lo, hi = ci(did); d = (D['traj'][1] - D['traj'][0]) - (D['ctrl'][1] - D['ctrl'][0])
    print(f'DiD traj − ctrl {d:+.3f} [{lo:+.3f},{hi:+.3f}]')
    valid = t_sr >= 0.40 and D['ctrl'][0] >= 0.20 and D['traj'][0] >= 0.20
    c_lo, c_hi = ci(BS['ctrl'])
    if not valid: v = 'INCONCLUSIVE (validity failed) → C'
    elif c_hi < 0 and lo > 0: v = 'REPLICATED'
    elif c_hi >= 0: v = 'NOT REPLICATED (CtrlKD blur Δ CI includes 0) → restrict claim to E-a′'
    else: v = 'PARTIAL (CtrlKD degrades but DiD CI includes 0)'
    print('VERDICT:', v)

# R4-C（2026-12-19）：走廊 C1 / C2 / C3 汇总与事先登记判据（30_plan R4-C 节）。看结果前写好。
# 运行：python kd_uav/eval/corridor_summary.py
import csv, os, random
B = 10000
random.seed(0)

def load(e, role='eval'):
    f = f'results/tables/{e}/exclude/runs.csv'
    if not os.path.exists(f): return None
    r = [x for x in csv.DictReader(open(f)) if x['role'] == role and x['scored'] == '1']
    return [(int(x['reached']), int(x['n_goals'])) for x in r] or None

sr = lambda ss: sum(r for s in ss for r, n in s) / max(1, sum(n for s in ss for r, n in s))
boot = lambda D: [sr([[random.choice(s) for _ in s] for s in [random.choice(D) for _ in D]]) for _ in range(B)]

def ci_diff(Da, Db):
    d = sorted(a - b for a, b in zip(boot(Da), boot(Db)))
    return d[int(.025 * B)], d[int(.975 * B)]

def line(name, D):
    if D is None or None in D: return f'{name:22s} missing'
    return f'{name:22s} {sr(D):.3f} {[round(sr([x]), 2) for x in D]}'

refs = {'C1': (load('g1_teacher'), load('g1_straight')), 'C2': (load('c2_teacher'), load('c2_straight'))}
# g1_teacher / g1_straight 含 static + dyn9：C1 只用静态行
def static_only(e):
    f = f'results/tables/{e}/exclude/runs.csv'
    if not os.path.exists(f): return None
    r = [x for x in csv.DictReader(open(f)) if x['role'] == 'eval' and x['scored'] == '1' and 'static' in x['task']]
    return [(int(x['reached']), int(x['n_goals'])) for x in r]
refs['C1'] = (static_only('g1_teacher'), static_only('g1_straight'))

for task, pre in (('C1', 'c1'), ('C2', 'c2')):
    T, N = refs[task]
    t, n = (sr([T]) if T else float('nan')), (sr([N]) if N else float('nan'))
    print(f'== {task}  teacher {t:.3f}  straight {n:.3f}' + ('  (task valid: teacher ≥ 0.6 → %s)' % (t >= 0.6) if task == 'C2' else ''))
    for a in ('traj', 'ctrl', 'jointT'):
        D = [load(f'{pre}_{a}_s{s}') for s in (0, 1)]
        out = line(f'zero-shot {a}', D)
        if None not in D:
            v = sr(D)
            out += '  → ' + ('零样本可用 (≥ 0.46)' if v >= 0.46 else '零样本失败 (≤ 直飞+0.10)' if v <= n + 0.10 else '中间')
        print(out)
    for a in ('traj', 'ctrl'):
        D3 = [load(f'c3_{pre}_{a}_s{s}') for s in (0, 1)]
        D0 = [load(f'{pre}_{a}_s{s}') for s in (0, 1)]
        out = line(f'corridor-trained {a}', D3)
        if None not in D3 and None not in D0:
            lo, hi = ci_diff(D3, D0)
            out += f'  Δ vs zero-shot {sr(D3) - sr(D0):+.3f} [{lo:+.3f},{hi:+.3f}] → ' + ('场内数据有效' if lo > 0 else '不显著')
        print(out)

print('== E-a′ forgetting check (corridor-trained vs original)')
for a, base in (('traj', 'cp_ea_traj_armscript_s{}'), ('ctrl', 'r2_ea_ctrl_s{}')):
    D3 = [load(f'c3_ea_{a}_s{s}') for s in (0, 1)]; D0 = [load(base.format(s)) for s in (0, 1)]
    out = line(f'{a} c3 on E-a′', D3)
    if None not in D3 and None not in D0:
        lo, hi = ci_diff(D3, D0); d = sr(D3) - sr(D0)
        out += f'  Δ {d:+.3f} [{lo:+.3f},{hi:+.3f}] → ' + ('遗忘' if d < -0.10 and hi < 0 else '无显著遗忘')
    print(out)

# R3 闭环鲁棒性：各臂「扰动 − 干净」（同种子 s0,s1），种子—episode 分层 bootstrap（2026-12-18，R3-D3）。
# 运行：python3 kd_uav/eval/r3_bootstrap.py [noise2 blur3]
import csv, os, random, sys
CLEAN = dict(bc='r2_ea_bc_s{}', ctrl='r2_ea_ctrl_s{}', traj='ea_v99s{}', jointT='r2_ea_jointT_s{}',
             traj_mnv3s='cp_ea_traj_mnv3s_s{}', ctrl_mnv3s='cp_ea_ctrl_mnv3s_s{}',  # R3-D6 交叉点
             trajv='r2_ea_trajv_s{}')  # R3-D10 输出形式判别
def load(e):
    f = f'results/tables/{e}/exclude/runs.csv'
    if not os.path.exists(f): return None
    r = [x for x in csv.DictReader(open(f)) if x['role'] == 'eval' and x['scored'] == '1']
    return [(int(x['reached']), int(x['n_goals']), int(x['collision'])) for x in r]
sr = lambda ss: sum(r for s in ss for r, n, c in s) / max(1, sum(n for s in ss for r, n, c in s))
col = lambda ss: sum(c for s in ss for r, n, c in s) / max(1, sum(len(s) for s in ss))
B = 10000
def boot(D):
    return [sr([[random.choice(s) for _ in s] for s in [random.choice(D) for _ in D]]) for _ in range(B)]
random.seed(0)
SEEDS = (0, 1, 2, 3) if "--s4" in sys.argv else (0, 1, 2) if "--s3" in sys.argv else (0, 1)
sys.argv = [a for a in sys.argv if a not in ("--s3", "--s4")]
for t in (sys.argv[1:] or ["noise2", "blur3"]):
    print(f'== {t}')
    for a, c in CLEAN.items():
        Dc = [load(c.format(s)) for s in SEEDS]
        Dp = [load(f"r3_ea_{a}_{t}_s{s}") for s in SEEDS]
        if None in Dp or None in Dc: print(a, "missing"); continue
        d = sorted(p - q for p, q in zip(boot(Dp), boot(Dc)))
        print(f'{a:7s} clean {sr(Dc):.3f} {[round(sr([x]),2) for x in Dc]}  {t} {sr(Dp):.3f} {[round(sr([x]),2) for x in Dp]}  '
              f'Δ {sr(Dp)-sr(Dc):+.3f} 95%CI [{d[int(.025*B)]:+.3f},{d[int(.975*B)]:+.3f}]  collision {col(Dc):.2f}→{col(Dp):.2f}  n_ep {sum(map(len,Dp))}')

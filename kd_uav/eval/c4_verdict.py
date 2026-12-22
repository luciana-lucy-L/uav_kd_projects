# R4-C4（2026-12-20 00:40 写好，看 C3 结果之前）：走廊上的鲁棒性复现判定，判据与 R3-D16 相同（30_plan R4-C 节）。
# 干净 = C3 的 3 次（c3_{task}_{a}_s{s}）+ C4 补飞 2 次（c4_{task}_{a}_clean_s{s}）合并；模糊 = c4_{task}_{a}_blur3_s{s} 5 次。
# 运行：python kd_uav/eval/c4_verdict.py c1   （或 c2）
import csv, os, random, sys
T = sys.argv[1]; SEEDS, B = (0, 1), 10000
REF = {'c1': ('g1_teacher', 'eval'), 'c2': ('c2_teacher', 'ref')}[T]   # g1_teacher 的教师飞行记为 eval，且含 dyn9：C1 只取静态行

def load(*es):
    out = []
    for e in es:
        f = f'results/tables/{e}/exclude/runs.csv'
        if not os.path.exists(f): continue
        out += [(int(x['reached']), int(x['n_goals'])) for x in csv.DictReader(open(f)) if x['role'] == 'eval' and x['scored'] == '1']
    return out or None

def ref_sr(e, role):
    f = f'results/tables/{e}/exclude/runs.csv'
    r = [x for x in csv.DictReader(open(f)) if x['role'] == role and x['scored'] == '1' and (T != 'c1' or 'static' in x['task'])]
    return sum(int(x['reached']) for x in r) / max(1, sum(int(x['n_goals']) for x in r)), len(r)

sr = lambda ss: sum(r for s in ss for r, n in s) / max(1, sum(n for s in ss for r, n in s))
boot = lambda D: [sr([[random.choice(s) for _ in s] for s in [random.choice(D) for _ in D]]) for _ in range(B)]
ci = lambda v: (sorted(v)[int(.025 * B)], sorted(v)[int(.975 * B)])
random.seed(0)
t_sr, t_n = ref_sr(*REF)
print(f'[{T}] teacher leg SR {t_sr:.3f} (n={t_n})  validity ≥ 0.40 → {t_sr >= 0.40}')
D, BS = {}, {}
for a in ('ctrl', 'traj'):
    Dc = [load(f'c3_{T}_{a}_s{s}', f'c4_{T}_{a}_clean_s{s}') for s in SEEDS]; Dp = [load(f'c4_{T}_{a}_blur3_s{s}') for s in SEEDS]
    if None in Dc or None in Dp: print(a, 'missing'); continue
    bc, bp = boot(Dc), boot(Dp); BS[a] = [p - q for p, q in zip(bp, bc)]; D[a] = (sr(Dc), sr(Dp))
    lo, hi = ci(BS[a])
    print(f'{a:5s} clean {sr(Dc):.3f} {[round(sr([x]), 2) for x in Dc]} n={[len(x) for x in Dc]}  blur {sr(Dp):.3f} {[round(sr([x]), 2) for x in Dp]}  '
          f'Δ {sr(Dp) - sr(Dc):+.3f} [{lo:+.3f},{hi:+.3f}]  validity clean ≥ 0.20 → {sr(Dc) >= 0.20}')
if len(BS) == 2:
    did = [t - c for t, c in zip(BS['traj'], BS['ctrl'])]; lo, hi = ci(did)
    print(f'DiD traj − ctrl {(D["traj"][1] - D["traj"][0]) - (D["ctrl"][1] - D["ctrl"][0]):+.3f} [{lo:+.3f},{hi:+.3f}]')
    c_lo, c_hi = ci(BS['ctrl'])
    if not (t_sr >= 0.40 and D['ctrl'][0] >= 0.20 and D['traj'][0] >= 0.20): v = 'INCONCLUSIVE (validity failed)'
    elif c_hi < 0 and lo > 0: v = 'REPLICATED on corridor'
    elif c_hi >= 0: v = 'NOT REPLICATED (CtrlKD blur Δ CI includes 0)'
    else: v = 'PARTIAL (CtrlKD degrades but DiD CI includes 0)'
    print('VERDICT:', v)

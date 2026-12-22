# 压缩探针交互效应：种子—episode 分层 bootstrap（2026-12-18，R2-D27）。运行：python3 kd_uav/eval/g3_bootstrap.py
import csv, random
G = {'ctrl_full': [f'r2_ea_ctrl_s{i}' for i in range(3)], 'traj_full': [f'ea_v99s{i}' for i in range(5)], 'traj_fullnew': [f'cp_ea_traj_armscript_s{i}' for i in range(2)],
     'ctrl_shuf': [f'cp_ea_ctrl_shuf05_s{i}' for i in range(4)], 'traj_shuf': [f'cp_ea_traj_shuf05_s{i}' for i in range(4)],
     'ctrl_scr100': [f'cp_ea_ctrl_w100_scratch_s{i}' for i in range(2)], 'traj_scr100': [f'cp_ea_traj_w100_scratch_s{i}' for i in range(2)],
     'ctrl_mnv3s': [f'cp_ea_ctrl_mnv3s_s{i}' for i in range(4)], 'traj_mnv3s': [f'cp_ea_traj_mnv3s_s{i}' for i in range(4)]}  # 第二个压缩点（R2-D31）
import os
G = {k: v for k, v in G.items() if all(os.path.exists(f'results/tables/{e}/exclude/runs.csv') for e in v)}
def load(e):
    r = [x for x in csv.DictReader(open(f'results/tables/{e}/exclude/runs.csv')) if x['role'] == 'eval' and x['scored'] == '1']
    return [(int(x['reached']), int(x['n_goals'])) for x in r]
D = {k: [load(e) for e in v] for k, v in G.items()}
sr = lambda ss: sum(r for s in ss for r, n in s) / sum(n for s in ss for r, n in s)
for k, v in D.items(): print(f'{k:12s} seeds', [round(sr([s]), 2) for s in v], 'pooled %.3f' % sr(v))
random.seed(0); B = 10000
bs = {k: [sr([[random.choice(s) for _ in s] for s in [random.choice(D[k]) for _ in D[k]]]) for _ in range(B)] for k in D}
def rep(name, d):
    d = sorted(d); print(f'{name}: 95%CI [{d[int(.025*B)]:+.3f},{d[int(.975*B)]:+.3f}]  P(<=0)={sum(x <= 0 for x in d)/B:.3f}')
for c in [c for c in ['shuf', 'scr100', 'mnv3s'] if 'ctrl_'+c in D]:
    print(f'-- {c}: ctrl−traj {sr(D["ctrl_"+c])-sr(D["traj_"+c]):+.3f}; 交互 (ctrl_full−ctrl_{c})−(traj_full−traj_{c}) = '
          f'{(sr(D["ctrl_full"])-sr(D["ctrl_"+c]))-(sr(D["traj_full"])-sr(D["traj_"+c])):+.3f}')
    rep('  ctrl−traj', [a - b for a, b in zip(bs['ctrl_'+c], bs['traj_'+c])])
    rep('  traj 跌幅 − ctrl 跌幅', [(tf - ts) - (cf - cs) for tf, ts, cf, cs in zip(bs['traj_full'], bs['traj_'+c], bs['ctrl_full'], bs['ctrl_'+c])])
# 对照（R2-D29）：用新脚本训的全尺寸 TrajKD 作参照
print('-- 参照换成新脚本全尺寸 TrajKD:', 'traj_fullnew %.3f' % sr(D['traj_fullnew']))
rep('  traj 跌幅(新参照) − ctrl 跌幅', [(tf - ts) - (cf - cs) for tf, ts, cf, cs in zip(bs['traj_fullnew'], bs['traj_shuf'], bs['ctrl_full'], bs['ctrl_shuf'])])
rep('  traj_fullnew − traj_full(v99)', [a - b for a, b in zip(bs['traj_fullnew'], bs['traj_full'])])
D['traj_pool'] = D['traj_full'] + D['traj_fullnew']
random.seed(1); bs['traj_pool'] = [sr([[random.choice(s) for _ in s] for s in [random.choice(D['traj_pool']) for _ in D['traj_pool']]]) for _ in range(B)]
print('-- 参照 = 7 种子合并:', 'traj_pool %.3f' % sr(D['traj_pool']), '交互点估计 %+.3f' % ((sr(D['traj_pool']) - sr(D['traj_shuf'])) - (sr(D['ctrl_full']) - sr(D['ctrl_shuf']))))
rep('  traj 跌幅(合并参照) − ctrl 跌幅', [(tf - ts) - (cf - cs) for tf, ts, cf, cs in zip(bs['traj_pool'], bs['traj_shuf'], bs['ctrl_full'], bs['ctrl_shuf'])])
if 'ctrl_mnv3s' in D:
    print('-- mnv3s，参照 = 7 种子合并:', '交互点估计 %+.3f' % ((sr(D['traj_pool']) - sr(D['traj_mnv3s'])) - (sr(D['ctrl_full']) - sr(D['ctrl_mnv3s']))))
    rep('  traj 跌幅(合并参照) − ctrl 跌幅 [mnv3s]', [(tf - ts) - (cf - cs) for tf, ts, cf, cs in zip(bs['traj_pool'], bs['traj_mnv3s'], bs['ctrl_full'], bs['ctrl_mnv3s'])])

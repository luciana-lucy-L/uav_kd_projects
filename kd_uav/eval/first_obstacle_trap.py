# R3-D15（2026-12-19）：统计计分飞行中「死在第一个障碍处」的比例（终点离 (-1.7, 1.8) <1 m 且最远离起点 <3.5 m，坐标相对起点）。
# 运行：python kd_uav/eval/first_obstacle_trap.py
import numpy as np, csv, os
P = np.array([-1.7, 1.8])
def frac(e):
    f = f'results/tables/{e}/exclude/runs.csv'
    if not os.path.exists(f): return None
    eps = [r['episode'] for r in csv.DictReader(open(f)) if r['role'] == 'eval' and r['scored'] == '1']
    n = k = 0
    for ep in eps:
        g = f'results/deployment/{e}/{ep}/student_log.npz'
        if not os.path.exists(g): continue
        xy = np.load(g, allow_pickle=True)['log'][:, 1:3]; xy = xy - xy[0]
        n += 1; k += np.hypot(*(xy[-1] - P)) < 1.0 and np.hypot(*xy.T).max() < 3.5
    return k, n
CL = dict(bc='r2_ea_bc_s{}', ctrl='r2_ea_ctrl_s{}', traj='ea_v99s{}', jointT='r2_ea_jointT_s{}')
for a, c in CL.items():
    row = []
    for t in ['clean', 'noise2', 'blur3', 'dark2']:
        K = N = 0
        for s in range(4):
            r = frac(c.format(s) if t == 'clean' else f'r3_ea_{a}_{t}_s{s}')
            if r: K += r[0]; N += r[1]
        row.append(f'{t} {K}/{N}')
    print(f'{a:7s}', '  '.join(row))
for e in ['r2_ea_trajv_s0', 'r2_ea_trajv_s1', 'r2_ea_trajv_rechk_s0', 'r2_ea_trajv_rechk_s1']: print(e, frac(e))

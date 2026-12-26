"""R6-D3 / R6-D5（2026-12-25）：逐腿成功率 + 恢复次数指标 + 边缘接触次数。
指标（每腿）：
  reached     到达（主规则，Q0 故障飞行不计，未开始的腿按失败计）
  n_rec       该腿时间段内触发的恢复次数（student_log.npz 的 rec 时间戳，仿真时间）
  auton       到达且该腿 0 次恢复（自主到达）
  coll        该腿离障最小值 < 0.25 m
每次恢复：eff = 恢复后 10 s 内离目标距离缩短 ≥ 0.5 m 或该腿到达。
每趟：contacts = 离障 < 0.25 m 的进入次数（两次之间离开 ≥ 1 s 才算新的一次；z > 0.3 m）。
用法：python kd_uav/eval/r6_metrics.py <set> ...   set ∈ {e23, e24arms, e24c2, r6a, r6b, r6s, r6s_teacher}
输出：results/tables/r6/<set>_legs.csv、<set>_rec.csv、<set>_runs.csv、<set>.json
"""
import glob, json, os, subprocess, sys
import numpy as np, pandas as pd, yaml
sys.path.insert(0, '/home/l/uav_kd_project')
from kd_uav.eval.r5_side_scan import parse
from kd_uav.eval.closed_loop_metrics import truth_map, CLEAR_COLLISION
D = 'results/deployment'; T = 'results/tables/r6'; PY = sys.executable
os.makedirs(T, exist_ok=True)

DROP_PROBES = ('probe_c2_leg2',)   # 教师 0/2（12-26 r6s_teacher，起点附近教师卡住）
ARMS = ['bc', 'ctrl', 'joint', 'traj']
SETS = {
    # set: (列表 [(组名, 实验前缀)], 种子)
    'e23': ([(f'{t}_{g}', f'r5full_{t}_{g}') for t in ('ea', 'ea2') for g in ('base_none', 'base_A', 'dep_none', 'dep_B')], range(5)),
    'e24arms': ([(f'{a}_{m}', f'r5arm_{a}_{m}') for a in ARMS for m in ('none', 'A')], range(4)),
    'e24c2': ([(g, f'r5c2_{g}') for g in ('base_none', 'base_A')], range(5)),
    'r6a': ([(f'{t}_{g}', f'r6a_{t}_{g}') for t in ('ea', 'c2') for g in ('back', 'full')], range(5)),
    'r6b': ([(f'{a}_{m}', f'r6b_{a}_{m}') for a in ARMS for m in ('none', 'A')], range(4)),
    # R6-D8 筛查：单腿探针，按探针（episode 名前缀）分组
    'r6s': ([('base', 'r6s_base'), ('m2', 'r6s_m2'), ('m1', 'r6s_m1')], range(5)),
    'r6s_teacher': ([('teacher', 'r6s_teacher')], [-1]),   # -1 = 无种子后缀
}


def metrics(exp):
    out = f'{T}/{exp}/exclude/runs.csv'
    eps = glob.glob(f'{D}/{exp}/*__r??*')
    if not eps:
        return None
    if not os.path.exists(out) or os.path.getmtime(out) < max(os.path.getmtime(p) for p in eps):
        subprocess.run([PY, 'kd_uav/eval/closed_loop_metrics.py', '--exp', f'r6/{exp}', '--episodes', *glob.glob(f'{D}/{exp}/*')],
                       check=True, stdout=subprocess.DEVNULL)
    return pd.read_csv(out)


def contacts(P, tm):
    P = P[P.z > 0.3]
    c = np.array([tm.clearance(x, y) for x, y in P[['x', 'y']].values])
    t = P.timestamp.values
    n, inside, last_out = 0, False, -1e9
    for ti, ci in zip(t, c):
        if ci < CLEAR_COLLISION:
            if not inside and ti - last_out >= 1.0:
                n += 1
            inside = True
        else:
            if inside:
                last_out = ti
            inside = False
    return n


def one(exp):
    runs = metrics(exp)
    if runs is None:
        return [], [], []
    legs_rows, rec_rows, run_rows = [], [], []
    runs = runs[~runs.episode.str.startswith(DROP_PROBES)]   # R6-D8：教师 0/2 的探针段剔除
    for _, r in runs[runs.scored == 1].iterrows():
        d = f'{D}/{exp}/{r.episode}'
        legs, P = parse(d)
        tm = truth_map(yaml.safe_load(open(d + '/meta.yaml'))['world_path'])
        f = d + '/student_log.npz'
        rec = np.load(f, allow_pickle=True)['rec'] if os.path.exists(f) else np.zeros((0, 6))
        tt, xy = P.timestamp.values, P[['x', 'y']].values
        for L in legs:
            seg = P[(P.timestamp >= L['t0']) & (P.timestamp <= L['t1']) & (P.z > 0.3)]
            clear = min((tm.clearance(x, y) for x, y in seg[['x', 'y']].values[::3]), default=np.nan)
            ev = rec[(rec[:, 0] >= L['t0']) & (rec[:, 0] <= L['t1'])] if len(rec) else rec
            reached = int(L['out'] == 'reached')
            for e in ev:
                g = np.array(L['g'])
                i0 = np.searchsorted(tt, e[0]); i1 = np.searchsorted(tt, e[0] + 10.0)
                dd = np.hypot(*(xy[i0:max(i1, i0 + 1)] - g).T)
                eff = int((dd[0] - dd.min() >= 0.5) or (reached and L['t1'] - e[0] <= 10.0))
                rec_rows.append(dict(exp=exp, ep=r.episode, leg=L['k'], t=e[0], eff=eff))
            legs_rows.append(dict(exp=exp, ep=r.episode, leg=L['k'], reached=reached, out=L['out'], coll=int(clear < CLEAR_COLLISION),
                                  n_rec=len(ev), auton=int(reached and len(ev) == 0)))
        for k in range(len(legs) + 1, int(r.n_goals) + 1):
            legs_rows.append(dict(exp=exp, ep=r.episode, leg=k, reached=0, out='not_started', coll=0, n_rec=0, auton=0))
        run_rows.append(dict(exp=exp, ep=r.episode, contacts=contacts(P, tm), n_rec=len(rec)))
    return legs_rows, rec_rows, run_rows


def summarize(name):
    groups, seeds = SETS[name]
    L, R, U = [], [], []
    for g, pre in groups:
        for s in seeds:
            a, b, c = one(pre if s == -1 else f'{pre}_s{s}')
            L += [dict(grp=g, seed=s, **x) for x in a]; R += [dict(grp=g, seed=s, **x) for x in b]; U += [dict(grp=g, seed=s, **x) for x in c]
    if not L:
        print(name, 'no data'); return
    L, R, U = pd.DataFrame(L), pd.DataFrame(R, columns=['grp', 'seed', 'exp', 'ep', 'leg', 't', 'eff']), pd.DataFrame(U)
    for df, k in ((L, 'legs'), (R, 'rec'), (U, 'runs')):
        df.to_csv(f'{T}/{name}_{k}.csv', index=False)
    per = L.groupby(['grp', 'seed']).agg(sr=('reached', 'mean'), auton=('auton', 'mean')).reset_index()
    pooled = L.groupby('grp').agg(sr=('reached', 'mean'), auton=('auton', 'mean'), coll=('coll', 'mean'),
                                  n_leg=('reached', 'size'), n_reached=('reached', 'sum'), n_rec=('n_rec', 'sum'))
    pooled['rec_per_reached'] = pooled.n_rec / pooled.n_reached.clip(lower=1)
    pooled['rec_eff'] = R.groupby('grp').eff.mean() if len(R) else np.nan
    pooled['contacts_per_run'] = U.groupby('grp').contacts.mean()
    pooled['runs'] = U.groupby('grp').size()
    print(f'===== {name}'); print(pooled.round(3).to_string())
    print(per.pivot(index='grp', columns='seed', values='sr').round(3).to_string())
    res = dict(pooled=pooled.round(4).to_dict(orient='index'),
               per_seed_sr=per.pivot(index='grp', columns='seed', values='sr').round(4).to_dict(orient='index'),
               per_seed_auton=per.pivot(index='grp', columns='seed', values='auton').round(4).to_dict(orient='index'),
               per_leg=L.groupby(['grp', 'leg']).reached.mean().unstack().round(3).to_dict(orient='index'))
    res['per_seed_contacts'] = U.groupby(['grp', 'seed']).contacts.mean().unstack().round(4).to_dict(orient='index')
    if name.startswith('r6s'):
        for df in (L, U):
            df['probe'] = df.ep.str.split('__').str[0]
        pp = L.groupby(['grp', 'probe', 'seed']).reached.mean().rename('sr').to_frame()
        pp['contacts'] = U.groupby(['grp', 'probe', 'seed']).contacts.mean()
        pp['n'] = L.groupby(['grp', 'probe', 'seed']).size()
        print(pp.round(3).to_string())
        pp.reset_index().to_csv(f'{T}/{name}_probe_seed.csv', index=False)
        res['per_probe'] = {f'{g}|{p}': v for (g, p), v in
                            L.groupby(['grp', 'probe']).reached.mean().round(4).items()}
        res['per_probe_contacts'] = {f'{g}|{p}': v for (g, p), v in
                                     U.groupby(['grp', 'probe']).contacts.mean().round(4).items()}
    json.dump(res, open(f'{T}/{name}.json', 'w'), indent=1, default=float)


if __name__ == '__main__':
    for n in sys.argv[1:] or list(SETS):
        summarize(n)

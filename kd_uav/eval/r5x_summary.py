"""R5-D24…D26 汇总（2026-12-22）。先对每个实验跑 closed_loop_metrics（主规则，Q0 不计），再汇总：
  arms : E-a′ 整趟四臂 × 开/关恢复 A × s0–s3   → results/tables/r5x/arms_*.csv
  c2   : C2 走廊 TrajKD × 开/关 × s0–s4        → results/tables/r5x/c2_*.csv
  abl  : ea2 第 1 段探针 只后退 / 只转向 × s0–s4 → results/tables/r5x/abl.csv
逐腿碰撞 = 该腿时间段内离墙最小值 < 0.25 m（与 closed_loop_metrics 同一真值地图）。
用法：python kd_uav/eval/r5x_summary.py [arms|c2|abl ...]
"""
import glob, json, os, re, subprocess, sys
import numpy as np, pandas as pd, yaml
sys.path.insert(0, '/home/l/uav_kd_project')
from kd_uav.eval.r5_side_scan import parse
from kd_uav.eval.closed_loop_metrics import truth_map, CLEAR_COLLISION
D = 'results/deployment'; T = 'results/tables/r5x'; PY = sys.executable
os.makedirs(T, exist_ok=True)


def metrics(exp):
    out = f'results/tables/r5x/{exp}/exclude/runs.csv'
    if not os.path.exists(out) or os.path.getmtime(out) < max(os.path.getmtime(p) for p in glob.glob(f'{D}/{exp}/*')):
        subprocess.run([PY, 'kd_uav/eval/closed_loop_metrics.py', '--exp', f'r5x/{exp}', '--episodes', *glob.glob(f'{D}/{exp}/*')],
                       check=True, stdout=subprocess.DEVNULL)
    return pd.read_csv(out)


def legs_of(exp):
    rows = []
    runs = metrics(exp)
    for _, r in runs[runs.scored == 1].iterrows():
        d = f'{D}/{exp}/{r.episode}'
        legs, P = parse(d)
        tm = truth_map(yaml.safe_load(open(d + '/meta.yaml'))['world_path'])
        pol = open(d + '/_logs/policy.log', errors='ignore').read()
        for L in legs:
            seg = P[(P.timestamp >= L['t0']) & (P.timestamp <= L['t1']) & (P.z > 0.3)]
            clear = min((tm.clearance(x, y) for x, y in seg[['x', 'y']].values[::3]), default=np.nan)
            rows.append(dict(exp=exp, ep=r.episode, leg=L['k'], reached=int(L['out'] == 'reached'), out=L['out'],
                             coll=int(clear < CLEAR_COLLISION), n_rec_run=len(re.findall('recover side', pol))))
        # 未开始的腿（整趟提前结束）按失败计
        for k in range(len(legs) + 1, int(r.n_goals) + 1):
            rows.append(dict(exp=exp, ep=r.episode, leg=k, reached=0, out='not_started', coll=0, n_rec_run=0))
    return rows


def full(prefix, groups, seeds, pairs, name):
    rows = []
    for g in groups:
        for s in seeds:
            for row in legs_of(f'{prefix}_{g}_s{s}'):
                rows.append(dict(grp=g, seed=s, **row))
    df = pd.DataFrame(rows); df.to_csv(f'{T}/{name}_legs.csv', index=False)
    per = df.groupby(['grp', 'seed']).reached.mean().unstack()
    print(f'===== {name}: leg SR by seed'); print(per.round(3).to_string())
    pooled = df.groupby('grp').agg(sr=('reached', 'mean'), coll=('coll', 'mean'), runs=('ep', lambda x: x.nunique()))
    pooled['rec_per_run'] = df.drop_duplicates(['grp', 'seed', 'ep']).groupby('grp').n_rec_run.mean()
    print(pooled.round(3).to_string())
    print(df.groupby(['grp', 'leg']).reached.mean().unstack().round(2).to_string())
    res = dict(per_seed=per.round(3).to_dict(orient='index'), pooled=pooled.round(3).to_dict(orient='index'),
               per_leg=df.groupby(['grp', 'leg']).reached.mean().unstack().round(3).to_dict(orient='index'))
    for a, b in pairs:
        dl = per.loc[a] - per.loc[b]
        res[f'{a}-{b}'] = dict(mean=round(float(dl.mean()), 3), higher=int((dl > 0).sum()), n=int(dl.notna().sum()), deltas=dl.round(3).tolist())
        print(f'{a} - {b}: mean {dl.mean():+.3f}, higher {(dl > 0).sum()}/{dl.notna().sum()}, {dl.round(3).tolist()}')
    # 非恢复腿 SR 不含碰撞腿（成功且不擦墙）
    print('SR & no-collision', df.assign(ok=df.reached * (1 - df.coll)).groupby('grp').ok.mean().round(3).to_dict())
    json.dump(res, open(f'{T}/{name}.json', 'w'), indent=1, default=float)
    return df, per


def abl():
    rows = []
    for g in ['backonly', 'turnonly']:
        for s in range(5):
            r = metrics(f'r5abl_{g}_s{s}'); r = r[r.scored == 1]
            rows.append(dict(grp=g, seed=s, n=len(r), reached=int(r.all_reached.sum())))
    df = pd.DataFrame(rows); df['escape'] = (df.reached >= 3).astype(int); df.to_csv(f'{T}/abl.csv', index=False)
    print(df.to_string()); print(df.groupby('grp')[['reached', 'n', 'escape']].sum().to_string())


if __name__ == '__main__':
    what = sys.argv[1:] or ['arms', 'c2', 'abl']
    if 'arms' in what:
        A = ['bc', 'ctrl', 'joint', 'traj']
        full('r5arm', [f'{a}_{m}' for a in A for m in ('none', 'A')], range(4), [(f'{a}_A', f'{a}_none') for a in A], 'arms')
    if 'c2' in what:
        full('r5c2', ['base_none', 'base_A'], range(5), [('base_A', 'base_none')], 'c2')
    if 'abl' in what:
        abl()

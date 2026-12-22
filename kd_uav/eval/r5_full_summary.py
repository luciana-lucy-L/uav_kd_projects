"""R5-D21 整趟检查汇总：每组 × 种子腿 SR、逐段 SR、离墙、恢复次数。用法：python kd_uav/eval/r5_full_summary.py"""
import glob, re, json, sys, os
import numpy as np, pandas as pd
sys.path.insert(0, '/home/l/uav_kd_project')
from kd_uav.eval.r5_side_scan import parse
from scipy.stats import wilcoxon
R = 'results/deployment'; rows = []
for t in ['ea', 'ea2']:
    for g in ['base_none', 'base_A', 'dep_none', 'dep_B']:
        for s in range(5):
            runs = pd.read_csv(f'results/tables/r5full/{t}_{g}_s{s}/exclude/runs.csv')
            for _, r in runs[runs.scored == 1].iterrows():
                d = f'{R}/r5full_{t}_{g}_s{s}/{r.episode}'
                legs, _ = parse(d)
                pol = open(d + '/_logs/policy.log').read()
                rows.append(dict(task=t, grp=g, seed=s, ep=r.episode, reached=r.reached, n=r.n_goals, min_clear=r.min_clear_m,
                                 n_rec=len(re.findall('recover side', pol)),
                                 **{f'leg{L["k"]}': int(L['out'] == 'reached') for L in legs}))
df = pd.DataFrame(rows); os.makedirs('results/tables/r5full', exist_ok=True); df.to_csv('results/tables/r5full/all_runs.csv', index=False)
out = {}
for t in ['ea', 'ea2']:
    D = df[df.task == t]
    per = D.groupby(['grp', 'seed']).apply(lambda x: x.reached.sum() / x.n.sum()).unstack()
    print(f'===== {t}  leg SR by seed'); print(per.round(3).to_string())
    print('pooled', D.groupby('grp').apply(lambda x: f'{x.reached.sum()}/{x.n.sum()} = {x.reached.sum()/x.n.sum():.3f}').to_string())
    legs = D.groupby('grp')[[f'leg{k}' for k in range(1, 7)]].mean().round(2); print(legs.to_string())
    print('min_clear median', D.groupby('grp').min_clear.median().round(2).to_dict(), 'clear<0.15 frac', D.groupby('grp').min_clear.apply(lambda x: round((x < 0.15).mean(), 2)).to_dict())
    print('recoveries/run', D.groupby('grp').n_rec.mean().round(2).to_dict(), 'runs', D.groupby('grp').size().to_dict())
    for a, b in [('base_A', 'base_none'), ('dep_B', 'dep_none')]:
        dlt = per.loc[a] - per.loc[b]
        print(f'{a}-{b}: mean {dlt.mean():+.3f} seeds higher {(dlt > 0).sum()}/5 deltas {dlt.round(3).tolist()}')
        out[f'{t}:{a}-{b}'] = dict(mean=float(dlt.mean()), higher=int((dlt > 0).sum()), deltas=dlt.round(3).tolist())
json.dump(out, open('results/tables/r5full/deltas.json', 'w'), indent=1)

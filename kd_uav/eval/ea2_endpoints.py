# R3-D17（2026-12-19）：第二个任务 ea2 计分飞行终点聚类（1.5 m 网格，坐标相对起点）+ 到达目标数 + 种子。运行：python kd_uav/eval/ea2_endpoints.py
import numpy as np, csv
from collections import defaultdict
for a in ['ctrl','traj']:
  for t in ['','_blur3']:
    C=defaultdict(list)
    for s in range(4):
      e=f'ea2_{a}{t}_s{s}'
      for r in csv.DictReader(open(f'results/tables/{e}/exclude/runs.csv')):
        if r['role']!='eval' or r['scored']!='1': continue
        xy=np.load(f'results/deployment/{e}/{r["episode"]}/student_log.npz',allow_pickle=True)['log'][:,1:3]; p=xy[-1]-xy[0]
        k=(round(p[0]/1.5)*1.5,round(p[1]/1.5)*1.5)
        C[k].append((s,int(r['reached']),r['collision']))
    print(a,t or 'clean',{k:(len(v),sorted(set(x[1] for x in v)),sorted(set(x[0] for x in v))) for k,v in sorted(C.items(),key=lambda z:-len(z[1]))})

# G2 判定用：种子—episode 分层 bootstrap（2026-12-17，R2-D26）。运行：python3 kd_uav/eval/g2_bootstrap.py
import csv,random,itertools
G={'bc':[f'r2_ea_bc_s{i}' for i in range(3)],'ctrl':[f'r2_ea_ctrl_s{i}' for i in range(3)],'traj':[f'ea_v99s{i}' for i in range(5)],
   'jointT':[f'r2_ea_jointT_s{i}' for i in range(3)],'joint':[f'r2_ea_joint_s{i}' for i in range(3)],'ctrl1':[f'r2_ea_ctrl1_s{i}' for i in range(2)]}
def load(e):
    r=[x for x in csv.DictReader(open(f'results/tables/{e}/exclude/runs.csv')) if x['role']=='eval' and x['scored']=='1']
    return [(int(x['reached']),int(x['n_goals'])) for x in r]
D={k:[load(e) for e in v] for k,v in G.items()}
def sr(seeds): 
    a=sum(r for s in seeds for r,n in s); b=sum(n for s in seeds for r,n in s); return a/b
for k,v in D.items(): print(k,'seeds',[round(sr([s]),2) for s in v],'pooled %.3f'%sr(v),'eps',sum(len(s) for s in v))
random.seed(0)
def boot(k,B=10000):
    out=[]
    for _ in range(B):
        ss=[random.choice(D[k]) for _ in D[k]]  # resample seeds
        ss=[[random.choice(s) for _ in s] for s in ss]  # resample episodes
        out.append(sr(ss))
    return out
bs={k:boot(k) for k in D}
for a,b in [('ctrl','bc'),('traj','bc'),('jointT','bc'),('ctrl','traj'),('jointT','ctrl'),('jointT','joint'),('ctrl1','bc'),('ctrl','ctrl1')]:
    d=sorted(x-y for x,y in zip(bs[a],bs[b])); n=len(d)
    print(f'{a}-{b}: {sr(D[a])-sr(D[b]):+.3f}  95%CI [{d[int(.025*n)]:+.3f},{d[int(.975*n)]:+.3f}]  P(d<=0)={sum(x<=0 for x in d)/n:.3f}')

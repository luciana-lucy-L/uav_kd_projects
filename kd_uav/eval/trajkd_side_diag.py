# trajkd_side_diag.py（2026-12-20）：TrajKD 提升方向的诊断。(1) 真值地图最短路线（L3 同一规划器）作参照的侧别一致率，先用教师实际飞行校准；(2) 左右两侧代价接近的状态比例；(3) 实际飞行横向幅度 教师 vs TrajKD。只读部署日志，不占仿真。
# 运行：python kd_uav/eval/trajkd_side_diag.py
import sys, glob, csv, math, numpy as np
sys.path.insert(0,'kd_uav/eval')
from pathlib import Path
from t24_truth_route import TruthMap
tm=TruthMap(Path('/home/l/catkin_ws/src/uav_simulator/worlds/floorplan2/floorplan2_static.world'))
G=[tuple(map(float,g.split(','))) for g in "-3.8,6.2 3.3,7.7 6.1,2.9 -0.0,6.1 -4.9,0.5 -2.0,-4.9".split()]
def side_info(x,y,gx,gy):
    """返回 (L3 1.5 m 处相对目标射线的横向, 左右两侧代价相对差)"""
    Lr,pts=tm.route((x,y),(gx,gy))
    if pts is None: return None
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
    p=pts[min(np.searchsorted(s,1.5),len(pts)-1)]
    g=np.array([gx-x,gy-y]); u=g/np.linalg.norm(g); nl=np.array([-u[1],u[0]])
    lat=float((p-[x,y])@nl)
    cost={}
    for sgn in (1,-1):
        best=np.inf
        for off in (0.6,1.0,1.5):
            v=np.array([x,y])+1.0*u+sgn*off*nl
            if tm.clearance(*v)!=tm.clearance(*v) or tm.clearance(*v)<0.35: continue
            L2,_=tm.route(tuple(v),(gx,gy))
            if L2==L2: best=min(best,np.linalg.norm(v-[x,y])+L2)
        cost[sgn]=best
    amb=abs(cost[1]-cost[-1])/max(1e-6,min(cost.values())) if np.isfinite(min(cost.values())) else np.nan
    return lat,amb,u,nl
# 教师：位姿 + 实际 1.5 m 后位置
res=[]
for d in glob.glob('results/deployment/ea_teacher/ea_fp2_static__r0[0-9]'):
    p=np.genfromtxt(d+'/S_state/pose.csv',delimiter=',',names=True); p=p[p['z']>0.5]
    xy=np.c_[p['x'],p['y']]; t=p['timestamp']-p['timestamp'][0]
    gi=0
    for k in np.searchsorted(t,np.arange(0,t[-1],1.0)):
        x,y=xy[k]
        while gi<6 and math.hypot(G[gi][0]-x,G[gi][1]-y)<0.6: gi+=1
        if gi>=6: break
        si=side_info(x,y,*G[gi]);
        if si is None: continue
        lat,amb,u,nl=si
        arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy[k:],axis=0),axis=1))]
        j=k+min(np.searchsorted(arc,1.5),len(arc)-1); act=float((xy[j]-xy[k])@nl)
        if abs(lat)>0.3: res.append((np.sign(lat)==np.sign(act),amb))
r=np.array(res,dtype=float); print('教师 实际飞行 vs L3 侧别一致', round(r[:,0].mean(),2), 'n',len(r), '；其中两侧代价差<10% 的比例', round(np.nanmean(r[:,1]<0.1),2))
for name,pat in [('TrajKD','ea_v99s[0-4]'),('CtrlKD','r2_ea_ctrl_s[0-3]')]:
    res=[]
    for e in sorted(glob.glob('results/tables/'+pat)):
        e=Path(e).name
        for rr in csv.DictReader(open(f'results/tables/{e}/exclude/runs.csv')):
            if rr['role']!='eval' or rr['scored']!='1': continue
            z=np.load(f'results/deployment/{e}/{rr["episode"]}/student_log.npz',allow_pickle=True); c=list(z['cols']); L=z['log']
            T=L[:,0]-L[0,0]
            for k in np.searchsorted(T,np.arange(0,T[-1],1.0)):
                x,y,yaw,gx,gy=L[k,1],L[k,2],L[k,3],L[k,c.index('goal_x')],L[k,c.index('goal_y')]
                if math.hypot(gx-x,gy-y)<1.0: continue
                si=side_info(x,y,gx,gy)
                if si is None: continue
                lat,amb,u,nl=si
                W=L[k,c.index('w0x'):c.index('w9z')+1].reshape(10,3)[:,:2]; cs,sn=math.cos(yaw),math.sin(yaw)
                Wg=np.array([[x+cs*a-sn*b,y+sn*a+cs*b] for a,b in W])
                arc=np.r_[0,np.cumsum(np.linalg.norm(np.diff(np.vstack([[x,y],Wg]),axis=0),axis=1))][1:]
                q=Wg[min(np.searchsorted(arc,1.5),9)]; pl=float((q-[x,y])@nl)
                # 实际 1.5 m 后的位置
                xy=L[k:,1:3]; a2=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy,axis=0),axis=1))]; j=min(np.searchsorted(a2,1.5),len(a2)-1); act=float((xy[j]-xy[0])@nl)
                if abs(lat)>0.3: res.append((np.sign(lat)==np.sign(pl),np.sign(lat)==np.sign(act),amb,abs(pl)))
    r=np.array(res,dtype=float)
    clear=r[r[:,2]>=0.1]; amb=r[r[:,2]<0.1]
    print(f'{name}: n={len(r)}；计划侧别 vs L3 {r[:,0].mean():.2f}，实际飞行侧别 vs L3 {r[:,1].mean():.2f}；两侧明显不等(≥10%) 时计划一致 {clear[:,0].mean():.2f} (n={len(clear)})，两侧接近 (<10%) 时 {amb[:,0].mean():.2f} (n={len(amb)})；计划横向 |lat| 中位 {np.median(r[:,3]):.2f} m')
# 实际飞行的横向幅度（相对目标射线，1.5 m 弧长后），不依赖 L3 参照
def lat_actual(xy,gs_fn):
    out=[]
    t=np.arange(len(xy))
    for k in range(0,len(xy),10):
        g=gs_fn(k)
        if g is None: continue
        x,y=xy[k]; gv=np.array(g)-[x,y]
        if np.linalg.norm(gv)<1.5: continue
        u=gv/np.linalg.norm(gv); nl=np.array([-u[1],u[0]])
        a2=np.r_[0,np.cumsum(np.linalg.norm(np.diff(xy[k:],axis=0),axis=1))]
        if a2[-1]<1.5: continue
        j=k+np.searchsorted(a2,1.5); out.append(abs(float((xy[j]-xy[k])@nl)))
    return out
T=[]
for d in glob.glob('results/deployment/ea_teacher/ea_fp2_static__r0[0-9]'):
    p=np.genfromtxt(d+'/S_state/pose.csv',delimiter=',',names=True); p=p[p['z']>0.5]; xy=np.c_[p['x'],p['y']]
    gi=[0]
    def gf(k):
        while gi[0]<6 and math.hypot(G[gi[0]][0]-xy[k][0],G[gi[0]][1]-xy[k][1])<0.6: gi[0]+=1
        return G[gi[0]] if gi[0]<6 else None
    T+=lat_actual(xy,gf)
S=[]
for e in sorted(glob.glob('results/tables/ea_v99s[0-4]')):
    e=Path(e).name
    for rr in csv.DictReader(open(f'results/tables/{e}/exclude/runs.csv')):
        if rr['role']!='eval' or rr['scored']!='1': continue
        z=np.load(f'results/deployment/{e}/{rr["episode"]}/student_log.npz',allow_pickle=True); c=list(z['cols']); L=z['log']
        S+=lat_actual(L[:,1:3],lambda k:(L[k,c.index('goal_x')],L[k,c.index('goal_y')]))
for n,v in [('教师',T),('TrajKD',S)]:
    v=np.array(v); print(n,'实际横向 |lat|@1.5m：中位',round(np.median(v),2),'P75',round(np.percentile(v,75),2),'>0.3 m 占比',round((v>0.3).mean(),2),'n',len(v))

"""R5-T5（2026-12-21）：找「正确侧为右」的关键段。
对每个任务腿：基线学生（c3_ds1c）卡住的位置/朝向；同一腿教师的路径在卡住点附近从哪一侧绕过（以学生卡住时机头朝向为前方，左 = +）。
用法：python kd_uav/eval/r5_side_scan.py
"""
import glob, re, os, sys
import numpy as np
import pandas as pd
ROOT = '/home/l/uav_kd_project/results/deployment'
EV = re.compile(r'\[\d+\.\d+, (\d+\.\d+)\]: \[fly\]\s+(goal (\d+)/\d+ -> \(([-\d.]+), ([-\d.]+)\)|reached in|STUCK|TIMEOUT)')

def parse(run):
    fly = os.path.join(run, '_logs/fly.log'); pose = os.path.join(run, 'S_state/pose.csv')
    if not (os.path.exists(fly) and os.path.exists(pose)): return None
    ev = []
    for line in open(fly):
        m = EV.search(line)
        if m:
            t = float(m.group(1))
            if m.group(3): ev.append((t, 'goal', int(m.group(3)), float(m.group(4)), float(m.group(5))))
            else: ev.append((t, m.group(2).split()[0], None, None, None))
    ev.sort(key=lambda e: e[0])
    P = pd.read_csv(pose)
    legs = []; cur = None
    for e in ev:
        if e[1] == 'goal': cur = dict(k=e[2], g=(e[3], e[4]), t0=e[0])
        elif cur is not None:
            cur['t1'] = e[0]; cur['out'] = e[1]; legs.append(cur); cur = None
    return legs, P

def at(P, t):
    i = int(np.clip(np.searchsorted(P.timestamp.values, t), 0, len(P) - 1)); r = P.iloc[i]
    return np.array([r.x, r.y]), float(r['yaw'])

def scan(task, teacher_exps, student_exps):
    T = {}
    for e in teacher_exps:
        for run in sorted(glob.glob(f'{ROOT}/{e}/{task}__r??')):
            r = parse(run)
            if not r: continue
            legs, P = r
            for L in legs:
                if L['out'] == 'reached':
                    seg = P[(P.timestamp >= L['t0']) & (P.timestamp <= L['t1'])][['x', 'y']].values
                    T.setdefault(L['k'], []).append(seg)
    rows = []
    for e in student_exps:
        for run in sorted(glob.glob(f'{ROOT}/{e}/{task}__r??')):
            r = parse(run)
            if not r: continue
            legs, P = r
            for L in legs:
                p, yaw = at(P, L['t1'])
                rec = dict(exp=e, run=os.path.basename(run), leg=L['k'], out=L['out'], x=round(p[0], 2), y=round(p[1], 2),
                           yaw=round(np.degrees(yaw)), t_teacher=len(T.get(L['k'], [])))
                if L['out'] != 'reached' and L['k'] in T:
                    u = np.array([np.cos(yaw), np.sin(yaw)]); n = np.array([-u[1], u[0]])
                    sides = []
                    for seg in T[L['k']]:
                        d = seg - p; a = d @ u; l = d @ n
                        m = (np.hypot(*d.T) < 2.5) & (a > -0.3)
                        if m.sum() >= 3: sides.append(float(np.median(l[m])))
                    rec['teacher_lat'] = [round(s, 2) for s in sides]
                rows.append(rec)
    return pd.DataFrame(rows)

if __name__ == '__main__':
    pd.set_option('display.width', 250); pd.set_option('display.max_rows', 500)
    for task, te, se in [('ea_fp2_static', ['ea_teacher'], ['c3_ea_traj_s0', 'c3_ea_traj_s1']),
                         ('ea2_fp2_static', ['ea2_teacher'], ['ea2_traj_s0', 'ea2_traj_s1']),
                         ('c2_corridor_short', ['c2_teacher'], ['c3_c2_traj_s0', 'c3_c2_traj_s1']),
                         ('g1_corridor_static', ['g1_teacher'], ['c3_c1_traj_s0', 'c3_c1_traj_s1'])]:
        df = scan(task, te, se)
        if len(df) == 0: print(task, 'no data'); continue
        print('=====', task)
        print(df[df.out != 'reached'].to_string(index=False))
        print(df.groupby('leg').out.apply(lambda s: f"{(s=='reached').sum()}/{len(s)}").to_string())

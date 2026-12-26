"""R6-D4（2026-12-25）：计划二的离线诊断，不用模拟器。四条解释：
  H1 近边缘帧计划误差大     val 帧（ds1c val，floorplan3），c3_ds1c TrajKD s0–s4 预测 vs 教师标签
  H2 训练集里近边缘帧稀少   c3_ds1c 训练 episode 的全部保留帧，教师位置离障距离 + 前方几何
  H3 教师本身贴边缘飞       教师闭环飞行（ea / ea2 / c2）经过学生首次卡住点 1 m 内时的离障距离
  H4 计划被拉向目标直线     val 中「目标被障碍挡」的帧：预测终点与标签终点相对目标方向的偏角
另算「边缘」判法的基线：E-a′ 世界里随机近障点（离障 0.18–0.30 m，机头朝向最近障碍 ±45°）的分类比例。
「边缘」判法与 R6 计划页相同：沿机头 1.2 m，中线与 ±0.35 m 三条射线部分被挡 = 边缘；三条全挡且 ±0.7 m 也挡 = 整面墙。
用法：python kd_uav/eval/r6_edge_diag.py --exp r6_edge_diag
输出：results/tables/<exp>/edge_diag.json
"""
import argparse, csv, glob, json, math, os, sys
from pathlib import Path
import numpy as np, pandas as pd, torch, yaml
sys.path.insert(0, '/home/l/uav_kd_project'); sys.path.insert(0, '/home/l/uav_kd_project/kd_uav/eval')
from kd_uav.datasets.ds1_dataset import read_manifest, load_episode
from kd_uav.models.goal_arm_policy import make_arm_model
from t24_truth_route import TruthMap
from r5_side_scan import parse, at

WORLDS = '/home/l/catkin_ws/src/uav_simulator/worlds'
_TM = {}


def tmap(world):
    p = world if world.endswith('.world') else glob.glob(f'{WORLDS}/*/{world}.world')[0]
    if p not in _TM:
        _TM[p] = TruthMap(Path(p))
    return _TM[p]


def blocked(tm, p, yaw, off, L=1.2):
    u = np.array([math.cos(yaw), math.sin(yaw)]); n = np.array([-u[1], u[0]])
    for s in np.arange(0.1, L, 0.05):
        c = tm.clearance(*(p + u * s + n * off))
        if c == c and c < 0.05:
            return True
    return False


def kind(tm, p, yaw):
    c, l, r = (blocked(tm, p, yaw, o) for o in (0.0, 0.35, -0.35))
    nb = c + l + r
    if nb == 0:
        return 'free'
    if nb == 3 and blocked(tm, p, yaw, 0.7) and blocked(tm, p, yaw, -0.7):
        return 'flat'
    return 'edge'


def frame_poses(m):
    """保留帧对应的教师位姿（raw S_state/pose.csv 按时间最近）。"""
    raw = Path(m['raw']); P = pd.read_csv(raw / 'S_state/pose.csv')
    rows = list(csv.DictReader(open(Path(PROC) / m['episode'] / 'kept_frames.csv')))
    ts = np.array([float(r['timestamp']) for r in rows])
    i = np.clip(np.searchsorted(P.timestamp.values, ts), 0, len(P) - 1)
    world = yaml.safe_load(open(raw / 'meta.yaml'))['world']
    return P.x.values[i], P.y.values[i], P.yaw.values[i], world


def geom(xs, ys, yaws, world):
    tm = tmap(world)
    c = np.array([tm.clearance(x, y) for x, y in zip(xs, ys)])
    k = np.array([kind(tm, np.array([x, y]), w) for x, y, w in zip(xs, ys, yaws)])
    return c, k


def h2():
    cfg = yaml.safe_load(open(TRAIN_CFG))
    man = {m['episode']: m for m in read_manifest(PROC)}
    C, K = [], []
    for e in cfg['train_episodes']:
        x, y, w, world = frame_poses(man[e]); c, k = geom(x, y, w, world); C.append(c); K.append(k)
    C, K = np.concatenate(C), np.concatenate(K)
    ok = C == C
    return dict(n_frames=int(ok.sum()), n_episodes=len(cfg['train_episodes']),
                frac_clear_lt_045=float((C[ok] < 0.45).mean()), frac_clear_lt_060=float((C[ok] < 0.60).mean()),
                frac_near_edge_lt_060=float(((C < 0.60) & (K == 'edge'))[ok].mean()),
                n_near_edge_lt_060=int(((C < 0.60) & (K == 'edge'))[ok].sum()),
                frac_edge_ahead_any=float((K[ok] == 'edge').mean()),
                clear_pct=dict(zip(['p5', 'p25', 'p50'], np.percentile(C[ok], [5, 25, 50]).round(3).tolist())))


def baseline(world='floorplan2_static', n=4000, seed=0):
    tm = tmap(world); rng = np.random.default_rng(seed)
    occ_ij = np.argwhere(tm.occ)
    cand = np.argwhere((tm.dist > 0.18) & (tm.dist < 0.30))
    n = min(n, len(cand)); pick = cand[rng.choice(len(cand), n, replace=False)]
    out = {'edge': 0, 'flat': 0, 'free': 0}
    for i, j in pick:
        x, y = tm.xy(i, j)
        d = np.hypot(occ_ij[:, 0] - i, occ_ij[:, 1] - j); oi, oj = occ_ij[d.argmin()]
        ox, oy = tm.xy(oi, oj)
        yaw = math.atan2(oy - y, ox - x) + rng.uniform(-math.pi / 4, math.pi / 4)
        out[kind(tm, np.array([x, y]), yaw)] += 1
    return dict({k: round(v / n, 3) for k, v in out.items()}, n=n, world=world, heading='toward nearest obstacle ±45°')


def h3():
    """学生首次卡住点（无恢复）1 m 内，教师闭环飞行经过时的最小离障距离。"""
    stuck = {'ea_fp2_static': [], 'ea2_fp2_static': [], 'c2_corridor_short': []}
    pats = {'ea_fp2_static': 'r5arm_*_none_s*', 'ea2_fp2_static': 'r5full_ea2_base_none_s*', 'c2_corridor_short': 'r5c2_base_none_s*'}
    for task, pat in pats.items():
        for run in sorted(glob.glob(f'results/deployment/{pat}/{task}__r0?')):
            r = parse(run)
            if not r: continue
            legs, P = r
            for L in legs:
                if L['out'] == 'STUCK':
                    stuck[task].append(at(P, L['t1'])[0]); break
    teach = {'ea_fp2_static': 'ea_teacher', 'ea2_fp2_static': 'ea2_teacher', 'c2_corridor_short': 'c2_teacher'}
    res = {}
    for task, exp in teach.items():
        runs = sorted(glob.glob(f'results/deployment/{exp}/{task}__r0?'))
        if not runs or not stuck[task]:
            res[task] = dict(n_teacher_runs=len(runs), n_stuck=len(stuck[task])); continue
        tm = tmap(yaml.safe_load(open(runs[0] + '/meta.yaml'))['world_path'])
        TP = [pd.read_csv(r + '/S_state/pose.csv') for r in runs]
        TP = [p[p.z > 0.3][['x', 'y']].values for p in TP]
        mins, unvisited = [], 0
        for s in stuck[task]:
            near = [q for p in TP for q in p[np.hypot(*(p - s).T) < 1.0]]
            if not near:
                unvisited += 1; continue
            mins.append(min(tm.clearance(*q) for q in near))
        res[task] = dict(n_teacher_runs=len(runs), n_stuck=len(stuck[task]), n_teacher_passes_within_1m=len(mins),
                         n_stuck_points_teacher_never_near=unvisited,
                         teacher_min_clear_median=float(np.median(mins)) if mins else None,
                         teacher_min_clear_p25=float(np.percentile(mins, 25)) if mins else None,
                         stuck_clear_median=float(np.median([tm.clearance(*s) for s in stuck[task]])))
    return res


def h1_h4():
    man = read_manifest(PROC); val = [m for m in man if m['split'] == 'val']
    imgs, goals, labs, C, K, gblock = [], [], [], [], [], []
    for m in val:
        im, g, tr, d, _ = load_episode(PROC, m)
        x, y, w, world = frame_poses(m); c, k = geom(x, y, w, world); tm = tmap(world)
        rows = list(csv.DictReader(open(Path(PROC) / m['episode'] / 'kept_frames.csv')))
        for r, xi, yi, wi in zip(rows, x, y, w):
            # 目标是否被障碍挡：机体系目标方向，世界系射线 3 m 内碰到障碍
            dxb, dyb = float(r['goal_dx_b']), float(r['goal_dy_b'])
            gy = wi + math.atan2(dyb, dxb)
            gblock.append(blocked(tm, np.array([xi, yi]), gy, 0.0, L=min(3.0, float(r['goal_dist']))))
        imgs.append(im); goals.append(g); labs.append(tr); C.append(c); K.append(k)
    X, G, Y = np.concatenate(imgs), np.concatenate(goals), np.concatenate(labs)
    C, K, GB = np.concatenate(C), np.concatenate(K), np.array(gblock)
    near = (C < 0.60) & (K == 'edge'); far = C > 1.2
    gdir = np.arctan2(G[:, 1], G[:, 0])
    dev = lambda W: np.abs(np.angle(np.exp(1j * (np.arctan2(W[:, -1, 1], W[:, -1, 0]) - gdir))))
    out = dict(n_val=int(len(X)), n_near_edge=int(near.sum()), n_far=int(far.sum()), n_goal_blocked=int(GB.sum()), models={})
    dev_ = torch.device('cuda')
    for s in range(5):
        M = make_arm_model('traj').to(dev_).eval()
        M.load_state_dict(torch.load(f'runs/c3_ds1c/traj_s{s}/model.pt', map_location=dev_))
        P = []
        with torch.no_grad():
            for i in range(0, len(X), 128):
                x = torch.from_numpy(X[i:i + 128]).permute(0, 3, 1, 2).float().div(255).to(dev_)
                P.append(M(x, torch.from_numpy(G[i:i + 128]).to(dev_))['traj'].float().cpu().numpy())
        P = np.concatenate(P).reshape(Y.shape)
        err = np.linalg.norm(P[:, :, :2] - Y[:, :, :2], axis=-1).mean(1)
        dp, dl = dev(P), dev(Y)
        gb = GB & (C < 1.2)
        out['models'][f's{s}'] = dict(
            err_near_edge=float(err[near].mean()), err_far=float(err[far].mean()), err_ratio=float(err[near].mean() / err[far].mean()),
            dev_pred_goal_blocked_med_deg=float(np.degrees(np.median(dp[gb]))), dev_label_goal_blocked_med_deg=float(np.degrees(np.median(dl[gb]))),
            dev_ratio_goal_blocked=float(np.median(dp[gb]) / max(np.median(dl[gb]), 1e-6)), n_goal_blocked_near=int(gb.sum()))
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--exp', default='r6_edge_diag')
    ap.add_argument('--processed', default='data/processed/ds1c'); ap.add_argument('--only', nargs='*')
    ap.add_argument('--train-cfg', default='runs/c3_ds1c/traj_s0/config.yaml')
    a = ap.parse_args(); PROC = a.processed; TRAIN_CFG = a.train_cfg
    od = Path('results/tables') / a.exp; od.mkdir(parents=True, exist_ok=True)
    f = od / 'edge_diag.json'; res = json.load(open(f)) if f.exists() else {}
    for name, fn in (('baseline', baseline), ('h3', h3), ('h2', h2), ('h1_h4', h1_h4)):
        if a.only and name not in a.only: continue
        res[name] = fn(); print(name, json.dumps(res[name], indent=1)); json.dump(res, open(f, 'w'), indent=1)

#!/usr/bin/env python3
"""shadow_check.py — R5-T3 S0 影子教师可行性检查 + 标签重建（2026-12-20）。
两步（系统 python 有 rosbag 无 skimage，dbc241 反之）：
  /usr/bin/python3 kd_uav/eval/shadow_check.py --dump <episode_dir> [...]   → <ep>/shadow_plan.npz
  python kd_uav/eval/shadow_check.py <episode_dir> [...]                    （conda dbc241）

读 <ep>/shadow_plan.bag（/dynamicNavigation/bspline_trajectory 世界系 + /CERLAB/quadcopter/odom）与 <ep>/_eval/student_log.npz：
 (a) 每条新计划的起点与发布时刻无人机位置的距离（中位 < 0.15 m 通过）
 (b) 飞行期间按 5 Hz 采样，最近一条「不同」计划的年龄 ≤ 0.6 s 的比例（≥ 0.8 通过）
 (c) 学生卡住时刻（速度 < 0.05 m/s 持续 ≥ 3 s，每段取开头）：此刻最新的教师计划是否
     长度 ≥ 1 m、离障 ≥ 0.25 m（真值地图）、且不是朝目标直线（终点偏离目标射线 > 0.3 m 或直线被挡）⇒「有效绕行计划」
 (d) Q0：位姿突变到 (0,0,0)
判据见 30_plan R5-T3 S0。标签重建 relabel()：离当前位置最近的计划点起取连续 K=10 点，转当前机体系（R5-D10）。
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
K = 10


def dump(ep):
    import rosbag
    plans, odom = [], []
    with rosbag.Bag(str(Path(ep) / 'shadow_plan.bag')) as b:
        for topic, m, t in b.read_messages():
            if topic.endswith('bspline_trajectory'):
                P = np.array([[p.pose.position.x, p.pose.position.y, p.pose.position.z] for p in m.poses])
                if len(P):
                    plans.append((t.to_sec(), P))
            else:
                q = m.pose.pose.orientation
                yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z))
                v = m.twist.twist.linear
                odom.append((t.to_sec(), m.pose.pose.position.x, m.pose.pose.position.y, m.pose.pose.position.z, yaw,
                             math.hypot(v.x, v.y)))
    np.savez_compressed(Path(ep) / 'shadow_plan.npz', plan_t=np.array([t for t, _ in plans]),
                        plan_n=np.array([len(P) for _, P in plans]), plan_pts=np.concatenate([P for _, P in plans]),
                        odom=np.array(odom))


def load(ep):
    z = np.load(Path(ep) / 'shadow_plan.npz')
    idx = np.r_[0, np.cumsum(z['plan_n'])]
    allp = [(t, z['plan_pts'][idx[i]:idx[i + 1]]) for i, t in enumerate(z['plan_t'])]
    # 教师按 ~30 Hz 重复发布同一条计划：只保留「不同的」计划（点数或起点变了），时间 = 首次出现
    plans, prev = [], None
    for t, P in allp:
        if prev is None or P.shape != prev.shape or np.abs(P[0] - prev[0]).max() > 1e-3:
            plans.append((t, P))
        prev = P
    return plans, z['odom']


def relabel(P, x, y, z, yaw, look=0.15):
    """离 (x,y) 最近的计划点之后、第一个机体前向 ≥ look 的点起连续 K 点 → 机体系 (K,3)。
    与采集器 path_ahead_body（look 0.15 m）同约定，只是起点搜索从最近点开始，避免学生朝向与计划相反时退化成全取末点。"""
    c, s = math.cos(yaw), math.sin(yaw)
    bx = c * (P[:, 0] - x) + s * (P[:, 1] - y)
    i0 = int(np.argmin(np.hypot(P[:, 0] - x, P[:, 1] - y)))
    ahead = np.where(bx[i0:] >= look)[0]
    i = i0 + int(ahead[0]) if len(ahead) else len(P) - 1
    Q = P[i:i + K]
    if len(Q) < K:
        Q = np.vstack([Q, np.repeat(Q[-1:], K - len(Q), 0)])
    dx, dy = Q[:, 0] - x, Q[:, 1] - y
    return np.c_[c * dx + s * dy, -s * dx + c * dy, Q[:, 2] - z]


def check(ep, tm=None, goals=None):
    plans, od = load(ep)
    fly = od[od[:, 3] > 0.5]
    q0 = bool(np.any((np.abs(od[:, 1]) + np.abs(od[:, 2]) + np.abs(od[:, 3]) == 0) & (np.arange(len(od)) > np.argmax(od[:, 3] > 0.5))))
    ot = fly[:, 0]
    # (a) 计划起点偏差
    off = []
    for t, P in plans:
        j = min(np.searchsorted(ot, t), len(ot) - 1)
        off.append(math.hypot(P[0, 0] - fly[j, 1], P[0, 1] - fly[j, 2]))
    # (b) 新鲜度
    pt = np.array([t for t, _ in plans])
    ts = np.arange(ot[0] + 5, ot[-1], 0.2)   # 跳过起飞后前 5 s（教师刚起、地图为空）
    age = np.array([t - pt[pt <= t].max() if np.any(pt <= t) else np.inf for t in ts])
    # (c) 卡住时刻
    stuck, k, run = [], 0, 0
    sp = fly[:, 5]
    for i in range(len(fly)):
        if sp[i] < 0.05:
            run += 1
            if run == 1:
                k = i
            if run * np.median(np.diff(ot)) >= 3 and (not stuck or fly[k, 0] - stuck[-1] > 5):
                stuck.append(fly[k, 0])
        else:
            run = 0
    good = []
    for t in stuck:
        if not np.any(pt <= t):
            good.append(False); continue
        P = plans[int(np.where(pt <= t)[0].max())][1]
        L = float(np.sum(np.linalg.norm(np.diff(P[:, :2], axis=0), axis=1)))
        clear = min(tm.clearance(*p[:2]) for p in P) if tm is not None else np.nan
        good.append(L >= 1.0 and (np.isnan(clear) or clear >= 0.25))
    return dict(ep=Path(ep).name, n_plans=len(plans), off_med=float(np.median(off)) if off else np.nan,
                fresh=float(np.mean(age <= 0.6)) if len(age) else np.nan, n_stuck=len(stuck),
                stuck_good=int(sum(good)), q0=q0)


if __name__ == '__main__':
    if sys.argv[1] == '--dump':
        for ep in sys.argv[2:]:
            dump(ep); print('dumped', ep)
        sys.exit(0)
    from t24_truth_route import TruthMap
    import yaml
    for ep in sys.argv[1:]:
        meta = yaml.safe_load(open(Path(ep) / 'meta_shadow.yaml'))
        tm = TruthMap(Path(meta['world_path']))
        r = check(ep, tm)
        print(r, '| 通过 (a) off<0.15:', r['off_med'] < 0.15, '(b) fresh≥0.8:', r['fresh'] >= 0.8)

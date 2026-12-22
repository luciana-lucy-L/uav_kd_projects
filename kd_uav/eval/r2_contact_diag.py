#!/usr/bin/env python3
"""r2_contact_diag.py — 学生贴墙 / 卡住的原因判别（2026-12-17，支线；red-team 判别实验，见 41_diagnostics §7）

问题：所有学生的计分飞行都有贴墙（静态离墙 <0.25 m ≈ 机体半宽），教师离墙 0.40 m。是「计划本身就往墙里走」（策略）
还是「计划是空的、跟踪时擦墙」（跟踪）？
对每个学生推理帧（student_log.npz：t、x、y、yaw、10 个机体系路点）：
  drone_clear   ：机体当前位置离静态墙距离（TruthMap，与 closed_loop_metrics 同口径）
  plan_clear    ：计划路径（当前位置 + 10 路点，0.05 m 插值）上的最小离墙距离
  plan_len      ：计划路径弧长（m）
  goal_blocked  ：「当前位置 → 目标」直线在前 2 m 内是否穿过离墙 <0.25 m 的区域（目标被墙挡）
「贴墙事件」= drone_clear 从 ≥0.25 变成 <0.25 的时刻；取事件前 1 s 内的推理帧，看当时的计划是否已经撞墙。
「卡住帧」= 过去 3 s 水平位移 <0.15 m。
用法（conda dbc241）：python kd_uav/eval/r2_contact_diag.py --exp r2_contact_diag
输出：results/tables/<exp>/{frames_summary.csv, events.csv}
"""
import argparse
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import TruthMap  # noqa: E402

CONTACT = 0.25
GROUPS = dict(traj=[f'ea_v99s{s}' for s in range(5)], ctrl=[f'r2_ea_ctrl_s{s}' for s in range(3)],
              jointT=[f'r2_ea_jointT_s{s}' for s in range(3)], joint=[f'r2_ea_joint_s{s}' for s in range(3)],
              bc=[f'r2_ea_bc_s{s}' for s in range(3)])
_maps = {}


def tmap(world_path):
    if world_path not in _maps:
        _maps[world_path] = TruthMap(Path(world_path))
    return _maps[world_path]


def clear_along(tm, pts, step=0.05):
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        n = max(int(np.linalg.norm(b - a) / step), 1)
        for k in range(n + 1):
            p = a + (b - a) * k / n
            out.append(tm.clearance(*p))
    return np.nanmin(out) if out else np.nan


def frames(ep):
    E = Path(ep)
    meta = yaml.safe_load(open(E / 'meta.yaml'))
    tm = tmap(meta['world_path'])
    z = np.load(E / 'student_log.npz')
    c, L = list(z['cols']), z['log']
    wp = L[:, c.index('w0x'):c.index('w9z') + 1].reshape(-1, 10, 3)
    t, x, y, yaw = L[:, 0], L[:, 1], L[:, 2], L[:, 3]
    gx, gy = L[:, c.index('goal_x')], L[:, c.index('goal_y')]
    rows = []
    for i in range(len(L)):
        cs, sn = np.cos(yaw[i]), np.sin(yaw[i])
        W = np.stack([x[i] + cs * wp[i, :, 0] - sn * wp[i, :, 1], y[i] + sn * wp[i, :, 0] + cs * wp[i, :, 1]], 1)
        pts = np.vstack([[x[i], y[i]], W])
        d = np.array([gx[i] - x[i], gy[i] - y[i]])
        dn = np.linalg.norm(d)
        s = min(2.0, dn)
        gpts = np.array([[x[i], y[i]], [x[i] + d[0] / max(dn, 1e-6) * s, y[i] + d[1] / max(dn, 1e-6) * s]])
        rows.append(dict(t=t[i], x=x[i], y=y[i], drone_clear=tm.clearance(x[i], y[i]), plan_clear=clear_along(tm, pts),
                         plan_len=float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1))),
                         goal_blocked=bool(clear_along(tm, gpts) < CONTACT)))
    f = pd.DataFrame(rows)
    # 卡住：过去 3 s 水平位移 <0.15 m
    j = np.searchsorted(f.t.values, f.t.values - 3.0)
    f['stuck'] = (f.t.values - f.t.values[j] >= 2.9) & (np.hypot(f.x.values - f.x.values[j], f.y.values - f.y.values[j]) < 0.15)
    return f


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='r2_contact_diag')
    ap.add_argument('--groups', nargs='*', help='name=exp1,exp2 …（缺省用 GROUPS；12-17 支线 / R3 复用）')
    args = ap.parse_args()
    groups = {g.split('=')[0]: g.split('=')[1].split(',') for g in args.groups} if args.groups else GROUPS
    out = Path('results/tables') / args.exp
    out.mkdir(parents=True, exist_ok=True)
    summ, events = [], []
    for arm, gs in groups.items():
        F = []
        for g in gs:
            for ep in sorted(glob.glob(f'results/deployment/{g}/*__r??')):   # 只取最终（非 .glitch）尝试
                f = frames(ep)
                f['ep'] = f'{g}/{Path(ep).name}'
                F.append(f)
                on = np.where((f.drone_clear.values[1:] < CONTACT) & (f.drone_clear.values[:-1] >= CONTACT))[0] + 1
                for k in on:
                    pre = f[(f.t >= f.t.iloc[k] - 1.0) & (f.t < f.t.iloc[k])]
                    if len(pre):
                        events.append(dict(arm=arm, ep=f.ep.iloc[0], t=f.t.iloc[k], pre_plan_hits=bool((pre.plan_clear < CONTACT).any()),
                                           pre_goal_blocked=bool(pre.goal_blocked.any()), pre_plan_len=float(pre.plan_len.median())))
        F = pd.concat(F)
        ev = [e for e in events if e['arm'] == arm]
        st = F[F.stuck]
        summ.append(dict(arm=arm, n_frames=len(F), frac_contact=round((F.drone_clear < CONTACT).mean(), 3),
                         frac_plan_hits=round((F.plan_clear < CONTACT).mean(), 3),
                         n_events=len(ev), events_per_ep=round(len(ev) / F.ep.nunique(), 1),
                         ev_pre_plan_hits=round(np.mean([e['pre_plan_hits'] for e in ev]), 3) if ev else np.nan,
                         ev_pre_goal_blocked=round(np.mean([e['pre_goal_blocked'] for e in ev]), 3) if ev else np.nan,
                         frac_stuck=round(F.stuck.mean(), 3),
                         stuck_in_contact=round((st.drone_clear < CONTACT).mean(), 3) if len(st) else np.nan,
                         stuck_plan_hits=round((st.plan_clear < CONTACT).mean(), 3) if len(st) else np.nan,
                         stuck_plan_len=round(st.plan_len.median(), 2) if len(st) else np.nan,
                         free_plan_len=round(F[~F.stuck].plan_len.median(), 2)))
        print(summ[-1])
    pd.DataFrame(summ).to_csv(out / 'frames_summary.csv', index=False)
    pd.DataFrame(events).to_csv(out / 'events.csv', index=False)
    print('→', out)


if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""
t11_coverage_budget.py — T11：v2 该采多少数据？

⚠️ 为什么不能直接用 T7 的 2.28× 去重：
T7 在**视觉特征空间**量冗余，而 T10 证明视觉相似 ≠ 同一状态
（sim≥0.95 的配对 97.8% 相距 >5 m）。按视觉近邻去重会**删掉真正不同的状态**。

本脚本改在**决定动作的状态空间**里量覆盖度与冗余：

    状态 = (位置格 , 航向格 , 机体系目标方位格)

教师的动作由"我在哪、朝哪、目标在哪个方向"决定。同一个状态里的多帧才是真冗余；
位置相同但目标方位不同的帧是**不同的训练样本**，不能去。

输出：逐 episode 的覆盖度、真实冗余倍数、单位飞行时间的新状态产出率(yield)，
并据此把"采多少"换算成**飞行分钟数**。

用法：
  python kd_uav/eval/t11_coverage_budget.py --exp T11_coverage_budget
  （纯 CSV 分析，不需要 GPU，不需要 conda 环境以外的依赖）
"""

import argparse
import csv
import json
import math
from pathlib import Path


def read_csv(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def analyse(ep_dir: Path, xy_res, yaw_res_deg, goal_res_deg, speed_min, yr_max, turn_thr):
    pose = {int(r['frame_id']): r for r in read_csv(ep_dir / 'pose.csv')}
    ctrl = {int(r['frame_id']): r for r in read_csv(ep_dir / 'ctrl_body.csv')}
    gp = ep_dir / 'goal.csv'
    goal = {int(r['frame_id']): r for r in read_csv(gp)} if gp.exists() else {}
    if not pose or not ctrl:
        return None

    frames = sorted(set(pose) & set(ctrl))
    t0, t1 = float(ctrl[frames[0]]['timestamp']), float(ctrl[frames[-1]]['timestamp'])

    cells, states, turn_cells, turn_states = set(), set(), set(), set()
    kept = {0.15: 0, 0.25: 0.0, 0.5: 0}
    kept = {d: 0 for d in (0.15, 0.25, 0.5)}
    last = {d: None for d in kept}
    n_valid = n_turn = 0
    dist = 0.0
    prev = None

    for fid in frames:
        p, c = pose[fid], ctrl[fid]
        x, y, yaw = float(p['x']), float(p['y']), float(p['yaw'])
        yr = float(c['yaw_rate'])
        if prev is not None:
            dist += math.hypot(x - prev[0], y - prev[1])
        prev = (x, y)

        # 飞行段口径（21_data_spec §5.2）
        sp = float(goal[fid]['speed_body']) if fid in goal else None
        if sp is None:
            vx, vy = float(c['vx_b']), float(c['vy_b'])
            sp = math.hypot(vx, vy)
        if sp <= speed_min or abs(yr) > yr_max:
            continue
        n_valid += 1
        is_turn = abs(yr) > turn_thr
        n_turn += is_turn

        cell = (round(x / xy_res), round(y / xy_res), round(math.degrees(yaw) / yaw_res_deg))
        cells.add(cell)
        if is_turn:
            turn_cells.add(cell)
        if fid in goal:
            gb = math.degrees(math.atan2(float(goal[fid]['goal_dy_b']), float(goal[fid]['goal_dx_b'])))
            st = cell + (round(gb / goal_res_deg),)
            states.add(st)
            if is_turn:
                turn_states.add(st)
        # 按位移采样
        for d in kept:
            L = last[d]
            if L is None or math.hypot(x - L[0], y - L[1]) >= d or \
               abs((yaw - L[2] + math.pi) % (2 * math.pi) - math.pi) >= math.radians(15):
                kept[d] += 1
                last[d] = (x, y, yaw)

    mins = (t1 - t0) / 60.0
    out = dict(episode=ep_dir.name, minutes=round(mins, 2), distance_m=round(dist, 1),
               n_frames=len(frames), n_valid=n_valid, n_turn=n_turn,
               turn_ratio=round(n_turn / n_valid, 4) if n_valid else 0.0,
               n_cells=len(cells), n_turn_cells=len(turn_cells),
               frames_per_cell=round(n_valid / len(cells), 2) if cells else 0.0,
               has_goal=bool(goal), n_states=len(states), n_turn_states=len(turn_states),
               frames_per_state=round(n_valid / len(states), 2) if states else None,
               cells_per_min=round(len(cells) / mins, 1) if mins else 0.0,
               states_per_min=round(len(states) / mins, 1) if mins and states else None,
               turn_states_per_min=round(len(turn_states) / mins, 1) if mins and turn_states else None,
               keep_015=kept[0.15], keep_025=kept[0.25], keep_050=kept[0.5])
    return out


def coverage_curve(ep_dir: Path, xy_res, yaw_res_deg, goal_res_deg, speed_min, yr_max,
                   turn_thr, bucket_s=30.0):
    """累计唯一状态 vs 飞行时间 —— 回答"每张地图采多久够"。"""
    pose = {int(r['frame_id']): r for r in read_csv(ep_dir / 'pose.csv')}
    ctrl = {int(r['frame_id']): r for r in read_csv(ep_dir / 'ctrl_body.csv')}
    gp = ep_dir / 'goal.csv'
    if not gp.exists():
        return None
    goal = {int(r['frame_id']): r for r in read_csv(gp)}
    frames = sorted(set(pose) & set(ctrl) & set(goal))
    if not frames:
        return None
    t0 = float(ctrl[frames[0]]['timestamp'])
    seen, curve = set(), []
    nb = 0
    for fid in frames:
        p_, c, g = pose[fid], ctrl[fid], goal[fid]
        if float(g['speed_body']) <= speed_min or abs(float(c['yaw_rate'])) > yr_max:
            continue
        x, y, yaw = float(p_['x']), float(p_['y']), float(p_['yaw'])
        gb = math.degrees(math.atan2(float(g['goal_dy_b']), float(g['goal_dx_b'])))
        seen.add((round(x / xy_res), round(y / xy_res),
                  round(math.degrees(yaw) / yaw_res_deg), round(gb / goal_res_deg)))
        t = float(c['timestamp']) - t0
        while t >= (nb + 1) * bucket_s:
            nb += 1
            curve.append((round((nb * bucket_s) / 60.0, 2), len(seen)))
    return dict(episode=ep_dir.name, bucket_s=bucket_s, curve=curve, total=len(seen))


def main():
    ap = argparse.ArgumentParser(description='T11 采集预算')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--episodes', nargs='*', default=None)
    ap.add_argument('--xy-res', type=float, default=0.5, help='位置格边长 (m)')
    ap.add_argument('--yaw-res', type=float, default=30.0, help='航向格 (deg)')
    ap.add_argument('--goal-res', type=float, default=30.0, help='机体系目标方位格 (deg)')
    ap.add_argument('--speed-min', type=float, default=0.3)
    ap.add_argument('--yr-max', type=float, default=3.0)
    ap.add_argument('--turn-threshold', type=float, default=0.15)
    ap.add_argument('--exp', default='T11_coverage_budget')
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()

    root = Path(args.raw_root)
    eps = args.episodes or sorted(d.name for d in root.iterdir()
                                  if d.is_dir() and (d / 'pose.csv').exists())
    rows = []
    for e in eps:
        r = analyse(root / e, args.xy_res, args.yaw_res, args.goal_res,
                    args.speed_min, args.yr_max, args.turn_threshold)
        if r and r['n_valid'] > 0:
            rows.append(r)

    print(f"格子：位置 {args.xy_res} m × 航向 {args.yaw_res}° × 目标方位 {args.goal_res}°"
          f" | 飞行段口径 speed>{args.speed_min}, |yr|<={args.yr_max}\n")
    hdr = f"{'episode':>18} {'min':>5} {'有效帧':>7} {'转向%':>6} {'位姿格':>7} {'帧/格':>6} {'状态':>6} {'帧/状态':>7} {'0.25m留':>7}"
    print(hdr); print('-' * len(hdr))
    for r in rows:
        print(f"{r['episode']:>18} {r['minutes']:5.1f} {r['n_valid']:7d} {r['turn_ratio']*100:5.1f}% "
              f"{r['n_cells']:7d} {r['frames_per_cell']:6.1f} "
              f"{r['n_states'] if r['has_goal'] else '—':>6} "
              f"{r['frames_per_state'] if r['has_goal'] else '—':>7} {r['keep_025']:7d}")

    # ⚠️ 必须按**采集协议**分组统计，不能混在一起取中位数：
    #    测试集那几条是 use_yaw_control:=false 采的，飞行段转向帧恒为 0（这是教师行为，不是缺陷）
    import statistics as st
    groups = {'v2 协议（yaw_control=true，有转向）': [r for r in rows if r['has_goal'] and r['turn_ratio'] > 0.05],
              '测试集协议（yaw_control=false，飞行段无转向）': [r for r in rows if r['has_goal'] and r['turn_ratio'] <= 0.05]}
    json_extra = {}
    for name, g in groups.items():
        if not g:
            continue
        print(f"\n{name}  n={len(g)}  中位数：")
        fps = st.median(r['frames_per_state'] for r in g)
        spm = st.median(r['states_per_min'] for r in g)
        tr = st.median(r['turn_ratio'] for r in g)
        k25 = st.median(r['keep_025'] / r['n_valid'] for r in g)
        fpm = st.median(r['n_valid'] / r['minutes'] for r in g)
        print(f"  真实冗余（帧/状态）           : {fps:.2f}×")
        print(f"  有效帧产出率                  : {fpm:.0f} 帧/分钟（飞行段）")
        print(f"  新状态产出率                  : {spm:.1f} 状态/分钟")
        print(f"  转向帧占比                    : {tr:.1%}")
        print(f"  按 0.25 m 位移采样后保留比例  : {k25:.1%}  → 去重后 {fpm*k25:.0f} 帧/分钟")
        ts = [r['turn_states_per_min'] for r in g if r['turn_states_per_min']]
        if ts:
            print(f"  新**转向**状态产出率          : {st.median(ts):.1f} 转向状态/分钟")
        json_extra[name] = dict(n_episodes=len(g), frames_per_state=fps, frames_per_min=fpm,
                                states_per_min=spm, turn_ratio=tr, keep_ratio_025=k25,
                                kept_frames_per_min=fpm * k25,
                                turn_states_per_min=st.median(ts) if ts else None)

    # ── 覆盖饱和曲线 ─────────────────────────────────────────────
    curves = []
    for r in rows:
        if r['has_goal'] and r['minutes'] >= 1.5:
            cv = coverage_curve(root / r['episode'], args.xy_res, args.yaw_res, args.goal_res,
                                args.speed_min, args.yr_max, args.turn_threshold)
            if cv and len(cv['curve']) >= 3:
                curves.append(cv)
    if curves:
        print("\n覆盖饱和：每 30 s 新增多少**新**状态（看它什么时候掉下来）")
        for cv in curves:
            c = cv['curve']
            marg = [c[0][1]] + [c[i][1] - c[i - 1][1] for i in range(1, len(c))]
            head = ' '.join(f'{m:4d}' for m in marg[:12])
            print(f"  {cv['episode']:>18} 总 {cv['total']:4d} | {head}")

    td = Path(args.results_root) / 'tables' / args.exp
    td.mkdir(parents=True, exist_ok=True)
    json.dump(dict(params=vars(args), episodes=rows, summary=json_extra, curves=curves),
              open(td / 'coverage.json', 'w'), indent=2, ensure_ascii=False)
    with open(td / 'per_episode.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    print(f"\n  表: {td}/coverage.json | per_episode.csv")


if __name__ == '__main__':
    main()

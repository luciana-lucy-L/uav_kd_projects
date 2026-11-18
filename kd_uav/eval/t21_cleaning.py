#!/usr/bin/env python3
"""
t21_cleaning.py — 清洗规则的离线保留率 + 每层体积实测（T19/T21，33_ds1_plan.md §4 / §14）

输入：record_teacher_layers.py 采的分层 episode（全部帧都在盘上，index.csv 标 kept）。
⛔ 不改 data/raw：每帧的丢弃原因写到 results/tables/<exp>/frames_<episode>.csv。

规则按顺序过一遍（漏斗），每条只统计「前面规则留下的帧里它又删掉多少」：
  Q0  层不完整：缺深度 / 缺 L1 / L4 过期（采集端同步问题，不是教师行为）
      状态损坏：位姿恰为 (0,0,0) 或 odom 速度 NaN 之后的全部帧（仿真器无人机插件出 NaN，
      教师随后 NaN 锁死，与碰撞、指令无关 —— 见 51_issues.md 2026-10-28）
  Q1  低空帧：z<0.5 m 的帧（只删该帧；动态图里教师主动下探后会恢复）；姿态倾角 >30° 的帧
  C4  失败段：该帧所属目标最终 STUCK / TIMEOUT（fly.log）
  C8  轨迹不可行：B 样条前方 K 点离静态结构 < 0.25 m（机体半宽）。
      已知地图用 T24 真值地图（精确）；未知地图退回 ESDF，阈值放到 0.10 m ——
      T21 smoke 实测 ESDF 比真值低估 0.10–0.15 m（体素量化 + 深度噪声），用 0.25 会误删贴墙转弯段
  C1  位移采样：≥0.25 m 或 ≥15°（采集端 kept 列）
  SP  原地转圈：C1 因航向保留、但低速（<0.3 m/s）且位移 <0.25 m 的帧，航向阈值放宽到 45°
C5（低速）与 C7（悬停帧）只统计不删：CLAUDE.md §3b 规定静止/悬停帧不得删除。

用法（conda dbc241）：
  python kd_uav/eval/t21_cleaning.py --exp T21_cleaning --episodes <ep1> <ep2> ...
"""
import argparse
import csv
import math
import re
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t24_truth_route import MAPS, TruthMap
from t13_map_geometry import WORLD_ROOT

CROP_N, CROP_RES, CROP_BACK = 64, 0.1, 1.6
C8_THRESH = (0.10, 0.25, 0.35)     # m：0.25 = robot_size 0.5 的一半
SPIN_YAW = math.radians(45)


def read_csv(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def goal_outcomes(fly_log):
    """fly.log → {goal_index(0-based): 'reached'|'stuck'|'timeout'}

    ⚠️ logwarn（STUCK/TIMEOUT）走 stderr 不缓冲、loginfo 走 stdout 有缓冲，文件里行序是乱的；
    必须按行内的 wall 时间戳重排后再解析（第一版按文件顺序解析，C4 全部漏判）。
    """
    lines = []
    for line in open(fly_log, errors='ignore'):
        m = re.search(r'\[(\d+\.\d+), [0-9.]+\]', line)
        if m:
            lines.append((float(m.group(1)), line))
    lines.sort(key=lambda t: t[0])
    out, cur = {}, None
    for _, line in lines:
        m = re.search(r'goal (\d+)/\d+ ->', line)
        if m:
            cur = int(m.group(1)) - 1
            continue
        if cur is None:
            continue
        if 'reached in' in line:
            out[cur] = 'reached'
        elif 'STUCK' in line:
            out[cur] = 'stuck'
        elif 'TIMEOUT' in line:
            out[cur] = 'timeout'
    return out


def tilt_deg(p):
    """机体 z 轴与世界 z 轴夹角（度），由四元数算。"""
    qx, qy = float(p['qx']), float(p['qy'])
    return math.degrees(math.acos(max(-1.0, min(1.0, 1 - 2 * (qx * qx + qy * qy)))))


def esdf_min_along(l1_npz, pts):
    """B 样条前方点在 L1 裁片 ESDF 上的最小值（裁片外的点忽略）。"""
    z = np.load(l1_npz)
    esdf = z['esdf'].astype(np.float32)
    best = np.inf
    for dx, dy in pts:
        j = int((dx + CROP_BACK) / CROP_RES)
        i = int((dy + CROP_N * CROP_RES / 2) / CROP_RES)
        if 0 <= i < CROP_N and 0 <= j < CROP_N and np.isfinite(esdf[i, j]):
            best = min(best, float(esdf[i, j]))
    return best


def dir_bytes(d, pattern):
    fs = list(Path(d).glob(pattern))
    return sum(f.stat().st_size for f in fs), len(fs)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T21_cleaning')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episodes', nargs='+', required=True)
    ap.add_argument('--stale', type=float, default=0.5, help='L4 消息最大年龄（s）')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)

    funnel_rows, size_rows = [], []
    for ep in args.episodes:
        E = Path(args.raw_root) / ep
        idx = read_csv(E / 'index.csv')
        pose = {r['frame_id']: r for r in read_csv(E / 'S_state/pose.csv')}
        bsp = {r['frame_id']: r for r in read_csv(E / 'L4_local_plan/bspline_body.csv')}
        outcomes = goal_outcomes(E / '_logs/fly.log') if (E / '_logs/fly.log').exists() else {}
        K = sum(1 for k in next(iter(bsp.values())) if k.startswith('dx')) if bsp else 0
        world = yaml.safe_load(open(E / 'meta.yaml')).get('world', '')
        world = {'floorplan2_dynamic_12': 'floorplan2_dyn12', 'square_dynamic_7': 'square_dyn7',
                 'square_box_dynamic_8': 'square_box_dyn8', 'corridor_dynamic_9': 'corridor_dyn9',
                 # 静态结构与 floorplan3_static 完全相同（parse_world 逐盒比对，ds1 val 用）
                 'floorplan3_dynamic_8': 'floorplan3_static'}.get(world, world)
        tm = TruthMap(WORLD_ROOT / MAPS[world][0]) if world in MAPS else None
        truth_min = {}
        flown_clear = []

        alive = []
        reasons = {}
        esdf_min = {}
        # Q0：仿真器状态损坏 —— 位姿恰为 (0,0,0) 且 odom 速度为 NaN（T23 floorplan1 / T18 g4p4 实测，
        # 损坏前一帧的 target_state 完全正常 ⇒ NaN 来自仿真器无人机插件，不是教师）。之后全部截断。
        glitch_at = None
        odom = {r['frame_id']: r for r in read_csv(E / 'S_state/odom.csv')}
        for r in idx:
            p, o = pose[r['frame_id']], odom.get(r['frame_id'], {})
            if (float(p['x']) == 0.0 and float(p['y']) == 0.0 and float(p['z']) == 0.0) \
                    or any(o.get(k, '') == 'nan' for k in ('vx', 'vy', 'vz')):
                glitch_at = int(r['frame_id']); break
        for r in idx:
            fid = r['frame_id']
            # Q0
            if glitch_at is not None and int(fid) >= glitch_at:
                reasons[fid] = 'Q0_state_glitch'; continue
            # Q1：低空帧（z<0.5 m，T22 square_dyn7 实测下探到 0.03 m 后恢复）只删该帧
            if float(pose[fid]['z']) < 0.5:
                reasons[fid] = 'Q1_low_alt'; continue
            # Q1：姿态异常（倾角 >30°）。10-22 square_box v3 实测无人机翻倒（qx≈-0.47, qy≈0.51），
            # 图像拍到地面/机身 —— 该 episode 当时的验收结论因此作废
            if tilt_deg(pose[fid]) > 30.0:
                reasons[fid] = 'Q1_tilt'; continue
            age_b = float(r['age_bspline']) if r['age_bspline'] not in ('', 'nan') else 9e9
            if r['has_depth'] != '1' or r['has_L1'] != '1' or age_b > args.stale:
                reasons[fid] = 'Q0_incomplete'; continue
            # C4
            if outcomes.get(int(r['goal_id']), 'reached') != 'reached':
                reasons[fid] = 'C4_failed_leg'; continue
            # C8（按 0.25 m 判定，其余阈值只统计）
            m, mt = np.inf, np.inf
            p = pose[fid]
            ux, uy, uyaw = float(p['x']), float(p['y']), float(p['yaw'])
            if tm is not None:
                flown_clear.append(tm.clearance(ux, uy))
            if fid in bsp:
                pts = [(float(bsp[fid][f'dx{k}']), float(bsp[fid][f'dy{k}'])) for k in range(K)]
                m = esdf_min_along(E / f'L1_geometry/local/{int(fid):06d}.npz', pts)
                if tm is not None:
                    c, sn = math.cos(uyaw), math.sin(uyaw)
                    mt = min(tm.clearance(ux + dx * c - dy * sn, uy + dx * sn + dy * c) for dx, dy in pts)
            esdf_min[fid] = m
            truth_min[fid] = mt
            if (tm is not None and mt < 0.25) or (tm is None and m < 0.10):
                reasons[fid] = 'C8_infeasible'; continue
            alive.append(r)

        # C1 + SP（在存活帧上重做位移采样，避免被删帧的 kept 状态带偏）
        last = None
        for r in alive:
            p = pose[r['frame_id']]
            x, y, yaw = float(p['x']), float(p['y']), float(p['yaw'])
            if last is None:
                last = (x, y, yaw); continue
            dd = math.hypot(x - last[0], y - last[1])
            dyaw = abs(math.atan2(math.sin(yaw - last[2]), math.cos(yaw - last[2])))
            if dd >= 0.25:
                last = (x, y, yaw)
            elif dyaw >= math.radians(15):
                if r['low_speed'] == '1' and dyaw < SPIN_YAW:
                    reasons[r['frame_id']] = 'SP_spin'
                else:
                    last = (x, y, yaw)
            else:
                reasons[r['frame_id']] = 'C1_redundant'

        n = len(idx)
        kept = [r for r in idx if r['frame_id'] not in reasons]
        cnt = lambda k: sum(1 for v in reasons.values() if v == k)
        mins = np.array([v for v in esdf_min.values() if np.isfinite(v)])
        row = dict(episode=ep, raw=n,
                   Q0_incomplete=cnt('Q0_incomplete'), Q0_state_glitch=cnt('Q0_state_glitch'), Q1_low_alt=cnt('Q1_low_alt'), Q1_tilt=cnt('Q1_tilt'), C4_failed_leg=cnt('C4_failed_leg'),
                   C8_infeasible=cnt('C8_infeasible'), C1_redundant=cnt('C1_redundant'),
                   SP_spin=cnt('SP_spin'), kept=len(kept),
                   kept_ratio=round(len(kept) / max(n, 1), 4),
                   kept_turning=sum(1 for r in kept if r['is_turning'] == '1'),
                   kept_low_speed=sum(1 for r in kept if r['low_speed'] == '1'),
                   raw_low_speed=sum(1 for r in idx if r['low_speed'] == '1'),
                   c8_source='truth' if tm is not None else 'esdf',
                   flown_min_clear_m=round(float(np.nanmin(flown_clear)), 3) if flown_clear else '',
                   **{f'esdf_lt_{t}': int(np.sum(mins < t)) for t in C8_THRESH},
                   **{f'truth_lt_{t}': int(sum(1 for v in truth_min.values() if v < t)) for t in C8_THRESH})
        funnel_rows.append(row)

        with open(tdir / f'frames_{ep}.csv', 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['frame_id', 'drop_reason', 'esdf_min_bspline', 'truth_min_bspline'])
            for r in idx:
                fid = r['frame_id']
                w.writerow([fid, reasons.get(fid, ''), round(esdf_min.get(fid, float('nan')), 3),
                            round(truth_min.get(fid, float('nan')), 3)])

        # 每层体积
        layers = {
            'L0_rgb': dir_bytes(E / 'L0_sensor/rgb', '*.png'),
            'L0_depth': dir_bytes(E / 'L0_sensor/depth', '*.png'),
            'L1_local': dir_bytes(E / 'L1_geometry/local', '*.npz'),
            'L2_csv': dir_bytes(E / 'L2_dynamic', '*.csv'),
            'L3': dir_bytes(E / 'L3_global_plan', '*'),
            'L4_csv': dir_bytes(E / 'L4_local_plan', '*.csv'),
            'L5_csv': dir_bytes(E / 'L5_control', '*.csv'),
            'S_M_index': (sum(dir_bytes(E / d, '*.csv')[0] for d in ('S_state', 'M_mission'))
                          + (E / 'index.csv').stat().st_size, 0),
        }
        for k, (b, nf) in layers.items():
            size_rows.append(dict(episode=ep, layer=k, files=nf, bytes=b,
                                  kb_per_frame=round(b / 1024 / max(n, 1), 2)))
        print(f"{ep}: raw={n} → kept={len(kept)} ({len(kept) / max(n, 1):.1%}) | "
              + ' '.join(f'{k}={v}' for k, v in row.items() if k not in ('episode', 'raw', 'kept', 'kept_ratio')))

    for name, rows in (('funnel.csv', funnel_rows), ('layer_size.csv', size_rows)):
        with open(tdir / name, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
    print(f'→ {tdir}')


if __name__ == '__main__':
    main()

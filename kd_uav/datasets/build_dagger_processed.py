#!/usr/bin/env python3
"""build_dagger_processed.py — R5-T3 迷你 DAgger 的训练集（2026-12-20）。
基础集（ds1c）每条 episode 以符号链接接入新 processed 目录（不复制、不改动原目录）；影子教师 episode 逐帧重打标签加进 train：
  帧 = 采集器 index.csv 中 kept=1（位移 ≥0.25 m 或 ≥15° 采样）且 has_rgb 的帧
  标签 = 该帧时刻最近一条「不同」教师计划（shadow_plan.npz），年龄 ≤ --max-age（默认 0.6 s）才收，否则丢帧；
         离当前位置最近的计划点起连续 K=10 点 → 当前机体系（shadow_check.relabel，R5-D10）
  学生输入 = M_mission/goal.csv 的机体系目标；位姿 = S_state/pose.csv（同 frame_id）
  ctrl 标签：traj 臂不用，写全零 + mask 0（训练脚本要求文件存在）
用法（conda dbc241；先对每个影子 episode 跑 shadow_check.py --dump）：
  python kd_uav/datasets/build_dagger_processed.py --base data/processed/ds1c --dagger data/raw/dagger_r1 --out data/processed/ds1c_dag1
"""
import argparse
import csv
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from shadow_check import K, load, relabel  # noqa: E402


def rows(p):
    with open(p) as f:
        return {r['frame_id']: r for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='data/processed/ds1c')
    ap.add_argument('--dagger', nargs='+', required=True, help='影子 episode 的父目录（可多个）')
    ap.add_argument('--out', required=True)
    ap.add_argument('--max-age', type=float, default=0.6)
    ap.add_argument('--repeat', type=int, default=1, help='DAgger 帧重复次数（R5-D14 小测试用 4：约占训练集 15%%）')
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    base = list(csv.DictReader(open(Path(args.base) / 'manifest.csv')))
    for m in base:
        link = out / m['episode']
        if not link.exists():
            os.symlink(Path(args.base).resolve() / m['episode'], link)
    fields = (['frame_id', 'timestamp', 'rgb', 'goal_dx_b', 'goal_dy_b', 'goal_dist']
              + [f'd{a}{j}' for j in range(K) for a in 'xyz'] + ['yaw_rate', 'is_turning', 'plan_age'])
    man = list(base)
    stat = []
    for root in args.dagger:
        for E in sorted(p for p in Path(root).iterdir() if p.is_dir() and '.glitch' not in p.name):
            if not (E / 'shadow_plan.npz').exists():
                print('跳过（未 dump）', E); continue
            plans, _ = load(E)
            pt = np.array([t for t, _ in plans])
            idx, goal, pose = rows(E / 'index.csv'), rows(E / 'M_mission/goal.csv'), rows(E / 'S_state/pose.csv')
            outr, n_kept = [], 0
            for fid, ix in idx.items():
                if ix['kept'] != '1' or ix['has_rgb'] != '1' or fid not in goal or fid not in pose:
                    continue
                n_kept += 1
                t = float(ix['timestamp'])
                k = np.where(pt <= t)[0]
                if not len(k) or t - pt[k[-1]] > args.max_age:
                    continue
                p = pose[fid]
                lab = relabel(plans[k[-1]][1], float(p['x']), float(p['y']), float(p['z']), float(p['yaw']))
                g = goal[fid]
                r = dict(frame_id=fid, timestamp=ix['timestamp'], rgb=f'L0_sensor/rgb/{int(fid):06d}.png',
                         goal_dx_b=g['goal_dx_b'], goal_dy_b=g['goal_dy_b'], goal_dist=g['goal_dist'],
                         yaw_rate=ix['yaw_rate'], is_turning=ix['is_turning'], plan_age=f'{t - pt[k[-1]]:.3f}')
                r.update({f'd{a}{j}': f'{lab[j, i]:.4f}' for j in range(K) for i, a in enumerate('xyz')})
                outr.append(r)
            ep = f'train__dagger-{E.name.split("__")[1]}__{E.parent.name}-{E.name.split("__")[-1]}'
            D = out / ep
            D.mkdir(exist_ok=True)
            outr = outr * args.repeat
            with open(D / 'kept_frames.csv', 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(outr)
            n = len(outr)
            np.savez(D / 'ctrl_H10_dt200ms.npz', U=np.zeros((n, 10, 3), np.float32), mask=np.zeros((n, 10), np.uint8),
                     F=np.zeros((n, 10, 2), np.float32))
            man.append(dict(base[0], episode=ep, split='train', family='dagger', variant=f'dagger-{E.name.split("__")[1]}',
                            run=E.name.split('__')[-1], kept=n, turning=sum(r['is_turning'] == '1' for r in outr),
                            batch=3, in_batch1_slots=0, raw=str(E)))
            stat.append((ep, n_kept, n // args.repeat))
            print(f'{ep:45s} kept {n_kept:4d} → labelled {n // args.repeat:4d} (×{args.repeat})')
    with open(out / 'manifest.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(base[0])); w.writeheader(); w.writerows(man)
    print(f'DAgger {len(stat)} eps / {sum(s[2] for s in stat)} 帧（kept {sum(s[1] for s in stat)}）；基础 train '
          f'{sum(int(m["kept"]) for m in base if m["split"] == "train")} 帧')


if __name__ == '__main__':
    main()

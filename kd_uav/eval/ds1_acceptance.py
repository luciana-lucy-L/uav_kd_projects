#!/usr/bin/env python3
"""
ds1_acceptance.py — ds1 每条 episode 的验收（ds1 标准 ②「每条 episode 的采集与验收」表）

先跑 t21_cleaning.py 得到 funnel.csv（Q0 / Q1 / 飞行真值最小离墙），本脚本再补：
  相机频率 ≈30 Hz（_logs/rgb_hz.log 平均）、存帧率 ≥29 帧/s（仿真时间，飞行段：>1 s 空档不计）、深度/L1/L4/L5 覆盖率 100%、
  到达率 ≥2/3（出现 Q0 仿真器损坏的不查）、真值最小离墙 ≥0.25 m、无连续 >30° 倾角（≥30 帧 = 1 s 算连续）、Q0 截断后保留帧 ≥100。
不合格的不删文件夹；按标准顺延编号重采。

用法（conda dbc241）：
  python kd_uav/eval/t21_cleaning.py --exp ds1_batch1 --raw-root data/raw/ds1 --episodes <eps>
  python kd_uav/eval/ds1_acceptance.py --exp ds1_batch1 --episodes <eps>
输出：results/tables/<exp>/acceptance.csv
"""
import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t21_cleaning import goal_outcomes, read_csv, tilt_deg  # noqa: E402


def rgb_hz(log):
    v = [float(x) for x in re.findall(r'average rate: ([0-9.]+)', log.read_text(errors='ignore'))] if log.exists() else []
    return sum(v) / len(v) if v else float('nan')


def max_tilt_run(pose):
    run = best = 0
    for p in pose:
        run = run + 1 if tilt_deg(p) > 30.0 else 0
        best = max(best, run)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', required=True)
    ap.add_argument('--raw-root', default='data/raw/ds1')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episodes', nargs='+', required=True)
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    funnel = {r['episode']: r for r in read_csv(tdir / 'funnel.csv')}

    rows = []
    for ep in args.episodes:
        E = Path(args.raw_root) / ep
        meta = yaml.safe_load(open(E / 'meta.yaml'))
        idx = read_csv(E / 'index.csv')
        pose = read_csv(E / 'S_state/pose.csv')
        f = funnel[ep]
        t = [float(r['timestamp']) for r in idx]
        # 飞行段存帧率：B 样条过期（教师 STUCK）时采集节点按设计不存帧，>1 s 的空档不计入分母
        span = sum(b - a for a, b in zip(t[:-1], t[1:]) if b - a <= 1.0)
        fps = (len(t) - 1) / span if span > 0 else 0.0
        gaps = sum(1 for a, b in zip(t[:-1], t[1:]) if b - a > 1.0)
        cov = meta.get('coverage', {})
        cov_min = min(cov.get(k, 0.0) for k in ('depth', 'l1', 'l4', 'l5'))
        out = goal_outcomes(E / '_logs/fly.log')
        n_goals = meta.get('n_goals') or len(out)
        reached = sum(1 for v in out.values() if v == 'reached')
        clear = float(f['flown_min_clear_m']) if f['flown_min_clear_m'] not in ('', 'nan') else float('nan')
        tilt = max_tilt_run(pose)
        glitch = int(f['Q0_state_glitch'])
        r = dict(episode=ep, frames=len(idx), kept=int(f['kept']),
                 rgb_hz=round(rgb_hz(E / '_logs/rgb_hz.log'), 2), save_fps=round(fps, 2),
                 cov_min=round(cov_min, 4), reached=f'{reached}/{n_goals}',
                 flown_min_clear_m=clear, max_tilt_run=tilt, save_gaps=gaps, q0_glitch_frames=glitch)
        fails = []
        if not r['rgb_hz'] >= 28.5: fails.append('rgb_hz')
        if fps < 29: fails.append('save_fps')
        if cov_min < 0.999: fails.append('coverage')
        # 仿真器 NaN（Q0）后的目标没飞，不算教师到达率；截断前的帧照常用（标准：保留帧 <100 才重采）
        if not glitch and reached * 3 < 2 * n_goals: fails.append('reach<2/3')
        if clear < 0.25: fails.append('collision')      # NaN = 没有有效帧（Q0 起飞即损坏），由 q0_kept 判
        if tilt >= 30: fails.append('tilt')
        if glitch and r['kept'] < 100: fails.append('q0_kept<100')
        r['pass'] = int(not fails)
        r['fail'] = ';'.join(fails)
        rows.append(r)
        print(' '.join(f'{k}={v}' for k, v in r.items()))

    with open(tdir / 'acceptance.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f'pass {sum(r["pass"] for r in rows)}/{len(rows)} → {tdir / "acceptance.csv"}')


if __name__ == '__main__':
    main()

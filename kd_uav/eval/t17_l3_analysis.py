#!/usr/bin/env python3
"""
t17_l3_analysis.py — T17：L3（全局路线）的可用性与代价

读 scripts/run_t17_l3.sh 的 runs.csv + 每条 episode 的 t17_l3.npz，回答：
  1. 可用性：rrt_path 全程收到多少条、多少条不同路线
  2. 是否被执行：飞行轨迹离「当时最新的 rrt_path」多远（中位 / p90）
  3. 代价：gp=on 时教师飞法相对 gp=off 变了多少（Fréchet / DTW），
     以 gp=off 两轮之间的差作为教师自身噪声基线
  4. 路径效率：飞行路径长度 / T24 真值最优路线长度

用法（conda dbc241）：
  python kd_uav/eval/t17_l3_analysis.py --exp T17_l3_global_plan
输出：results/tables/<exp>/metrics.csv、results/figures/<exp>/*.png
"""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from traj_metrics import (discrete_frechet, dist_to_polyline, dtw_mean,  # noqa: E402
                          path_length, resample_arclength)

CFG_ORDER = ['gpoff', 'gp0.1', 'gp0.5', 'gp1.0', 'gp2.0', 'gp5.0']


def load_ep(raw_root, ep):
    f = Path(raw_root) / ep / 't17_l3.npz'
    if not f.exists():
        return None
    z = np.load(f)
    rrt, off = [], 0
    for t, n in zip(z['rrt_t'], z['rrt_len']):
        rrt.append((float(t), z['rrt_pts'][off:off + n, :2]))
        off += n
    return dict(odom=z['odom'], rrt=rrt,
                n_rrt=len(z['stamps_rrt']), n_poly=len(z['stamps_poly']),
                n_bspline=len(z['stamps_bspline']))


def flown_xy(odom, min_z=0.5):
    """只取起飞后（z>0.5 m）的轨迹点。"""
    m = odom[:, 3] > min_z
    return odom[m][:, :3]  # t, x, y


def rrt_deviation(txy, rrt):
    """每个 odom 点到「该时刻最新一条 rrt_path」的距离。"""
    if not rrt:
        return np.array([])
    ts = np.array([t for t, _ in rrt])
    out = []
    for t, x, y in txy:
        k = np.searchsorted(ts, t, side='right') - 1
        if k < 0:
            continue
        out.append(dist_to_polyline([[x, y]], rrt[k][1])[0])
    return np.array(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T17_l3_global_plan')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--optimal-csv', default='results/tables/T24_truth_route/routes.csv')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    fdir = Path(args.results_root) / 'figures' / args.exp
    fdir.mkdir(parents=True, exist_ok=True)

    optimal = defaultdict(float)
    with open(args.optimal_csv) as f:
        for r in csv.DictReader(f):
            if r['optimal_m']:
                optimal[r['map']] += float(r['optimal_m'])

    runs = list(csv.DictReader(open(tdir / 'runs.csv')))
    eps = {}
    for r in runs:
        e = load_ep(args.raw_root, r['episode'])
        if e is not None:
            eps[r['episode']] = (r, e)

    # 每张图 gp=off 第 1 轮作为参照轨迹
    ref = {}
    for ep, (r, e) in eps.items():
        if r['cfg'] == 'gpoff' and r['run'] == '1':
            ref[r['map']] = resample_arclength(flown_xy(e['odom'])[:, 1:])

    rows = []
    for ep, (r, e) in sorted(eps.items()):
        txy = flown_xy(e['odom'])
        xy = txy[:, 1:]
        L = path_length(resample_arclength(xy, 0.05))
        dev = rrt_deviation(txy, e['rrt'])
        rs = resample_arclength(xy)
        fr = dtw = ''
        if r['map'] in ref and len(rs) > 2 and not (r['cfg'] == 'gpoff' and r['run'] == '1'):
            fr = round(discrete_frechet(rs, ref[r['map']]), 2)
            dtw = round(dtw_mean(rs, ref[r['map']]), 2)
        dur = float(txy[-1, 0] - txy[0, 0]) if len(txy) > 1 else 0.0
        rows.append(dict(
            map=r['map'], cfg=r['cfg'], run=r['run'], episode=ep,
            reached=r['reached'], n_goals=r['n_goals'], traj_ok=r['traj_ok'],
            collision_replan=r['collision_replan'], minsnap_notfound=r['minsnap_notfound'],
            path_m=round(L, 1), flight_s=round(dur, 1),
            efficiency=round(L / optimal[r['map']], 3) if optimal[r['map']] else '',
            rrt_msgs=e['n_rrt'], rrt_distinct=len(e['rrt']),
            rrt_hz=round(e['n_rrt'] / dur, 1) if dur > 0 else '',
            dev_rrt_med_m=round(float(np.median(dev)), 2) if len(dev) else '',
            dev_rrt_p90_m=round(float(np.percentile(dev, 90)), 2) if len(dev) else '',
            frechet_vs_off_m=fr, dtw_vs_off_m=dtw))

    with open(tdir / 'metrics.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)

    # 汇总打印：每图 × 配置
    print(f"{'map':18s} {'cfg':6s} {'reached':>8s} {'path':>6s} {'eff':>5s} {'rrt#':>6s} {'distinct':>8s} "
          f"{'dev_med':>7s} {'Fréchet':>8s} {'DTW':>5s}")
    for m in sorted({r['map'] for r in rows}):
        for c in CFG_ORDER:
            sel = [r for r in rows if r['map'] == m and r['cfg'] == c]
            if not sel:
                continue
            def col(k):
                v = [float(r[k]) for r in sel if r[k] != '']
                return f"{np.mean(v):.2f}" if v else '-'
            print(f"{m:18s} {c:6s} {'/'.join(r['reached'] for r in sel):>8s} {col('path_m'):>6s} "
                  f"{col('efficiency'):>5s} {col('rrt_msgs'):>6s} {col('rrt_distinct'):>8s} "
                  f"{col('dev_rrt_med_m'):>7s} {col('frechet_vs_off_m'):>8s} {col('dtw_vs_off_m'):>5s}")

    # 图：每张图一行，每个配置一格，叠画两轮轨迹 + 最后一条 rrt_path
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    for m in sorted({r['map'] for r in rows}):
        fig, axs = plt.subplots(1, len(CFG_ORDER), figsize=(3.2 * len(CFG_ORDER), 3.6), sharex=True, sharey=True)
        for ax, c in zip(axs, CFG_ORDER):
            for ep, (r, e) in eps.items():
                if r['map'] != m or r['cfg'] != c:
                    continue
                xy = flown_xy(e['odom'])[:, 1:]
                ax.plot(xy[:, 0], xy[:, 1], lw=1.2, label=f"r{r['run']} {r['reached']}/6")
                for _, p in e['rrt'][-1:]:
                    ax.plot(p[:, 0], p[:, 1], 'k--', lw=0.8)
            if m in ref:
                ax.plot(ref[m][:, 0], ref[m][:, 1], color='0.75', lw=3, zorder=0)
            ax.set_title(c, fontsize=10); ax.legend(fontsize=7); ax.set_aspect('equal')
        fig.suptitle(f'{m}: flown (color) vs gp=off r1 (grey) vs last rrt_path (dashed)', fontsize=10)
        fig.tight_layout(); fig.savefig(fdir / f'traj_{m}.png', dpi=110); plt.close(fig)
    print(f'→ {tdir / "metrics.csv"}, {fdir}')


if __name__ == '__main__':
    main()

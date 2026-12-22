#!/usr/bin/env python3
"""eb_select_holdout.py — E-b′ 同族留出集选择（41_diagnostics §6.4，2026-12-07 冻结）
覆盖率 = 一条 episode 的航迹点（水平速度 > 0.2 m/s，每 5 帧取 1）中，0.5 m 内且航向差 < 30° 处
         有其他 episode 航迹点的比例（同一张地图上算）。
留出：floorplan2-static ∪ floorplan2-dyn12 中覆盖率最低 3 条（lo）+ 其余随机 3 条（hi，rng 0）。
用法（conda dbc241）：
  python kd_uav/eval/eb_select_holdout.py --exp eb_holdout
输出：results/tables/<exp>/{holdout_lo.txt, holdout_hi.txt, holdout_all.txt, coverage.csv}
⚠️ 已知缺陷（2026-12-07）：候选取自 raw 目录，未按 processed manifest 过滤；当晚选出的 6 条中 dyn12__r06、static__r18
   不在 manifest（未过验收）。实际有效留出见 holdout_{hi,lo}_eff.txt。默认参数保持当晚行为以便复现；
   新实验加 --manifest data/processed/ds1/manifest.csv（只取 manifest 中的 episode），--n 每组条数。
   E-b″（2026-12-08）：python kd_uav/eval/eb_select_holdout.py --exp eb2_holdout --manifest data/processed/ds1/manifest.csv --n 4
"""
import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

R_M, HD = 0.5, np.deg2rad(30)


def track(ep):
    o = pd.read_csv(Path(ep) / 'S_state' / 'odom.csv')
    o = o[np.hypot(o.vx, o.vy) > 0.2]
    return o[['x', 'y']].values[::5], np.arctan2(o.vy, o.vx).values[::5]


def coverage(q, others):
    xy = np.vstack([o[0] for o in others])
    hd = np.concatenate([o[1] for o in others])
    hits = cKDTree(xy).query_ball_point(q[0], R_M)
    return float(np.mean([any(abs(np.angle(np.exp(1j * (q[1][i] - hd[j])))) < HD for j in h)
                          for i, h in enumerate(hits)]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='eb_holdout')
    ap.add_argument('--raw', default='data/raw/ds1')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--manifest', default=None, help='只取该 manifest 中的 episode（默认不过滤，复现 12-07）')
    ap.add_argument('--n', type=int, default=3, help='低/高覆盖组各取几条')
    args = ap.parse_args()

    eps = sorted(glob.glob(f'{args.raw}/train__floorplan2-static__r*') + glob.glob(f'{args.raw}/train__floorplan2-dyn12__r*'))
    if args.manifest:
        ok = set(pd.read_csv(args.manifest).episode)
        eps = [e for e in eps if Path(e).name in ok]
    T = {Path(e).name: track(e) for e in eps}
    names = list(T)
    cov0 = {n: coverage(T[n], [T[k] for k in names if k != n]) for n in names}
    order = sorted(names, key=cov0.get)
    lo = order[:args.n]
    rest = order[args.n:]
    hi = [rest[i] for i in sorted(np.random.default_rng(0).choice(len(rest), args.n, replace=False))]
    held = lo + hi
    keep = [k for k in names if k not in held]
    # 覆盖率按最终训练集（不含任何留出 episode）重算
    rows = [dict(episode=n, group='lo' if n in lo else 'hi' if n in hi else 'train',
                 cov_vs_all_others=round(cov0[n], 3),
                 cov_vs_final_train=round(coverage(T[n], [T[k] for k in keep if k != n]), 3)) for n in names]
    out = Path(args.results_root) / 'tables' / args.exp
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).sort_values(['group', 'cov_vs_final_train']).to_csv(out / 'coverage.csv', index=False)
    for name, lst in [('lo', lo), ('hi', hi), ('all', held)]:
        (out / f'holdout_{name}.txt').write_text('\n'.join(lst) + '\n')
    for r in rows:
        if r['group'] != 'train':
            print(r)
    print('→', out)


if __name__ == '__main__':
    main()

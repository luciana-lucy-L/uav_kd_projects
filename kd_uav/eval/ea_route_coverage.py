#!/usr/bin/env python3
"""ea_route_coverage.py — E-a′ 任务腿的真值最优路线被 floorplan2 训练航迹覆盖的比例（41_diagnostics §6.4 措辞约束）
覆盖口径同 eb_select_holdout.py：0.5 m 内且航向差 < 30° 有训练航迹点（static + dyn12 全部训练 episode）。
用法（conda dbc241）：python kd_uav/eval/ea_route_coverage.py
输出：results/tables/ea_route_coverage/legs.csv
"""
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eb_select_holdout import HD, R_M, track  # noqa: E402
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import MAPS, TruthMap  # noqa: E402

man = set(pd.read_csv('data/processed/ds1/manifest.csv').episode)
eps = [e for e in glob.glob('data/raw/ds1/train__floorplan2-*') if Path(e).name in man]
T = [track(e) for e in eps]
xy = np.vstack([t[0] for t in T]); hd = np.concatenate([t[1] for t in T]); kd = cKDTree(xy)
tm = TruthMap(WORLD_ROOT / MAPS['floorplan2_static'][0])
rows = []
for leg in yaml.safe_load(open('configs/eval/ea_seen_site_tasks.yaml'))['legs']:
    r = tm.route(tuple(leg['start']), tuple(leg['goal']))[1]
    d = np.diff(r, axis=0); h = np.arctan2(d[:, 1], d[:, 0]); q = r[:-1]
    hits = kd.query_ball_point(q, R_M)
    cov = np.mean([any(abs(np.angle(np.exp(1j * (h[i] - hd[j])))) < HD for j in hh) for i, hh in enumerate(hits)])
    pos = np.mean([len(hh) > 0 for hh in hits])
    rows.append(dict(leg=leg['leg'], route_cov_same_heading=round(float(cov), 2), route_cov_any_heading=round(float(pos), 2),
                     ratio=round(leg['optimal_m'] / leg['straight_m'], 2)))
out = Path('results/tables/ea_route_coverage'); out.mkdir(parents=True, exist_ok=True)
pd.DataFrame(rows).to_csv(out / 'legs.csv', index=False)
print(pd.DataFrame(rows).to_string(index=False), f'\n训练 episode {len(eps)} 条 →', out)

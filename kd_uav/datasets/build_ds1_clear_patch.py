#!/usr/bin/env python3
"""
build_ds1_clear_patch.py — R6 计划二 M1（几何安全损失）的训练期标签（2026-12-26，R6-D11）

每个保留帧：以教师位姿（raw S_state/pose.csv，按时间最近）为原点、机头为 +x，在机体系
x, y ∈ [−3.2, 3.2) m、0.1 m 网格（64×64）上采样真值地图（TruthMap：world 文件静态 box，
不含动态障碍）的「到最近障碍距离」（m）。行 i ↔ x_b = −3.2 + (i+0.5)·0.1，列 j ↔ y_b 同理。
只作训练期损失的查表（CLAUDE.md 规则 5），学生部署不使用。
输出：<processed>/<ep>/clear64.npy  float16 (N, 64, 64)，行序 = kept_frames.csv
用法（conda dbc241）：python kd_uav/datasets/build_ds1_clear_patch.py --processed data/processed/ds1c
"""
import argparse
import csv
import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.eval.t24_truth_route import RES, TruthMap  # noqa: E402

WORLDS = '/home/l/catkin_ws/src/uav_simulator/worlds'
N, HALF = 64, 3.2
C = -HALF + (np.arange(N) + 0.5) * (2 * HALF / N)   # 机体系网格中心
_TM = {}


def tmap(world):
    p = glob.glob(f'{WORLDS}/*/{world}.world')[0]
    if p not in _TM:
        _TM[p] = TruthMap(Path(p))
    return _TM[p]


def patches(tm, X, Y, W):
    xb, yb = np.meshgrid(C, C, indexing='ij')            # (64,64)：行 = x_b，列 = y_b
    c, s = np.cos(W)[:, None, None], np.sin(W)[:, None, None]
    wx = X[:, None, None] + c * xb - s * yb
    wy = Y[:, None, None] + s * xb + c * yb
    # 世界 (x, y) → 网格 (行 i 对应 y，列 j 对应 x)，双线性
    fi = (wy - tm.y0) / RES - 0.5
    fj = (wx - tm.x0) / RES - 0.5
    d = ndimage.map_coordinates(tm.dist, [fi.ravel(), fj.ravel()], order=1, mode='nearest')
    return d.reshape(len(X), N, N).astype(np.float16)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--processed', default='data/processed/ds1c')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    man = list(csv.DictReader(open(Path(a.processed) / 'manifest.csv')))
    for m in man:
        out = Path(a.processed) / m['episode'] / 'clear64.npy'
        if out.exists() and not a.force:
            continue
        raw = Path(m['raw'])
        rows = list(csv.DictReader(open(Path(a.processed) / m['episode'] / 'kept_frames.csv')))
        P = pd.read_csv(raw / 'S_state/pose.csv')
        ts = np.array([float(r['timestamp']) for r in rows])
        i = np.clip(np.searchsorted(P.timestamp.values, ts), 0, len(P) - 1)
        world = yaml.safe_load(open(raw / 'meta.yaml'))['world']
        D = patches(tmap(world), P.x.values[i], P.y.values[i], P.yaw.values[i])
        np.save(out, D)
        print(m['episode'], D.shape, 'center clear p50 %.2f' % float(np.median(D[:, N // 2, N // 2])))


if __name__ == '__main__':
    main()

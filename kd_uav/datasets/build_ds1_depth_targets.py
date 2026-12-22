#!/usr/bin/env python3
"""build_ds1_depth_targets.py — R5-T2 深度辅助损失的训练目标（2026-12-20）。
每个保留帧：L0_sensor/depth/<同名>.png（uint16 毫米）→ 0 值记为 5 m（D0 核查：0 = 超出 5 m 量程，非无效）
→ 裁到 [0, 5] m → 按 7×7 网格（MobileNetV2 224 输入的最后特征图尺寸）每格取 10% 分位（对近障敏感）→ ÷5 归一化。
输出 <processed>/<ep>/depth7.npy（float16，(N,7,7)，行序同 kept_frames.csv）。深度只作训练期标签（CLAUDE.md 规则 4、5）。
用法（conda dbc241）：python kd_uav/datasets/build_ds1_depth_targets.py --processed data/processed/ds1c [--split train]
"""
import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

G, DMAX, Q = 7, 5.0, 10


def target(png):
    a = cv2.imread(str(png), cv2.IMREAD_UNCHANGED).astype(np.float32) / 1000.0
    a[a <= 0] = DMAX
    a = np.minimum(a, DMAX)
    H, W = a.shape
    out = np.empty((G, G), np.float32)
    for i in range(G):
        for j in range(G):
            out[i, j] = np.percentile(a[i * H // G:(i + 1) * H // G, j * W // G:(j + 1) * W // G], Q)
    return out / DMAX


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--processed', default='data/processed/ds1c')
    ap.add_argument('--split', default='train')
    args = ap.parse_args()
    man = [m for m in csv.DictReader(open(Path(args.processed) / 'manifest.csv')) if m['split'] == args.split]
    n = 0
    for m in man:
        D = Path(args.processed) / m['episode']
        if (D / 'depth7.npy').exists():
            n += len(np.load(D / 'depth7.npy')); continue
        rows = list(csv.DictReader(open(D / 'kept_frames.csv')))
        T = np.stack([target(Path(m['raw']) / r['rgb'].replace('/rgb/', '/depth/')) for r in rows]).astype(np.float16)
        np.save(D / 'depth7.npy', T)
        n += len(T)
    print(f'{len(man)} episodes, {n} frames → depth7.npy')


if __name__ == '__main__':
    main()

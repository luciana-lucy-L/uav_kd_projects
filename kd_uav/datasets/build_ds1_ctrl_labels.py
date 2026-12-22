#!/usr/bin/env python3
"""
build_ds1_ctrl_labels.py — R2 CtrlKD / BC / JointKD 的 L5 控制层标签（2026-12-08，R2-D2 见 results/figures/r2_arms/decisions.md）

对 data/processed/ds1/<ep>/kept_frames.csv 的每一帧（时刻 t，行序与 rgb224.npy 一致）：
  U[k] = 教师 L5 target_state 在 t + k·DT 的 [v_fwd, v_lat, yaw_rate]，k = 0..H-1（DT = 0.2 s，H = 10 ⇒ 2 s）
  - v_fwd / v_lat：target_state 的世界系速度 (vx_w, vy_w) 旋转到 **t 时刻**机体系（S_state/pose.csv 的 yaw，
    与 L4 bspline_body 同一参考系），这样积分 U 就得到 t 时刻机体系下的路径，可与 L4 路点、实际航迹直接比
  - yaw_rate：用 target_state.yaw 解缠后差分（原始 yaw_rate 列在起飞时有 6.29 的跳变）
  - 超出 episode 末尾的步：按末值保持（悬停），mask 记 0
另存 F[j] = 实际飞过的未来位移（S_state/pose，t 时刻机体系）在 t + j·DT，j = 1..H —— 各臂共用的中立离线真值。
输出：data/processed/ds1/<ep>/ctrl_H10_dt200ms.npz：U (N,H,3) float32, mask (N,H) uint8, F (N,H,2) float32
用法（conda dbc241）：python kd_uav/datasets/build_ds1_ctrl_labels.py
"""
import argparse
import csv
from pathlib import Path

import numpy as np
import pandas as pd

H, DT = 10, 0.2


def build(proc_dir, raw_dir):
    kf = pd.read_csv(proc_dir / 'kept_frames.csv')
    ts = pd.read_csv(raw_dir / 'L5_control/target_state.csv')
    # 原始 target_state 偶有重复时间戳（square-dyn7 r11 第 1662/1663 行），差分会除零 ⇒ 去重保留首条（2026-12-08）
    ts = ts.drop_duplicates('timestamp', keep='first').reset_index(drop=True)
    po = pd.read_csv(raw_dir / 'S_state/pose.csv')
    t_ts, t_po = ts.timestamp.values, po.timestamp.values
    yaw_cmd = np.unwrap(ts.yaw.values)
    yr = np.gradient(yaw_cmd, t_ts)
    yaw_now = np.interp(kf.timestamp.values, t_po, np.unwrap(po.yaw.values))
    N = len(kf)
    U = np.zeros((N, H, 3), np.float32)
    M = np.zeros((N, H), np.uint8)
    F = np.zeros((N, H, 2), np.float32)
    for i, (t0, yw) in enumerate(zip(kf.timestamp.values, yaw_now)):
        c, s = np.cos(yw), np.sin(yw)
        tq = t0 + DT * np.arange(H)
        M[i] = tq <= t_ts[-1]
        tq = np.minimum(tq, t_ts[-1])
        vx, vy = np.interp(tq, t_ts, ts.vx_w.values), np.interp(tq, t_ts, ts.vy_w.values)
        U[i, :, 0], U[i, :, 1] = c * vx + s * vy, -s * vx + c * vy
        U[i, :, 2] = np.interp(tq, t_ts, yr)
        tf = np.minimum(t0 + DT * np.arange(1, H + 1), t_po[-1])
        x0, y0 = np.interp(t0, t_po, po.x.values), np.interp(t0, t_po, po.y.values)
        dx, dy = np.interp(tf, t_po, po.x.values) - x0, np.interp(tf, t_po, po.y.values) - y0
        F[i, :, 0], F[i, :, 1] = c * dx + s * dy, -s * dx + c * dy
    U[..., 2] = np.clip(U[..., 2], -2.0, 2.0)
    assert np.isfinite(U).all() and np.isfinite(F).all(), proc_dir
    np.savez_compressed(proc_dir / f'ctrl_H{H}_dt{int(DT * 1000)}ms.npz', U=U, mask=M, F=F)
    return N, float(np.abs(U[..., 1]).mean()), float(U[..., 0].mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--processed', default='data/processed/ds1')
    args = ap.parse_args()
    P = Path(args.processed)
    for m in csv.DictReader(open(P / 'manifest.csv')):
        n, lat, fwd = build(P / m['episode'], Path(m['raw']))
        print(f"{m['episode']}: {n} frames, mean v_fwd {fwd:.2f}, mean |v_lat| {lat:.2f}")


if __name__ == '__main__':
    main()

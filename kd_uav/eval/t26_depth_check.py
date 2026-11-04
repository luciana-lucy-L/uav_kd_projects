#!/usr/bin/env python3
"""
t26_depth_check.py — 深度图内容检查（T26）

分层采集的 L0_sensor/depth（16UC1 毫米，采集端 NaN/inf → 0）是否可信：
  1. 配对：rgb / depth 帧数、index.csv has_depth
  2. 0 值：按图像上 / 中 / 下三带统计；中心行上的 0 是「远」还是「缺失」
  3. 几何：中心行（v=240，相机水平视线）测量深度 vs 真值地图射线投射深度
     （相机 = 机体 + 前 0.09 m，quadcopter.urdf；内参 fx=554.25, cx=320.5，mapping_param.yaml）
  4. 时间对齐：每帧在 ±6° 内找使误差最小的偏航修正 δ，δ 对 yaw_rate 回归 ⇒ 深度相对位姿的时延

只取 T21 未判 Q0/Q1 的帧（状态可信、近水平），每 STRIDE 帧取 1。
真值地图不含动态障碍 ⇒ 几何误差只在静态图上解读；动态图里「测得比真值近」的比例即动态障碍占比。

用法（conda dbc241）：
  python kd_uav/eval/t26_depth_check.py --exp T26_depth_check --episodes <ep> ...
输出：results/tables/<exp>/summary.csv、results/figures/<exp>/{samples_<ep>.png, zero_rows.png, lag.png}
"""
import argparse
import csv
import math
import sys
from pathlib import Path

import numpy as np
import yaml
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t13_map_geometry import WORLD_ROOT  # noqa: E402
from t24_truth_route import MAPS, TruthMap  # noqa: E402
from t25_l3_offline import ALIAS  # noqa: E402

FX, CX, CY = 554.254691191187, 320.5, 240.5
CAM_FWD, CAM_UP = 0.09, 0.095
RES = 0.05
COLS = np.arange(4, 640, 8)
STRIDE = 10
NEAR_MAX, FAR_MIN = 4.8, 5.2        # 真值射线 <4.8 m 视为「应有读数」，>5.2 m 视为「超量程」
SHIFTS = np.deg2rad(np.arange(-6, 6.01, 0.5))


class SliceMap:
    """相机高度处的 2D 占据（不膨胀），供射线投射。"""

    def __init__(self, tm, h):
        self.x0, self.y0 = tm.x0, tm.y0
        self.W = int(tm.W * 0.1 / RES)
        self.H = int(tm.H * 0.1 / RES)
        occ = np.zeros((self.H, self.W), dtype=bool)
        for cx, cy, cz, ax, ay, sz in tm.boxes:
            if not (cz - sz / 2 <= h <= cz + sz / 2):
                continue
            j0, i0 = int((cx - ax / 2 - self.x0) / RES), int((cy - ay / 2 - self.y0) / RES)
            j1, i1 = int((cx + ax / 2 - self.x0) / RES), int((cy + ay / 2 - self.y0) / RES)
            occ[max(i0, 0):i1 + 1, max(j0, 0):j1 + 1] = True
        self.occ = occ

    def cast(self, x, y, ang, rmax=10.0):
        """ang: (N,) 世界系方向；返回 (N,) 射程（未命中 = inf）。"""
        r = np.arange(0, rmax, RES / 2)
        xs = x + np.outer(np.cos(ang), r)
        ys = y + np.outer(np.sin(ang), r)
        j = ((xs - self.x0) / RES).astype(int)
        i = ((ys - self.y0) / RES).astype(int)
        inside = (i >= 0) & (i < self.H) & (j >= 0) & (j < self.W)
        hit = np.zeros_like(inside)
        hit[inside] = self.occ[i[inside], j[inside]]
        first = np.where(hit.any(1), hit.argmax(1), -1)
        return np.where(first >= 0, r[np.maximum(first, 0)], np.inf)


def roll_pitch(qx, qy, qz, qw):
    roll = math.atan2(2 * (qw * qx + qy * qz), 1 - 2 * (qx * qx + qy * qy))
    pitch = math.asin(max(-1.0, min(1.0, 2 * (qw * qy - qz * qx))))
    return roll, pitch


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='T26_depth_check')
    ap.add_argument('--raw-root', default='data/raw')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--episodes', nargs='+', required=True)
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    fdir = Path(args.results_root) / 'figures' / args.exp
    tdir.mkdir(parents=True, exist_ok=True); fdir.mkdir(parents=True, exist_ok=True)
    clean = Path(args.results_root) / 'tables/T21_cleaning'

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    bearing = np.arctan2(CX - COLS, FX)              # 左正
    summary, zero_rows, lag_pts = [], {}, []
    for ep in args.episodes:
        E = Path(args.raw_root) / ep
        world = yaml.safe_load(open(E / 'meta.yaml'))['world']
        world = ALIAS.get(world, world)
        idx = list(csv.DictReader(open(E / 'index.csv')))
        pose = {r['frame_id']: r for r in csv.DictReader(open(E / 'S_state/pose.csv'))}
        drop = {r['frame_id']: r['drop_reason'] for r in csv.DictReader(open(clean / f'frames_{ep}.csv'))}
        n_rgb = len(list((E / 'L0_sensor/rgb').glob('*.png')))
        n_dep = len(list((E / 'L0_sensor/depth').glob('*.png')))
        tm = TruthMap(WORLD_ROOT / MAPS[world][0]) if world in MAPS else None
        sm = SliceMap(tm, 1.0 + CAM_UP) if tm is not None else None

        use = [r for r in idx if r['has_depth'] == '1' and not drop.get(r['frame_id'], '').startswith(('Q0', 'Q1'))]
        use = use[::STRIDE]
        zr, err, n_valid_near, n_zero_near, n_zero_far, n_valid_far, n_closer = [], [], 0, 0, 0, 0, 0
        n_zero_c, n_c, n_sat = 0, 0, 0
        samples = []
        for r in use:
            fid = r['frame_id']
            d = np.asarray(Image.open(E / f'L0_sensor/depth/{int(fid):06d}.png'), dtype=np.float32) / 1000.0
            zr.append((d == 0).mean(1))
            row = d[238:243, COLS]
            meas = np.nanmedian(np.where(row > 0, row, np.nan), 0) if (row > 0).any() else np.zeros(len(COLS))
            meas = np.nan_to_num(meas, nan=0.0)
            n_c += meas.size; n_zero_c += int((meas == 0).sum()); n_sat += int((meas > 4.9).sum())
            if sm is None:
                continue
            p = pose[fid]
            ro, pi = roll_pitch(*(float(p[k]) for k in ('qx', 'qy', 'qz', 'qw')))
            if max(abs(ro), abs(pi)) > math.radians(3):
                continue
            yaw = float(p['yaw'])
            cx_ = float(p['x']) + CAM_FWD * math.cos(yaw)
            cy_ = float(p['y']) + CAM_FWD * math.sin(yaw)
            rng = sm.cast(cx_, cy_, yaw + bearing)
            exp_ = rng * np.cos(bearing)
            near, far = exp_ < NEAR_MAX, exp_ > FAR_MIN
            v = meas > 0
            n_valid_near += int((near & v).sum()); n_zero_near += int((near & ~v).sum())
            n_zero_far += int((far & ~v).sum()); n_valid_far += int((far & v).sum())
            ok = near & v
            e = meas[ok] - exp_[ok]
            n_closer += int((e < -0.3).sum())
            err.extend(np.abs(e).tolist())
            # 时间对齐：偏航修正 δ
            if ok.sum() > 20 and r['yaw_rate'] not in ('', 'nan'):
                best = []
                for s in SHIFTS:
                    ex2 = sm.cast(cx_, cy_, yaw + s + bearing) * np.cos(bearing)
                    m2 = (ex2 < NEAR_MAX) & v
                    best.append(np.median(np.abs(meas[m2] - ex2[m2])) if m2.sum() > 20 else np.inf)
                if np.isfinite(min(best)):
                    lag_pts.append((world, float(r['yaw_rate']), float(SHIFTS[int(np.argmin(best))])))
            if len(samples) < 4 and len(use) > 4 and use.index(r) % (len(use) // 4) == 0:
                samples.append((fid, d, meas, exp_))

        zero_rows[ep] = np.mean(zr, 0) if zr else None
        Z = np.mean(zr, 0) if zr else np.full(480, np.nan)
        q = lambda v, p: round(float(np.percentile(v, p)), 3) if len(v) else ''
        nn = n_valid_near + n_zero_near
        summary.append(dict(
            episode=ep, world=world, n_rgb=n_rgb, n_depth=n_dep, frames_checked=len(use),
            zero_all=round(float(Z.mean()), 3), zero_top=round(float(Z[:160].mean()), 3),
            zero_mid=round(float(Z[160:320].mean()), 3), zero_bot=round(float(Z[320:].mean()), 3),
            center_zero=round(n_zero_c / max(n_c, 1), 3), center_sat_4p9=round(n_sat / max(n_c, 1), 3),
            near_valid=round(n_valid_near / nn, 3) if nn else '',
            far_zero=round(n_zero_far / (n_zero_far + n_valid_far), 3) if n_zero_far + n_valid_far else '',
            abs_err_med=q(err, 50), abs_err_p90=q(err, 90),
            within_0p2=round(float(np.mean(np.array(err) < 0.2)), 3) if err else '',
            closer_than_truth=round(n_closer / max(len(err), 1), 3) if err else ''))
        print(summary[-1])

        if samples:
            fig, axs = plt.subplots(3, len(samples), figsize=(3.6 * len(samples), 7.5))
            axs = np.atleast_2d(axs).reshape(3, -1)
            for k, (fid, d, meas, exp_) in enumerate(samples):
                axs[0, k].imshow(np.asarray(Image.open(E / f'L0_sensor/rgb/{int(fid):06d}.png')))
                axs[0, k].set_title(f'frame {fid}', fontsize=8)
                axs[1, k].imshow(np.where(d > 0, d, np.nan), cmap='viridis', vmin=0, vmax=5)
                axs[1, k].axhline(240, color='r', lw=0.6)
                axs[2, k].plot(COLS, np.where(meas > 0, meas, np.nan), '.', ms=3, label='depth')
                axs[2, k].plot(COLS, np.where(np.isfinite(exp_), np.minimum(exp_, 8), np.nan), lw=1, label='truth ray')
                axs[2, k].set_ylim(0, 8); axs[2, k].set_xlabel('u (px)', fontsize=8)
                for a in axs[:2, k]:
                    a.axis('off')
            axs[2, 0].legend(fontsize=7); axs[2, 0].set_ylabel('depth (m)')
            fig.suptitle(f'{ep}  (white in depth = 0)', fontsize=9)
            fig.tight_layout(); fig.savefig(fdir / f'samples_{ep}.png', dpi=90); plt.close(fig)

    with open(tdir / 'summary.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader(); w.writerows(summary)

    fig, ax = plt.subplots(figsize=(6, 4))
    for ep, z in zero_rows.items():
        if z is not None:
            ax.plot(z, np.arange(480), lw=0.8, label=ep.split('__', 1)[1])
    ax.invert_yaxis(); ax.set_xlabel('fraction of zero pixels'); ax.set_ylabel('image row v')
    ax.axhline(240, color='k', lw=0.5, ls='--'); ax.legend(fontsize=5)
    fig.tight_layout(); fig.savefig(fdir / 'zero_rows.png', dpi=110); plt.close(fig)

    if lag_pts:
        a = np.array([(yr, dl) for _, yr, dl in lag_pts])
        m = np.abs(a[:, 0]) > 0.05
        slope = float(np.polyfit(a[m, 0], a[m, 1], 1)[0]) if m.sum() > 10 else float('nan')
        fig, ax = plt.subplots(figsize=(5, 4))
        ax.scatter(a[:, 0], np.rad2deg(a[:, 1]), s=4, alpha=0.4)
        ax.set_xlabel('yaw_rate (rad/s)'); ax.set_ylabel('best yaw correction δ (deg)')
        ax.set_title(f'slope ⇒ depth-vs-pose lag ≈ {slope * 1000:.0f} ms (n={len(a)})', fontsize=9)
        fig.tight_layout(); fig.savefig(fdir / 'lag.png', dpi=110); plt.close(fig)
        with open(tdir / 'lag.csv', 'w', newline='') as f:
            w = csv.writer(f); w.writerow(['world', 'yaw_rate', 'delta_rad']); w.writerows(lag_pts)
        print(f'lag slope δ/yaw_rate = {slope:.4f} s  (n={len(a)}, |δ|=0 share {np.mean(a[:, 1] == 0):.2f})')


if __name__ == '__main__':
    main()

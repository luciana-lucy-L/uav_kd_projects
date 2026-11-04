"""
traj_metrics.py — 闭环评价用的轨迹指标（33_ds1_plan.md §8.1）

T17/T22 先用它量「教师 vs 教师」，之后 uav_kd_eval_tools 量「学生 vs 教师」用同一份实现，
保证分子分母同口径。

⛔ 不用逐点欧氏距离：两次飞行时间对不齐（§8.1）。轨迹先按**弧长**重采样，再算 Fréchet / DTW。
"""
import numpy as np


def path_length(xy):
    xy = np.asarray(xy, dtype=float)
    if len(xy) < 2:
        return 0.0
    return float(np.sum(np.linalg.norm(np.diff(xy, axis=0), axis=1)))


def resample_arclength(xy, step=0.25):
    """按弧长等距重采样（去掉悬停时堆积的重复点）。"""
    xy = np.asarray(xy, dtype=float)
    if len(xy) < 2:
        return xy
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] < step:
        return xy[[0, -1]]
    t = np.arange(0.0, s[-1], step)
    return np.stack([np.interp(t, s, xy[:, k]) for k in range(xy.shape[1])], axis=1)


def discrete_frechet(a, b):
    """离散 Fréchet 距离（m）：两条路线「最坏处」相差多远。O(nm)，输入先重采样。"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n, m = len(a), len(b)
    d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    ca = np.full((n, m), np.inf)
    ca[0, 0] = d[0, 0]
    for i in range(1, n):
        ca[i, 0] = max(ca[i - 1, 0], d[i, 0])
    for j in range(1, m):
        ca[0, j] = max(ca[0, j - 1], d[0, j])
    for i in range(1, n):
        for j in range(1, m):
            ca[i, j] = max(min(ca[i - 1, j], ca[i - 1, j - 1], ca[i, j - 1]), d[i, j])
    return float(ca[-1, -1])


def dtw_mean(a, b):
    """DTW 对齐后的**平均**点间距离（m）：两条路线「平均」相差多远。"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n, m = len(a), len(b)
    d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    acc = np.full((n + 1, m + 1), np.inf)
    steps = np.zeros((n + 1, m + 1), dtype=np.int32)
    acc[0, 0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            opts = (acc[i - 1, j], acc[i - 1, j - 1], acc[i, j - 1])
            k = int(np.argmin(opts))
            pi, pj = ((i - 1, j), (i - 1, j - 1), (i, j - 1))[k]
            acc[i, j] = opts[k] + d[i - 1, j - 1]
            steps[i, j] = steps[pi, pj] + 1
    return float(acc[n, m] / steps[n, m])


def dist_to_polyline(pts, poly):
    """每个点到折线的最近距离（m）。"""
    pts, poly = np.asarray(pts, float), np.asarray(poly, float)
    if len(poly) == 1:
        return np.linalg.norm(pts - poly[0], axis=1)
    a, b = poly[:-1], poly[1:]
    ab = b - a
    L2 = np.maximum(np.sum(ab * ab, axis=1), 1e-12)
    ap = pts[:, None, :] - a[None, :, :]
    t = np.clip(np.sum(ap * ab[None], axis=2) / L2[None], 0, 1)
    proj = a[None] + t[..., None] * ab[None]
    return np.min(np.linalg.norm(pts[:, None, :] - proj, axis=2), axis=1)

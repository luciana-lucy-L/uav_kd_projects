#!/usr/bin/env python3
"""
ds1_seq_dataset.py — ds1 时序样本（Omni-View 学生结构：RGB 时序 + 目标向量）

每个样本以一个保留帧（kept_frames.csv）为当前时刻 t，取 raw 全帧里时间戳最接近
t − stride·k（k = T−1 … 0）的帧组成长度 T 的序列；距离 >stride/2 找不到时用最近帧（实测 0.6% 的位置）。
⇒ 只用时间间隔取历史，部署时只需相机缓存，不用位姿（CLAUDE.md 规则 4）。

item['images'] : Tensor(T, 3, 224, 224) float32 [0,1]，按时间先后
item['goal']   : Tensor(3,)  当前帧目标向量 [dx/d, dy/d, min(d,20)/20]（同 ds1_dataset）
item['action'] : Tensor(3,)  L5 target_state [vx_b, vy_b, yaw_rate]（论文 a = [vx, vy, ω]）
item['traj']   : Tensor(K,3) L4 bspline_body

历史帧缩到 224×224 缓存为 data/processed/ds1/<ep>/hist224_s<stride>.npz（uint8 图像 + 每帧的 T 个下标）。
"""
import csv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset

from kd_uav.datasets.ds1_dataset import SIZE, load_episode, read_manifest


def _load(p):
    return cv2.resize(cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB), (SIZE, SIZE),
                      interpolation=cv2.INTER_LINEAR)


def load_history(processed, m, T, stride):
    D = Path(processed) / m['episode']
    cache = D / f'hist224_T{T}_s{int(round(stride * 1000))}ms.npz'
    if cache.exists():
        z = np.load(cache)
        return z['imgs'], z['seq']
    raw = Path(m['raw'])
    with open(raw / 'index.csv') as f:
        idx = list(csv.DictReader(f))
    t = np.array([float(r['timestamp']) for r in idx])
    fid = [r['frame_id'] for r in idx]
    with open(D / 'kept_frames.csv') as f:
        kept = [float(r['timestamp']) for r in csv.DictReader(f)]
    want = np.array([[tk - stride * k for k in range(T - 1, -1, -1)] for tk in kept])   # (N, T) 先后顺序
    j = np.clip(np.searchsorted(t, want), 1, len(t) - 1)
    j = np.where(np.abs(t[j - 1] - want) < np.abs(t[j] - want), j - 1, j)            # 最近帧
    uniq, inv = np.unique(j, return_inverse=True)
    with ThreadPoolExecutor(8) as ex:
        imgs = np.stack(list(ex.map(_load, [raw / f'L0_sensor/rgb/{int(fid[u]):06d}.png' for u in uniq])))
    seq = inv.reshape(j.shape).astype(np.int32)
    np.savez(cache, imgs=imgs, seq=seq)
    return imgs, seq


def load_action(m, frame_ids, win=0.1, clip=3.0):
    """vx_b, vy_b 取 L5 target_state；yaw_rate 不用 L5 那一列——它是 target yaw 相邻消息的差分，
    target yaw 会跳变（实测最大 183 rad/s）。改用无人机实际 yaw（S_state/pose.csv）在 ±win 秒上的中心差分，限幅 ±clip（采集节点 yaw_rate_max）。"""
    with open(Path(m['raw']) / 'L5_control/target_state.csv') as f:
        ts = {r['frame_id']: r for r in csv.DictReader(f)}
    with open(Path(m['raw']) / 'S_state/pose.csv') as f:
        pose = list(csv.DictReader(f))
    t = np.array([float(r['timestamp']) for r in pose])
    y = np.array([float(r['yaw']) for r in pose])
    ok = np.isfinite(y)
    t, y, fid = t[ok], np.unwrap(y[ok]), [r['frame_id'] for r, o in zip(pose, ok) if o]
    pos = {f: i for i, f in enumerate(fid)}
    out = []
    for i in frame_ids:
        k = pos[i]
        a, b = np.searchsorted(t, t[k] - win), min(np.searchsorted(t, t[k] + win), len(t) - 1)
        yr = (y[b] - y[a]) / (t[b] - t[a]) if t[b] - t[a] > win / 2 else 0.0
        out.append([float(ts[i]['vx_b']), float(ts[i]['vy_b']), float(np.clip(yr, -clip, clip))])
    return np.array(out, np.float32)


class Ds1SeqDataset(Dataset):
    def __init__(self, processed, episodes, T=5, stride=0.2):
        man = {m['episode']: m for m in read_manifest(processed)}
        imgs, seqs, goal, traj, act, keys, off = [], [], [], [], [], [], 0
        for e in episodes:
            m = man[e]
            _, g, tr, _, k = load_episode(processed, m)
            im, sq = load_history(processed, m, T, stride)
            imgs.append(im); seqs.append(sq + off); off += len(im)
            goal.append(g); traj.append(tr); keys += k
            act.append(load_action(m, [fid for _, fid in k]))
        self.imgs = np.concatenate(imgs)
        self.seq = np.concatenate(seqs)
        self.goal, self.traj, self.action = np.concatenate(goal), np.concatenate(traj), np.concatenate(act)
        self.keys, self.T = keys, T

    def __len__(self):
        return len(self.keys)

    def __getitem__(self, i):
        return dict(images=torch.from_numpy(self.imgs[self.seq[i]]).permute(0, 3, 1, 2).float() / 255.0,
                    goal=torch.from_numpy(self.goal[i]), action=torch.from_numpy(self.action[i]),
                    traj=torch.from_numpy(self.traj[i]))

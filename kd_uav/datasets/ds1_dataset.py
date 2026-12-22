#!/usr/bin/env python3
"""
ds1_dataset.py — ds1 processed 保留帧（build_ds1_processed.py 输出）的 PyTorch Dataset

item['image'] : Tensor(3, 224, 224) float32 RGB [0,1]（与 v1 学生同一预处理）
item['goal']  : Tensor(3,) float32  [goal_dx_b/d, goal_dy_b/d, min(d, GOAL_CLIP)/GOAL_CLIP]，d = goal_dist（机体系方向 + 距离）
item['traj']  : Tensor(K, 3) float32 L4 bspline_body 的 K 个点 [dx, dy, dz]（m，机体系）
学生输入只有 image + goal（CLAUDE.md 规则 4）；traj 只作标签。

图像首次读取时缩到 224×224 缓存为 data/processed/ds1/<ep>/rgb224.npy（uint8，按 kept_frames.csv 行序），
之后整份读入内存（全部 ~7k 帧 ≈ 1 GB）。
"""
import csv
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset

K = 10
GOAL_CLIP = 20.0
SIZE = 224


def goal_feature(dx_b, dy_b, dist):
    """学生的目标输入 [dx_b/d, dy_b/d, min(d, GOAL_CLIP)/GOAL_CLIP]。训练（load_episode）与部署
    （ros_ws/src/uav_kd_eval_tools/scripts/student_goal_traj_node.py）共用这一份，避免两边口径漂移。
    接受标量或同形状数组；返回 ((..., 3) float32, d)。"""
    d = np.maximum(np.asarray(dist, np.float32), 1e-3)
    g = np.stack([np.asarray(dx_b, np.float32) / d, np.asarray(dy_b, np.float32) / d,
                  np.minimum(d, GOAL_CLIP) / GOAL_CLIP], -1).astype(np.float32)
    return g, d


def read_manifest(processed):
    with open(Path(processed) / 'manifest.csv') as f:
        return list(csv.DictReader(f))


def load_episode(processed, m):
    D = Path(processed) / m['episode']
    with open(D / 'kept_frames.csv') as f:
        rows = list(csv.DictReader(f))
    cache = D / 'rgb224.npy'
    if cache.exists():
        imgs = np.load(cache)
    else:
        imgs = np.stack([cv2.resize(cv2.cvtColor(cv2.imread(str(Path(m['raw']) / r['rgb'])), cv2.COLOR_BGR2RGB),
                                    (SIZE, SIZE), interpolation=cv2.INTER_LINEAR) for r in rows])
        np.save(cache, imgs)
    assert len(imgs) == len(rows), cache
    goal, d = goal_feature(np.array([float(r['goal_dx_b']) for r in rows], np.float32),
                           np.array([float(r['goal_dy_b']) for r in rows], np.float32),
                           np.array([float(r['goal_dist']) for r in rows], np.float32))
    traj = np.array([[[float(r[f'd{a}{j}']) for a in 'xyz'] for j in range(K)] for r in rows], np.float32)
    keys = [(m['episode'], r['frame_id']) for r in rows]
    return imgs, goal, traj, d, keys


class Ds1Dataset(Dataset):
    def __init__(self, processed, episodes):
        man = {m['episode']: m for m in read_manifest(processed)}
        parts = [load_episode(processed, man[e]) for e in episodes]
        self.imgs = np.concatenate([p[0] for p in parts])
        self.goal = np.concatenate([p[1] for p in parts])
        self.traj = np.concatenate([p[2] for p in parts])
        self.goal_dist = np.concatenate([p[3] for p in parts])
        self.keys = [k for p in parts for k in p[4]]

    def __len__(self):
        return len(self.keys)

    def __getitem__(self, i):
        return dict(image=torch.from_numpy(self.imgs[i]).permute(2, 0, 1).float() / 255.0,
                    goal=torch.from_numpy(self.goal[i]), traj=torch.from_numpy(self.traj[i]))

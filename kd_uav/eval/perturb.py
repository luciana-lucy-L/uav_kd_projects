#!/usr/bin/env python3
"""
perturb.py — R3 鲁棒性轴的输入扰动（2026-12-17，R3-D1）。离线评测与部署节点共用同一函数，保证口径一致。

输入：uint8 RGB (H,W,3) 或 (N,H,W,3)，已缩放到模型输入尺寸（SIZE×SIZE）之后施加。
spec：'clean' 或 '<kind>:<level>'，level ∈ {1,2,3}（严重度，仿 ImageNet-C 的分级思路，数值本项目自定）：
  noise    高斯噪声 σ = 0.04 / 0.08 / 0.16（×255）
  blur     高斯模糊 σ = 1 / 2 / 4 px（224 输入）
  dark     亮度乘 0.6 / 0.4 / 0.25
  bright   亮度加 +0.15 / +0.30 / +0.45（×255）
  contrast 向图像均值收缩，保留 0.6 / 0.4 / 0.25
只用 numpy + cv2（部署节点在 ROS 的系统 python 下运行）。
"""
import cv2
import numpy as np

LEVELS = dict(noise=(0.04, 0.08, 0.16), blur=(1.0, 2.0, 4.0), dark=(0.6, 0.4, 0.25), bright=(0.15, 0.30, 0.45),
              contrast=(0.6, 0.4, 0.25))
KINDS = tuple(LEVELS)


def parse(spec):
    if not spec or spec == 'clean':
        return None, 0.0
    kind, lv = spec.split(':')
    return kind, LEVELS[kind][int(lv) - 1]


def apply(img, spec, rng=None):
    kind, a = parse(spec)
    if kind is None:
        return img
    x = img.astype(np.float32) / 255.0
    if kind == 'noise':
        rng = rng if rng is not None else np.random.default_rng()
        x = x + rng.normal(0.0, a, x.shape).astype(np.float32)
    elif kind == 'blur':
        if x.ndim == 4:
            x = np.stack([cv2.GaussianBlur(xi, (0, 0), a) for xi in x])
        else:
            x = cv2.GaussianBlur(x, (0, 0), a)
    elif kind == 'dark':
        x = x * a
    elif kind == 'bright':
        x = x + a
    elif kind == 'contrast':
        m = x.mean(axis=(-3, -2, -1), keepdims=True)
        x = m + (x - m) * a
    else:
        raise ValueError(spec)
    return (np.clip(x, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

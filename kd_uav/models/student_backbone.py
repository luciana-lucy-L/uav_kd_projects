#!/usr/bin/env python3
"""
student_backbone.py

Lightweight CNN visual encoder for the UAV KD student policy.
Uses MobileNetV2 as the backbone (pretrained on ImageNet).

Input : (B, 3, H, W)  float32  RGB  [0, 1]
Output: (B, feat_dim) float32  visual feature vector
"""

import torch
import torch.nn as nn
import torchvision.models as models


class StudentBackbone(nn.Module):
    """
    MobileNetV2 encoder with global average pooling.

    Args:
        pretrained  : load ImageNet weights (default True)
        freeze      : freeze all backbone weights (default False)
        feat_dim    : output feature dimension (1280 for MobileNetV2)
    """

    FEAT_DIM = 1280   # MobileNetV2 last-conv output channels

    def __init__(self, pretrained=True, freeze=False, width_mult=1.0, arch='mnv2'):
        super().__init__()
        # arch（2026-12-17，压缩探针第二轮 R2-D24）：从头训练全部失败 ⇒ 改用 torchvision 自带 ImageNet 权重的小骨干
        if arch == 'shuf05':
            base = models.shufflenet_v2_x0_5(weights=models.ShuffleNet_V2_X0_5_Weights.IMAGENET1K_V1 if pretrained else None)
            self.features = nn.Sequential(base.conv1, base.maxpool, base.stage2, base.stage3, base.stage4, base.conv5)
            self.FEAT_DIM = 1024
            self.pool = nn.AdaptiveAvgPool2d(1)
            if freeze:
                for p in self.features.parameters():
                    p.requires_grad = False
            return
        if arch == 'mnv3s':   # 第二个压缩点（2026-12-18，R2-D31）
            base = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None)
            self.features = base.features
            self.FEAT_DIM = 576
            self.pool = nn.AdaptiveAvgPool2d(1)
            if freeze:
                for p in self.features.parameters():
                    p.requires_grad = False
            return
        assert arch == 'mnv2', arch
        # width_mult（2026-12-17，压缩探针 R2-D19）：torchvision 只有 α=1.0 的 ImageNet 权重；α≠1 必须从头训练
        if pretrained and width_mult != 1.0:
            raise ValueError('torchvision 没有 width_mult≠1.0 的预训练权重；请用 pretrained=False')
        base = models.mobilenet_v2(
            weights=models.MobileNet_V2_Weights.IMAGENET1K_V1 if pretrained else None, width_mult=width_mult
        )
        self.FEAT_DIM = base.last_channel   # α≤1 时仍是 1280
        # Drop the original classifier; keep features + global pool
        self.features = base.features          # (B, 1280, H/32, W/32)
        self.pool     = nn.AdaptiveAvgPool2d(1) # (B, 1280, 1, 1)

        if freeze:
            for p in self.features.parameters():
                p.requires_grad = False

    def forward(self, x, return_map=False):
        m = self.features(x)          # (B, 1280, h, w)
        x = self.pool(m).flatten(1)   # (B, 1280)
        # return_map（2026-12-20，R5-T2 深度辅助）：同时返回池化前特征图（224 输入时 7×7）
        return (x, m) if return_map else x

    @property
    def feat_dim(self):
        return self.FEAT_DIM

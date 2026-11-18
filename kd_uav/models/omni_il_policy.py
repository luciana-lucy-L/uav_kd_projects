#!/usr/bin/env python3
"""
omni_il_policy.py — Omni-View（arXiv:2603.20679）学生结构的 IL 部分（33_ds1_plan §13.1，B 路线：不含 InfoNCE）

  RGB 时序 (B,T,3,H,W) → 共享 image encoder（ResNet18 / MobileNetV2，ImageNet 初始化）→ 图像 embedding 序列
  目标向量 (B,3) → MLP → goal embedding
  逐时间步 图像 emb ⊕ goal emb → LSTM → 最后一步隐状态 z2 → MLP → 输出
输出：action (B,3) [vx_b, vy_b, yaw_rate]（论文）或 traj (B,K,3)（§11.7）
T=1 时即同结构的单帧对照。
"""
import torch
import torch.nn as nn
import torchvision.models as models


def build_encoder(name):
    if name == 'resnet18':
        m = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
        m.fc = nn.Identity()
        return m, 512
    if name == 'mobilenet_v2':
        m = models.mobilenet_v2(weights=models.MobileNet_V2_Weights.IMAGENET1K_V1)
        return nn.Sequential(m.features, nn.AdaptiveAvgPool2d(1), nn.Flatten()), 1280
    raise ValueError(name)


class OmniILPolicy(nn.Module):
    def __init__(self, encoder='resnet18', goal_dim=3, goal_emb=128, hidden=512, out_dim=3, dropout=0.1):
        super().__init__()
        self.encoder, feat = build_encoder(encoder)
        self.goal_enc = nn.Sequential(nn.Linear(goal_dim, goal_emb), nn.ReLU(inplace=True),
                                      nn.Linear(goal_emb, goal_emb), nn.ReLU(inplace=True))
        self.lstm = nn.LSTM(feat + goal_emb, hidden, batch_first=True)
        self.head = nn.Sequential(nn.Linear(hidden, hidden), nn.ReLU(inplace=True), nn.Dropout(dropout),
                                  nn.Linear(hidden, out_dim))

    def forward(self, images, goal):
        B, T = images.shape[:2]
        f = self.encoder(images.flatten(0, 1)).view(B, T, -1)
        g = self.goal_enc(goal)[:, None].expand(B, T, -1)
        z, _ = self.lstm(torch.cat([f, g], -1))
        return self.head(z[:, -1])

    def param_groups(self, lr_enc, lr_rest):
        enc = list(self.encoder.parameters())
        ids = {id(p) for p in enc}
        return [dict(params=enc, lr=lr_enc), dict(params=[p for p in self.parameters() if id(p) not in ids], lr=lr_rest)]

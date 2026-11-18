#!/usr/bin/env python3
"""
goal_traj_policy.py — ds1 学生：前视 RGB + 相对目标向量 → Trajectory Head（§11.7，M=1）

Input : image (B, 3, H, W) [0,1]；goal (B, 3) [dx/d, dy/d, d/20]
Output: (B, K, 3) 机体系路点 [dx, dy, dz]
"""
import torch
import torch.nn as nn

from kd_uav.models.student_backbone import StudentBackbone
from kd_uav.models.trajectory_head import TrajectoryHead


class GoalTrajPolicy(nn.Module):
    def __init__(self, pretrained=True, goal_dim=3, goal_hidden=64, hidden_dim=256, K=10, dropout=0.3):
        super().__init__()
        self.backbone = StudentBackbone(pretrained=pretrained)
        self.goal_enc = nn.Sequential(nn.Linear(goal_dim, goal_hidden), nn.ReLU(inplace=True),
                                      nn.Linear(goal_hidden, goal_hidden), nn.ReLU(inplace=True))
        self.traj_head = TrajectoryHead(feat_dim=self.backbone.feat_dim + goal_hidden,
                                        hidden_dim=hidden_dim, K=K, dropout=dropout)

    def forward(self, image, goal):
        return self.traj_head(torch.cat([self.backbone(image), self.goal_enc(goal)], 1))

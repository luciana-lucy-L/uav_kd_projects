#!/usr/bin/env python3
"""
goal_arm_policy.py — R2 四臂统一学生（2026-12-08；臂定义见 results/figures/r2_arms/decisions.md）

与 GoalTrajPolicy 同一底座：MobileNetV2(ImageNet) + 目标 MLP(3→64) → concat → 头。
  traj 头：K=10 个机体系路点（L4）——与 GoalTrajPolicy.traj_head 结构完全相同
  ctrl 头：H 步 [v_fwd, v_lat, yaw_rate]（L5 target_state，t 时刻机体系，DT=0.2 s）；BC 取 H=1
两个头都是 TrajectoryHead（Linear→ReLU→Dropout→Linear(K·3)），容量一致。
forward 返回 dict(traj=..., ctrl=...)，没挂的头不返回。
"""
import numpy as np
import torch
import torch.nn as nn

from kd_uav.models.student_backbone import StudentBackbone
from kd_uav.models.trajectory_head import TrajectoryHead


class GoalArmPolicy(nn.Module):
    def __init__(self, traj=True, ctrl_H=0, pretrained=True, width=1.0, arch='mnv2', goal_dim=3, goal_hidden=64, hidden_dim=256, K=10, dropout=0.3,
                 depth_aux=False):
        super().__init__()
        self.backbone = StudentBackbone(pretrained=pretrained, width_mult=width, arch=arch)
        self.goal_enc = nn.Sequential(nn.Linear(goal_dim, goal_hidden), nn.ReLU(inplace=True),
                                      nn.Linear(goal_hidden, goal_hidden), nn.ReLU(inplace=True))
        f = self.backbone.feat_dim + goal_hidden
        self.traj_head = TrajectoryHead(feat_dim=f, hidden_dim=hidden_dim, K=K, dropout=dropout) if traj else None
        self.ctrl_head = TrajectoryHead(feat_dim=f, hidden_dim=hidden_dim, K=ctrl_H, dropout=dropout) if ctrl_H else None
        # depth_aux（2026-12-20，R5-T2）：只训练期的深度辅助头，从池化前特征图逐格预测归一化深度（7×7）。
        # 部署不用：train_ds1_arms.py 存 model.pt 时去掉 depth_head.*，部署节点按普通臂加载。
        self.depth_head = nn.Sequential(nn.Conv2d(self.backbone.feat_dim, 64, 1), nn.ReLU(inplace=True),
                                        nn.Conv2d(64, 1, 1)) if depth_aux else None

    def forward(self, image, goal):
        out = {}
        if self.depth_head is not None:
            v, fmap = self.backbone(image, return_map=True)
            out['depth'] = self.depth_head(fmap)[:, 0]          # (B, h, w)
        else:
            v = self.backbone(image)
        z = torch.cat([v, self.goal_enc(goal)], 1)
        if self.traj_head is not None:
            out['traj'] = self.traj_head(z)
        if self.ctrl_head is not None:
            out['ctrl'] = self.ctrl_head(z)
        return out


# ── 臂 → 部署输出（训练、离线评测、部署节点共用；R2-D1/D3） ─────────────────────
ARMS = dict(bc=dict(traj=False, H=1), ctrl=dict(traj=False, H=10), traj=dict(traj=True, H=0), joint=dict(traj=True, H=10),
            trajv=dict(traj=False, H=10))   # R3-D10：L4 路径标签差分成增量序列（L4 知识 + 速度式输出），判别 CtrlKD 扰动脆弱的来源
CTRL_DT = 0.2   # s，L5 序列步长（build_ds1_ctrl_labels.py）
DEPLOY_HEAD = dict(bc='ctrl', ctrl='ctrl', traj='traj', joint='ctrl', trajv='ctrl')   # JointKD 按 20_architecture §3 部署 ctrl 头


def make_arm_model(arm, pretrained=False, width=1.0, arch='mnv2', depth_aux=False):
    a = ARMS[arm]
    return GoalArmPolicy(traj=a['traj'], ctrl_H=a['H'], pretrained=pretrained, width=width, arch=arch, depth_aux=depth_aux)


def ctrl_to_waypoints(U, n=10):
    """U (H,3) = [v_fwd, v_lat, yaw_rate]（t 时刻机体系）→ n 个机体系路点，第 k 个是 (k+1)·CTRL_DT 时刻的位置。
    H < n（BC 的 H=1）时末步速度保持。yaw_rate 不参与：速度已在 t 时刻机体系下表达。"""
    V = np.asarray(U)[:, :2]
    if len(V) < n:
        V = np.vstack([V, np.repeat(V[-1:], n - len(V), 0)])
    P = np.cumsum(V[:n] * CTRL_DT, 0)
    return np.hstack([P, np.zeros((n, 1))]).astype(np.float32)


def arm_waypoints(arm, out, head=None):
    """out = forward 的 dict（单样本，numpy）。返回部署用 (10,3) 机体系路点；ctrl 路点的时间间隔是 CTRL_DT。"""
    head = head or DEPLOY_HEAD[arm]
    if head == 'ctrl1':   # 只用速度序列第 1 步并保持（模拟 BC 的部署接口；G2 判别实验，2026-12-17 R2-D25）
        return ctrl_to_waypoints(np.asarray(out['ctrl'])[:1])
    return out['traj'] if head == 'traj' else ctrl_to_waypoints(out['ctrl'])

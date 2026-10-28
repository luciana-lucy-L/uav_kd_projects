# v1 时期的对比图（历史存档）

v1（2026-06/07）训练与部署阶段的图，**早于本轮所有发现**。

| 文件 | 内容 |
|---|---|
| `compare_ctrl_loss_curves.png` | 各臂的控制 loss 曲线 |
| `compare_offline_ctrl_mse.png` | 离线 Ctrl MSE 对比 |
| `compare_deployment_yr.png` | 部署期 yaw_rate 对比 |

## ⚠️ 引用前必读

1. **所有基于 v002 验证集的数字已失效** —— 该 val 与 train 存在视觉泄露
   （13.6% 的帧有 ≥0.98 近邻），指标被抬高约 2.3 倍。真实水平见
   [`../T8_cross_map/`](../T8_cross_map/)。
2. **loss 曲线不能跨臂比较**（CLAUDE.md §11）—— 各臂 loss 定义不同。
3. 部署期数字与离线数字是两个独立差距，不可混为一谈。

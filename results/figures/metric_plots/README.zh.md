# v1 训练指标图（历史存档）

v1 时期的训练过程指标，**早于本轮所有发现**。

| 文件 | 内容 |
|---|---|
| `yr_learning_curves.png` | yaw_rate std 随 epoch 的变化 |
| `val_loss_curves_v002.png` | 验证 loss 曲线 |
| `ctrl_dim_mse_v002.png` | 四个控制维度的 MSE |
| `train_val_gap.png` | 训练/验证差距 |
| `dataset_composition.png` | v002 数据集构成 |
| `ate_curves.png` | 轨迹 ATE 曲线 |

## ⚠️ 引用前必读

**所有带 val 的曲线都受视觉泄露影响**（v002 的 val 有 13.6% 的帧在 train 里有
≥0.98 近邻），验证指标被系统性抬高。真实泛化水平见
[`../T8_cross_map/`](../T8_cross_map/)，失效原因见 [`../T9_ambiguity/`](../T9_ambiguity/)。

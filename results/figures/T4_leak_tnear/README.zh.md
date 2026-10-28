# T4_leak_tnear — 视觉泄露核查（testset_tnear vs v002 train）

> 图：`neighbor_conflict_imagenet.png` ｜ 数据：`../../tables/T4_leak_tnear/`
> 汇总对比见 [`../T8_cross_map/`](../T8_cross_map/) 的面板 (c)

## 做什么

量测试集的每一帧在 **v002 训练集**里最相似的那一帧有多像。
相似度 ≥0.98 视为"近重复"= 泄露。

**判据：≥0.98 的占比 < 2%**（对照：v002 原 val 是 13.6%）

## 两个面板

| 面板 | 内容 |
|---|---|
| 左 | 近邻相似度分布（转向帧 vs 直飞帧分开） |
| 右 | 相似度 vs 标签差异散点。**右下角（高相似 + 大标签差）= 标签冲突** |

## 本级结果

见 `../../tables/T4_leak_tnear/neighbor_conflict.json` 的 `leak_ge_098_all` 字段。

## 注意

特征用 **ImageNet backbone（未微调）**。用训练好的 backbone 会循环论证——
那个模型已背下训练集，会人为拉开表征距离，低估泄露。

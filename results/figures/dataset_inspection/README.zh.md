# 数据集抽样可视化（v002）

`inspect_train_*.png`：从 v002 训练集随机抽取的 10 帧，叠加教师轨迹与控制标签，
用于肉眼核对数据处理是否正确（坐标系、投影、标签对齐）。

生成：`kd_uav/datasets/inspect_dataset.py`

⚠️ v002 **没有 `goal.csv`**，所以图上没有目标向量——这正是 v1 架构缺失目标输入的体现，
也是它无法学会转向的根本原因（见 [`../T9_ambiguity/`](../T9_ambiguity/)）。

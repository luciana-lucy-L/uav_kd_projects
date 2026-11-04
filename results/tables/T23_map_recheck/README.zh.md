# T23 — 剩余地图复验 + 相机故障排查（2026-10-28）

> ⛔ **2026-11-04 更正**：真值地图解析 bug（`<state>` 位姿）已修，数字已重跑，见 `results/tables/T26_depth_check/README.zh.md`。
> **building_2f 没有撞墙**（最小离墙 0.64 m），失败是教师原地 STUCK，原因未明；**corridor 目标 4/5 不可达**（在走廊外），不是教师卡住。

> 分层采集，gp=off，目标由 `sample_goals(n=6, clearance=1.2, seed=0)` 在真值地图上生成（T24 已验证全部可达）

| 地图 | 到达 | 原始帧 | 真值最小离墙 | 结论 |
|---|---|---|---|---|
| building_4f_static | 5/6 | 3948 | 0.57 m | ✅ 训练 |
| floorplan1_static | 1/6 | 874 | 0.90 m | ⚠️ 第 368 帧仿真器 NaN；T13 也只有 2/6；真值地图上 6/6 可达、绕行比 1.37–1.42 ⇒ 无全局规划的教师飞不了长绕行 |
| building_2f_static | 3/6 | 670 | **0.00 m（撞墙）** | ⛔ 剔除（C8 90 帧） |
| square_box_dynamic_8 | 0 帧 | 0 | — | ⛔ 相机不出图（仅仿真单独启动复测 2/2 无图） |
| floorplan3_box_static | 0 帧 | 0 | — | ⛔ 相机不出图（复测无图）⇒ 10-22 零帧之谜的原因 |
| room_static | 起飞失败 | — | — | ⛔ 相机正常（30.4 Hz），原因未明（第 2 次复现） |
| corridor_static | 4/6 | 2594 | — | 评价场景：前 4 段可作师生对照任务；走廊尽头 (−7.1,−0.8) 教师 STUCK |
| corridor_dynamic_9 | 3/6 | 1372 | — | 同上，前 3 段 |

## ⛔ 更正 10-22 的 square_box 验收

10-22 记为「7390 帧、22.0% 转向、可作备选训练图」。复查第 6000 帧姿态四元数 qx≈-0.47、qy≈0.51 ⇒
**无人机已翻倒**，图像拍到地面 / 机身。该验收结论作废。

## 可用地图现状

训练：floorplan2（static + dyn12）、square_dyn7、building_4f ⇒ **3 个地图族**（floorplan2 / square / building）
测试：floorplan1 需要换短腿目标或换图（见影响文件）

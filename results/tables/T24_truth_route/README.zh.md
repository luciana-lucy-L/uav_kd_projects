# T24 — 真值地图 + 最优路线（2026-10-28）

> ⛔ **2026-11-04 更正**：真值地图解析 bug（`<state>` 位姿）已修，数字已重跑，见 `results/tables/T26_depth_check/README.zh.md`。

> `kd_uav/eval/t24_truth_route.py` ｜ SDF 盒子 → 0.1 m 栅格 → 膨胀 0.35 m → 8 邻接最短路
> 输出：`routes.csv`（每腿直线 / 最优长度、绕行比、目标离墙）、`results/figures/T24_truth_route/*.png`

10 张候选图的 T13/T23 目标序列在真值地图上**全部可达**。教师在 floorplan2 的路径长度 = 最优的 0.95–1.01 倍。

用途：① 路径效率分母 ② 碰撞判据（真值离墙 <0.25 m）③ C8 清洗 ④ L3 真值口径。

**修正**：`parse_world` 新增 `skip_dynamic`：带插件的动态障碍在 SDF 里位姿是原点占位，
square_dyn7 有 4 个这样的盒子把出生点堵死（T13 的障碍密度统计也受影响，需要时重算）。

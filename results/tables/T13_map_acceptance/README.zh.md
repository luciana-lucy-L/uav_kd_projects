# T13 — 地图可飞性验收（2026-10-22）

> 数据：`maps.csv`（v1，环形目标，**已作废**）、`maps_v2_sampled_goals.csv`（v2，按几何采样目标）、
> `geometry_check.csv`（轨迹-几何校验）
> 工具：`scripts/map_acceptance.sh`、`kd_uav/eval/t13_map_geometry.py`

## ⛔ v1 的方法论错误（用户目视发现）

v1 用**绕原点的环形目标**（`4,0 0,4 -4,0 0,-4 6,2 -6,-2`），隐含假设"自由空间在原点周围"。
用户在 Gazebo 里看到**隧道那一轮无人机在隧道外乱飞**，由此暴露问题。三类地图直接失效：

| 失效类型 | 地图 | 表现 |
|---|---|---|
| 细长结构 | `tunnel_s_shape`（x∈[-71,66]，y 仅 [-8,0]） | 目标 `(0,4)` 在结构外 → 空地飞行，却记为 "5/6 ✅可用" |
| 有内墙 | `floorplan1` / `floorplan4` | 目标落在墙里 → 教师不规划，路径 0.0 m |
| 空房间 | `square_static` | 目标全可达 → "6/6、41.9 m、**0 次 collision replan**" 看似最佳 |

⚠️ **`square_static` 实测只有 4 面外墙，内部空无一物**，轨迹离最近墙面中位 **6.95 m**。
**0 次 collision replan 不是优点，是"没有障碍物可撞"的警报**，v1 却把它排成了最佳训练图。

## 校验工具自身的两个 bug（都已修）

1. 第一版解析器取到的是**模型根位姿**而非每面墙的 link 位姿 → 27 面墙的"结构范围"只有 0.3 m。
   SDF 里 link 的 `<pose>` 在 `<visual>` **之后**，必须先剔掉 collision/visual 子块才能取到
2. 修好后 `square_static` 仍采不出合法目标 —— 它有一块 **20×20×0.01 的地板 box**，
   被当成墙 → 全图距离变 0。按 `sz < 0.3` 过滤地板后正常

**交叉验证**：修复后 `floorplan1_static` 解析出 **23 面墙、40×20 m**，
与 `results/figures/T8_cross_map/README.zh.md` 中独立记录的"40×20 m，23 段墙"完全吻合。

## v2 结果（按真实几何采样目标，clearance ≥1.2 m，目标间距 ≥3 m）

| 地图 | 到达 | 路径 | collision replan | 轨迹离墙中位 | 判定 |
|---|---|---|---|---|---|
| **`floorplan2_static`** | **6/6** | 32.1 m | 0 | **2.26 m** | ✅ **最佳** |
| **`floorplan2_dyn12`** | **6/6** | 33.9 m | 3 | **2.25 m** | ✅ **最佳（动态）** |
| **`square_dyn7`** | **6/6** | 46.0 m | 0 | **2.83 m** | ✅ 好 |
| `floorplan3_static` | 6/6 | 73.7 m | 0 | 4.87 m | ⚠️ 障碍稀疏 |
| `floorplan3_dyn8` | 6/6 | 75.8 m | 0 | 5.05 m | ⚠️ 障碍稀疏 |
| `floorplan1_static` | 2/6 | 21.1 m | 18 | 1.91 m | ⚠️ 到达率低 |
| `building_2f_static` | 2/6 | 16.7 m | 4 | 0.55 m | ⚠️ 过于紧凑 |
| `floorplan4_static` | 0/6 | 1.1 m | 3 | **0.19 m** | ⛔ 太密，飞不动 |
| `room_static` | 0/6 | 0.0 m | 0 | 3.14 m | ⛔ 起飞后不动 |
| `tunnel_s_shape` | 6/6 | 61.7 m | 0 | — | ❓ **无法验证**（mesh 地图） |

**目标换对后的改善**（同一地图，仅换目标）：
`floorplan2` 2/6 → **6/6**；`floorplan3` 4/6 → **6/6**（路径 36 → 74 m）；
`square_dyn7` 0/6 → **6/6**（1.2 → 46 m）。
⇒ **之前判"不可用"的地图，多数只是目标点选错了。**

## ⭐ 新增的选图维度：轨迹离墙距离 = 避障难度

这是 v1 完全没有的维度，**它决定这张图能不能教会避障**：

| 离墙中位 | 含义 | 例子 |
|---|---|---|
| > 5 m | **空地飞行**，没有可学的避障 | `square_static` 6.95、`floorplan3` 4.9–5.1 |
| **1.5 – 3 m** | **甜区**：持续绕障但飞得动 | `floorplan2` 2.26、`square_dyn7` 2.83、`floorplan1` 1.91 |
| < 1 m | 过紧，教师频繁重规划甚至瘫痪 | `building_2f` 0.55、`floorplan4` **0.19**（路径仅 1.1 m） |

## 对 ds1 地图选择的修订

| 原方案 | 实测后 |
|---|---|
| 训练 `floorplan2` + `floorplan3` + `square_static` | **`floorplan2`（static + dyn12）+ `square_dyn7`** ⇒ 三者都在甜区。`floorplan3` 降级（障碍太稀疏）、`square_static` **剔除**（空房间） |
| 验证 `floorplan4_static` | ⛔ **剔除**，飞不动（离墙 0.19 m） |
| 测试 `floorplan1` + `building_2f` | 保留但**需要更好的目标**（当前 2/6）。`building_2f` 偏紧 |
| 压力测试 `tunnel` | ❓ 待定，mesh 几何无法自动验收 |

## 未解决

- **`tunnel` 的几何是 mesh**，box 解析器看不见。v2 那组目标是按模型位姿范围**人工猜的**，
  6/6 的结果**无法确认是否在隧道内**。要么扩展解析器支持 mesh，要么人工在 Gazebo 里取点
- **`room_static`**：v1 起飞失败、v2 起飞成功但一步不动。原因未查
- **`floorplan1` / `building_2f` 到达率仅 2/6**：是目标仍不够好，还是地图本身难？需要加大采样数再试

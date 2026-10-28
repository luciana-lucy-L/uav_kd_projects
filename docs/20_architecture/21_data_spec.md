# 数据规格与采集协议

> 层级：架构层。**数据格式变更时修改本文件。**
> 版本：v2（2026-09-07）。v1 见 `_archive/2026-09_v1/03_data_schema.md`、`06_data_collection_protocol.md`
> ⚠️ v2 新增**目标条件化字段**，v1 的 9 个 episode 无这些字段，**不能用于 v2 训练**（但保留用于 R1 诊断）

---

## 1. 坐标系约定

```
世界系（ROS 标准）：       机体系（UAV body）：
  x — 前（走廊方向）         x — 机头方向
  y — 左                     y — 左
  z — 上                     z — 上

世界 → 机体旋转：
  [vx_b]   [ cos(yaw)  sin(yaw)  0 ] [vx_w]
  [vy_b] = [-sin(yaw)  cos(yaw)  0 ] [vy_w]
  [vz_b]   [    0         0      1 ] [vz_w]

相机系映射：x_c = -dy_b,  y_c = -dz_b,  z_c = dx_b
```

**为什么标签用机体系**：世界系标签会让学生记住地图上的绝对位置，而不是学习基于视觉的导航行为。机体系标签能跨起始位置泛化。

### 相机内参（`corridor_dynamic_9_nohuman`）

| 参数 | 值 |
|---|---|
| 分辨率 | 640 × 480 |
| HFoV | 60°（1.047198 rad） |
| fx = fy | ≈ 554.3 |
| cx, cy | 320, 240 |
| 挂载 | base_link 原点，无偏移，光轴沿机头方向 |

---

## 2. Episode 目录结构

```
data/raw/<episode_id>/
├── metadata.yaml
├── rosbag/flight.bag          原始 bag（全部话题，source of truth）
├── images/000000.png ...      BGR, 640×480
├── ctrl_world.csv
├── ctrl_body.csv
├── traj_world.csv
├── traj_body.csv
├── goal.csv                   ⭐ v2 新增
├── odom.csv
└── pose.csv
```

所有 CSV 前两列均为 `frame_id`（从 0 计的整数）和 `timestamp`（图像回调时的 wall-clock 秒）。

---

## 3. CSV Schema

### 3.1 `goal.csv` ⭐ v2 新增

| 列 | 单位 | 来源 |
|---|---|---|
| `goal_id` | — | 本帧生效的目标点编号（一个 episode 内可切换多个目标） |
| `goal_x_w`, `goal_y_w`, `goal_z_w` | m | 目标点世界坐标（来自 `/move_base_simple/goal`） |
| `goal_dx_b`, `goal_dy_b`, `goal_dz_b` | m | **机体系相对目标向量 —— 学生的目标输入** |
| `goal_dist` | m | 到目标的欧氏距离 |
| `goal_dir_x`, `goal_dir_y`, `goal_dir_z` | — | 归一化方向向量（Loquercio 式备选输入） |
| `goal_reached` | bool | 本帧是否已到达该目标 |

**换算**：`goal_d_b = R(yaw)ᵀ · (goal_w − uav_pos_w)`，`R(yaw)` 取自 `pose.csv` 的 yaw。

### 3.2 `ctrl_world.csv` / `ctrl_body.csv`

| 列 | 单位 | 来源 / 推导 |
|---|---|---|
| `vx_w, vy_w, vz_w` | m/s | `target_state.velocity` |
| `vx_b` | m/s | `vx_w·cos(yaw) + vy_w·sin(yaw)` |
| `vy_b` | m/s | `-vx_w·sin(yaw) + vy_w·cos(yaw)` |
| `vz_b` | m/s | 同 `vz_w` |
| `yaw_rate` | rad/s | `wrap(yaw[t] − yaw[t−1]) / dt`，来自 `target_state.yaw` |
| `target_yaw` | rad | `target_state.yaw` |

**动作 / 执行层标签**：`[vx_b, vy_b, vz_b, yaw_rate]` 取自 `ctrl_body.csv`。

⚠️ `yaw_rate` 不是独立话题，必须由连续 yaw 差分得到，建议加滑窗滤波降噪。

### 3.3 `traj_world.csv` / `traj_body.csv`

- 世界系列名：`x0,y0,z0, ..., x{K-1},y{K-1},z{K-1}`
- 机体系列名：`dx0,dy0,dz0, ..., dx{K-1},dy{K-1},dz{K-1}`
- K = 10；若轨迹路点不足 K，重复最后一个
- **规划层标签**：`traj_body.csv`

⚠️ **dyaw 缺失**：`bspline_trajectory` 的 `PoseStamped.orientation` 未存入 CSV，v1 数据中 dyaw 恒为 0。**v2 采集时应一并记录朝向**（若不需要可显式声明放弃）。

### 3.4 `odom.csv` / `pose.csv`

| 文件 | 列 |
|---|---|
| `odom.csv` | `x, y, z, vx, vy, vz` |
| `pose.csv` | `x, y, z, qx, qy, qz, qw, yaw` |

`yaw = atan2(2(qw·qz + qx·qy), 1 − 2(qy² + qz²))`

---

## 4. 处理后数据集

```
data/processed/<dataset_name>/
├── manifest.csv
├── train_index.csv / val_index.csv / test_index.csv
├── samples/000000.npz ...
└── dataset_summary.json
```

### 4.1 npz Schema

| 键 | 形状 | dtype | 说明 |
|---|---|---|---|
| `image` | (H,W,3) | uint8 | BGR 原始分辨率 |
| `ctrl_body` | (4,) | float32 | **动作标签** `[vx_b, vy_b, vz_b, yaw_rate]` |
| `ctrl_seq_body` | (H_max,4) | float32 | ⭐ v2 新增：H 步控制序列标签（滑窗，不跨 episode） |
| `traj_body` | (K,3) | float32 | **规划层标签** |
| `goal_body` | (3,) | float32 | ⭐ v2 新增：**机体系相对目标向量（学生输入）** |
| `goal_dist` | scalar | float32 | ⭐ v2 新增 |
| `pose` | (4,) | float32 | `[x, y, z, yaw]` |
| `odom` | (6,) | float32 | `[x, y, z, vx, vy, vz]` |
| `episode_id` | scalar | str | |
| `frame_id` | scalar | int | episode 内帧号 |
| `timestamp` | scalar | float64 | |
| `valid_motion` | scalar | bool | 速度 > 0.05 m/s 或 \|yaw_rate\| ≥ 0.3（保留原地转） |
| `valid_traj` | scalar | bool | `dx0 ≥ 0` 且轨迹未退化 |
| `is_turning` | scalar | bool | ⭐ v2 新增：\|yaw_rate\| > 0.15，用于平衡采样与分层统计 |

### 4.2 `manifest.csv`

| 列 | 说明 |
|---|---|
| `sample_id` | 全局唯一编号 |
| `episode_id` / `frame_id` / `timestamp` | |
| `sample_path` | npz 路径 |
| `split` | train / val / test |
| `valid_motion` / `valid_traj` / `is_turning` | 过滤与分层标记 |
| `goal_id` | ⭐ v2 新增 |
| `filter_reason` | `speed_below_threshold` / `traj_behind_uav` / `traj_degenerate`（逗号分隔） |

### 4.3 划分规则

**按 episode 划分，绝不随机分帧。** 相邻帧几乎完全相同，随机分帧会让验证分数虚高。

#### ⛔ v2 新增硬性要求（2026-09-11，T1 发现 v002 的 val split 无判别力后加入）

v002 的 val 只有两条 episode：`ep_test_005` 的 yaw_rate 恒为 0，`ep_test_006` 的 121 个转向帧
**全部是右转**。结果是 val 上的"转向方向正确率"只是在统计"模型输出负数的比例"，**无法测量转向泛化**；
训练侧同样偏，880 个转向帧中 87.7% 来自 `ep_test_007` 一条 episode。详见 `50_records/51_issues.md` 同日条目。

因此 v2 的划分必须满足：

| # | 要求 | 判据 |
|---|---|---|
| 1 | val / test 的转向帧**左右转都有** | 每侧 ≥ 25% |
| 2 | val / test 的转向帧分布在 **≥ 2 条 episode** 上 | |
| 3 | 单条 episode 贡献的转向帧不超过该 split 的 **50%** | train / val / test 均适用 |
| 4 | 每个 split 的转向帧占比 ≥ 协议目标 | 见 §5.1 |
| 5 | 转向帧必须**伴随平移**（非原地旋转） | 转向帧 speed 中位数 > 0.5 m/s |

第 5 条是 2026-09-22 pilot 后加入：v002 的转向帧 100% 是 speed=0 的原地旋转，
学生无法从中学到"边飞边转"。合格的 v2 数据应接近 pilot B 组的 0.69 m/s。

**划分完成后、开训之前**必须跑一次分层统计确认以上四条，不要留到诊断阶段才发现。

### 4.4 已知的退化轨迹问题（v1 修复，v2 继承）

UAV 原地旋转（不平移）时 `bspline_trajectory` 不重新发布 → 该时段 K 个路点冻结在 UAV 自身位置附近（幅值 ≈ 0）。
**修复**：`dataset_builder.py` 的 `traj_magnitude_threshold`（默认 0.02，检查 `Σ(|dx_i|+|dy_i|)` over K），`valid_traj = (dx0 ≥ 0) AND 未退化`。
影响主要集中在旋转密集的 episode。对 BC/CtrlKD 无影响（动作标签本身有效），对 TrajKD/JointKD 训练需过滤。

---

### 4.5 ⛔ 静止帧必须保留（2026-10-06 确立）

`valid_motion=False` 表示该帧速度低于 `speed_threshold`（0.05 m/s）且未在转向
—— 即无人机静止或悬停。**这些帧不得删除。**

**为什么**：它们是**避障训练的数据来源**。无人机停下有两种原因，用 `goal.csv`
的字段即可区分：

| 情形 | 判别 | 用途 |
|---|---|---|
| 遇障停下 / 等待动态障碍 | `goal_dist` 仍大 | ⭐ 避障监督信号 |
| 到达目标后悬停 | `goal_dist ≤ goal_reach_dist` | 终止条件 |

v002 中静止帧占 34.6%（4044 / 11701），testset_tnear 中占 27.4%
—— 体量可观，丢掉等于丢掉整个避障子任务的数据。

**实现约束**：
- `dataset_builder.py` **只写标志位，不过滤**（`valid_motion` 在 §4.2 manifest 中）
- `filter_static` 只能是 `UavKdDataset` 的**加载时**开关
- 任何清理脚本都不得以 `valid_motion=False` 为依据删除 npz 或 PNG

同步写入 `CLAUDE.md` 规则 3b。

---

## 5. v2 采集计划（2026-10-22 定稿，取代原 §5.1/5.2 的范围部分）

> 本节是**计划**，执行前需逐条确认。流程类细节（启动顺序、`use_yaw_control` 等）见 §5.5，不变。
> 依据：`41_diagnostics.md` §T8/§T9/§T10、`results/tables/T11_coverage_budget/`

### 5.0 两条范围决定

**(1) ⛔ 全部走廊（corridor）数据弃用，不再用于 v2 训练或评估。**

| 资产 | 地图 | 新状态 |
|---|---|---|
| `data/processed/uav_kd_v002`（7 ep） | corridor | **弃用**（仅保留为 v1 诊断证据） |
| `data/processed/testset_tnear` | `corridor_dynamic_9` | **弃用** |
| `data/processed/testset_tmid` | `corridor_static` | **弃用** |
| `data/raw/ep_v2_pilot_00{1,2,3}` | `corridor_dynamic_9_nohuman` | **弃用**（仅保留为管线验证证据与产出率基准） |
| `data/processed/testset_tfar` | `floorplan1_dynamic_16` | 保留，但**不能当 v2 测试集**（见下方 ⚠️） |

⛔ **"弃用"= 不再作为训练/评估数据，不等于删除。** 按 CLAUDE.md §3 与 §14，
R1 结束前一律保留在磁盘：T1/T4/T7/T8/T9/T10 的全部结论都直接依赖它们，删了就无法复查。

⚠️ **`testset_tfar` 不能直接当 v2 测试集**：它是用 `use_yaw_control:=false` 采的
（当时为了与 v002 训练教师一致）。v2 训练教师是 `true`，若测试集仍是 `false`，
教师行为在训练/测试之间变了，失败就有两个混杂原因。**全部地图都要按 v2 协议重采。**

**理由**：走廊是最差的训练场景 —— T10 实测 66.9% 的转向帧，其视觉最近邻其实在 5 m 之外
（纯粹的视觉混淆）；且结构单一、岔路少，目标歧义的样本只占 4.8%。
换成多房间/多岔路的地图，这两项都会改善。

**(2) ⭐ 教师暴露的 5 个知识层**全部录（见 §5.2）。
录 ≠ 用：按 `30_plan.md` §8，地图/ESDF 现阶段**只录不训**，保留可选项。
时间窗不对称——现在录几乎免费，不录则将来重采全部数据。

---

### 5.1 地图选择（全部非走廊）⭐ 2026-10-22 按 T13 实测重写

> 原选择（floorplan2 + floorplan3 + square_static 训练 / floorplan4 验证 /
> floorplan1 + building_2f 测试 / tunnel 压力测试）**有三处错误**，
> 全文见 `results/tables/T13_map_acceptance/README.zh.md`。

**⛔ 划分按地图族，不按变体**（T8：`corridor_dynamic_9` 与 `corridor_static` 泄露率 3.75% vs 3.76%）。

**⭐ 新增硬性筛选维度：轨迹离最近墙面的中位距离 = 避障难度**

| 离墙中位 | 含义 | 可用性 |
|---|---|---|
| > 5 m | **空地飞行**，没有可学的避障 | ⛔ |
| **1.5 – 3 m** | **甜区**：持续绕障且飞得动 | ✅ |
| < 1 m | 过紧，教师频繁重规划甚至瘫痪 | ⛔ |

**验收通过（T13 v2，每图 6 个按几何采样的目标）**

| 用途 | 地图 | 到达 | 路径 | 离墙中位 |
|---|---|---|---|---|
| **训练** | `floorplan2_static` | **6/6** | 32.1 m | **2.26 m** ✅ |
| **训练** | `floorplan2_dynamic_12` | **6/6** | 33.9 m | **2.25 m** ✅ |
| **训练** | `square_dynamic_7` | **6/6** | 46.0 m | **2.83 m** ✅ |
| 候选（降级） | `floorplan3_static` / `_dynamic_8` | 6/6 | 74–76 m | 4.87 / 5.05 m ⚠️ 障碍稀疏 |
| **测试（留出）** | `floorplan1_static` | 2/6 | 21.1 m | 1.91 m ⚠️ 目标需再调 |
| 测试（备选） | `building_2f_static` | 2/6 | 16.7 m | 0.55 m ⚠️ 过紧 |

**⛔ 已剔除**

| 地图 | 原定位 | 剔除原因（实测） |
|---|---|---|
| `square_static` | **训练主力** | **只有 4 面外墙、内部空无一物**，离墙中位 **6.95 m**。v1 的"6/6、41.9 m、0 次 collision replan"是**没有障碍物可撞** |
| `floorplan4_static` | **验证集** | 离墙中位 **0.19 m**，太密，路径仅 1.1 m，飞不动 |
| `room_static` | 候选 | v1 起飞失败、v2 起飞后一步不动，原因未查 |
| `tunnel_s_shape` | 压力测试 | 几何是 **mesh**，无法自动验收。**2026-10-22 搁置** |
| `room_empty` / `simple_box` / `test/empty` | — | 几乎无结构，无岔路 |

**⚠️ 目标点必须按真实几何采样，不能用通用模式。**
T13 v1 用绕原点的环形目标，对细长地图落在结构外、对有内墙的地图落在墙里，结论全废。
改用 `kd_uav/eval/t13_map_geometry.py` 采样后：
floorplan2 2/6 → **6/6**、floorplan3 4/6 → **6/6**、square_dyn7 0/6 → **6/6**。

**⛔ 开采前的阻塞项：训练集目前只剩 `floorplan2`、`square` 两个族。**
§1.2 要求训练至少 3 个族才能谈跨族泛化 ⇒ **必须再验收 1–2 个族**
（候选：`floorplan3` 加密目标后重测、`simple_box`、`test/*`）。

### 5.2 按知识层分类采集（⭐ 本次最大变更）

教师暴露 5 个知识层（2026-09-07 源码扫描）。v1/v002 只用了其中 2 个。
**v2 全部录下来**，按层分目录存放。

⚠️ **下表的话题名取自源码静态扫描，命名空间（`dynamic_map` / `occupancy_map` / `esdf_map`）
由运行时的类构造决定。执行前必须先做 §5.6 第 0 步（`rostopic list` + `rostopic bw` 实测），以运行时为准。**

| # | 知识层 | 话题（源码扫描） | 消息类型 | 落盘形式 |
|---|---|---|---|---|
| L0 | **传感器** | `/camera/color/image_raw` | `sensor_msgs/Image` | `images/*.png`（已有） |
| L1 | **感知-静态几何** | `<ns>/2D_occupancy_map` | `nav_msgs/OccupancyGrid` | ⭐ 逐帧 **ego-centric 裁片** `.npz` |
| L1 | | `<ns>/esdf` | `sensor_msgs/PointCloud2` | ⭐ 逐帧 ego-centric 裁片 |
| L1 | | `<ns>/inflated_voxel_map`、`<ns>/voxel_map` | `sensor_msgs/PointCloud2` | episode 级快照（见下） |
| L2 | **感知-动态障碍** | `/tracked_bboxes`、`/dynamic_bboxes`、`/filtered_bboxes` | `visualization_msgs/MarkerArray` | **解析成 CSV**，不存原始 marker |
| L2 | | `/history_trajectories`、`/velocity_visualizaton` | `visualization_msgs/MarkerArray` | 解析成 CSV |
| L2 | | `/dynamic_point_cloud` | `sensor_msgs/PointCloud2` | episode 级快照 |
| L3 | **全局规划** | `dynamicNavigation/rrt_path` | `nav_msgs/Path` | `plan_global.csv`（重采样到固定点数） |
| L4 | **局部规划** | `dynamicNavigation/bspline_trajectory` | `nav_msgs/Path` | `traj_{world,body}.csv`（已有） |
| L4 | | `dynamicNavigation/pwl_trajectory`、`.../poly_traj`、`.../input_trajectory` | `nav_msgs/Path` | ⭐ **优化前的中间阶段**，支持更细的消融 |
| L5 | **控制** | `/autonomous_flight/target_state` | `tracking_controller/Target` | `ctrl_{world,body}.csv`（已有） |
| — | 本体 | `/CERLAB/quadcopter/{odom,pose}` | — | `odom.csv` / `pose.csv`（已有） |
| — | 任务 | `/move_base_simple/goal` | `geometry_msgs/PoseStamped` | `goal.csv`（已有） |

**⛔ 不存原始 PointCloud2 / OccupancyGrid 的逐帧全量。** 两条理由：
1. 体积不可控（未实测，可能单 episode 就超过图像总量）
2. 学生要用的本来就是**机体系局部信息**，全局地图还得再裁一次

**L1 的落盘形式**：每个保留帧存一个 `maps/<frame_id>.npz`，内含机体系对齐的
`occ`（占据，uint8）、`esdf`（距离，float16），固定 `64×64 @ 0.2 m`（= 12.8 m × 12.8 m 视野）。
单帧约 **12 KB**（对照：图像 132 KB），**占增量不到 10%**。
全局地图每 episode 存首尾两次快照 `maps/global_{start,end}.npz` 用于复查。

**L2 的落盘形式**：`obstacles.csv`，每行 `frame_id, obs_id, x_b, y_b, z_b, dx, dy, dz, vx_b, vy_b`
（机体系）。MarkerArray 只是可视化包装，解析后体积可忽略。

---

### 5.3 目录布局（按类别分类）

```
data/raw/<episode_id>/
├── metadata.yaml               含 world / 协议参数 / QC 段
├── images/000000.png ...       L0 传感器
├── maps/                       L1 感知-静态几何  ⭐ 新增
│   ├── 000000.npz              occ(64×64 uint8) + esdf(64×64 float16)，机体系
│   └── global_{start,end}.npz  episode 级全局地图快照
├── obstacles.csv               L2 感知-动态障碍  ⭐ 新增
├── plan_global.csv             L3 全局规划（rrt_path） ⭐ 新增
├── traj_world.csv / traj_body.csv          L4 局部规划（bspline，已有）
├── traj_pwl_body.csv / traj_poly_body.csv  L4 优化前中间阶段 ⭐ 新增
├── ctrl_world.csv / ctrl_body.csv          L5 控制（已有）
├── odom.csv / pose.csv                     本体（已有）
└── goal.csv                                任务（已有）
```

⛔ **不录 rosbag。** 现有 19 条 episode 的 bag 已占 **37 GB**（`data/raw` 总共 49 GB，
**75% 是永远不会被训练读到的 bag**）。`record_bag` 默认已是 `false`，保持。
需要复查时用 `maps/global_*.npz` + CSV，够用。

---

### 5.4 采样规则 ⭐ 从"按时间"改为"按位移"

**⛔ 不再按固定帧率存帧。** 只在满足以下任一条件时写一帧：

```
距上一保留帧位移 ≥ 0.25 m   或   航向变化 ≥ 15°
```

**依据**（`results/tables/T11_coverage_budget/`，在 v2 协议的 3 条 pilot 上实测）：

| 量 | 实测值 |
|---|---|
| 状态空间冗余（帧 / 状态） | **7.94×**（状态 = 0.5 m 位置格 × 30° 航向格 × 30° 目标方位格） |
| 按 0.25 m 位移采样后保留比例 | **12.2%** |
| ⇒ 去重后每个状态剩余帧数 | **≈ 0.97 帧** —— 位移采样 ≈ 状态级去重，正好 |

⚠️ **为什么不用 T7 的视觉去重（2.28×）**：T10 证明视觉相似 ≠ 同一状态
（sim ≥0.95 的配对 97.8% 相距 >5 m）。按视觉近邻去重会**删掉真正不同的状态**。
位移采样直接在决定动作的状态空间里去重，不依赖任何表征。

⛔ **去重必须在写盘时做**，不是事后筛。否则白写 8.2 倍的图像。

---

### 5.5 采集预算

实测产出率（v2 协议 3 条 pilot 中位数，`corridor_dynamic_9_nohuman`）：
飞行段 **978 帧/分钟** → 位移采样后 **119 帧/分钟**；转向帧占比 **24.1%**。
⚠️ 这是走廊的数字，新地图会变（T-far 的 floorplan1 实测 870 帧/分、保留率 10.5%）。
**首批采完必须重算，再定第二批。**

**第一批（tranche 1）**

| 用途 | 地图族 | 变体 | ep/变体 | min/ep | 飞行分钟 | 去重后帧数 | 图像+地图体积 |
|---|---|---|---|---|---|---|---|
| 训练 | 3 | 2 | 3 | 4 | 72 | **≈ 8,600** | ≈ 1.24 GB |
| 验证 | 1 | 1 | 2 | 4 | 8 | ≈ 950 | ≈ 0.14 GB |
| 测试 | 2 | 1 | 3 | 4 | 24 | ≈ 2,900 | ≈ 0.42 GB |
| **合计** | **6** | | | | **104** | **≈ 12,400** | **≈ 1.8 GB** |

- **对照 v002**：6722 原始帧 / 约 2900 视觉有效帧，**单一走廊**。
  第一批训练集 ≈ v002 有效帧的 **3.0×**，且跨 **3 个地图族**、带目标标注
- 转向帧：训练集约 **2,070**（对照 v002 的 880，其中 87.7% 挤在一条 episode 里）
- 不去重直接存会是 **101,712 帧 / 13 GB**（8.2× 浪费）；再加 rosbag 约 **+51 GB**
- **每条 episode 4 分钟**的依据：T11 饱和曲线显示单条 episode 的新状态产出在
  第 4–5 分钟掉到个位数（`ep_tfar_001`: 每 30 s 新增 34→43→45→19→52→45→12→20→1→11）。
  **多条短 episode（换目标序列）优于少数长 episode。**

**⛔ 停止规则（这才是"采多少"的真正答案）**

没人能先验算出"多少帧够"。第一批采完后按 **episode** 抽 25% / 50% / 100% 三档训练
（⛔ 按 episode 抽，不按帧抽，否则又是泄露），画学习曲线，看 **T-far 口径的转向幅值比 + Pearson r**：

| 曲线形态 | 判定 |
|---|---|
| 50% → 100% 基本持平 | **已饱和，不再采**。瓶颈在架构/信息，不在数据量 |
| 100% 处仍在上升 | 采第二批（同样 104 分钟），预期总量翻倍 |
| 三档都贴地（r < 0.2） | **停止采集**，回到 `41_diagnostics.md` §3 的 update condition 重审诊断 |

---

### 5.6 执行顺序

> ⛔ **第 0 步和第 1 步没完成之前，不要开始正式采集。**

| # | 任务 | 产出 | 阻塞原因 |
|---|---|---|---|
| **0** | `rostopic list` + `rostopic bw` 实测 L1/L2 各话题的真实名字、频率、带宽（约 15 min） | 话题清单 + 带宽表 | **当前全部是源码静态扫描的推测**。带宽若超预期需降频或只留 2D 层 |
| **1** | ⛔ 修 `ep_v2_fp1_001` 的 0 帧问题 | 跨 world 采集成功一次 | **跨地图采集至今没成功过**（`51_issues.md` 2026-09-22）。本计划 6 个地图族全要换 world，这是硬阻塞 |
| 2 | 采集节点加 L1/L2/L3/L4-中间阶段 的订阅与落盘 + 位移采样 | 改 `record_teacher_data.py` | 依赖第 0 步的话题名 |
| 3 | 单条 pilot（`floorplan2_static`，4 min）验收新管线 | 1 条 episode + QC | 体积/对齐/裁片正确性 |
| 4 | 按 §5.5 表正式采集第一批 | 26 条 episode | |
| 5 | 实现 Goal Encoder，跑第一个点 | T-far 口径的幅值比 + r | **与采集并行，不要串行等** |
| 6 | 学习曲线 → 判定是否采第二批 | 停止规则的判定 | |

---

### 5.7 风险与 update condition

| 风险 | 触发信号 | 应对 |
|---|---|---|
| L1 裁片带宽/体积超预期 | 第 0 步实测单 episode 地图数据 > 图像体积 | 降到 5 Hz 或只存 `occ` 不存 `esdf` |
| 新地图的转向帧占比 < 20% | 首条 pilot 的 QC | 加密目标序列（pilot 实测：10 目标→4.9%，32 目标→23.1%） |
| 新地图产出率远低于走廊 | 首条 pilot 的 min/ep 与保留率 | 按实测重算 §5.5 的表，不照搬 |
| 教师在新地图上频繁规划失败 | `Trajectory generation fails` 计数 | 降目标密度；逐 episode 剔除失败段（§5.2 已有要求） |
| 多层地图（`building_2f`）高度跨度大 | z 方向超出 64×64 裁片假设 | 裁片改 3 层或退回单层 + 记录 z |

**⛔ 本计划作废的条件**：若第 5 步（Goal Encoder + 现有 floorplan1 数据）显示
**即使给了目标向量、T-far 口径的 r 仍 < 0.2**，则问题不在数据，
**立刻停止采集**，回 `41_diagnostics.md` §3 重审 —— 不要先采完 104 分钟再发现方向错了。

---

### 5.8 采集流程与质检（原 §5，保持不变）

> ⚠️ **本节的具体参数待 R1 诊断结论确定**（见 `40_experiments/41_diagnostics.md`）。诊断结果直接决定要采什么数据。

### 5.8.1 诊断结论 → 采集策略的映射（⚠️ 已由 §5.0 收敛为 M2 为主）

| 诊断结论 | 采集策略 |
|---|---|
| M1（类别不平衡）为主 | **刻意采集转向密集的 episode**：多设岔路目标、S 形路线、往返掉头。目标转向帧占比 ≥ 30% |
| M2（标签多峰）为主 | 目标点记录是必需的；数据量不必大，但**目标点覆盖度**要高（同一走廊配多个不同目标） |
| M3（梯度干扰）为主 | 与采集无关，是 loss 权重问题 |
| 混合（最可能） | 三条合并执行 |

### 5.8.2 采集流程（固定不变的部分）

> ⛔ **0. 教师必须以 `use_yaw_control:=true` 启动**（2026-09-11 加入）
> ```bash
> roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true
> ```
> CERLAB 默认值让教师**只会停下来原地转、从不边飞边转**（v002 转向帧 100% speed=0）。
> 不开这个参数，采再多数据学生也学不会转弯飞行。
> 机理与 A/B 实测见 `50_records/51_issues.md` 与 `50_records/50_log.md` 的 2026-09-11 条目。
> **每个 episode 开始前确认日志出现** `Yaw control use is set to: 1`。
>
> ⚠️ **连带要求（2026-09-22 五分钟 pilot 定稿）**：
> 1. **`is_turning` 阈值仍用 0.15** —— 飞行段口径下给出转向帧 31.2%，满足 §5.8.1 的 ≥30% 目标。
>    （09-11 曾判 "0.15 作废"，系被 atan2 低速抖动段稀释所致，已更正。）
> 2. **必须按 `speed > 0.3 m/s` 过滤**：开启连续偏航后 `atan2(vel_y, vel_x)` 在低速时剧烈抖动，
>    speed∈[0.05,0.20) 有 9.97% 的帧 \|yaw_rate\|>3 rad/s（最大 489）。不过滤会污染标签。
> 3. **逐 episode 剔除轨迹生成失败段**：pilot 中 10 个目标约 3 个未到达，
>    失败段的 target_state 不代表有效教师行为。

1. 启动顺序见 `50_records/52_environment.md`（Gazebo → CERLAB teacher → RViz）
2. 等待自动起飞完成（约 2–5 秒，起飞高度 1.0 m）
3. 用 RViz 的 **2D Nav Goal** 下发目标点 → **同时被采集节点记录**
4. 一个 episode 内可连续下发多个目标点，`goal_id` 递增
5. Ctrl+C 结束，写出 `metadata.yaml`

### 5.8.3 每个 episode 的质检清单

| 检查项 | 判据 |
|---|---|
| 图像非黑、无缺帧 | 抽查 10 帧 |
| `goal.csv` 字段齐全 | `goal_dx_b` 非全零，`goal_id` 有切换 |
| `ctrl_body` 起飞后非零 | |
| 时间戳连续 | 相邻帧间隔稳定 |
| `valid_traj` 比例 | > 85% |
| 转向帧占比 | 达到协议目标 |
| 碰撞 / 失败标记 | 记入 `metadata.yaml` |

### 5.8.4 `metadata.yaml`

```yaml
episode_id:       ep_v2_001
date:             2026-XX-XX
world:            corridor_dynamic_9_nohuman
teacher_system:   CERLAB Autonomous Flight / dynamic_navigation
record_type:      teacher_demonstration
student_used:     false
K:                10
H_max:            10            # 控制序列标签的最大步数
sync_tolerance_s: 1.0
camera_topic:     /camera/color/image_raw
control_topic:    /autonomous_flight/target_state
trajectory_topic: /dynamicNavigation/bspline_trajectory
goal_topic:       /move_base_simple/goal      # v2 新增
odom_topic:       /CERLAB/quadcopter/odom
pose_topic:       /CERLAB/quadcopter/pose
total_frames:     0
n_goals:          0             # v2 新增：本 episode 下发的目标点数
turning_ratio:    0.0           # v2 新增：|yaw_rate|>0.15 的帧占比
result:
  success:   true
  collision: false
  notes:     ""
```

---

## 6. Legacy 数据（v1，仅用于诊断）

| 数据集 | train / val | Episodes | 用途 |
|---|---|---|---|
| `uav_kd_v001` | 6376 / 569 | 003+004+007 / 005 | ⛔ 不用于 v2 训练 |
| `uav_kd_v002` | 10170 / 1531 | 003+004+007+008+009 / 005+006 | ✅ **R1 诊断实验（T1/T4）使用** |
| `uav_kd_red_wp_v001` | 3040 / 475 | — | ⛔ SelfRedWP 方向已废弃 |
| `uav_kd_debug_v000/v001` | — | — | ⛔ 仅 pipeline 验证 |

**v1 的 9 个 raw episode 与 5 个训练好的模型必须保留**，R1 诊断直接依赖它们。详见 `40_experiments/41_diagnostics.md`。

### v1 数据的 episode 统计

| Episode | 帧数 | 转向帧占比 | 状态 |
|---|---|---|---|
| ep_test_001 / 002 | 864 / 875 | — | ❌ traj 无效（早期 bug） |
| ep_test_003 | 1013 | ~0% | ✅ 直飞 |
| ep_test_004 | 958 | ~0% | ✅ 直飞 |
| ep_test_005 | 569 | ~0% | ✅ 直飞 |
| ep_test_006 | 962 | 18.2% | ✅ |
| ep_test_007 | 4405 | 22.9% | ✅ 最长 |
| ep_008 | 2457 | 4.2% | ✅ |
| ep_009 | 1337 | 6.2% | ✅ 含一段原地转 |

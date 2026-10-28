# T12 — 话题与带宽实测（2026-10-22）

> 数据：`topics_passA_idle.csv`（悬停/静态）、`topics_passB_flying.csv`（飞行中）
> 环境：`floorplan2_static`，教师 `use_yaw_control:=true`，CERLAB 默认其余参数

## ⛔ 方法论：必须分两种状态测

**规划层与控制层话题只在"主动导航期间"发布。** 教师到达目标后停止规划，
在悬停状态测会得到**假阴性**（Pass A 里 L3/L4/L5 全是 0 消息，实为教师已到达）。
同理，**L2 动态障碍只在动态世界里有数据**，`floorplan2_static` 里恒为空。

## 结果

| 层 | 话题 | 类型 | Hz | 带宽 | 状态 |
|---|---|---|---|---|---|
| L0 | `/camera/color/image_raw` | `sensor_msgs/Image` | 30.2 | **28.6 MB/s** | ✅ |
| L0 | `/camera/depth/image_raw` | `sensor_msgs/Image` | 30.1 | **37.1 MB/s** | ✅ |
| L0 | `/camera/depth/points` | `PointCloud2` | 30.0 | **304.8 MB/s** | ⛔ 太大，不存 |
| L1 | `/dynamic_map/2D_occupancy_map` | `OccupancyGrid` | 10.0 | 3.49 MB/s | ✅ |
| L1 | `/dynamic_map/voxel_map` | `PointCloud2` | 10.0 | 1.77 MB/s | ✅ |
| L1 | `/dynamic_map/inflated_voxel_map` | `PointCloud2` | 9.9 | 5.76 MB/s | ✅ |
| L1 | `/dynamic_map/explored_voxel_map` | `PointCloud2` | 10.0 | 20.40 MB/s | ⚠️ 大 |
| L1 | `/dynamic_map/depth_cloud` | `PointCloud2` | 10.5 | 11.03 MB/s | ⚠️ 大 |
| L1 | `/dynamic_map/esdf` | — | — | — | ⛔ **话题不存在** |
| L2 | `/onboard_detector/tracked_bboxes` | `MarkerArray` | 30.3 | 23.2 KB/s | ✅ 便宜 |
| L2 | `/onboard_detector/dynamic_bboxes` | `MarkerArray` | 30.4 | 120 B/s | ✅ |
| L2 | `/onboard_detector/filtered_bboxes` | `MarkerArray` | 30.3 | 124 B/s | ✅ |
| L2 | `/onboard_detector/history_trajectories` | `MarkerArray` | 30.2 | 0 | ⚠️ 静态世界里为空 |
| L2 | `velocity_visualizaton` / `dynamic_point_cloud` / `GT_obstacle_bbox` | — | 0 | 0 | ⚠️ 静态世界里无消息 |
| **L3** | `/dynamicNavigation/rrt_path` | `nav_msgs/Path` | **0** | **0** | ⛔ **不发布，见下** |
| **L4** | `/dynamicNavigation/pwl_trajectory` | `nav_msgs/Path` | **0** | **0** | ⛔ 同上 |
| **L4** | `/dynamicNavigation/poly_traj` | `nav_msgs/Path` | **0** | **0** | ⛔ 同上 |
| L4 | `/dynamicNavigation/input_trajectory` | `nav_msgs/Path` | 30.3 | 29.6 KB/s | ✅ 飞行中 |
| L4 | `/dynamicNavigation/bspline_trajectory` | `nav_msgs/Path` | 30.1 | 67.5 KB/s | ✅ 飞行中 |
| L5 | `/autonomous_flight/target_state` | `tracking_controller/Target` | **200.0** | 18.5 KB/s | ✅ 飞行中 |
| L5 | `/tracking_controller/target_pose` | `PoseStamped` | 30.3 | 2.33 KB/s | ✅ |
| L5 | `/tracking_controller/trajectory_history` | `nav_msgs/Path` | 30.3 | 235.1 KB/s | ✅ |
| L5 | `/tracking_controller/target_trajectory_history` | `nav_msgs/Path` | 30.3 | 236.8 KB/s | ✅ |
| L5 | `/CERLAB/quadcopter/cmd_vel` | `TwistStamped` | 0 | 0 | ⚠️ 本模式下不发 |
| S | `/CERLAB/quadcopter/odom` | `Odometry` | 26.3 | 18.8 KB/s | ✅ |
| S | `/CERLAB/quadcopter/pose` | `PoseStamped` | 29.2 | 2.18 KB/s | ✅ |

## ⛔ 两个推翻先前假设的结论

### 1. ESDF 根本不存在

`22_teacher_data_nodes.md` 曾把 `esdf` 评为 ⭐⭐「最贴近避障目标的监督信号」。**错的。**

源码核实：`dynamicMap : public occMap` 与 `ESDFMap : public occMap` 是**兄弟类**，
dynamic_navigation 模式用的是 `dynamicMap`，**不含 ESDF**。要拿到它必须改 CERLAB 源码（⛔ 禁止）。

**替代方案**：ESDF 本质是占据栅格的**距离变换**。
拿 `2D_occupancy_map` 或 `voxel_map` 自己离线算一次距离变换即可，信号等价，成本极低。

### 2. L3 全局路线：**参数是总闸**（⚠️ 本节于 2026-10-22 晚更正，初版结论错误）

`22_teacher_data_nodes.md` 曾把 `rrt_path` 评为 ⭐⭐⭐。初版 T12 测到"0 消息"后，
我一度判定"L3 不可用"——**那是假阴性**，当时无人机正卡在 (7.57, 9.68) 反复 collision replan，
教师已处于劣化状态。**多地图复测后结论推翻。**

**源码（`dynamicNavigation.cpp`）的确定性事实**：

| 消息 | 赋值位置 | 结论 |
|---|---|---|
| `rrtPathMsg_` | L183，在 `useGlobalPlanner_` 且 RRT 成功（`poses>=2`）时 | 受参数控制 |
| `polyTrajMsg_` | L194，在 `useGlobalPlanner_` 且 `globalPlanReady_` 时 | 受参数控制 |
| `pwlTrajMsg_` | **全文件无任何赋值**，只在 L519 被读取作非空判断 | ⛔ **任何地图、任何参数都不可能发布** |

**多地图实测**（`global_planner_by_world.csv`）：

| world | `use_global_planner` | rrt_path | poly_traj | pwl | bspline | target_state | 备注 |
|---|---|---|---|---|---|---|---|
| `floorplan2_static` | **true** | **30.27 Hz** | **30.30 Hz** | 0 | 30.27 | 200.0 | ✅ |
| `floorplan2_static` | false | 0 | 0 | 0 | 30.37 | 200.0 | ✅ 参数闸门确认 |
| `corridor_dynamic_9` | **true** | **30.34 Hz** | **30.24 Hz** | 0 | 30.53 | 199.4 | ✅ 跨地图族复现 |
| `floorplan1_static` | true | 0 | 0 | 0 | **0** | **0** | ⚠️ 教师完全没飞，见下 |
| `room_static` | true | — | — | — | — | — | ⚠️ **起飞失败** |

**⇒ 三层结论，不要混为一谈**：

1. **参数闸门（全局、主因）**：`autonomous_flight/use_global_planner` 默认 **false**，
   false 时所有地图的 rrt/poly 都为 0。设为 true 即可拿到，**不需要改 CERLAB 源码**
   （`teacher_yaw_control.launch` 已加该参数）
2. **`pwl_trajectory` 源码级死亡（全局）**：与地图、参数都无关，永远不发
3. **每张地图还需各自满足"能起飞 + 目标点合法"**：
   - `floorplan1_static`：连 `bspline` 和 `target_state` 都是 0 —— 教师**压根没开始导航**，
     大概率是目标点 (5,0) 落在墙里/不可达。**这不是 rrt 的问题**
   - `room_static`：**起飞就失败**，这张地图本身起不来

⚠️ **对 ds1 地图选择的直接影响**：方案里选的训练/测试地图 **floorplan1 与 room 在本次快测中都没能产出可用飞行**。
⇒ **每张候选地图必须先过一次"可飞性验收"**（能起飞 + 有合法目标点 + 教师能持续导航），
再决定是否纳入 ds1。这一步此前没有列入计划。

### 3. 开启全局规划会改变飞行策略（仍然成立）

初版观察到的"飞行行为劣化"（偏离到 (7.57, 9.68)、反复 `Replan for collision`）仍是事实，
只是**不能据此说 rrt_path 拿不到**。两件事要分开：
- **能不能拿到数据** → 能（上表）
- **开了之后教师飞得一样吗** → 不一样，这是用户明确说过不要动的"教师飞行策略"

⇒ 这是一个**需要拍板的权衡**，不是技术障碍。见 `33_ds1_plan.md` §12。

## 对采集方案的直接影响

| 原计划 | 实测后 |
|---|---|
| L1 存 `occ` + `esdf` 裁片 | **只存 `occ`**，ESDF 自己做距离变换 |
| L3 存 `rrt_path.csv` | **删掉这一层** |
| L4 存 bspline + pwl + poly 三级 | **只有 bspline + input_trajectory 可用** |
| 深度图体积未知 | **37.1 MB/s 原始**（float32）⇒ 必须转 16UC1 PNG（毫米）再存 |
| `target_state` 频率假设 ~100 Hz | **实测 200 Hz** |

## 复现

```bash
source scripts/ros_env.sh
roslaunch uav_kd_data_collector sim_world.launch world:=floorplan2_static      # 终端 1
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true  # 终端 2
python3 scripts/fly_goal_sequence.py --goals "4,0 6,2 4,-2 2,2 5,0 1,0" --laps 5  # 终端 3
rostopic hz <话题> ; rostopic bw <话题>                                         # 终端 4
```

⚠️ **每轮必须在全新 ROS master 上起**：kill 掉 roslaunch 后 master 会残留僵尸注册，
新节点静默退出（`51_issues.md` 有记录，本次又踩了一遍）。

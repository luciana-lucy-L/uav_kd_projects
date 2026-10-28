# T16 — 对照 CERLAB 原始文档复核昨天的"不可用"结论（2026-10-23）

> 对照对象：`https://github.com/Zhefan-Xu/CERLAB-UAV-Autonomy`
> 本地 HEAD `e045ce55`（2025-04-02），2026-09-07 已核实与上游一致，故**本地各模块 README 即上游文档**。
> 顶层 README 不列话题，权威接口文档在各子模块的 `README.md` 与 `cfg/*.yaml`。

---

## 复核结论总览

| # | 昨天的结论 | 文档复核 | 处置 |
|---|---|---|---|
| 1 | **ESDF 话题不存在，要拿必须改源码（禁止）** | ❌ **与文档相违背** | **已更正** —— ESDF 有独立节点，可旁路运行 |
| 2 | `use_global_planner` 开启后教师完全不飞 | ⚠️ 文档未否定，但显示这是**官方支持的配置项** | 实测复查（放宽 RRT 超时） |
| 3 | `pwl_trajectory` 源码级不发布 | ✅ **确认，且结论可加强** | 保持，范围扩大 |
| 4 | 机上没有激光雷达，"雷达图"是深度相机建的 | ✅ **官方文档确认** | 保持，补一处措辞 |
| 5 | 只有 1 个前视 RGB-D，无全景 | ✅ **官方文档确认** | 保持 |

---

## 1. ⛔ ESDF —— 昨天的结论错了

**昨天写的**：
> `dynamicMap` 与 `ESDFMap` 是 `occMap` 的兄弟类，dynamic_navigation 用的是前者，不含 ESDF。
> 要拿到它必须改 CERLAB 源码（⛔ 禁止）。**替代方案**：自己对占据图做距离变换。

**文档说的**（`map_manager/README.md`）：
> b. **ESDF Map:** The ESDF map is built upon on the occupancy map. The following command runs the ESDF map:
> ```
> roslaunch map_manager ESDF_map.launch
> ```

**核实**：
- `map_manager/launch/esdf_map.launch` **存在**（README 写的大写 `ESDF_map.launch`，实际文件名小写）
- `map_manager/cfg/esdf_map_param.yaml` 存在
- `esdf_map_node` **已编译**（`/home/l/cerlab_ws/devel/lib/map_manager/esdf_map_node`）
- 该 launch 把参数加载到 ns `/esdf_map`，节点独立运行

**⇒ 前半句对，后半句错。**
"dynamic_navigation 的地图不含 ESDF" 成立；但"必须改源码才能拿到" **不成立** ——
ESDF 可以作为**旁路节点**单独起，只订阅 depth + odom 自建一份地图，
**不改 CERLAB 源码，也不改变教师的飞行决策**。

**已落地**：`ros_ws/src/uav_kd_data_collector/launch/esdf_map_side.launch`
（参数复用教师的 `mapping_param.yaml`，避免 map_manager 自带 cfg 里 mavros 话题名不匹配）。

---

## 2. ⚠️ `use_global_planner` —— 文档显示是官方配置项

**文档/配置证据**：
- `autonomous_flight/cfg/dynamic_navigation/flight_base.yaml`：
  `use_global_planner: false`、`use_yaw_control: false` —— **两者都是出厂默认值**，
  说明都是官方预期用户可调的配置，不是隐藏开关
- `trajectory_planner/README.md` 把 RRT + min-snap 的组合作为**官方 demo** 提供：
  `roslaunch trajectory_planner poly_RRT_goal_interactive.launch`
  （"The example of the **global** trajectory planning using the min-snap trajectory optimization with the global planner"）
- `autonomous_flight/cfg/dynamic_navigation/planner_param.yaml`：
  `rrt/timeout: 0.1`、`rrt/ignore_unknown: true`、`rrt/pass_goal_check: true`

**⇒ 文档没有否定昨天的实测结果**（T15a：开启后教师 0/6 到达、路径 0.0 m，3/3 一致），
**但它表明这是一条官方支持的路径，失败更可能是参数问题而非功能不可用。**
最可疑的参数是 **`rrt/timeout: 0.1`**（只给 RRT 0.1 秒搜索）。

**复查实验**：同一地图、同一目标序列，比较
`gp=false/timeout=0.1`（对照）、`gp=true/timeout=0.5`、`gp=true/timeout=2.0`。

---

## 3. ✅ `pwl_trajectory` —— 确认，且结论比昨天更强

昨天只查了 `dynamicNavigation.cpp`。本次把**全部飞行模式**都查了：

| 文件 | `pwlTrajMsg_ =` 赋值次数 |
|---|---|
| `simulation/navigation.cpp` | **0** |
| `simulation/dynamic_navigation_node.cpp` | **0** |
| `simulation/dynamic_exploration_node.cpp` | **0** |
| `simulation/dynamic_inspection_node.cpp` | **0** |
| `simulation/navigation_node.cpp` | **0** |

全部只在发布前被读一次做非空判断（如 `navigation.cpp:489`）。

⚠️ 注意区分：`pwlTraj` **类本身是在用的**
（`trajectory_planner/include/trajectory_planner/piecewiseLinearTraj.h`，
`dynamicNavigation.cpp:339` 调用 `pwlTraj_->makePlan(inputTraj, ...)`），
但结果写进**局部变量**喂给 B 样条优化器，**从不写进 `pwlTrajMsg_`，因此从不发布**。

**⇒ 昨天的"源码级不可用"成立，且适用范围从 dynamic_navigation 扩大到全部飞行模式。**

---

## 4. ✅ 传感器 —— 官方文档确认

`uav_simulator/README.md` §V ROS Topics 列出的机载传感器话题（Non-PX4 仿真器）：

```
/camera/color/image_raw    The color image from the onboard camera.
/camera/depth/image_raw    The depth image from the onboard camera.
/camera/depth/points       The depth cloud from the onboard camera.
```

**"the onboard camera"（单数），没有任何 LiDAR 话题。** ⇒ 昨天的结论成立。

**一处措辞要补**：框架**本身支持 LiDAR 输入**
（`mapping_param.yaml`：`sensor_input_mode: 0 # 0 camera 1: lidar`，
`occupancyMap.cpp:33` 读该参数）。
准确说法是：**框架支持 LiDAR，但仿真的无人机模型没装 LiDAR，所以占据/ESDF 地图是深度相机建的。**

---

## 5. ✅ 无全景/多相机 —— 官方文档确认

同上 §V 的话题列表只有一组 `camera/*`。
加装需要改 `uav_simulator` 的 urdf/sdf（CLAUDE.md §1 禁止）。⇒ 结论成立。

---

## 6. 实测复查结果

地图 `floorplan2_static`，同一条 4 目标序列，每组全新 ROS master。

| case | `use_global_planner` | `rrt/timeout` | **/esdf_map/esdf** | rrt_path | bspline | 路径 | 动了吗 |
|---|---|---|---|---|---|---|---|
| 对照 | false | 0.1 | **19.96 Hz / 5.29 MB/s** | 0 | 30.5 Hz | 17.1 m | 是 |
| A | true | 0.5 | **19.96 Hz / 7.26 MB/s** | 0 | 0 | **0.0 m** | 否 |
| B | true | **2.0** | **19.96 Hz / 6.77 MB/s** | 0 | 0 | **11.0 m** | **是** |

### 6.1 ✅ ESDF 旁路节点可用 —— 昨天的结论正式作废

`/esdf_map/esdf` 在**三种配置下都稳定发布 19.96 Hz / 5.3–7.3 MB/s**，
与教师是否开全局规划无关 —— 它是独立旁路，只吃 depth + odom。

⇒ **ds1 的 L1 层可以直接拿教师口径的 ESDF，不必自己对占据图做距离变换。**
体积可接受（约 6 MB/s，与 2D 占据图的 3.5 MB/s 同量级，远小于深度点云的 305 MB/s）。

### 6.2 ⚠️ `use_global_planner` —— 昨天的结论**下得太死**

昨天（T15a）写的是"开启后教师**完全不飞**（0/6 到达、路径 0.0 m，3/3 一致）"。

本次复查显示**它是超时参数依赖的**：

| `rrt/timeout` | 路径 | 教师日志 |
|---|---|---|
| **0.1 s（出厂默认）** | 0.0 m | 无一次 `Trajectory generated successfully.` |
| 0.5 s | 0.0 m | 同上 |
| **2.0 s** | **11.0 m** | **2 次 `Trajectory generated successfully.`** |

⇒ 正确表述应为：**在 CERLAB 出厂默认的 `rrt/timeout: 0.1` 下，全局规划在本仿真中无法产出可飞轨迹；
把超时放宽到 2.0 s 可部分恢复（11.0 m vs 对照 17.1 m）。**
**不是"功能不可用"，是"默认参数不够用"。**

### 6.3 ❓ `rrt_path` 的可用性重新变为未决

三组测量中 `rrt_path` 都是 0 Hz —— 但 case B 里教师**确实成功生成了轨迹并飞了 11 m**，
按源码（`rrtPathMsg_` 非空即发布）此时应当有 `rrt_path`。
**测量窗口（10 s）可能错过了发布时段**（B 组全程只有 2 次全局规划）。

⚠️ **因此不能据此断言 `rrt_path` 不发布。** 需要一次干净的跟进实验：
长时间订阅计数（而非 `rostopic hz` 窗口采样）+ 多个 timeout 档位。
**在该实验完成前，`33_ds1_plan.md` §12 里"L3 删除"的处置保持，但理由要改为
"默认参数下教师不可用 + 可用性未确认"，而不是"话题不发布"。**

---

## 7. 处置清单

| 文档 | 改什么 |
|---|---|
| `20_architecture/22_teacher_data_nodes.md` | ESDF 从 🔴 不可用 → ✅ 旁路节点可取（19.96 Hz） |
| `30_plan/33_ds1_plan.md` §12 | L1 不再需要自算距离变换；L3 的否决理由改写 |
| `50_records/50_log.md` | 本次复查记录 |
| `results/tables/T15_global_planner_ab/README.zh.md` | 加更正块：结论是超时参数依赖的 |
